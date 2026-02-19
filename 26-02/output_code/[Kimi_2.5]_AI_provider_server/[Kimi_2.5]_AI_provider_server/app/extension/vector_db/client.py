"""
Vector Database Extension

Provides vector storage and retrieval for:
- Document embeddings
- Semantic search
- Context management
- RAG (Retrieval-Augmented Generation) support
"""

from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from abc import ABC, abstractmethod
import asyncio


@dataclass
class Document:
    """Document with embedding"""
    id: str
    content: str
    embedding: Optional[List[float]] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class SearchResult:
    """Search result"""
    document: Document
    score: float


class BaseVectorDB(ABC):
    """Base vector database interface"""
    
    @abstractmethod
    async def add_documents(self, documents: List[Document]) -> None:
        """Add documents to the database"""
        pass
    
    @abstractmethod
    async def search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        filter: Optional[Dict] = None
    ) -> List[SearchResult]:
        """Search for similar documents"""
        pass
    
    @abstractmethod
    async def delete(self, document_ids: List[str]) -> None:
        """Delete documents"""
        pass
    
    @abstractmethod
    async def clear(self) -> None:
        """Clear all documents"""
        pass


class InMemoryVectorDB(BaseVectorDB):
    """In-memory vector database implementation"""
    
    def __init__(self):
        self.documents: Dict[str, Document] = {}
        self._lock = asyncio.Lock()
    
    async def add_documents(self, documents: List[Document]) -> None:
        """Add documents"""
        async with self._lock:
            for doc in documents:
                self.documents[doc.id] = doc
    
    async def search(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        filter: Optional[Dict] = None
    ) -> List[SearchResult]:
        """Search using cosine similarity"""
        async with self._lock:
            results = []
            
            for doc in self.documents.values():
                if doc.embedding is None:
                    continue
                
                # Apply filter if provided
                if filter and not self._matches_filter(doc, filter):
                    continue
                
                # Calculate cosine similarity
                score = self._cosine_similarity(query_embedding, doc.embedding)
                results.append(SearchResult(document=doc, score=score))
            
            # Sort by score and return top_k
            results.sort(key=lambda x: x.score, reverse=True)
            return results[:top_k]
    
    def _matches_filter(self, doc: Document, filter: Dict) -> bool:
        """Check if document matches filter"""
        for key, value in filter.items():
            if key not in doc.metadata or doc.metadata[key] != value:
                return False
        return True
    
    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        """Calculate cosine similarity between two vectors"""
        import math
        
        dot_product = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        
        if norm_a == 0 or norm_b == 0:
            return 0
        
        return dot_product / (norm_a * norm_b)
    
    async def delete(self, document_ids: List[str]) -> None:
        """Delete documents"""
        async with self._lock:
            for doc_id in document_ids:
                self.documents.pop(doc_id, None)
    
    async def clear(self) -> None:
        """Clear all documents"""
        async with self._lock:
            self.documents.clear()


class VectorDBClient:
    """Vector database client"""
    
    def __init__(self, db: BaseVectorDB, embedding_model: str = "text-embedding-3-small"):
        self.db = db
        self.embedding_model = embedding_model
    
    async def add_texts(
        self,
        texts: List[str],
        metadatas: Optional[List[Dict]] = None,
        ids: Optional[List[str]] = None
    ) -> List[str]:
        """Add texts to the database"""
        import uuid
        
        if ids is None:
            ids = [str(uuid.uuid4()) for _ in texts]
        
        if metadatas is None:
            metadatas = [{} for _ in texts]
        
        # Generate embeddings (placeholder - would use actual embedding model)
        documents = []
        for text, doc_id, metadata in zip(texts, ids, metadatas):
            # Placeholder embedding
            embedding = await self._get_embedding(text)
            
            doc = Document(
                id=doc_id,
                content=text,
                embedding=embedding,
                metadata=metadata
            )
            documents.append(doc)
        
        await self.db.add_documents(documents)
        return ids
    
    async def search(
        self,
        query: str,
        top_k: int = 5,
        filter: Optional[Dict] = None
    ) -> List[SearchResult]:
        """Search for similar documents"""
        # Generate query embedding
        query_embedding = await self._get_embedding(query)
        
        return await self.db.search(query_embedding, top_k, filter)
    
    async def _get_embedding(self, text: str) -> List[float]:
        """Get embedding for text (placeholder)"""
        # Placeholder implementation - would use actual embedding model
        # For now, return a simple hash-based embedding
        import hashlib
        
        hash_val = hashlib.md5(text.encode()).hexdigest()
        # Create a simple 1536-dim embedding from hash
        embedding = []
        for i in range(1536):
            val = int(hash_val[i % 32 : (i % 32) + 2], 16) / 255.0
            embedding.append(val)
        
        return embedding


# Global client instance
_vector_db_client: Optional[VectorDBClient] = None


async def init_vector_db():
    """Initialize vector database"""
    global _vector_db_client
    
    from app.config.settings import get_config
    config = get_config()
    
    if config.vector_db.type == "chroma":
        # Use in-memory for now (would connect to ChromaDB in production)
        db = InMemoryVectorDB()
    else:
        db = InMemoryVectorDB()
    
    _vector_db_client = VectorDBClient(
        db=db,
        embedding_model=config.vector_db.embedding_model
    )


async def shutdown_vector_db():
    """Shutdown vector database"""
    global _vector_db_client
    
    if _vector_db_client:
        await _vector_db_client.db.clear()
    
    _vector_db_client = None


def get_vector_db_client() -> Optional[VectorDBClient]:
    """Get vector database client"""
    return _vector_db_client
