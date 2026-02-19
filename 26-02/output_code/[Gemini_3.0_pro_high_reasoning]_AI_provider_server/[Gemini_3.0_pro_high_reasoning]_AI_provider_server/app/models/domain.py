from typing import Dict, List, Optional, Any, Union
from pydantic import BaseModel, Field
from enum import Enum
import time

class ModelCapability(BaseModel):
    text: bool = True
    vision: bool = False
    audio: bool = False
    tool_call: bool = False
    reasoning: bool = False

class ModelStatus(str, Enum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    MAINTENANCE = "maintenance"

class Pricing(BaseModel):
    input_cost: float = 0.0
    output_cost: float = 0.0
    currency: str = "USD"

class ModelInfo(BaseModel):
    id: str
    name: str
    provider_id: str
    context_length: int = 4096
    pricing: Pricing = Field(default_factory=Pricing)
    capabilities: ModelCapability = Field(default_factory=ModelCapability)
    status: ModelStatus = ModelStatus.ACTIVE
    description: Optional[str] = None
    raw_data: Dict[str, Any] = Field(default_factory=dict)
    
    def to_openai_format(self) -> Dict[str, Any]:
        return {
            "id": f"{self.provider_id}/{self.id}", # Namespaced ID
            "object": "model",
            "created": int(time.time()),
            "owned_by": self.provider_id,
            "permission": [],
            "root": self.id,
            "parent": None,
        }

class ChatMessage(BaseModel):
    role: str
    content: Union[str, List[Dict[str, Any]]]
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None

class ChatCompletionRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: Optional[float] = 1.0
    top_p: Optional[float] = 1.0
    n: Optional[int] = 1
    stream: Optional[bool] = False
    stop: Optional[Union[str, List[str]]] = None
    max_tokens: Optional[int] = None
    presence_penalty: Optional[float] = 0
    frequency_penalty: Optional[float] = 0
    logit_bias: Optional[Dict[str, float]] = None
    user: Optional[str] = None
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None

class ProviderConfig(BaseModel):
    provider_id: str
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    enabled: bool = True
    weight: int = 100  # For load balancing/topology
    extra_config: Dict[str, Any] = Field(default_factory=dict)
