"""RAG context retrieval for SQL generation."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set

from src.config import get_settings
from src.database.schema import SchemaIntrospector, DatabaseSchema
from src.embeddings.schema_embedder import SchemaEmbedder
from src.embeddings.vector_store import VectorStore
from src.embeddings.business_glossary import BusinessGlossary, BusinessTerm
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class RetrievedContext:
    """Context retrieved for SQL generation."""

    schema_context: str
    business_definitions: str
    relevant_tables: List[str]
    relevant_columns: Dict[str, List[str]]
    confidence_score: float
    raw_results: List[Dict[str, Any]]

    def to_prompt_context(self) -> str:
        """Format context for prompt injection."""
        parts = []

        if self.schema_context:
            parts.append("DATABASE SCHEMA:")
            parts.append(self.schema_context)
            parts.append("")

        if self.business_definitions:
            parts.append(self.business_definitions)
            parts.append("")

        return "\n".join(parts)


class ContextRetriever:
    """Retrieves relevant schema context for SQL generation."""

    def __init__(
        self,
        embedder: Optional[SchemaEmbedder] = None,
        vector_store: Optional[VectorStore] = None,
        glossary: Optional[BusinessGlossary] = None,
        introspector: Optional[SchemaIntrospector] = None,
    ):
        """
        Initialize context retriever.

        Args:
            embedder: Schema embedder instance
            vector_store: Vector store instance
            glossary: Business glossary instance
            introspector: Schema introspector instance
        """
        self.embedder = embedder or SchemaEmbedder()
        self.vector_store = vector_store or VectorStore()
        self.glossary = glossary or BusinessGlossary()
        self.introspector = introspector or SchemaIntrospector()

    def get_context(
        self,
        query: str,
        n_results: int = 10,
        include_related_tables: bool = True,
    ) -> RetrievedContext:
        """
        Retrieve relevant context for a query.

        Args:
            query: User's natural language query
            n_results: Number of vector search results
            include_related_tables: Whether to include related tables

        Returns:
            RetrievedContext object
        """
        logger.info("retrieving_context", query=query[:100])

        # Search vector store for relevant schema elements
        search_results = self.vector_store.search_by_text(
            query_text=query,
            embedder=self.embedder,
            n_results=n_results,
        )

        # Extract relevant tables and columns
        relevant_tables: Set[str] = set()
        relevant_columns: Dict[str, Set[str]] = {}

        for result in search_results:
            metadata = result.get("metadata", {})
            doc_type = metadata.get("doc_type", "")

            if doc_type == "table":
                table_name = metadata.get("table_name", "")
                if table_name:
                    relevant_tables.add(table_name)

            elif doc_type == "column":
                table_name = metadata.get("table_name", "")
                column_name = metadata.get("column_name", "")
                if table_name and column_name:
                    relevant_tables.add(table_name)
                    if table_name not in relevant_columns:
                        relevant_columns[table_name] = set()
                    relevant_columns[table_name].add(column_name)

            elif doc_type == "relationship":
                from_table = metadata.get("from_table", "")
                to_table = metadata.get("to_table", "")
                if from_table:
                    relevant_tables.add(from_table)
                if to_table:
                    relevant_tables.add(to_table)

        # Include related tables via foreign keys
        if include_related_tables:
            schema = self.introspector.get_schema()
            tables_to_add = set()
            for table in relevant_tables:
                related = schema.get_related_tables(table)
                tables_to_add.update(related)
            relevant_tables.update(tables_to_add)

        # Build schema context
        schema_context = self._build_schema_context(
            list(relevant_tables), relevant_columns
        )

        # Get matching business definitions
        matching_terms = self.glossary.find_matching_terms(query)
        business_definitions = self.glossary.format_matching_terms(matching_terms)

        # Calculate confidence score
        confidence = self._calculate_confidence(search_results, matching_terms)

        # Convert column sets to lists
        columns_dict = {k: list(v) for k, v in relevant_columns.items()}

        context = RetrievedContext(
            schema_context=schema_context,
            business_definitions=business_definitions,
            relevant_tables=list(relevant_tables),
            relevant_columns=columns_dict,
            confidence_score=confidence,
            raw_results=search_results,
        )

        logger.info(
            "context_retrieved",
            tables=len(relevant_tables),
            confidence=f"{confidence:.2f}",
        )

        return context

    def _build_schema_context(
        self,
        table_names: List[str],
        highlighted_columns: Dict[str, Set[str]],
    ) -> str:
        """Build schema context string from table names."""
        if not table_names:
            # Return full schema if no specific tables identified
            schema = self.introspector.get_schema()
            return schema.to_full_schema_string()

        schema = self.introspector.get_schema()
        lines = []

        for table_name in sorted(table_names):
            table_info = schema.get_table(table_name)
            if not table_info:
                continue

            lines.append(f"Table: {table_name}")

            if table_info.description:
                lines.append(f"  Description: {table_info.description}")

            lines.append(f"  Rows: ~{table_info.row_count}")
            lines.append("  Columns:")

            # Highlight relevant columns
            highlight_set = highlighted_columns.get(table_name, set())

            for col in table_info.columns:
                col_desc = col.to_description()
                if col.name in highlight_set:
                    lines.append(f"    * {col_desc}")  # Highlighted
                else:
                    lines.append(f"    - {col_desc}")

            # Include foreign key relationships
            if table_info.foreign_keys:
                lines.append("  Relationships:")
                for fk in table_info.foreign_keys:
                    lines.append(
                        f"    - {fk['column']} -> {fk['referred_table']}.{fk['referred_column']}"
                    )

            lines.append("")

        return "\n".join(lines)

    def _calculate_confidence(
        self,
        search_results: List[Dict[str, Any]],
        matching_terms: List[BusinessTerm],
    ) -> float:
        """
        Calculate confidence score for the retrieved context.

        Args:
            search_results: Vector search results
            matching_terms: Matching business terms

        Returns:
            Confidence score between 0 and 1
        """
        if not search_results:
            return 0.0

        # Base score from search result distances
        # Lower distance = higher relevance
        distances = [r.get("distance", 1.0) for r in search_results[:5]]
        avg_distance = sum(distances) / len(distances) if distances else 1.0

        # Convert distance to similarity (assuming cosine distance)
        # Cosine distance ranges from 0 to 2, with 0 being most similar
        similarity_score = max(0, 1 - (avg_distance / 2))

        # Boost for matching business terms
        term_boost = min(len(matching_terms) * 0.1, 0.3)

        # Boost for having table-level matches
        table_matches = sum(
            1 for r in search_results
            if r.get("metadata", {}).get("doc_type") == "table"
        )
        table_boost = min(table_matches * 0.05, 0.2)

        # Combined score
        confidence = min(similarity_score + term_boost + table_boost, 1.0)

        return round(confidence, 2)

    def get_full_schema_context(self) -> str:
        """Get the full database schema as context."""
        schema = self.introspector.get_schema()
        return schema.to_full_schema_string()

    def get_table_context(self, table_names: List[str]) -> str:
        """
        Get schema context for specific tables.

        Args:
            table_names: List of table names

        Returns:
            Schema context string
        """
        return self._build_schema_context(table_names, {})

    def refresh_embeddings(self) -> None:
        """Refresh the vector store with current schema embeddings."""
        logger.info("refreshing_schema_embeddings")

        # Clear existing embeddings
        self.vector_store.clear_collection()

        # Generate new documents and embeddings
        documents = self.embedder.generate_schema_documents()
        ids, embeddings, metadatas = self.embedder.embed_documents(documents)

        # Add to vector store
        self.vector_store.add_documents(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        # Also add glossary terms
        glossary_docs = self.glossary.to_embedding_documents()
        if glossary_docs:
            glossary_ids = [d["id"] for d in glossary_docs]
            glossary_contents = [d["content"] for d in glossary_docs]
            glossary_metadatas = [d["metadata"] for d in glossary_docs]

            glossary_embeddings = self.embedder.model.encode(
                glossary_contents, convert_to_numpy=True
            ).tolist()

            self.vector_store.add_documents(
                ids=glossary_ids,
                embeddings=glossary_embeddings,
                metadatas=glossary_metadatas,
            )

        logger.info(
            "embeddings_refreshed",
            schema_docs=len(documents),
            glossary_docs=len(glossary_docs),
        )

    def is_initialized(self) -> bool:
        """Check if the vector store has been initialized with embeddings."""
        return self.vector_store.collection_exists()
