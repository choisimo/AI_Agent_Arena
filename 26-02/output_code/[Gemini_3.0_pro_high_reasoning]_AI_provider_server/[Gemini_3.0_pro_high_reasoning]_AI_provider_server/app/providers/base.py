from abc import ABC, abstractmethod
from typing import AsyncGenerator, Dict, Any, List
from app.models.domain import ChatCompletionRequest, ModelInfo, ProviderConfig

class BaseProvider(ABC):
    def __init__(self, config: ProviderConfig):
        self.config = config

    @property
    def provider_id(self) -> str:
        return self.config.provider_id

    @abstractmethod
    async def get_models(self) -> List[ModelInfo]:
        """Fetch available models from the provider."""
        pass

    @abstractmethod
    async def chat_completion(self, request: ChatCompletionRequest) -> Dict[str, Any]:
        """Send a chat completion request to the provider."""
        pass

    @abstractmethod
    async def chat_completion_stream(self, request: ChatCompletionRequest) -> AsyncGenerator[str, None]:
        """Stream chat completion response from the provider."""
        pass

    @abstractmethod
    async def validate_credentials(self) -> bool:
        """Check if the provider credentials are valid."""
        pass
