"""
Provider Connection Module

Handles connections to various AI providers with support for:
- API Key authentication
- Device code authentication (OAuth2)
- Web authentication flows
- Basic authentication
- No authentication (public endpoints)
"""

from typing import Any, Dict, Optional, AsyncGenerator, Callable
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
import asyncio
import aiohttp
import json

from app.domain.models import AIProvider, AIModel, ModelCapabilities, ModelPricing, ModelStatus
from app.config.settings import ProviderAuthConfig, ProviderConfig


class AuthError(Exception):
    """Authentication error"""
    def __init__(self, message: str, provider_id: str = None):
        self.provider_id = provider_id
        super().__init__(message)


class ConnectionError(Exception):
    """Connection error"""
    def __init__(self, message: str, provider_id: str = None, status_code: int = None):
        self.provider_id = provider_id
        self.status_code = status_code
        super().__init__(message)


@dataclass
class AuthContext:
    """Authentication context"""
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expires_at: Optional[datetime] = None
    device_code: Optional[str] = None
    user_code: Optional[str] = None
    verification_uri: Optional[str] = None
    auth_headers: Dict[str, str] = None
    
    def __post_init__(self):
        if self.auth_headers is None:
            self.auth_headers = {}
    
    @property
    def is_expired(self) -> bool:
        """Check if token is expired"""
        if not self.expires_at:
            return False
        return datetime.utcnow() >= self.expires_at
    
    @property
    def is_authenticated(self) -> bool:
        """Check if authenticated"""
        return bool(self.access_token) and not self.is_expired


class BaseAuthHandler(ABC):
    """Base authentication handler"""
    
    def __init__(self, config: ProviderAuthConfig):
        self.config = config
        self.context = AuthContext()
    
    @abstractmethod
    async def authenticate(self) -> AuthContext:
        """Perform authentication and return auth context"""
        pass
    
    @abstractmethod
    def get_headers(self) -> Dict[str, str]:
        """Get authentication headers"""
        pass
    
    async def refresh(self) -> AuthContext:
        """Refresh authentication if needed"""
        return self.context


class ApiKeyAuthHandler(BaseAuthHandler):
    """API Key authentication handler"""
    
    async def authenticate(self) -> AuthContext:
        """API key auth is immediate"""
        if not self.config.api_key:
            raise AuthError("API key is required")
        
        self.context.access_token = self.config.api_key
        return self.context
    
    def get_headers(self) -> Dict[str, str]:
        """Get API key headers"""
        if not self.context.access_token:
            return {}
        
        prefix = self.config.api_key_prefix or "Bearer"
        header_name = self.config.api_key_header or "Authorization"
        
        return {
            header_name: f"{prefix} {self.context.access_token}" if prefix else self.context.access_token
        }


class BasicAuthHandler(BaseAuthHandler):
    """Basic authentication handler"""
    
    async def authenticate(self) -> AuthContext:
        """Basic auth is immediate"""
        import base64
        
        if not self.config.username or not self.config.password:
            raise AuthError("Username and password are required for basic auth")
        
        credentials = base64.b64encode(
            f"{self.config.username}:{self.config.password}".encode()
        ).decode()
        
        self.context.auth_headers["Authorization"] = f"Basic {credentials}"
        return self.context
    
    def get_headers(self) -> Dict[str, str]:
        """Get basic auth headers"""
        return self.context.auth_headers


