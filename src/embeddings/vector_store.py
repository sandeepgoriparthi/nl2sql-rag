"""ChromaDB vector store for schema embeddings."""

from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from src.config import get_settings
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


class VectorStore:
    """ChromaDB vector store for schema embeddings and similarity search."""

    def __init__(
        self,
        persist_dir: Optional[str] = None,
        collection_name: Optional[str] = None,
    ):
        """
        Initialize vector store.

        Args:
            persist_dir: Directory for persistence
            collection_name: Name of the collection
        """
        settings = get_settings()
        self.persist_dir = Path(persist_dir or settings.chroma_persist_dir)
        self.collection_name = collection_name or settings.chroma_collection_name

        self._client: Optional[chromadb.Client] = None
        self._collection: Optional[chromadb.Collection] = None

    @property
    def client(self) -> chromadb.Client:
        """Get or create ChromaDB client."""
        if self._client is None:
            # Ensure persist directory exists
            self.persist_dir.mkdir(parents=True, exist_ok=True)

            self._client = chromadb.PersistentClient(
                path=str(self.persist_dir),
                settings=ChromaSettings(
                    anonymized_telemetry=False,
                    allow_reset=True,
                ),
            )
            logger.info("chromadb_client_created", persist_dir=str(self.persist_dir))

        return self._client

    @property
    def collection(self) -> chromadb.Collection:
        """Get or create the collection."""
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"description": "Schema embeddings for NL2SQL"},
            )
            logger.info(
                "collection_ready",
                name=self.collection_name,
                count=self._collection.count(),
            )

        return self._collection

    def add_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        metadatas: List[Dict[str, Any]],
        documents: Optional[List[str]] = None,
    ) -> None:
        """
        Add documents to the vector store.

        Args:
            ids: Document IDs
            embeddings: Document embeddings
            metadatas: Document metadata
            documents: Optional document texts
        """
        # ChromaDB requires string values in metadata
        sanitized_metadatas = []
        for metadata in metadatas:
            sanitized = {}
            for key, value in metadata.items():
                if isinstance(value, bool):
                    sanitized[key] = str(value).lower()
                elif isinstance(value, (int, float)):
                    sanitized[key] = value
                elif value is None:
                    sanitized[key] = ""
                else:
                    sanitized[key] = str(value)
            sanitized_metadatas.append(sanitized)

        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            metadatas=sanitized_metadatas,
            documents=documents,
        )

        logger.info("documents_added", count=len(ids))

    def update_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        metadatas: List[Dict[str, Any]],
    ) -> None:
        """
        Update existing documents in the vector store.

        Args:
            ids: Document IDs
            embeddings: Document embeddings
            metadatas: Document metadata
        """
        self.collection.update(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        logger.info("documents_updated", count=len(ids))

    def query(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Query the vector store for similar documents.

        Args:
            query_embedding: Query embedding vector
            n_results: Number of results to return
            where: Optional filter conditions
            include: What to include in results

        Returns:
            Query results with ids, distances, metadatas, and documents
        """
        include = include or ["metadatas", "documents", "distances"]

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            include=include,
        )

        logger.debug(
            "vector_query_executed",
            n_results=n_results,
            actual_results=len(results.get("ids", [[]])[0]),
        )

        return results

    def search_by_text(
        self,
        query_text: str,
        embedder: Any,
        n_results: int = 10,
        doc_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Search for similar documents using text query.

        Args:
            query_text: Natural language query
            embedder: SchemaEmbedder instance for generating query embedding
            n_results: Number of results to return
            doc_type: Optional filter by document type

        Returns:
            List of matching documents with scores
        """
        # Generate query embedding
        query_embedding = embedder.embed_query(query_text)

        # Build filter
        where = None
        if doc_type:
            where = {"doc_type": doc_type}

        # Query
        results = self.query(
            query_embedding=query_embedding,
            n_results=n_results,
            where=where,
        )

        # Format results
        formatted_results = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                result = {
                    "id": doc_id,
                    "distance": results["distances"][0][i] if results.get("distances") else None,
                    "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                    "content": results["metadatas"][0][i].get("content", "") if results.get("metadatas") else "",
                }
                formatted_results.append(result)

        return formatted_results

    def get_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a document by ID.

        Args:
            doc_id: Document ID

        Returns:
            Document data or None
        """
        result = self.collection.get(
            ids=[doc_id],
            include=["metadatas", "embeddings"],
        )

        if result["ids"]:
            return {
                "id": result["ids"][0],
                "metadata": result["metadatas"][0] if result.get("metadatas") else {},
                "embedding": result["embeddings"][0] if result.get("embeddings") else None,
            }
        return None

    def delete_by_ids(self, ids: List[str]) -> None:
        """
        Delete documents by IDs.

        Args:
            ids: List of document IDs to delete
        """
        self.collection.delete(ids=ids)
        logger.info("documents_deleted", count=len(ids))

    def clear_collection(self) -> None:
        """Clear all documents from the collection."""
        # Delete and recreate collection
        self.client.delete_collection(self.collection_name)
        self._collection = None
        logger.info("collection_cleared", name=self.collection_name)

    def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the collection."""
        return {
            "name": self.collection_name,
            "count": self.collection.count(),
            "persist_dir": str(self.persist_dir),
        }

    def collection_exists(self) -> bool:
        """Check if collection has any documents."""
        return self.collection.count() > 0


def get_vector_store(
    persist_dir: Optional[str] = None,
    collection_name: Optional[str] = None,
) -> VectorStore:
    """
    Get a vector store instance.

    Args:
        persist_dir: Optional persistence directory
        collection_name: Optional collection name

    Returns:
        VectorStore instance
    """
    return VectorStore(persist_dir, collection_name)
