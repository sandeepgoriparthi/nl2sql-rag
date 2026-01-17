"""Configuration management for the NL2SQL RAG system."""

from pathlib import Path
from typing import Optional, List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database Configuration
    database_url: str = Field(
        default="sqlite:///./data/logistics.db",
        description="Database connection URL",
    )

    # Ollama Configuration
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Ollama API base URL",
    )
    ollama_model: str = Field(
        default="deepseek-coder-v2:latest",
        description="Ollama model to use for SQL generation",
    )

    # OpenAI Configuration (Optional)
    openai_api_key: Optional[str] = Field(
        default=None,
        description="OpenAI API key for fallback",
    )
    openai_model: str = Field(
        default="gpt-4-turbo-preview",
        description="OpenAI model to use if Ollama is unavailable",
    )

    # Embedding Configuration
    embedding_model: str = Field(
        default="all-MiniLM-L6-v2",
        description="SentenceTransformer model for embeddings",
    )

    # ChromaDB Configuration
    chroma_persist_dir: str = Field(
        default="./data/chroma",
        description="Directory for ChromaDB persistence",
    )
    chroma_collection_name: str = Field(
        default="schema_embeddings",
        description="ChromaDB collection name",
    )

    # Query Configuration
    query_timeout_seconds: int = Field(
        default=30,
        description="Maximum query execution time in seconds",
    )
    max_result_rows: int = Field(
        default=100,
        description="Maximum number of rows to return",
    )

    # Logging Configuration
    log_level: str = Field(
        default="INFO",
        description="Logging level",
    )
    log_format: str = Field(
        default="json",
        description="Logging format (json or text)",
    )

    # Security Configuration
    allowed_tables: str = Field(
        default="customers,warehouses,products,inventory,orders,order_items,shipments,carriers,suppliers",
        description="Comma-separated list of allowed tables",
    )
    read_only_mode: bool = Field(
        default=True,
        description="Enforce read-only queries",
    )

    @property
    def allowed_tables_list(self) -> List[str]:
        """Get allowed tables as a list."""
        return [t.strip() for t in self.allowed_tables.split(",")]

    @property
    def chroma_path(self) -> Path:
        """Get ChromaDB path as Path object."""
        return Path(self.chroma_persist_dir)

    @property
    def is_sqlite(self) -> bool:
        """Check if using SQLite database."""
        return self.database_url.startswith("sqlite")


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance."""
    return settings
