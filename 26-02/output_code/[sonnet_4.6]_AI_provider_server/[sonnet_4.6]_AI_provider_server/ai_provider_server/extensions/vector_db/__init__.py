"""
Vector DB extension: pluggable vector store connectors.
Enabled via VECTOR_DB_ENABLED=true + VECTOR_DB_TYPE=qdrant|chroma.
"""
from .base import BaseVectorStore, VectorDocument, VectorSearchResult
from .factory import create_vector_store

__all__ = [
    "BaseVectorStore",
    "VectorDocument",
    "VectorSearchResult",
    "create_vector_store",
]
