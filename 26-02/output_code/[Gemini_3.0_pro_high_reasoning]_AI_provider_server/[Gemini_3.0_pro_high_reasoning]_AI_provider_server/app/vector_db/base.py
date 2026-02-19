from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

class VectorDocument(BaseModel):
    id: str
    content: str
    metadata: Dict[str, Any] = {}
    embedding: Optional[List[float]] = None

class VectorSearchResult(BaseModel):
    document: VectorDocument
    score: float

class BaseVectorDB(ABC):
    @abstractmethod
    async def connect(self):
        pass

    @abstractmethod
    async def disconnect(self):
        pass

    @abstractmethod
    async def add_documents(self, documents: List[VectorDocument]):
        pass

    @abstractmethod
    async def search(self, query: str, top_k: int = 5) -> List[VectorSearchResult]:
        pass

    @abstractmethod
    async def delete_document(self, document_id: str):
        pass
