from typing import List, Optional, Dict, Any
from app.services.provider_registry import registry
from app.services.routing_service import routing_service
from app.services.model_manager import model_manager
from app.models.domain import ModelInfo, ChatCompletionRequest
import logging

logger = logging.getLogger(__name__)

class ModelService:
    def __init__(self):
        pass

    async def refresh_models(self) -> List[ModelInfo]:
        # Fetch from providers
        provider_models = []
        for provider in registry.list_providers():
            try:
                models = await provider.get_models()
                provider_models.extend(models)
            except Exception as e:
                logger.error(f"Failed to refresh models for {provider.provider_id}: {e}")
        
        # Enrich with external metadata if available
        enriched_models = []
        for model in provider_models:
            # Check if we have better info in model_manager
            full_id = f"{model.provider_id}/{model.id}"
            external_info = await model_manager.get_model_info(full_id)
            if external_info:
                # Merge logic: prefer external metadata (pricing, caps) but keep provider's operational data
                model.pricing = external_info.pricing
                model.capabilities = external_info.capabilities
                model.status = external_info.status
            enriched_models.append(model)
            
        return enriched_models

    async def get_all_models(self) -> List[ModelInfo]:
        # caching logic should be here
        return await self.refresh_models()

    async def get_model(self, model_id: str) -> Optional[ModelInfo]:
        models = await self.get_all_models()
        for model in models:
            # Check for namespaced ID "provider/model" or just "model" if unique
            if model.to_openai_format()["id"] == model_id or model.id == model_id:
                return model
        return None

class CompletionService:
    async def create_chat_completion(self, request: ChatCompletionRequest) -> Dict[str, Any]:
        provider = await routing_service.get_best_provider(request.model)
        
        if not provider:
             raise ValueError(f"No suitable provider found for model {request.model}")

        return await provider.chat_completion(request)

    async def create_chat_completion_stream(self, request: ChatCompletionRequest):
        provider = await routing_service.get_best_provider(request.model)
        
        if not provider:
             raise ValueError(f"No suitable provider found for model {request.model}")

        async for chunk in provider.chat_completion_stream(request):
            yield chunk

model_service = ModelService()
completion_service = CompletionService()
