"""
Configuration Management Module

Centralized configuration with validation, supporting multiple sources:
- Environment variables
- Configuration files (JSON, YAML)
- Runtime configuration via API

No hardcoded values - everything is configurable.
"""

import os
import json
import yaml
from typing import Any, Optional, Dict, List
from dataclasses import dataclass, field, asdict
from functools import lru_cache
from pathlib import Path


class ConfigValidationError(Exception):
    """Raised when configuration validation fails"""
    def __init__(self, field: str, message: str):
        self.field = field
        self.message = message
        super().__init__(f"Config validation failed for {field}: {message}")


@dataclass
class ServerConfig:
    """Server configuration"""
    host: str = "0.0.0.0"
    port: int = 8080
    debug: bool = False
    workers: int = 1
    reload: bool = False
    
    def __post_init__(self):
        if self.port < 1 or self.port > 65535:
            raise ConfigValidationError("port", f"Invalid port number: {self.port}")


@dataclass
class ProviderAuthConfig:
    """Provider authentication configuration"""
    type: str = "api_key"  # api_key, device_code, oauth, web, none
    api_key: Optional[str] = None
    api_key_header: str = "Authorization"
    api_key_prefix: str = "Bearer"
    device_code_url: Optional[str] = None
    token_url: Optional[str] = None
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    scope: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    
    def __post_init__(self):
        valid_types = ["api_key", "device_code", "oauth", "web", "basic", "none"]
        if self.type not in valid_types:
            raise ConfigValidationError("auth.type", f"Invalid auth type: {self.type}")


@dataclass
class ProviderConfig:
    """Individual provider configuration"""
    id: str
    name: str
    enabled: bool = True
    base_url: str = ""
    api_base: str = "/v1"
    timeout: int = 120
    auth: ProviderAuthConfig = field(default_factory=ProviderAuthConfig)
    models_endpoint: Optional[str] = None
    models_refresh_interval: int = 3600
    retry_attempts: int = 3
    retry_delay: float = 1.0
    rate_limit_rpm: int = 60
    rate_limit_tpm: int = 100000
    priority: int = 0
    fallback_providers: List[str] = field(default_factory=list)
    custom_headers: Dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.id:
            raise ConfigValidationError("provider.id", "Provider ID is required")
        if not self.name:
            self.name = self.id


@dataclass
class ModelFilterConfig:
    """Model filtering configuration"""
    exclude_deprecated: bool = True
    exclude_untested: bool = False
    min_context_length: Optional[int] = None
    max_context_length: Optional[int] = None
    supported_modalities: List[str] = field(default_factory=lambda: ["text"])
    min_capabilities: Dict[str, bool] = field(default_factory=dict)


@dataclass
class CacheConfig:
    """Cache configuration"""
    type: str = "memory"  # memory, redis, disk
    ttl: int = 3600
    max_size: int = 1000
    redis_url: Optional[str] = None
    disk_path: Optional[str] = None


@dataclass
class VectorDBConfig:
    """Vector database configuration"""
    enabled: bool = False
    type: str = "chroma"  # chroma, pinecone, qdrant, weaviate
    url: Optional[str] = None
    api_key: Optional[str] = None
    collection: str = "ai_provider"
    embedding_model: str = "text-embedding-3-small"
    dimension: int = 1536


@dataclass
class MCPConfig:
    """MCP (Model Context Protocol) configuration"""
    enabled: bool = False
    server_name: str = "ai-provider-mcp"
    server_version: str = "1.0.0"
    http_path: str = "/mcp"
    tools_enabled: bool = True
    resources_enabled: bool = True


@dataclass
class AgentConfig:
    """Agent skills configuration"""
    enabled: bool = False
    max_iterations: int = 50
    default_temperature: float = 0.7
    skills: List[str] = field(default_factory=list)


@dataclass
class LoggingConfig:
    """Logging configuration"""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file: Optional[str] = None
    max_bytes: int = 10485760  # 10MB
    backup_count: int = 5