class DeviceCodeAuthHandler(BaseAuthHandler):
    """Device code (OAuth2) authentication handler"""
    
    def __init__(self, config: ProviderAuthConfig):
        super().__init__(config)
        self._poll_interval = 5
        self._max_attempts = 60
    
    async def authenticate(self) -> AuthContext:
        """Start device code flow"""
        if not self.config.device_code_url:
            raise AuthError("Device code URL is required")
        
        async with aiohttp.ClientSession() as session:
            # Step 1: Request device code
            payload = {
                "client_id": self.config.client_id,
                "scope": self.config.scope or "",
            }
            
            async with session.post(
                self.config.device_code_url,
                data=payload
            ) as response:
                if response.status != 200:
                    raise AuthError(f"Failed to get device code: {response.status}")
                
                data = await response.json()
                
                self.context.device_code = data.get("device_code")
                self.context.user_code = data.get("user_code")
                self.context.verification_uri = data.get("verification_uri")
                
                # Poll for token
                await self._poll_for_token()
        
        return self.context
    
    async def _poll_for_token(self) -> None:
        """Poll for access token"""
        if not self.config.token_url:
            raise AuthError("Token URL is required")
        
        async with aiohttp.ClientSession() as session:
            for attempt in range(self._max_attempts):
                await asyncio.sleep(self._poll_interval)
                
                payload = {
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    "device_code": self.context.device_code,
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                }
                
                async with session.post(
                    self.config.token_url,
                    data=payload
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        self.context.access_token = data.get("access_token")
                        self.context.refresh_token = data.get("refresh_token")
                        
                        expires_in = data.get("expires_in")
                        if expires_in:
                            self.context.expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
                        
                        return
                    elif response.status == 400:
                        data = await response.json()
                        error = data.get("error")
                        if error == "authorization_pending":
                            continue
                        elif error == "slow_down":
                            self._poll_interval += 5
                        else:
                            raise AuthError(f"Device code error: {error}")
        
        raise AuthError("Device code authentication timed out")
    
    async def refresh(self) -> AuthContext:
        """Refresh access token"""
        if not self.context.refresh_token:
            raise AuthError("No refresh token available")
        
        if not self.config.token_url:
            raise AuthError("Token URL is required")
        
        async with aiohttp.ClientSession() as session:
            payload = {
                "grant_type": "refresh_token",
                "refresh_token": self.context.refresh_token,
                "client_id": self.config.client_id,
                "client_secret": self.config.client_secret,
            }
            
            async with session.post(
                self.config.token_url,
                data=payload
            ) as response:
                if response.status != 200:
                    raise AuthError(f"Failed to refresh token: {response.status}")
                
                data = await response.json()
                self.context.access_token = data.get("access_token")
                
                expires_in = data.get("expires_in")
                if expires_in:
                    self.context.expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        return self.context
    
    def get_headers(self) -> Dict[str, str]:
        """Get OAuth headers"""
        if not self.context.access_token:
            return {}
        return {"Authorization": f"Bearer {self.context.access_token}"}


class OAuthAuthHandler(BaseAuthHandler):
    """OAuth2 client credentials flow handler"""
    
    async def authenticate(self) -> AuthContext:
        """Authenticate with OAuth2 client credentials"""
        if not self.config.token_url:
            raise AuthError("Token URL is required")
        
        async with aiohttp.ClientSession() as session:
            payload = {
                "grant_type": "client_credentials",
                "client_id": self.config.client_id,
                "client_secret": self.config.client_secret,
                "scope": self.config.scope or "",
            }
            
            async with session.post(
                self.config.token_url,
                data=payload
            ) as response:
                if response.status != 200:
                    raise AuthError(f"OAuth authentication failed: {response.status}")
                
                data = await response.json()
                self.context.access_token = data.get("access_token")
                
                expires_in = data.get("expires_in")
                if expires_in:
                    self.context.expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        return self.context
    
    def get_headers(self) -> Dict[str, str]:
        """Get OAuth headers"""
        if not self.context.access_token:
            return {}
        return {"Authorization": f"Bearer {self.context.access_token}"}


class NoAuthHandler(BaseAuthHandler):
    """No authentication handler (public endpoints)"""
    
    async def authenticate(self) -> AuthContext:
        """No authentication needed"""
        return self.context
    
    def get_headers(self) -> Dict[str, str]:
        """No headers needed"""
        return {}


class AuthHandlerFactory:
    """Factory for creating authentication handlers"""
    
    _handlers: Dict[str, type] = {
        "api_key": ApiKeyAuthHandler,
        "basic": BasicAuthHandler,
        "device_code": DeviceCodeAuthHandler,
        "oauth": OAuthAuthHandler,
        "web": OAuthAuthHandler,  # Web auth uses OAuth flow
        "none": NoAuthHandler,
    }
    
    @classmethod
    def create(cls, auth_type: str, config: ProviderAuthConfig) -> BaseAuthHandler:
        """Create authentication handler"""
        handler_class = cls._handlers.get(auth_type)
        if not handler_class:
            raise ValueError(f"Unsupported auth type: {auth_type}")
        return handler_class(config)


class ProviderConnection:
    """Manages connection to an AI provider"""
    
    def __init__(self, provider: AIProvider, config: ProviderConfig):
        self.provider = provider
        self.config = config
        self.auth_handler: Optional[BaseAuthHandler] = None
        self._session: Optional[aiohttp.ClientSession] = None
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize connection and authenticate"""
        if self._initialized:
            return
        
        # Create auth handler
        auth_config = self.config.auth or ProviderAuthConfig()
        self.auth_handler = AuthHandlerFactory.create(auth_config.type, auth_config)
        
        # Authenticate
        await self.auth_handler.authenticate()
        
        # Create HTTP session
        timeout = aiohttp.ClientTimeout(
            total=self.config.timeout,
            connect=self.config.timeout / 4
        )
        self._session = aiohttp.ClientSession(timeout=timeout)
        
        self._initialized = True
    
    async def close(self) -> None:
        """Close connection"""
        if self._session:
            await self._session.close()
            self._session = None
        self._initialized = False
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers with auth"""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        
        # Add auth headers
        if self.auth_handler:
            headers.update(self.auth_handler.get_headers())
        
        # Add custom headers from config
        if self.config.custom_headers:
            headers.update(self.config.custom_headers)
        
        return headers
    
    async def fetch_models(self) -> Dict[str, AIModel]:
        """Fetch available models from provider"""
        await self.initialize()
        
        models_url = self.config.models_endpoint or f"{self.config.base_url}{self.config.api_base}/models"
        
        try:
            async with self._session.get(
                models_url,
                headers=self._get_headers()
            ) as response:
                if response.status == 401:
                    raise AuthError("Authentication failed", self.provider.id)
                
                response.raise_for_status()
                
                data = await response.json()
                return self._parse_models(data)
        
        except aiohttp.ClientError as e:
            raise ConnectionError(
                f"Failed to fetch models: {str(e)}",
                self.provider.id
            )
    
    def _parse_models(self, data: Any) -> Dict[str, AIModel]:
        """Parse models from provider response"""
        models = {}
        
        # Handle different response formats
        model_list = data
        if isinstance(data, dict):
            model_list = data.get("data", data.get("models", []))
        
        if not isinstance(model_list, list):
            return models
        
        for model_data in model_list:
            if not isinstance(model_data, dict):
                continue
            
            model_id = model_data.get("id")
            if not model_id:
                continue
            
            # Handle nested model ID (provider/model)
            if "/" in model_id:
                _, model_id = model_id.split("/", 1)
            
            model = AIModel(
                id=model_id,
                name=model_data.get("name", model_id),
                provider_id=self.provider.id,
                context_length=model_data.get("context_length", 8192),
                max_output_tokens=model_data.get("max_output_tokens", 4096),
                capabilities=ModelCapabilities(
                    text=model_data.get("capabilities", {}).get("text", True),
                    vision=model_data.get("capabilities", {}).get("vision", False),
                    audio=model_data.get("capabilities", {}).get("audio", False),
                    tool_call=model_data.get("capabilities", {}).get("tool_call", False),
                    reasoning=model_data.get("capabilities", {}).get("reasoning", False),
                ),
                pricing=ModelPricing(
                    input_cost=model_data.get("pricing", {}).get("input", 0),
                    output_cost=model_data.get("pricing", {}).get("output", 0),
                ),
                status=ModelStatus(model_data.get("status", "active")),
                raw_data=model_data,
            )
            
            models[model_id] = model
        
        return models
    
    async def chat_completion(
        self,
        model_id: str,
        messages: list,
        stream: bool = False,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Send chat completion request"""
        await self.initialize()
        
        url = f"{self.config.base_url}{self.config.api_base}/chat/completions"
        
        payload = {
            "model": model_id,
            "messages": messages,
            "stream": stream,
        }
        
        # Add optional parameters
        for key in ["temperature", "max_tokens", "top_p", "stop", "presence_penalty", "frequency_penalty"]:
            if key in kwargs and kwargs[key] is not None:
                payload[key] = kwargs[key]
        
        try:
            if stream:
                async with self._session.post(
                    url,
                    headers=self._get_headers(),
                    json=payload
                ) as response:
                    response.raise_for_status()
                    
                    async for line in response.content:
                        line = line.decode("utf-8").strip()
                        if not line or not line.startswith("data: "):
                            continue
                        
                        data = line[6:]  # Remove "data: " prefix
                        if data == "[DONE]":
                            yield {"done": True}
                            break
                        
                        try:
                            chunk = json.loads(data)
                            yield chunk
                        except json.JSONDecodeError:
                            continue
            else:
                async with self._session.post(
                    url,
                    headers=self._get_headers(),
                    json=payload
                ) as response:
                    response.raise_for_status()
                    yield await response.json()
        
        except aiohttp.ClientError as e:
            raise ConnectionError(
                f"Chat completion failed: {str(e)}",
                self.provider.id
            )
    
    async def check_health(self) -> bool:
        """Check if provider is healthy"""
        try:
            await self.initialize()
            
            # Try to fetch models as health check
            health_url = self.config.models_endpoint or f"{self.config.base_url}{self.config.api_base}/models"
            
            async with self._session.get(
                health_url,
                headers=self._get_headers(),
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                return response.status == 200
        
        except Exception:
            return False


class ConnectionManager:
    """Manages provider connections with topology awareness"""
    
    def __init__(self):
        self._connections: Dict[str, ProviderConnection] = {}
        self._lock = asyncio.Lock()
    
    async def get_connection(
        self,
        provider: AIProvider,
        config: ProviderConfig
    ) -> ProviderConnection:
        """Get or create connection for provider"""
        async with self._lock:
            if provider.id not in self._connections:
                connection = ProviderConnection(provider, config)
                await connection.initialize()
                self._connections[provider.id] = connection
            
            return self._connections[provider.id]
    
    async def close_connection(self, provider_id: str) -> None:
        """Close connection for provider"""
        async with self._lock:
            if provider_id in self._connections:
                await self._connections[provider_id].close()
                del self._connections[provider_id]
    
    async def close_all(self) -> None:
        """Close all connections"""
        async with self._lock:
            for connection in self._connections.values():
                await connection.close()
            self._connections.clear()
    
    async def get_healthy_providers(self) -> list:
        """Get list of healthy providers"""
        healthy = []
        for provider_id, connection in self._connections.items():
            if await connection.check_health():
                healthy.append(provider_id)
        return healthy
