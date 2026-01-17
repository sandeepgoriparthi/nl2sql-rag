"""Tests for SQL generator."""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.generation.sql_generator import SQLGenerator
from src.retrieval.context_retriever import RetrievedContext


class TestSQLGenerator:
    """Test cases for SQL generation."""

    @pytest.fixture
    def mock_context(self):
        """Create a mock context for testing."""
        return RetrievedContext(
            schema_context="""
            Table: orders
              Columns:
                - order_id (INTEGER) PRIMARY KEY
                - customer_id (INTEGER) REFERENCES customers.customer_id
                - order_date (DATETIME)
                - status (VARCHAR)
                - total_amount (DECIMAL)

            Table: customers
              Columns:
                - customer_id (INTEGER) PRIMARY KEY
                - first_name (VARCHAR)
                - last_name (VARCHAR)
                - email (VARCHAR)
            """,
            business_definitions="",
            relevant_tables=["orders", "customers"],
            relevant_columns={"orders": ["order_id", "customer_id", "order_date"]},
            confidence_score=0.8,
            raw_results=[],
        )

    def test_sql_generator_initialization(self):
        """Test that SQL generator can be initialized."""
        # Skip if Ollama is not available
        try:
            generator = SQLGenerator()
            assert generator is not None
        except Exception:
            pytest.skip("LLM not available")

    def test_clean_sql_response(self):
        """Test SQL response cleaning."""
        from src.utils.helpers import clean_sql_response

        # Test with markdown code block
        response = """```sql
SELECT * FROM orders
```"""
        cleaned = clean_sql_response(response)
        assert "```" not in cleaned
        assert "SELECT" in cleaned.upper()

    def test_format_sql(self):
        """Test SQL formatting."""
        from src.utils.helpers import format_sql

        sql = "select * from orders where status='pending'"
        formatted = format_sql(sql)
        assert "SELECT" in formatted
        assert "FROM" in formatted


class TestSQLGeneratorPrompts:
    """Test prompt templates."""

    def test_sql_generation_prompt_contains_placeholders(self):
        """Test that prompt template has required placeholders."""
        from src.generation.prompts.sql_generation import SQL_GENERATION_PROMPT

        assert "{context}" in SQL_GENERATION_PROMPT
        assert "{question}" in SQL_GENERATION_PROMPT

    def test_system_prompt_contains_rules(self):
        """Test that system prompt contains safety rules."""
        from src.generation.prompts.sql_generation import SQL_GENERATION_SYSTEM_PROMPT

        assert "DELETE" in SQL_GENERATION_SYSTEM_PROMPT
        assert "DROP" in SQL_GENERATION_SYSTEM_PROMPT
        assert "UPDATE" in SQL_GENERATION_SYSTEM_PROMPT
