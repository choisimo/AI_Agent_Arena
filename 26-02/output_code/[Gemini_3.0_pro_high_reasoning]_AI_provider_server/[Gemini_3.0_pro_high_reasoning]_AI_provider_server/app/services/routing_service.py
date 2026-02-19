from typing import Dict, Any, AsyncGenerator, List, Optional
from app.services.provider_registry import registry
from app.models.domain import ChatCompletionRequest, ProviderConfig
from app.services.model_manager import model_manager
import logging
import random

logger = logging.getLogger(__name__)

class RoutingService:
    """
    Handles logic for selecting the best provider for a given request.
    Considers:
    - Model availability
    - Provider health/status
    - Provider weight/priority
    - Model deprecation warnings
    """
    
    async def get_best_provider(self, model_id: str) -> Optional[ProviderConfig]:
        # 1. Parse model_id (provider/model vs model)
        target_provider_id = None
        target_model_name = model_id

        if "/" in model_id:
            parts = model_id.split("/", 1)
            target_provider_id = parts[0]
            target_model_name = parts[1]

        # 2. Check for deprecation
        if await model_manager.is_model_deprecated(model_id):
            logger.warning(f"Request for deprecated model: {model_id}")
            # We could reject here, or just log. Proceeding with warning.

        # 3. Candidate selection
        candidates = []
        
        # If specific provider requested
        if target_provider_id:
            provider = registry.get_provider(target_provider_id)
            if provider:
                candidates.append(provider)
        else:
            # Find all providers that might support this model
            # This is where a more complex mapping is needed. 
            # For now, we ask all providers or rely on manual config mapping.
            # Assuming providers are generic OpenAI-compatible, they might all support "gpt-4" etc.
            # We filter by those enabled.
            for provider in registry.list_providers():
                if provider.config.enabled:
                    candidates.append(provider)

        if not candidates:
            return None

        # 4. Selection strategy (Weighted Random)
        # Sort by weight desc
        candidates.sort(key=lambda x: x.config.weight, reverse=True)
        
        # Simple Logic: Pick highest weight that is healthy (check later)
        # Or Weighted Random selection for load balancing
        total_weight = sum(p.config.weight for p in candidates)
        if total_weight <= 0:
            return candidates[0]
            
        pick = random.uniform(0, total_weight)
        current = 0
        for p in candidates:
            current += p.config.weight
            if current >= pick:
                return p
        
        return candidates[0]

routing_service = RoutingService()
