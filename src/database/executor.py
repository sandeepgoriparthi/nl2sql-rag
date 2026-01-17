"""Safe SQL query execution with timeout and result formatting."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from src.config import get_settings
from src.database.connection import get_db_connection
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class QueryResult:
    """Result of a SQL query execution."""

    success: bool
    columns: List[str]
    rows: List[Tuple[Any, ...]]
    row_count: int
    execution_time_ms: float
    error_message: Optional[str] = None
    query: Optional[str] = None
    truncated: bool = False

    def to_dataframe(self) -> pd.DataFrame:
        """Convert results to pandas DataFrame."""
        if not self.success or not self.rows:
            return pd.DataFrame()
        return pd.DataFrame(self.rows, columns=self.columns)

    def to_dict(self) -> Dict[str, Any]:
        """Convert results to dictionary."""
        return {
            "success": self.success,
            "columns": self.columns,
            "rows": [list(row) for row in self.rows],
            "row_count": self.row_count,
            "execution_time_ms": self.execution_time_ms,
            "error_message": self.error_message,
            "truncated": self.truncated,
        }

    def to_markdown_table(self, max_rows: int = 20) -> str:
        """Convert results to markdown table format."""
        if not self.success:
            return f"Error: {self.error_message}"

        if not self.rows:
            return "No results found."

        df = self.to_dataframe()
        display_df = df.head(max_rows)

        # Build markdown table
        header = "| " + " | ".join(str(col) for col in self.columns) + " |"
        separator = "| " + " | ".join("---" for _ in self.columns) + " |"

        rows = []
        for _, row in display_df.iterrows():
            row_str = "| " + " | ".join(self._format_value(v) for v in row) + " |"
            rows.append(row_str)

        table = "\n".join([header, separator] + rows)

        if len(df) > max_rows:
            table += f"\n\n*Showing {max_rows} of {len(df)} rows*"

        return table

    def _format_value(self, value: Any, max_length: int = 50) -> str:
        """Format a value for display."""
        if value is None:
            return "NULL"
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M")
        if isinstance(value, float):
            return f"{value:.2f}"

        str_val = str(value)
        if len(str_val) > max_length:
            return str_val[: max_length - 3] + "..."
        return str_val


class QueryExecutor:
    """Executes SQL queries with safety measures and logging."""

    def __init__(self, engine: Optional[Engine] = None):
        """
        Initialize query executor.

        Args:
            engine: SQLAlchemy engine (defaults to global connection)
        """
        if engine is None:
            db = get_db_connection()
            engine = db.engine
        self.engine = engine
        self.settings = get_settings()
        self._executor = ThreadPoolExecutor(max_workers=4)
        self._query_log: List[Dict[str, Any]] = []

    def execute(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: Optional[int] = None,
    ) -> QueryResult:
        """
        Execute a SQL query with timeout protection.

        Args:
            query: SQL query to execute
            params: Query parameters
            timeout: Timeout in seconds (defaults to config)

        Returns:
            QueryResult object
        """
        timeout = timeout or self.settings.query_timeout_seconds
        start_time = time.time()

        # Log query attempt
        log_entry = {
            "query": query,
            "params": params,
            "timestamp": datetime.now().isoformat(),
            "timeout": timeout,
        }

        try:
            # Execute with timeout
            future = self._executor.submit(
                self._execute_query, query, params
            )
            columns, rows = future.result(timeout=timeout)

            execution_time = (time.time() - start_time) * 1000

            # Check if results were truncated
            max_rows = self.settings.max_result_rows
            truncated = len(rows) >= max_rows

            result = QueryResult(
                success=True,
                columns=columns,
                rows=rows[:max_rows],
                row_count=len(rows),
                execution_time_ms=execution_time,
                query=query,
                truncated=truncated,
            )

            log_entry["success"] = True
            log_entry["row_count"] = result.row_count
            log_entry["execution_time_ms"] = execution_time

            logger.info(
                "query_executed",
                row_count=result.row_count,
                execution_time_ms=f"{execution_time:.2f}",
            )

        except TimeoutError:
            execution_time = (time.time() - start_time) * 1000
            error_msg = f"Query timed out after {timeout} seconds"

            result = QueryResult(
                success=False,
                columns=[],
                rows=[],
                row_count=0,
                execution_time_ms=execution_time,
                error_message=error_msg,
                query=query,
            )

            log_entry["success"] = False
            log_entry["error"] = error_msg

            logger.warning("query_timeout", timeout=timeout, query=query[:100])

        except SQLAlchemyError as e:
            execution_time = (time.time() - start_time) * 1000
            error_msg = self._sanitize_error(str(e))

            result = QueryResult(
                success=False,
                columns=[],
                rows=[],
                row_count=0,
                execution_time_ms=execution_time,
                error_message=error_msg,
                query=query,
            )

            log_entry["success"] = False
            log_entry["error"] = error_msg

            logger.error("query_error", error=error_msg, query=query[:100])

        except Exception as e:
            execution_time = (time.time() - start_time) * 1000
            error_msg = f"Unexpected error: {self._sanitize_error(str(e))}"

            result = QueryResult(
                success=False,
                columns=[],
                rows=[],
                row_count=0,
                execution_time_ms=execution_time,
                error_message=error_msg,
                query=query,
            )

            log_entry["success"] = False
            log_entry["error"] = error_msg

            logger.error("query_unexpected_error", error=error_msg)

        self._query_log.append(log_entry)
        return result

    def _execute_query(
        self, query: str, params: Optional[Dict[str, Any]]
    ) -> Tuple[List[str], List[Tuple]]:
        """Execute query and return results."""
        with self.engine.connect() as conn:
            result = conn.execute(text(query), params or {})

            # Get column names
            columns = list(result.keys()) if result.returns_rows else []

            # Fetch all rows
            rows = result.fetchall() if result.returns_rows else []

            return columns, rows

    def _sanitize_error(self, error: str) -> str:
        """Remove sensitive information from error messages."""
        # Remove potential file paths
        import re

        error = re.sub(r"[\w/\\]+\.py", "[file]", error)
        # Remove potential connection strings
        error = re.sub(r"(postgresql|mysql|sqlite)://[^\s]+", "[database]", error)
        return error

    async def execute_async(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: Optional[int] = None,
    ) -> QueryResult:
        """
        Execute a SQL query asynchronously.

        Args:
            query: SQL query to execute
            params: Query parameters
            timeout: Timeout in seconds

        Returns:
            QueryResult object
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, lambda: self.execute(query, params, timeout)
        )

    def get_query_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent query execution log."""
        return self._query_log[-limit:]

    def clear_query_log(self) -> None:
        """Clear the query log."""
        self._query_log.clear()

    def explain_query(self, query: str) -> Optional[str]:
        """Get query execution plan (for debugging)."""
        try:
            explain_query = f"EXPLAIN QUERY PLAN {query}"
            with self.engine.connect() as conn:
                result = conn.execute(text(explain_query))
                rows = result.fetchall()
                return "\n".join(str(row) for row in rows)
        except Exception as e:
            logger.warning("explain_query_error", error=str(e))
            return None


# Convenience function for quick queries
def execute_query(
    query: str,
    params: Optional[Dict[str, Any]] = None,
    timeout: Optional[int] = None,
) -> QueryResult:
    """
    Execute a SQL query using the default executor.

    Args:
        query: SQL query to execute
        params: Query parameters
        timeout: Timeout in seconds

    Returns:
        QueryResult object
    """
    executor = QueryExecutor()
    return executor.execute(query, params, timeout)
