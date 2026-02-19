"""
DTOs (Data Transfer Objects)

Request and response validation, transformation, and serialization.
Ensures type safety and consistent API contracts.
"""

from typing import Any, Dict, List, Optional, Type, TypeVar
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
import re


T = TypeVar('T', bound='BaseDto')


class ValidationError(Exception):
    """Raised when DTO validation fails"""
    def __init__(self, field: str, message: str, value: Any = None):
        self.field = field
        self.message = message
        self.value = value
        super().__init__(f"Validation error for '{field}': {message}")


class ValidationResult:
    """Validation result container"""
    def __init__(self):
        self.errors: List[Dict[str, Any]] = []
    
    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0
    
    def add_error(self, field: str, message: str, value: Any = None):
        self.errors.append({
            "field": field,
            "message": message,
            "value": value,
        })
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.is_valid,
            "errors": self.errors,
        }


class BaseDto(ABC):
    """Base DTO class with validation support"""
    
    # Validation rules to be defined by subclasses
    rules: Dict[str, Dict[str, Any]] = {}
    
    # Default values
    defaults: Dict[str, Any] = {}
    
    def __init__(self, data: Dict[str, Any]):
        """Initialize with raw data"""
        self._raw_data = data
        self._apply_defaults()
        self._apply_data()
    
    def _apply_defaults(self):
        """Apply default values"""
        for key, value in self.defaults.items():
            if not hasattr(self, key) or getattr(self, key) is None:
                setattr(self, key, value)
    
    def _apply_data(self):
        """Apply raw data to attributes"""
        for key, value in self._raw_data.items():
            if key in self.rules or key in self.defaults:
                setattr(self, key, value)
    
    def validate(self) -> ValidationResult:
        """Validate the DTO against rules"""
        result = ValidationResult()
        
        for field_name, rule in self.rules.items():
            value = getattr(self, field_name, None)
            
            # Required check
            if rule.get("required") and (value is None or value == ""):
                result.add_error(field_name, "This field is required", value)
                continue
            
            # Skip further checks if value is None and not required
            if value is None and not rule.get("required"):
                continue
            
            # Type check
            if "type" in rule:
                type_valid = self._check_type(value, rule["type"])
                if not type_valid:
                    result.add_error(
                        field_name,
                        f"Expected type {rule['type']}, got {type(value).__name__}",
                        value
                    )
                    continue
            
            # Length checks for strings
            if isinstance(value, str):
                if "minLength" in rule and len(value) < rule["minLength"]:
                    result.add_error(
                        field_name,
                        f"Minimum length is {rule['minLength']}",
                        value
                    )
                if "maxLength" in rule and len(value) > rule["maxLength"]:
                    result.add_error(
                        field_name,
                        f"Maximum length is {rule['maxLength']}",
                        value
                    )
                if "pattern" in rule:
                    if not re.match(rule["pattern"], value):
                        result.add_error(
                            field_name,
                            f"Value does not match pattern {rule['pattern']}",
                            value
                        )
            
            # Range checks for numbers
            if isinstance(value, (int, float)):
                if "min" in rule and value < rule["min"]:
                    result.add_error(
                        field_name,
                        f"Minimum value is {rule['min']}",
                        value
                    )
                if "max" in rule and value > rule["max"]:
                    result.add_error(
                        field_name,
                        f"Maximum value is {rule['max']}",
                        value
                    )
            
            # Array checks
            if isinstance(value, list):
                if "minItems" in rule and len(value) < rule["minItems"]:
                    result.add_error(
                        field_name,
                        f"Minimum items is {rule['minItems']}",
                        value
                    )
                if "maxItems" in rule and len(value) > rule["maxItems"]:
                    result.add_error(
                        field_name,
                        f"Maximum items is {rule['maxItems']}",
                        value
                    )
            
            # Custom validation
            if "custom" in rule and callable(rule["custom"]):
                custom_error = rule["custom"](value)
                if custom_error:
                    result.add_error(field_name, custom_error, value)
        
        return result
    
    def _check_type(self, value: Any, expected_type: str) -> bool:
        """Check if value matches expected type"""
        type_map = {
            "string": str,
            "number": (int, float),
            "integer": int,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        
        if expected_type in type_map:
            return isinstance(value, type_map[expected_type])
        return True
    
    def is_valid(self) -> bool:
        """Quick validation check"""
        return self.validate().is_valid
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        result = {}
        for key in {**self.rules, **self.defaults}.keys():
            if hasattr(self, key):
                result[key] = getattr(self, key)
        return result
    
    @classmethod
    def from_dict(cls: Type[T], data: Dict[str, Any]) -> T:
        """Create from dictionary"""
        return cls(data)


class ResponseDto(BaseDto):
    """Base response DTO"""
    
    # Fields to include in response
    fields: List[str] = []
    
    # Fields to exclude
    exclude: List[str] = []
    
    def to_response(self) -> Dict[str, Any]:
        """Convert to response dictionary"""
        result = {}
        
        # If specific fields defined, use them
        if self.fields:
            for field in self.fields:
                if hasattr(self, field):
                    result[field] = getattr(self, field)
        else:
            # Otherwise use all non-private attributes
            for key in dir(self):
                if not key.startswith("_") and not callable(getattr(self, key)):
                    result[key] = getattr(self, key)
        
        # Exclude specified fields
        for field in self.exclude:
            result.pop(field, None)
        
        return result


# ==================== Chat DTOs ====================

@dataclass
class ChatMessageDto(BaseDto):
    """Chat message DTO"""
    
    rules = {
        "role": {
            "required": True,
            "type": "string",
            "custom": lambda v: None if v in ["system", "user", "assistant", "tool", "developer"] else "Invalid role"
        },
        "content": {
            "required": True,
            "type": "string",
            "minLength": 1,
        },
        "name": {
            "type": "string",
            "maxLength": 64,
        },
    }
    
    defaults = {
        "name": None,
    }
    
    role: str = ""
    content: str = ""
    name: Optional[str] = None


class ChatRequestDto(BaseDto):
    """Chat request DTO"""
    
    rules = {
        "message": {
            "required": True,
            "type": "string",
            "minLength": 1,
            "maxLength": 100000,
        },
        "session_id": {
            "type": "string",
            "maxLength": 100,
        },
        "title": {
            "type": "string",
            "maxLength": 200,
        },
        "system_prompt": {
            "type": "string",
            "maxLength": 50000,
        },
        "model": {
            "type": "string",
            "maxLength": 200,
        },
        "temperature": {
            "type": "number",
            "min": 0,
            "max": 2,
        },
        "max_tokens": {
            "type": "integer",
            "min": 1,
        },
        "top_p": {
            "type": "number",
            "min": 0,
            "max": 1,
        },
        "stream": {
            "type": "boolean",
        },
        "create_session_if_invalid": {
            "type": "boolean",
        },
    }
    
    defaults = {
        "session_id": None,
        "title": "Chat Session",
        "system_prompt": None,
        "model": None,
        "temperature": None,
        "max_tokens": None,
        "top_p": None,
        "stream": False,
        "create_session_if_invalid": True,
    }
    
    message: str = ""
    session_id: Optional[str] = None
    title: str = "Chat Session"
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    stream: bool = False
    create_session_if_invalid: bool = True
    
    def is_streaming(self) -> bool:
        return self.stream


class ChatResponseDto(ResponseDto):
    """Chat response DTO"""
    
    fields = [
        "session_id",
        "session_created",
        "message_id",
        "response",
        "system_prompt_injected",
        "provider",
    ]
    
    exclude = ["_meta"]
    
    def __init__(self, data: Dict[str, Any]):
        super().__init__(data)
        self.session_id: str = data.get("session_id", "")
        self.session_created: bool = data.get("session_created", False)
        self.message_id: Optional[str] = data.get("message_id")
        self.response: Dict[str, str] = data.get("response", {"text": ""})
        self.system_prompt_injected: bool = data.get("system_prompt_injected", False)
        self.provider: Optional[str] = data.get("_meta", {}).get("provider")
        self._meta: Dict[str, Any] = data.get("_meta", {})
    
    def get_text(self) -> str:
        """Get response text"""
        if isinstance(self.response, dict):
            return self.response.get("text", "")
        return str(self.response) if self.response else ""


# ==================== OpenAI-Compatible DTOs ====================

class OpenAIChatRequestDto(BaseDto):
    """OpenAI-compatible chat request DTO"""
    
    rules = {
        "model": {
            "required": True,
            "type": "string",
            "minLength": 1,
            "maxLength": 200,
        },
        "messages": {
            "required": True,
            "type": "array",
            "minItems": 1,
            "custom": lambda v: None if all(
                isinstance(m, dict) and m.get("role") in ["system", "user", "assistant", "tool", "developer"]
                for m in v
            ) else "Invalid message format",
        },
        "temperature": {
            "type": "number",
            "min": 0,
            "max": 2,
        },
        "max_tokens": {
            "type": "integer",
            "min": 1,
        },
        "max_completion_tokens": {
            "type": "integer",
            "min": 1,
        },
        "top_p": {
            "type": "number",
            "min": 0,
            "max": 1,
        },
        "n": {
            "type": "integer",
            "min": 1,
            "max": 10,
        },
        "stream": {
            "type": "boolean",
        },
        "stop": {
            # Can be string or array of strings
        },
        "presence_penalty": {
            "type": "number",
            "min": -2,
            "max": 2,
        },
        "frequency_penalty": {
            "type": "number",
            "min": -2,
            "max": 2,
        },
        "user": {
            "type": "string",
        },
    }
    
    defaults = {
        "temperature": 1.0,
        "top_p": 1.0,
        "n": 1,
        "stream": False,
        "presence_penalty": 0,
        "frequency_penalty": 0,
    }
    
    model: str = ""
    messages: List[Dict[str, Any]] = field(default_factory=list)
    temperature: float = 1.0
    max_tokens: Optional[int] = None
    max_completion_tokens: Optional[int] = None
    top_p: float = 1.0
    n: int = 1
    stream: bool = False
    stop: Optional[Any] = None
    presence_penalty: float = 0
    frequency_penalty: float = 0
    user: Optional[str] = None
    
    def get_last_user_message(self) -> Optional[str]:
        """Extract the last user message from messages array"""
        for msg in reversed(self.messages):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if isinstance(content, str):
                    return content
                elif isinstance(content, list):
                    # Handle multi-modal content
                    text_parts = [
                        part.get("text", "") 
                        for part in content 
                        if part.get("type") == "text"
                    ]
                    return "\n".join(text_parts)
        return None
    
    def get_system_prompt(self) -> Optional[str]:
        """Extract system prompt from messages"""
        for msg in self.messages:
            if msg.get("role") == "system":
                return msg.get("content")
        return None
    
    def to_service_params(self) -> Dict[str, Any]:
        """Convert to internal service parameters"""
        return {
            "message": self.get_last_user_message() or "",
            "model": self.model,
            "system_prompt": self.get_system_prompt(),
            "temperature": self.temperature,
            "max_tokens": self.max_completion_tokens or self.max_tokens,
            "top_p": self.top_p,
            "stream": self.stream,
        }


class OpenAIChatResponseDto(ResponseDto):
    """OpenAI-compatible chat response DTO"""
    
    def __init__(self, data: Dict[str, Any]):
        super().__init__(data)
        self.raw_response = data
    
    def to_openai_format(self) -> Dict[str, Any]:
        """Convert to OpenAI response format"""
        return self.raw_response


# ==================== Provider DTOs ====================

class ProviderRequestDto(BaseDto):
    """Provider configuration request DTO"""
    
    rules = {
        "id": {
            "required": True,
            "type": "string",
            "minLength": 1,
            "maxLength": 50,
            "pattern": r"^[a-z0-9_-]+$",
        },
        "name": {
            "type": "string",
            "maxLength": 100,
        },
        "base_url": {
            "required": True,
            "type": "string",
            "maxLength": 500,
        },
        "api_base": {
            "type": "string",
            "maxLength": 100,
        },
        "enabled": {
            "type": "boolean",
        },
    }
    
    defaults = {
        "name": None,
        "api_base": "/v1",
        "enabled": True,
    }
    
    id: str = ""
    name: Optional[str] = None
    base_url: str = ""
    api_base: str = "/v1"
    enabled: bool = True


class ModelRequestDto(BaseDto):
    """Model request DTO for filtering"""
    
    rules = {
        "provider_id": {
            "type": "string",
        },
        "include_deprecated": {
            "type": "boolean",
        },
        "capability": {
            "type": "string",
        },
    }
    
    defaults = {
        "provider_id": None,
        "include_deprecated": False,
        "capability": None,
    }
    
    provider_id: Optional[str] = None
    include_deprecated: bool = False
    capability: Optional[str] = None
