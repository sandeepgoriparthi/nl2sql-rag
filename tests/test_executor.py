"""Tests for SQL executor."""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestQueryExecutor:
    """Test cases for query execution."""

    @pytest.fixture
    def executor(self):
        """Create executor with test database."""
        from src.database.executor import QueryExecutor
        from src.database.connection import DatabaseConnection

        # Use in-memory SQLite for testing
        conn = DatabaseConnection("sqlite:///:memory:", read_only=False)

        # Create test table
        with conn.engine.connect() as c:
            c.execute(
                """
                CREATE TABLE test_table (
                    id INTEGER PRIMARY KEY,
                    name VARCHAR(100),
                    value DECIMAL(10,2)
                )
                """
            )
            c.execute("INSERT INTO test_table VALUES (1, 'test', 100.00)")
            c.execute("INSERT INTO test_table VALUES (2, 'test2', 200.00)")
            c.commit()

        return QueryExecutor(engine=conn.engine)

    def test_execute_simple_query(self, executor):
        """Test executing a simple SELECT query."""
        result = executor.execute("SELECT * FROM test_table")

        assert result.success
        assert result.row_count == 2
        assert len(result.columns) == 3

    def test_execute_with_aggregation(self, executor):
        """Test executing aggregation query."""
        result = executor.execute("SELECT COUNT(*) as count FROM test_table")

        assert result.success
        assert result.row_count == 1
        assert result.rows[0][0] == 2

    def test_execute_invalid_query(self, executor):
        """Test executing invalid SQL."""
        result = executor.execute("SELECT * FROM nonexistent_table")

        assert not result.success
        assert result.error_message is not None

    def test_result_to_dataframe(self, executor):
        """Test converting results to DataFrame."""
        result = executor.execute("SELECT * FROM test_table")

        df = result.to_dataframe()
        assert len(df) == 2
        assert list(df.columns) == result.columns

    def test_result_to_markdown(self, executor):
        """Test converting results to markdown."""
        result = executor.execute("SELECT * FROM test_table")

        markdown = result.to_markdown_table()
        assert "| id |" in markdown
        assert "| name |" in markdown


class TestQueryResult:
    """Test QueryResult class."""

    def test_query_result_to_dict(self):
        """Test QueryResult serialization."""
        from src.database.executor import QueryResult

        result = QueryResult(
            success=True,
            columns=["id", "name"],
            rows=[(1, "test")],
            row_count=1,
            execution_time_ms=10.5,
        )

        data = result.to_dict()
        assert data["success"] is True
        assert data["row_count"] == 1
        assert data["columns"] == ["id", "name"]