@dataclass
class Config:
    """Main configuration container"""
    server: ServerConfig = field(default_factory=ServerConfig)
    providers: List[ProviderConfig] = field(default_factory=list)
    model_filter: ModelFilterConfig = field(default_factory=ModelFilterConfig)
    cache: CacheConfig = field(default_factory=CacheConfig)
    vector_db: VectorDBConfig = field(default_factory=VectorDBConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Create Config from dictionary"""
        providers = [
            ProviderConfig(**p) if isinstance(p, dict) else p
            for p in data.get("providers", [])
        ]
        
        return cls(
            server=ServerConfig(**data.get("server", {})),
            providers=providers,
            model_filter=ModelFilterConfig(**data.get("model_filter", {})),
            cache=CacheConfig(**data.get("cache", {})),
            vector_db=VectorDBConfig(**data.get("vector_db", {})),
            mcp=MCPConfig(**data.get("mcp", {})),
            agent=AgentConfig(**data.get("agent", {})),
            logging=LoggingConfig(**data.get("logging", {})),
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert Config to dictionary"""
        return asdict(self)


class ConfigLoader:
    """Configuration loader supporting multiple sources"""
    
    DEFAULT_CONFIG_PATHS = [
        "./config.yaml",
        "./config.json",
        "~/.ai_provider/config.yaml",
        "~/.ai_provider/config.json",
        "/etc/ai_provider/config.yaml",
        "/etc/ai_provider/config.json",
    ]
    
    @classmethod
    def load_from_file(cls, path: str) -> Dict[str, Any]:
        """Load configuration from file"""
        path = Path(path).expanduser()
        
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        
        content = path.read_text(encoding="utf-8")
        
        if path.suffix in [".yaml", ".yml"]:
            return yaml.safe_load(content) or {}
        elif path.suffix == ".json":
            return json.loads(content)
        else:
            raise ValueError(f"Unsupported config file format: {path.suffix}")
    
    @classmethod
    def load_from_env(cls, prefix: str = "AI_") -> Dict[str, Any]:
        """Load configuration from environment variables"""
        config = {}
        
        # Server settings
        if os.getenv(f"{prefix}SERVER_HOST"):
            config.setdefault("server", {})["host"] = os.getenv(f"{prefix}SERVER_HOST")
        if os.getenv(f"{prefix}SERVER_PORT"):
            config.setdefault("server", {})["port"] = int(os.getenv(f"{prefix}SERVER_PORT"))
        if os.getenv(f"{prefix}DEBUG"):
            config.setdefault("server", {})["debug"] = os.getenv(f"{prefix}DEBUG").lower() == "true"
        
        # Provider settings (JSON array)
        providers_env = os.getenv(f"{prefix}PROVIDERS")
        if providers_env:
            try:
                config["providers"] = json.loads(providers_env)
            except json.JSONDecodeError:
                pass
        
        # Cache settings
        if os.getenv(f"{prefix}CACHE_TYPE"):
            config.setdefault("cache", {})["type"] = os.getenv(f"{prefix}CACHE_TYPE")
        if os.getenv(f"{prefix}CACHE_TTL"):
            config.setdefault("cache", {})["ttl"] = int(os.getenv(f"{prefix}CACHE_TTL"))
        
        # Vector DB settings
        if os.getenv(f"{prefix}VECTOR_DB_ENABLED"):
            config.setdefault("vector_db", {})["enabled"] = os.getenv(f"{prefix}VECTOR_DB_ENABLED").lower() == "true"
        if os.getenv(f"{prefix}VECTOR_DB_TYPE"):
            config.setdefault("vector_db", {})["type"] = os.getenv(f"{prefix}VECTOR_DB_TYPE")
        if os.getenv(f"{prefix}VECTOR_DB_URL"):
            config.setdefault("vector_db", {})["url"] = os.getenv(f"{prefix}VECTOR_DB_URL")
        
        # MCP settings
        if os.getenv(f"{prefix}MCP_ENABLED"):
            config.setdefault("mcp", {})["enabled"] = os.getenv(f"{prefix}MCP_ENABLED").lower() == "true"
        
        # Agent settings
        if os.getenv(f"{prefix}AGENT_ENABLED"):
            config.setdefault("agent", {})["enabled"] = os.getenv(f"{prefix}AGENT_ENABLED").lower() == "true"
        
        return config
    
    @classmethod
    def find_config_file(cls) -> Optional[str]:
        """Find existing config file from default paths"""
        for path in cls.DEFAULT_CONFIG_PATHS:
            expanded = Path(path).expanduser()
            if expanded.exists():
                return str(expanded)
        return None
    
    @classmethod
    def load(cls, config_path: Optional[str] = None) -> Config:
        """Load configuration from all sources"""
        # Start with defaults
        config_data = {}
        
        # Load from file if available
        file_path = config_path or cls.find_config_file()
        if file_path:
            try:
                file_config = cls.load_from_file(file_path)
                config_data.update(file_config)
            except Exception as e:
                print(f"Warning: Failed to load config file: {e}")
        
        # Override with environment variables
        env_config = cls.load_from_env()
        config_data = cls._deep_merge(config_data, env_config)
        
        return Config.from_dict(config_data)
    
    @staticmethod
    def _deep_merge(base: Dict, override: Dict) -> Dict:
        """Deep merge two dictionaries"""
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = ConfigLoader._deep_merge(result[key], value)
            else:
                result[key] = value
        return result


# Global config instance
_config: Optional[Config] = None


def get_config() -> Config:
    """Get the global configuration instance"""
    global _config
    if _config is None:
        _config = ConfigLoader.load()
    return _config


def set_config(config: Config) -> None:
    """Set the global configuration instance"""
    global _config
    _config = config


def reload_config(config_path: Optional[str] = None) -> Config:
    """Reload configuration from all sources"""
    global _config
    _config = ConfigLoader.load(config_path)
    return _config
