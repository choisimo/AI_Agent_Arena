import httpx
import logging
import asyncio
from typing import Dict, Any, List
from app.core.config import get_settings
from app.models.domain import ModelInfo, ModelStatus, ModelCapability, Pricing

logger = logging.getLogger(__name__)

class ModelManager:
    def __init__(self):
        self._external_models: Dict[str, ModelInfo] = {}
        self._lock = asyncio.Lock()
        self.settings = get_settings()

    async def start_periodic_refresh(self):
        """Starts a background task to periodically refresh model definitions."""
        while True:
            try:
                await self.refresh_known_models()
            except Exception as e:
                logger.error(f"Error in model refresh loop: {e}")
            
            await asyncio.sleep(self.settings.MODELS_CACHE_TTL)

    async def refresh_known_models(self):
        """Fetches known model definitions from an external source (e.g. models.dev or internal config)."""
        logger.info("Refreshing known models from external source...")
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(self.settings.MODELS_DEV_URL)
                if response.status_code == 200:
                    data = response.json()
                    await self._parse_and_update_models(data)
                else:
                    logger.warning(f"Failed to fetch models: {response.status_code}")
        except Exception as e:
            logger.error(f"Failed to fetch models: {e}")

    async def _parse_and_update_models(self, data: Dict[str, Any]):
        async with self._lock:
            # adaptable parsing logic based on the source format
            # assuming a structure similar to what was seen in opencode-zen-proxy or standard
            # For now, we implement a generic parser or one matching the user's previous code
            
            # Example parsing logic (simplified)
            new_models = {}
            for provider_name, provider_data in data.items():
                if isinstance(provider_data, dict) and "models" in provider_data:
                    for model_id, model_data in provider_data["models"].items():
                        
                        # Determine status
                        status = ModelStatus.ACTIVE
                        if model_data.get("status") == "deprecated":
                            status = ModelStatus.DEPRECATED
                        elif model_data.get("status") == "maintenance":
                            status = ModelStatus.MAINTENANCE
                        
                        # Pricing
                        cost = model_data.get("cost", {})
                        pricing = Pricing(
                            input_cost=cost.get("input", 0.0) or 0.0,
                            output_cost=cost.get("output", 0.0) or 0.0
                        )
                        
                        # Capabilities
                        modalities = model_data.get("modalities", {}).get("input", [])
                        caps = ModelCapability(
                            text="text" in modalities,
                            vision="image" in modalities,
                            audio="audio" in modalities,
                            tool_call=model_data.get("tool_call", False),
                            reasoning=model_data.get("reasoning", False)
                        )

                        model_info = ModelInfo(
                            id=model_id,
                            name=model_data.get("name", model_id),
                            provider_id=provider_name, # This might need mapping to our internal provider IDs
                            context_length=model_data.get("limit", {}).get("context", 4096),
                            pricing=pricing,
                            capabilities=caps,
                            status=status,
                            raw_data=model_data
                        )
                        new_models[f"{provider_name}/{model_id}"] = model_info
            
            self._external_models = new_models
            logger.info(f"Updated {len(self._external_models)} external model definitions.")

    async def get_model_info(self, model_id: str) -> ModelInfo | None:
        """Get enriched model info from our external knowledge base."""
        return self._external_models.get(model_id)

    async def is_model_deprecated(self, model_id: str) -> bool:
        model = self._external_models.get(model_id)
        if model and model.status == ModelStatus.DEPRECATED:
            return True
        return False

model_manager = ModelManager()
