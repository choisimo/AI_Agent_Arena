from abc import ABC, abstractmethod
from typing import List, Dict, Any
from pydantic import BaseModel

class MCPTool(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any]

class MCPResource(BaseModel):
    uri: str
    name: str
    mime_type: Optional[str] = None

class BaseMCPClient(ABC):
    @abstractmethod
    async def connect(self):
        pass
        
    @abstractmethod
    async def list_tools(self) -> List[MCPTool]:
        pass
        
    @abstractmethod
    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        pass

    @abstractmethod
    async def list_resources(self) -> List[MCPResource]:
        pass

    @abstractmethod
    async def read_resource(self, uri: str) -> str:
        pass
