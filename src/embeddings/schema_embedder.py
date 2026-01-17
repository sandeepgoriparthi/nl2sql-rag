"""Schema embedding generation for RAG context retrieval."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any

from sentence_transformers import SentenceTransformer
import numpy as np

from src.config import get_settings
from src.database.schema import SchemaIntrospector, TableInfo, ColumnInfo, DatabaseSchema
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class SchemaDocument:
    """A document representing a piece of schema information."""

    id: str
    content: str
    metadata: Dict[str, Any]
    doc_type: str  # 'table', 'column', 'relationship'

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "id": self.id,
            "content": self.content,
            "metadata": self.metadata,
            "doc_type": self.doc_type,
        }


class SchemaEmbedder:
    """Generates embeddings for database schema metadata."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        introspector: Optional[SchemaIntrospector] = None,
    ):
        """
        Initialize schema embedder.

        Args:
            model_name: SentenceTransformer model name
            introspector: Schema introspector instance
        """
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._model: Optional[SentenceTransformer] = None
        self.introspector = introspector or SchemaIntrospector()

    @property
    def model(self) -> SentenceTransformer:
        """Lazy load the embedding model."""
        if self._model is None:
            logger.info("loading_embedding_model", model=self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def generate_schema_documents(self) -> List[SchemaDocument]:
        """
        Generate documents for all schema elements.

        Returns:
            List of SchemaDocument objects
        """
        schema = self.introspector.get_schema()
        documents = []

        # Generate table documents
        for table_name, table_info in schema.tables.items():
            # Full table document
            table_doc = self._create_table_document(table_info)
            documents.append(table_doc)

            # Individual column documents
            for col in table_info.columns:
                col_doc = self._create_column_document(table_info, col)
                documents.append(col_doc)

        # Generate relationship documents
        for rel in schema.relationships:
            rel_doc = self._create_relationship_document(rel)
            documents.append(rel_doc)

        logger.info("schema_documents_generated", count=len(documents))
        return documents

    def _create_table_document(self, table: TableInfo) -> SchemaDocument:
        """Create a document for a table."""
        # Build comprehensive table description
        parts = [f"Table: {table.name}"]

        if table.description:
            parts.append(f"Description: {table.description}")

        parts.append(f"Contains approximately {table.row_count} records.")

        # Add column summary
        col_names = [col.name for col in table.columns]
        parts.append(f"Columns: {', '.join(col_names)}")

        # Add key information
        if table.primary_keys:
            parts.append(f"Primary key: {', '.join(table.primary_keys)}")

        if table.foreign_keys:
            fk_descriptions = []
            for fk in table.foreign_keys:
                fk_descriptions.append(
                    f"{fk['column']} references {fk['referred_table']}"
                )
            parts.append(f"Foreign keys: {'; '.join(fk_descriptions)}")

        content = "\n".join(parts)

        return SchemaDocument(
            id=f"table_{table.name}",
            content=content,
            metadata={
                "table_name": table.name,
                "row_count": table.row_count,
                "column_count": len(table.columns),
                "has_foreign_keys": len(table.foreign_keys) > 0,
            },
            doc_type="table",
        )

    def _create_column_document(
        self, table: TableInfo, column: ColumnInfo
    ) -> SchemaDocument:
        """Create a document for a column."""
        parts = [f"Column: {table.name}.{column.name}"]
        parts.append(f"Data type: {column.data_type}")

        if column.description:
            parts.append(f"Description: {column.description}")

        if column.primary_key:
            parts.append("This is a primary key column.")

        if column.foreign_key:
            parts.append(f"Foreign key referencing {column.foreign_key}")

        if not column.nullable:
            parts.append("This column is required (NOT NULL).")

        if column.sample_values:
            samples = ", ".join(str(v) for v in column.sample_values[:5])
            parts.append(f"Sample values: {samples}")

        content = "\n".join(parts)

        return SchemaDocument(
            id=f"column_{table.name}_{column.name}",
            content=content,
            metadata={
                "table_name": table.name,
                "column_name": column.name,
                "data_type": column.data_type,
                "is_primary_key": column.primary_key,
                "is_foreign_key": column.foreign_key is not None,
                "nullable": column.nullable,
            },
            doc_type="column",
        )

    def _create_relationship_document(
        self, relationship: Dict[str, str]
    ) -> SchemaDocument:
        """Create a document for a relationship."""
        content = (
            f"Relationship: {relationship['from_table']}.{relationship['from_column']} "
            f"references {relationship['to_table']}.{relationship['to_column']}. "
            f"This means each record in {relationship['from_table']} is associated with "
            f"a record in {relationship['to_table']}."
        )

        return SchemaDocument(
            id=f"rel_{relationship['from_table']}_{relationship['to_table']}",
            content=content,
            metadata={
                "from_table": relationship["from_table"],
                "from_column": relationship["from_column"],
                "to_table": relationship["to_table"],
                "to_column": relationship["to_column"],
            },
            doc_type="relationship",
        )

    def embed_documents(
        self, documents: List[SchemaDocument]
    ) -> tuple[List[str], List[List[float]], List[Dict[str, Any]]]:
        """
        Generate embeddings for schema documents.

        Args:
            documents: List of SchemaDocument objects

        Returns:
            Tuple of (ids, embeddings, metadatas)
        """
        ids = []
        contents = []
        metadatas = []

        for doc in documents:
            ids.append(doc.id)
            contents.append(doc.content)
            # Combine metadata with doc_type and content for storage
            metadata = doc.metadata.copy()
            metadata["doc_type"] = doc.doc_type
            metadata["content"] = doc.content
            metadatas.append(metadata)

        # Generate embeddings
        logger.info("generating_embeddings", count=len(contents))
        embeddings = self.model.encode(contents, convert_to_numpy=True)

        # Convert to list format
        embeddings_list = embeddings.tolist()

        logger.info("embeddings_generated", count=len(embeddings_list))
        return ids, embeddings_list, metadatas

    def embed_query(self, query: str) -> List[float]:
        """
        Generate embedding for a user query.

        Args:
            query: User's natural language query

        Returns:
            Query embedding as list of floats
        """
        embedding = self.model.encode(query, convert_to_numpy=True)
        return embedding.tolist()

    def get_embedding_dimension(self) -> int:
        """Get the dimension of embeddings produced by the model."""
        # Encode a dummy text to get dimension
        dummy_embedding = self.model.encode("test", convert_to_numpy=True)
        return len(dummy_embedding)
