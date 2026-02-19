"""
Provider Adapter Management

Handles different provider types and their specific implementations.
"""

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from domains.provider import ModelInfo, ProviderConfig, ModelCapability, ModelStatus
from utils.logger import get_logger
from utils.errors import ProviderError

logger = get_logger(__name__)


class BaseProviderAdapter(ABC):
    """Base class for provider adapters."""

    def __init__(self, provider: ProviderConfig):
        self.provider = provider
        self._client: Optional[httpx.AsyncClient] = None
        self._last_health_check: Optional[datetime] = None
        self._health_status: bool = False

    @abstractmethod
    async def fetch_models(self, force_refresh: bool = False) -> List[ModelInfo]:
        """Fetch available models from provider."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check provider health."""
        pass

    @abstractmethod
    async def test_authentication(self) -> bool:
        """Test provider authentication."""
        pass

    async def get_client(self) -> httpx.AsyncClient:
        """Get HTTP client for provider."""
        if self._client is None:
            timeout = httpx.Timeout(
                connect=10.0,
                read=self.provider.timeout,
                write=10.0,
                pool=10.0,
            )
            
            self._client = httpx.AsyncClient(
                timeout=timeout,
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
            )
        return self._client

    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    def _build_headers(self) -> Dict[str, str]:
        """Build request headers based on auth type."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "AI-Provider-Server/1.0.0",
        }

        if self.provider.auth_type == "api_key" and self.provider.api_key:
            headers["Authorization"] = f"Bearer {self.provider.api_key}"
        elif self.provider.auth_type == "basic_auth" and self.provider.api_key:
            # For basic auth, api_key should be "username:password"
            import base64
            encoded = base64.b64encode(self.provider.api_key.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"

        return headers

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        reraise=True,
    )
    async def _make_request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> httpx.Response:
        """Make HTTP request with retry logic."""
        client = await self.get_client()
        headers = self._build_headers()
        
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        try:
            response = await client.request(method, url, headers=headers, **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error {e.response.status_code} for {self.provider.name}: {e.response.text}")
            raise ProviderError(f"HTTP error {e.response.status_code}: {e.response.text}")
        except httpx.ConnectError as e:
            logger.error(f"Connection error for {self.provider.name}: {e}")
            raise ProviderError(f"Connection failed: {e}")
        except httpx.TimeoutException as e:
            logger.error(f"Timeout error for {self.provider.name}: {e}")
            raise ProviderError(f"Request timeout: {e}")


class OpenAIAdapter(BaseProviderAdapter):
    """Adapter for OpenAI-compatible providers."""

    async def fetch_models(self, force_refresh: bool = False) -> List[ModelInfo]:
        """Fetch models from OpenAI-compatible API."""
        try:
            if not self.provider.base_url:
                raise ProviderError("Base URL not configured for OpenAI provider")

            models_url = f"{self.provider.base_url.rstrip('/')}/models"
            response = await self._make_request("GET", models_url)
            data = response.json()

            models = []
            for model_data in data.get("data", []):
                model = self._parse_openai_model(model_data)
                if model:
                    models.append(model)

            logger.info(f"Fetched {len(models)} models from OpenAI provider {self.provider.name}")
            return models

        except Exception as e:
            logger.error(f"Failed to fetch models from OpenAI provider {self.provider.name}: {e}")
            raise ProviderError(f"Failed to fetch models: {e}")

    async def health_check(self) -> bool:
        """Check OpenAI provider health."""
        try:
            if not self.provider.base_url:
                return False

            # Simple health check by fetching models
            await self.fetch_models()
            self._health_status = True
            self._last_health_check = datetime.utcnow()
            return True

        except Exception as e:
            logger.error(f"Health check failed for OpenAI provider {self.provider.name}: {e}")
            self._health_status = False
            self._last_health_check = datetime.utcnow()
            return False

    async def test_authentication(self) -> bool:
        """Test OpenAI authentication."""
        try:
            await self.fetch_models()
            return True
        except Exception:
            return False

    def _parse_openai_model(self, model_data: Dict[str, Any]) -> Optional[ModelInfo]:
        """Parse OpenAI model data."""
        try:
            model_id = model_data.get("id")
            if not model_id:
                return None

            # Extract model name from ID or use ID as name
            name = model_data.get("object", model_id)
            
            # Determine capabilities based on model ID patterns
            capabilities = {ModelCapability.CHAT}
            
            if any(x in model_id.lower() for x in ["gpt-4", "claude", "gemini"]):
                capabilities.add(ModelCapability.FUNCTION_CALLING)
                capabilities.add(ModelCapability.STREAMING)
            
            if "vision" in model_id.lower() or any(x in model_id.lower() for x in ["gpt-4-v", "claude-3"]):
                capabilities.add(ModelCapability.VISION)
                capabilities.add(ModelCapability.MULTIMODAL)
            
            if "embedding" in model_id.lower():
                capabilities = {ModelCapability.EMBEDDINGS}
            
            # Default context lengths based on model patterns
            context_length = 4096
            if "gpt-4" in model_id.lower():
                context_length = 8192
            elif "gpt-4-32k" in model_id.lower():
                context_length = 32768
            elif "gpt-3.5" in model_id.lower():
                context_length = 4096
            elif "claude-3" in model_id.lower():
                context_length = 200000
            elif "gemini" in model_id.lower():
                context_length = 32768

            return ModelInfo(
                id=model_id,
                name=name,
                provider_name=self.provider.name,
                context_length=context_length,
                capabilities=capabilities,
                status=ModelStatus.ACTIVE,
                raw_data=model_data,
            )

        except Exception as e:
            logger.error(f"Failed to parse OpenAI model {model_data.get('id')}: {e}")
            return None


class OpenCodeZenAdapter(BaseProviderAdapter):
    """Adapter for OpenCode Zen provider."""

    async def fetch_models(self, force_refresh: bool = False) -> List[ModelInfo]:
        """Fetch models from OpenCode Zen API."""
        try:
            if not self.provider.base_url:
                raise ProviderError("Base URL not configured for OpenCode Zen provider")

            # Use models_url if configured, otherwise default endpoint
            models_url = self.provider.models_url or f"{self.provider.base_url.rstrip('/')}/models"
            
            response = await self._make_request("GET", models_url)
            data = response.json()

            models = []
            for model_data in data.get("models", data.get("data", [])):
                model = self._parse_zen_model(model_data)
                if model:
                    models.append(model)

            logger.info(f"Fetched {len(models)} models from OpenCode Zen provider {self.provider.name}")
            return models

        except Exception as e:
            logger.error(f"Failed to fetch models from OpenCode Zen provider {self.provider.name}: {e}")
            raise ProviderError(f"Failed to fetch models: {e}")

    async def health_check(self) -> bool:
        """Check OpenCode Zen provider health."""
        try:
            if not self.provider.base_url:
                return False

            # Try to fetch a small model list as health check
            models_url = self.provider.models_url or f"{self.provider.base_url.rstrip('/')}/models"
            response = await self._make_request("GET", models_url)
            
            self._health_status = True
            self._last_health_check = datetime.utcnow()
            return True

        except Exception as e:
            logger.error(f"Health check failed for OpenCode Zen provider {self.provider.name}: {e}")
            self._health_status = False
            self._last_health_check = datetime.utcnow()
            return False

    async def test_authentication(self) -> bool:
        """Test OpenCode Zen authentication."""
        try:
            await self.fetch_models()
            return True
        except Exception:
            return False

    def _parse_zen_model(self, model_data: Dict[str, Any]) -> Optional[ModelInfo]:
        """Parse OpenCode Zen model data."""
        try:
            model_id = model_data.get("id")
            if not model_id:
                return None

            name = model_data.get("name", model_id)
            context_length = model_data.get("context_length", 4096)
            max_tokens = model_data.get("max_tokens")
            
            # Parse capabilities
            capabilities = set()
            raw_capabilities = model_data.get("capabilities", [])
            if isinstance(raw_capabilities, list):
                for cap in raw_capabilities:
                    try:
                        capabilities.add(ModelCapability(cap.lower()))
                    except ValueError:
                        continue
            
            # Default to chat if no capabilities specified
            if not capabilities:
                capabilities = {ModelCapability.CHAT}

            # Check if model is free
            is_free = model_data.get("is_free", False)
            if not is_free and not self.provider.api_key:
                # Skip paid models if no API key
                return None

            return ModelInfo(
                id=model_id,
                name=name,
                provider_name=self.provider.name,
                context_length=context_length,
                max_tokens=max_tokens,
                capabilities=capabilities,
                status=ModelStatus.ACTIVE,
                raw_data=model_data,
            )

        except Exception as e:
            logger.error(f"Failed to parse OpenCode Zen model {model_data.get('id')}: {e}")
            return None


class GitHubCopilotAdapter(BaseProviderAdapter):
    """Adapter for GitHub Copilot provider."""

    async def fetch_models(self, force_refresh: bool = False) -> List[ModelInfo]:
        """Fetch models from GitHub Copilot."""
        try:
            # GitHub Copilot models are typically static
            # Could be fetched from a configuration file or API if available
            models = [
                ModelInfo(
                    id="gpt-4o",
                    name="GPT-4o GitHub Copilot",
                    provider_name=self.provider.name,
                    context_length=128000,
                    capabilities={
                        ModelCapability.CHAT,
                        ModelCapability.FUNCTION_CALLING,
                        ModelCapability.STREAMING,
                        ModelCapability.VISION,
                        ModelCapability.MULTIMODAL,
                    },
                    status=ModelStatus.ACTIVE,
                ),
                ModelInfo(
                    id="gpt-4.1",
                    name="GPT-4.1 GitHub Copilot",
                    provider_name=self.provider.name,
                    context_length=128000,
                    capabilities={
                        ModelCapability.CHAT,
                        ModelCapability.FUNCTION_CALLING,
                        ModelCapability.STREAMING,
                    },
                    status=ModelStatus.ACTIVE,
                ),
                ModelInfo(
                    id="gpt-5-mini",
                    name="GPT-5 Mini GitHub Copilot",
                    provider_name=self.provider.name,
                    context_length=128000,
                    capabilities={
                        ModelCapability.CHAT,
                        ModelCapability.FUNCTION_CALLING,
                        ModelCapability.STREAMING,
                    },
                    status=ModelStatus.ACTIVE,
                ),
            ]

            logger.info(f"Returned {len(models)} static models for GitHub Copilot provider {self.provider.name}")
            return models

        except Exception as e:
            logger.error(f"Failed to get models from GitHub Copilot provider {self.provider.name}: {e}")
            raise ProviderError(f"Failed to get models: {e}")

    async def health_check(self) -> bool:
        """Check GitHub Copilot health."""
        try:
            # For GitHub Copilot, we might need to test the actual API
            # For now, assume healthy if provider is enabled
            self._health_status = True
            self._last_health_check = datetime.utcnow()
            return True

        except Exception as e:
            logger.error(f"Health check failed for GitHub Copilot provider {self.provider.name}: {e}")
            self._health_status = False
            self._last_health_check = datetime.utcnow()
            return False

    async def test_authentication(self) -> bool:
        """Test GitHub Copilot authentication."""
        try:
            # Would need to implement actual authentication test
            return True
        except Exception:
            return False


class CustomAdapter(BaseProviderAdapter):
    """Adapter for custom providers with configurable endpoints."""

    async def fetch_models(self, force_refresh: bool = False) -> List[ModelInfo]:
        """Fetch models from custom provider."""
        try:
            if not self.provider.models_url:
                raise ProviderError("Models URL not configured for custom provider")

            response = await self._make_request("GET", self.provider.models_url)
            data = response.json()

            models = []
            # Try different common response formats
            model_list = (
                data.get("models") or
                data.get("data") or
                data if isinstance(data, list) else []
            )

            for model_data in model_list:
                model = self._parse_custom_model(model_data)
                if model:
                    models.append(model)

            logger.info(f"Fetched {len(models)} models from custom provider {self.provider.name}")
            return models

        except Exception as e:
            logger.error(f"Failed to fetch models from custom provider {self.provider.name}: {e}")
            raise ProviderError(f"Failed to fetch models: {e}")

    async def health_check(self) -> bool:
        """Check custom provider health."""
        try:
            if not self.provider.models_url:
                return False

            response = await self._make_request("GET", self.provider.models_url)
            self._health_status = True
            self._last_health_check = datetime.utcnow()
            return True

        except Exception as e:
            logger.error(f"Health check failed for custom provider {self.provider.name}: {e}")
            self._health_status = False
            self._last_health_check = datetime.utcnow()
            return False

    async def test_authentication(self) -> bool:
        """Test custom provider authentication."""
        try:
            await self.fetch_models()
            return True
        except Exception:
            return False

    def _parse_custom_model(self, model_data: Dict[str, Any]) -> Optional[ModelInfo]:
        """Parse custom model data with flexible parsing."""
        try:
            # Try different field names for model ID
            model_id = (
                model_data.get("id") or
                model_data.get("model_id") or
                model_data.get("name") or
                model_data.get("model")
            )
            
            if not model_id:
                return None

            # Try different field names for model name
            name = (
                model_data.get("name") or
                model_data.get("display_name") or
                model_data.get("description") or
                model_id
            )

            # Context length
            context_length = (
                model_data.get("context_length") or
                model_data.get("max_context") or
                model_data.get("context_window") or
                4096
            )

            # Max tokens
            max_tokens = model_data.get("max_tokens")

            # Capabilities
            capabilities = set()
            raw_capabilities = model_data.get("capabilities", [])
            if isinstance(raw_capabilities, list):
                for cap in raw_capabilities:
                    try:
                        capabilities.add(ModelCapability(str(cap).lower()))
                    except ValueError:
                        continue
            elif isinstance(raw_capabilities, str):
                try:
                    capabilities.add(ModelCapability(raw_capabilities.lower()))
                except ValueError:
                    pass

            # Default to chat if no capabilities
            if not capabilities:
                capabilities = {ModelCapability.CHAT}

            return ModelInfo(
                id=model_id,
                name=name,
                provider_name=self.provider.name,
                context_length=context_length,
                max_tokens=max_tokens,
                capabilities=capabilities,
                status=ModelStatus.ACTIVE,
                raw_data=model_data,
            )

        except Exception as e:
            logger.error(f"Failed to parse custom model: {e}")
            return None


class ProviderAdapterManager:
    """Manager for provider adapters."""

    def __init__(self):
        self._adapters: Dict[str, BaseProviderAdapter] = {}
        self._adapter_classes = {
            "openai": OpenAIAdapter,
            "anthropic": OpenAIAdapter,  # Uses OpenAI-compatible format
            "google": OpenAIAdapter,     # Uses OpenAI-compatible format
            "azure": OpenAIAdapter,      # Uses OpenAI-compatible format
            "opencode_zen": OpenCodeZenAdapter,
            "github_copilot": GitHubCopilotAdapter,
            "custom": CustomAdapter,
        }

    async def register_provider(self, provider: ProviderConfig) -> None:
        """Register a provider adapter."""
        try:
            adapter_class = self._adapter_classes.get(provider.type.value)
            if not adapter_class:
                raise ProviderError(f"No adapter class for provider type: {provider.type.value}")

            adapter = adapter_class(provider)
            self._adapters[provider.name] = adapter
            
            # Test authentication
            if not await adapter.test_authentication():
                logger.warning(f"Authentication test failed for provider {provider.name}")
            
            logger.info(f"Registered adapter for provider {provider.name}")
            
        except Exception as e:
            logger.error(f"Failed to register adapter for provider {provider.name}: {e}")
            raise ProviderError(f"Failed to register adapter: {e}")

    async def unregister_provider(self, provider_name: str) -> None:
        """Unregister a provider adapter."""
        if provider_name in self._adapters:
            adapter = self._adapters[provider_name]
            await adapter.close()
            del self._adapters[provider_name]
            logger.info(f"Unregistered adapter for provider {provider_name}")

    async def update_provider(self, provider: ProviderConfig) -> None:
        """Update a provider adapter."""
        await self.unregister_provider(provider.name)
        await self.register_provider(provider)

    def get_adapter(self, provider_name: str) -> Optional[BaseProviderAdapter]:
        """Get adapter by provider name."""
        return self._adapters.get(provider_name)

    def get_all_adapters(self) -> Dict[str, BaseProviderAdapter]:
        """Get all registered adapters."""
        return self._adapters.copy()

    async def close_all(self) -> None:
        """Close all adapters."""
        for adapter in self._adapters.values():
            await adapter.close()
        self._adapters.clear()

    async def health_check_all(self) -> Dict[str, bool]:
        """Health check all providers."""
        results = {}
        for name, adapter in self._adapters.items():
            try:
                results[name] = await adapter.health_check()
            except Exception as e:
                logger.error(f"Health check failed for provider {name}: {e}")
                results[name] = False
        return results
