"""
Vector Database Integration

Provides vector database capabilities for embeddings and semantic search.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
from pydantic import BaseModel

from config.settings import get_settings
from utils.logger import get_logger
from utils.errors import VectorDBError

logger = get_logger(__name__)


class VectorDocument(BaseModel):
    """Document with vector embedding."""
    id: str
    content: str
    metadata: Dict[str, Any] = {}
    embedding: Optional[List[float]] = None
    namespace: str = "default"


class SearchResult(BaseModel):
    """Vector search result."""
    document: VectorDocument
    score: float
    metadata: Dict[str, Any] = {}


class BaseVectorDB(ABC):
    """Base class for vector database implementations."""

    @abstractmethod
    async def connect(self) -> None:
        """Connect to the vector database."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the vector database."""
        pass

    @abstractmethod
    async def create_collection(self, name: str, dimension: int) -> None:
        """Create a collection."""
        pass

    @abstractmethod
    async def delete_collection(self, name: str) -> None:
        """Delete a collection."""
        pass

    @abstractmethod
    async def add_documents(self, documents: List[VectorDocument]) -> List[str]:
        """Add documents to the collection."""
        pass

    @abstractmethod
    async def search(
        self,
        query_embedding: List[float],
        collection: str = "default",
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search for similar documents."""
        pass

    @abstractmethod
    async def get_document(self, document_id: str, collection: str = "default") -> Optional[VectorDocument]:
        """Get a document by ID."""
        pass

    @abstractmethod
    async def delete_document(self, document_id: str, collection: str = "default") -> bool:
        """Delete a document by ID."""
        pass

    @abstractmethod
    async def update_document(self, document: VectorDocument, collection: str = "default") -> bool:
        """Update a document."""
        pass


class ChromaDBAdapter(BaseVectorDB):
    """ChromaDB adapter for vector storage."""

    def __init__(self, settings):
        self.settings = settings
        self.client = None
        self._connected = False

    async def connect(self) -> None:
        """Connect to ChromaDB."""
        try:
            import chromadb
            
            if self.settings.vector_db.url:
                # Connect to remote ChromaDB
                self.client = chromadb.HttpClient(
                    host=self.settings.vector_db.url,
                    timeout=self.settings.vector_db.timeout,
                )
            else:
                # Use in-memory ChromaDB
                self.client = chromadb.Client()
            
            self._connected = True
            logger.info("Connected to ChromaDB")
            
        except Exception as e:
            logger.error(f"Failed to connect to ChromaDB: {e}")
            raise VectorDBError(f"Failed to connect to ChromaDB: {e}")

    async def disconnect(self) -> None:
        """Disconnect from ChromaDB."""
        if self.client:
            self.client = None
            self._connected = False
            logger.info("Disconnected from ChromaDB")

    async def create_collection(self, name: str, dimension: int) -> None:
        """Create a ChromaDB collection."""
        if not self._connected:
            await self.connect()
        
        try:
            # Check if collection exists
            try:
                self.client.get_collection(name)
                logger.info(f"Collection '{name}' already exists")
                return
            except Exception:
                pass
            
            # Create new collection
            self.client.create_collection(
                name=name,
                metadata={"dimension": dimension}
            )
            logger.info(f"Created collection '{name}' with dimension {dimension}")
            
        except Exception as e:
            logger.error(f"Failed to create collection '{name}': {e}")
            raise VectorDBError(f"Failed to create collection: {e}")

    async def delete_collection(self, name: str) -> None:
        """Delete a ChromaDB collection."""
        if not self._connected:
            await self.connect()
        
        try:
            self.client.delete_collection(name)
            logger.info(f"Deleted collection '{name}'")
            
        except Exception as e:
            logger.error(f"Failed to delete collection '{name}': {e}")
            raise VectorDBError(f"Failed to delete collection: {e}")

    async def add_documents(self, documents: List[VectorDocument]) -> List[str]:
        """Add documents to ChromaDB."""
        if not self._connected:
            await self.connect()
        
        try:
            collection_name = documents[0].namespace if documents else "default"
            collection = self.client.get_collection(collection_name)
            
            ids = []
            contents = []
            metadatas = []
            embeddings = []
            
            for doc in documents:
                ids.append(doc.id)
                contents.append(doc.content)
                metadatas.append(doc.metadata)
                if doc.embedding:
                    embeddings.append(doc.embedding)
            
            # Add documents
            collection.add(
                ids=ids,
                documents=contents,
                metadatas=metadatas,
                embeddings=embeddings if embeddings else None,
            )
            
            logger.info(f"Added {len(documents)} documents to collection '{collection_name}'")
            return ids
            
        except Exception as e:
            logger.error(f"Failed to add documents: {e}")
            raise VectorDBError(f"Failed to add documents: {e}")

    async def search(
        self,
        query_embedding: List[float],
        collection: str = "default",
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search ChromaDB for similar documents."""
        if not self._connected:
            await self.connect()
        
        try:
            coll = self.client.get_collection(collection)
            
            # Build query
            query_results = coll.query(
                query_embeddings=[query_embedding],
                n_results=limit,
                where=filters,
            )
            
            results = []
            if query_results and len(query_results) > 0:
                ids = query_results["ids"][0]
                documents = query_results["documents"][0]
                metadatas = query_results["metadatas"][0]
                distances = query_results["distances"][0]
                
                for i, doc_id in enumerate(ids):
                    if i < len(documents):
                        vector_doc = VectorDocument(
                            id=doc_id,
                            content=documents[i],
                            metadata=metadatas[i] if i < len(metadatas) else {},
                            namespace=collection,
                        )
                        
                        result = SearchResult(
                            document=vector_doc,
                            score=1.0 - distances[i],  # Convert distance to similarity score
                            metadata={"distance": distances[i]},
                        )
                        results.append(result)
            
            logger.info(f"Found {len(results)} results in collection '{collection}'")
            return results
            
        except Exception as e:
            logger.error(f"Failed to search collection '{collection}': {e}")
            raise VectorDBError(f"Failed to search: {e}")

    async def get_document(self, document_id: str, collection: str = "default") -> Optional[VectorDocument]:
        """Get a document by ID."""
        if not self._connected:
            await self.connect()
        
        try:
            coll = self.client.get_collection(collection)
            result = coll.get(ids=[document_id])
            
            if result and result["ids"] and len(result["ids"]) > 0:
                return VectorDocument(
                    id=result["ids"][0],
                    content=result["documents"][0] if result["documents"] else "",
                    metadata=result["metadatas"][0] if result["metadatas"] else {},
                    namespace=collection,
                )
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get document '{document_id}': {e}")
            raise VectorDBError(f"Failed to get document: {e}")

    async def delete_document(self, document_id: str, collection: str = "default") -> bool:
        """Delete a document by ID."""
        if not self._connected:
            await self.connect()
        
        try:
            coll = self.client.get_collection(collection)
            coll.delete(ids=[document_id])
            logger.info(f"Deleted document '{document_id}' from collection '{collection}'")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete document '{document_id}': {e}")
            raise VectorDBError(f"Failed to delete document: {e}")

    async def update_document(self, document: VectorDocument, collection: str = "default") -> bool:
        """Update a document."""
        # ChromaDB doesn't have direct update, so we delete and add
        await self.delete_document(document.id, collection)
        await self.add_documents([document])
        return True


class PineconeAdapter(BaseVectorDB):
    """Pinecone adapter for vector storage."""

    def __init__(self, settings):
        self.settings = settings
        self.client = None
        self._connected = False

    async def connect(self) -> None:
        """Connect to Pinecone."""
        try:
            import pinecone
            
            self.client = pinecone.Pinecone(
                api_key=self.settings.vector_db.api_key,
                environment=self.settings.vector_db.url,
            )
            
            self._connected = True
            logger.info("Connected to Pinecone")
            
        except Exception as e:
            logger.error(f"Failed to connect to Pinecone: {e}")
            raise VectorDBError(f"Failed to connect to Pinecone: {e}")

    async def disconnect(self) -> None:
        """Disconnect from Pinecone."""
        self.client = None
        self._connected = False
        logger.info("Disconnected from Pinecone")

    async def create_collection(self, name: str, dimension: int) -> None:
        """Create a Pinecone index."""
        if not self._connected:
            await self.connect()
        
        try:
            # Check if index exists
            if name in self.client.list_indexes().names():
                logger.info(f"Index '{name}' already exists")
                return
            
            # Create new index
            self.client.create_index(
                name=name,
                dimension=dimension,
                metric="cosine",
            )
            logger.info(f"Created index '{name}' with dimension {dimension}")
            
        except Exception as e:
            logger.error(f"Failed to create index '{name}': {e}")
            raise VectorDBError(f"Failed to create index: {e}")

    async def delete_collection(self, name: str) -> None:
        """Delete a Pinecone index."""
        if not self._connected:
            await self.connect()
        
        try:
            self.client.delete_index(name)
            logger.info(f"Deleted index '{name}'")
            
        except Exception as e:
            logger.error(f"Failed to delete index '{name}': {e}")
            raise VectorDBError(f"Failed to delete index: {e}")

    async def add_documents(self, documents: List[VectorDocument]) -> List[str]:
        """Add documents to Pinecone."""
        if not self._connected:
            await self.connect()
        
        try:
            collection_name = documents[0].namespace if documents else "default"
            index = self.client.Index(collection_name)
            
            vectors = []
            ids = []
            
            for doc in documents:
                if doc.embedding:
                    vectors.append({
                        "id": doc.id,
                        "values": doc.embedding,
                        "metadata": {
                            "content": doc.content,
                            **doc.metadata,
                        },
                    })
                    ids.append(doc.id)
            
            # Upsert vectors
            index.upsert(vectors=vectors)
            
            logger.info(f"Added {len(documents)} documents to index '{collection_name}'")
            return ids
            
        except Exception as e:
            logger.error(f"Failed to add documents: {e}")
            raise VectorDBError(f"Failed to add documents: {e}")

    async def search(
        self,
        query_embedding: List[float],
        collection: str = "default",
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search Pinecone for similar documents."""
        if not self._connected:
            await self.connect()
        
        try:
            index = self.client.Index(collection)
            
            query_results = index.query(
                vector=query_embedding,
                top_k=limit,
                filter=filters,
                include_metadata=True,
            )
            
            results = []
            for match in query_results["matches"]:
                vector_doc = VectorDocument(
                    id=match["id"],
                    content=match["metadata"].get("content", ""),
                    metadata={k: v for k, v in match["metadata"].items() if k != "content"},
                    namespace=collection,
                )
                
                result = SearchResult(
                    document=vector_doc,
                    score=match["score"],
                    metadata=match,
                )
                results.append(result)
            
            logger.info(f"Found {len(results)} results in index '{collection}'")
            return results
            
        except Exception as e:
            logger.error(f"Failed to search index '{collection}': {e}")
            raise VectorDBError(f"Failed to search: {e}")

    async def get_document(self, document_id: str, collection: str = "default") -> Optional[VectorDocument]:
        """Get a document by ID."""
        if not self._connected:
            await self.connect()
        
        try:
            index = self.client.Index(collection)
            result = index.fetch(ids=[document_id])
            
            if result and result["vectors"] and document_id in result["vectors"]:
                vector_data = result["vectors"][document_id]
                metadata = vector_data.get("metadata", {})
                
                return VectorDocument(
                    id=document_id,
                    content=metadata.get("content", ""),
                    metadata={k: v for k, v in metadata.items() if k != "content"},
                    namespace=collection,
                    embedding=vector_data.get("values"),
                )
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get document '{document_id}': {e}")
            raise VectorDBError(f"Failed to get document: {e}")

    async def delete_document(self, document_id: str, collection: str = "default") -> bool:
        """Delete a document by ID."""
        if not self._connected:
            await self.connect()
        
        try:
            index = self.client.Index(collection)
            index.delete(ids=[document_id])
            logger.info(f"Deleted document '{document_id}' from index '{collection}'")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete document '{document_id}': {e}")
            raise VectorDBError(f"Failed to delete document: {e}")

    async def update_document(self, document: VectorDocument, collection: str = "default") -> bool:
        """Update a document."""
        # Pinecone supports upsert which handles both insert and update
        await self.add_documents([document])
        return True


class VectorDBManager:
    """Manager for vector database operations."""

    def __init__(self):
        self.settings = get_settings()
        self.adapter: Optional[BaseVectorDB] = None
        self._embedding_cache: Dict[str, List[float]] = {}

    async def initialize(self) -> None:
        """Initialize the vector database manager."""
        if not self.settings.vector_db.enabled:
            logger.info("Vector database is disabled")
            return
        
        try:
            # Create adapter based on provider
            if self.settings.vector_db.provider == "chromadb":
                self.adapter = ChromaDBAdapter(self.settings)
            elif self.settings.vector_db.provider == "pinecone":
                self.adapter = PineconeAdapter(self.settings)
            else:
                raise VectorDBError(f"Unsupported vector DB provider: {self.settings.vector_db.provider}")
            
            # Connect to the database
            await self.adapter.connect()
            
            # Create default collection if it doesn't exist
            await self.adapter.create_collection(
                self.settings.vector_db.collection_name,
                self.settings.vector_db.dimension,
            )
            
            logger.info(f"Initialized vector database with {self.settings.vector_db.provider}")
            
        except Exception as e:
            logger.error(f"Failed to initialize vector database: {e}")
            raise VectorDBError(f"Failed to initialize vector database: {e}")

    async def shutdown(self) -> None:
        """Shutdown the vector database manager."""
        if self.adapter:
            await self.adapter.disconnect()
            logger.info("Vector database manager shutdown")

    async def add_document(self, document: VectorDocument) -> str:
        """Add a single document."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        ids = await self.adapter.add_documents([document])
        return ids[0] if ids else None

    async def search_similar(
        self,
        query: str,
        collection: str = "default",
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search for similar documents using text query."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        # Generate embedding for query (this would use an embedding model)
        query_embedding = await self._generate_embedding(query)
        
        return await self.adapter.search(
            query_embedding=query_embedding,
            collection=collection,
            limit=limit,
            filters=filters,
        )

    async def search_by_embedding(
        self,
        embedding: List[float],
        collection: str = "default",
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search for similar documents using embedding."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        return await self.adapter.search(
            query_embedding=embedding,
            collection=collection,
            limit=limit,
            filters=filters,
        )

    async def get_document(self, document_id: str, collection: str = "default") -> Optional[VectorDocument]:
        """Get a document by ID."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        return await self.adapter.get_document(document_id, collection)

    async def delete_document(self, document_id: str, collection: str = "default") -> bool:
        """Delete a document by ID."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        return await self.adapter.delete_document(document_id, collection)

    async def update_document(self, document: VectorDocument, collection: str = "default") -> bool:
        """Update a document."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        return await self.adapter.update_document(document, collection)

    async def create_collection(self, name: str, dimension: Optional[int] = None) -> None:
        """Create a new collection."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        dim = dimension or self.settings.vector_db.dimension
        await self.adapter.create_collection(name, dim)

    async def delete_collection(self, name: str) -> None:
        """Delete a collection."""
        if not self.adapter:
            raise VectorDBError("Vector database not initialized")
        
        await self.adapter.delete_collection(name)

    async def _generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text."""
        # Check cache first
        cache_key = f"emb_{hash(text)}"
        if cache_key in self._embedding_cache:
            return self._embedding_cache[cache_key]
        
        # This would integrate with an embedding model/provider
        # For now, return a dummy embedding
        import hashlib
        hash_obj = hashlib.md5(text.encode())
        hash_bytes = hash_obj.digest()
        
        # Convert to float values between -1 and 1
        embedding = []
        for byte in hash_bytes:
            embedding.append((byte / 255.0) * 2 - 1)
        
        # Pad or truncate to desired dimension
        target_dim = self.settings.vector_db.dimension
        if len(embedding) < target_dim:
            embedding.extend([0.0] * (target_dim - len(embedding)))
        else:
            embedding = embedding[:target_dim]
        
        # Cache the embedding
        self._embedding_cache[cache_key] = embedding
        
        return embedding
