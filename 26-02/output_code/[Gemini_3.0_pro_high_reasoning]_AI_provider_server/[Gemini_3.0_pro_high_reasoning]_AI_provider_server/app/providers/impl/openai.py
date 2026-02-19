import httpx
import json
import logging
from typing import AsyncGenerator, Dict, Any, List
from app.providers.base import BaseProvider
from app.models.domain import ChatCompletionRequest, ModelInfo, Pricing, ModelCapability

logger = logging.getLogger(__name__)

class OpenAIProvider(BaseProvider):
    def __init__(self, config):
        super().__init__(config)
        self.client = httpx.AsyncClient(
            base_url=self.config.base_url or "https://api.openai.com/v1",
            headers={"Authorization": f"Bearer {self.config.api_key}"},
            timeout=60.0
        )

    async def get_models(self) -> List[ModelInfo]:
        try:
            response = await self.client.get("/models")
            response.raise_for_status()
            data = response.json()
            models = []
            for item in data.get("data", []):
                # Basic mapping, can be improved with more metadata if available
                models.append(ModelInfo(
                    id=item["id"],
                    name=item["id"],
                    provider_id=self.provider_id,
                    context_length=8192, # Default, should ideally map known models
                    pricing=Pricing(), # Populate if known
                    capabilities=ModelCapability(text=True),
                    raw_data=item
                ))
            return models
        except Exception as e:
            logger.error(f"Error fetching models from {self.provider_id}: {e}")
            return []

    async def chat_completion(self, request: ChatCompletionRequest) -> Dict[str, Any]:
        payload = request.model_dump(exclude_none=True)
        # Remove namespaced model ID prefix if present
        if "/" in payload["model"]:
            payload["model"] = payload["model"].split("/", 1)[1]
            
        response = await self.client.post("/chat/completions", json=payload)
        response.raise_for_status()
        return response.json()

    async def chat_completion_stream(self, request: ChatCompletionRequest) -> AsyncGenerator[str, None]:
        payload = request.model_dump(exclude_none=True)
        if "/" in payload["model"]:
            payload["model"] = payload["model"].split("/", 1)[1]
        payload["stream"] = True

        async with self.client.stream("POST", "/chat/completions", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    yield line

    async def validate_credentials(self) -> bool:
        try:
            await self.get_models()
            return True
        except:
            return False
