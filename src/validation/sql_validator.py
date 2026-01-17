"""SQL query validation for safety and correctness."""

import re
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

import sqlparse
from sqlparse.sql import Statement, Token, TokenList
from sqlparse.tokens import Keyword, DML, DDL

from src.config import get_settings
from src.database.schema import SchemaIntrospector
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """Result of SQL validation."""

    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    normalized_sql: Optional[str] = None
    detected_tables: List[str] = field(default_factory=list)
    detected_columns: List[str] = field(default_factory=list)
    query_type: Optional[str] = None

    def add_error(self, error: str) -> None:
        """Add an error message."""
        self.errors.append(error)
        self.is_valid = False

    def add_warning(self, warning: str) -> None:
        """Add a warning message."""
        self.warnings.append(warning)


# Dangerous SQL patterns
DANGEROUS_KEYWORDS = {
    "DELETE", "DROP", "TRUNCATE", "ALTER", "CREATE",
    "INSERT", "UPDATE", "REPLACE", "GRANT", "REVOKE",
    "EXEC", "EXECUTE", "CALL", "MERGE",
}

# SQL injection patterns
INJECTION_PATTERNS = [
    r";\s*--",  # Comment after semicolon
    r";\s*/\*",  # Block comment after semicolon
    r"'\s*OR\s+'",  # OR injection
    r"'\s*OR\s+1\s*=\s*1",  # Classic injection
    r"UNION\s+ALL\s+SELECT",  # UNION injection (when suspicious)
    r"INTO\s+OUTFILE",  # File writing
    r"INTO\s+DUMPFILE",  # File writing
    r"LOAD_FILE",  # File reading
    r"BENCHMARK\(",  # Timing attacks
    r"SLEEP\(",  # Timing attacks
    r"WAITFOR\s+DELAY",  # SQL Server delay
    r"pg_sleep",  # PostgreSQL delay
]


class SQLValidator:
    """Validates SQL queries for safety and correctness."""

    def __init__(
        self,
        introspector: Optional[SchemaIntrospector] = None,
        allowed_tables: Optional[Set[str]] = None,
    ):
        """
        Initialize SQL validator.

        Args:
            introspector: Schema introspector for validation
            allowed_tables: Set of allowed table names
        """
        self.introspector = introspector or SchemaIntrospector()
        settings = get_settings()

        if allowed_tables:
            self.allowed_tables = allowed_tables
        else:
            self.allowed_tables = set(settings.allowed_tables_list)

        self.read_only = settings.read_only_mode

    def validate(self, sql: str) -> ValidationResult:
        """
        Validate a SQL query.

        Args:
            sql: SQL query to validate

        Returns:
            ValidationResult object
        """
        result = ValidationResult(is_valid=True)

        if not sql or not sql.strip():
            result.add_error("Empty SQL query")
            return result

        # Normalize SQL
        normalized = self._normalize_sql(sql)
        result.normalized_sql = normalized

        # Parse SQL
        try:
            parsed = sqlparse.parse(normalized)
            if not parsed:
                result.add_error("Failed to parse SQL query")
                return result
        except Exception as e:
            result.add_error(f"SQL parsing error: {str(e)}")
            return result

        # Check for multiple statements
        if len(parsed) > 1:
            result.add_error("Multiple SQL statements not allowed")
            return result

        statement = parsed[0]

        # Detect query type
        result.query_type = self._get_query_type(statement)

        # Check for dangerous operations
        if self.read_only:
            self._check_read_only(statement, result)

        # Check for injection patterns
        self._check_injection_patterns(normalized, result)

        # Check for dangerous keywords
        self._check_dangerous_keywords(normalized, result)

        # Extract and validate tables
        tables = self._extract_tables(normalized)
        result.detected_tables = list(tables)
        self._validate_tables(tables, result)

        # Extract columns (for reference, not strict validation)
        columns = self._extract_columns(normalized)
        result.detected_columns = list(columns)

        # Check query complexity
        self._check_complexity(normalized, result)

        logger.info(
            "sql_validated",
            is_valid=result.is_valid,
            query_type=result.query_type,
            errors=len(result.errors),
            warnings=len(result.warnings),
        )

        return result

    def _normalize_sql(self, sql: str) -> str:
        """Normalize SQL for consistent processing."""
        # Remove extra whitespace
        normalized = " ".join(sql.split())
        # Remove trailing semicolon
        normalized = normalized.rstrip(";").strip()
        return normalized

    def _get_query_type(self, statement: Statement) -> str:
        """Determine the type of SQL query."""
        first_token = statement.token_first(skip_cm=True, skip_ws=True)
        if first_token:
            return first_token.ttype and first_token.ttype in (DML, DDL) and first_token.value.upper() or first_token.value.upper()
        return "UNKNOWN"

    def _check_read_only(self, statement: Statement, result: ValidationResult) -> None:
        """Check if query violates read-only mode."""
        query_type = self._get_query_type(statement)

        if query_type in DANGEROUS_KEYWORDS:
            result.add_error(
                f"Query type '{query_type}' is not allowed in read-only mode"
            )

    def _check_injection_patterns(self, sql: str, result: ValidationResult) -> None:
        """Check for SQL injection patterns."""
        sql_upper = sql.upper()

        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, sql_upper, re.IGNORECASE):
                result.add_error(f"Potential SQL injection pattern detected")
                break

    def _check_dangerous_keywords(self, sql: str, result: ValidationResult) -> None:
        """Check for dangerous SQL keywords."""
        sql_upper = sql.upper()

        # Tokenize to avoid false positives in strings
        tokens = sqlparse.parse(sql)[0].tokens

        for token in tokens:
            if token.ttype in (Keyword, DML, DDL):
                keyword = token.value.upper()
                if keyword in DANGEROUS_KEYWORDS:
                    result.add_error(f"Dangerous keyword '{keyword}' is not allowed")

    def _extract_tables(self, sql: str) -> Set[str]:
        """Extract table names from SQL query."""
        tables = set()

        # Parse and extract from parsed structure
        parsed = sqlparse.parse(sql)[0]

        # Simple regex-based extraction for common patterns
        # FROM clause
        from_match = re.findall(
            r'\bFROM\s+(["\w]+(?:\s*,\s*["\w]+)*)',
            sql,
            re.IGNORECASE,
        )
        for match in from_match:
            for table in match.split(","):
                table = table.strip().strip('"').split()[0]
                tables.add(table.lower())

        # JOIN clauses
        join_match = re.findall(
            r'\bJOIN\s+(["\w]+)',
            sql,
            re.IGNORECASE,
        )
        for table in join_match:
            tables.add(table.strip().strip('"').lower())

        return tables

    def _extract_columns(self, sql: str) -> Set[str]:
        """Extract column references from SQL query."""
        columns = set()

        # Extract from SELECT clause
        select_match = re.search(
            r'\bSELECT\s+(.*?)\s+FROM\b',
            sql,
            re.IGNORECASE | re.DOTALL,
        )
        if select_match:
            select_part = select_match.group(1)
            # Extract column names (simplified)
            col_matches = re.findall(r'(\w+)\s*(?:,|$)', select_part)
            columns.update(c.lower() for c in col_matches)

        return columns

    def _validate_tables(self, tables: Set[str], result: ValidationResult) -> None:
        """Validate that tables exist and are allowed."""
        for table in tables:
            # Check if table is allowed
            if self.allowed_tables and table.lower() not in self.allowed_tables:
                result.add_error(f"Table '{table}' is not in the allowed list")

            # Check if table exists
            if not self.introspector.validate_table_name(table):
                result.add_warning(f"Table '{table}' not found in schema")

    def _check_complexity(self, sql: str, result: ValidationResult) -> None:
        """Check query complexity and add warnings."""
        # Count JOINs
        join_count = len(re.findall(r'\bJOIN\b', sql, re.IGNORECASE))
        if join_count > 5:
            result.add_warning(f"Query has {join_count} JOINs - may be slow")

        # Check for subqueries
        subquery_count = sql.count("(SELECT")
        if subquery_count > 3:
            result.add_warning(f"Query has {subquery_count} subqueries - may be slow")

        # Check for DISTINCT
        if "DISTINCT" in sql.upper():
            result.add_warning("Query uses DISTINCT - may impact performance")

        # Check for missing LIMIT
        if "SELECT" in sql.upper() and "LIMIT" not in sql.upper():
            if "COUNT(" not in sql.upper() and "SUM(" not in sql.upper():
                result.add_warning("Query has no LIMIT clause - may return many rows")

    def is_safe(self, sql: str) -> bool:
        """
        Quick check if SQL is safe to execute.

        Args:
            sql: SQL query to check

        Returns:
            True if safe, False otherwise
        """
        result = self.validate(sql)
        return result.is_valid

    def get_query_type(self, sql: str) -> str:
        """Get the type of SQL query."""
        try:
            parsed = sqlparse.parse(sql)
            if parsed:
                return self._get_query_type(parsed[0])
        except Exception:
            pass
        return "UNKNOWN"


def validate_sql(sql: str) -> ValidationResult:
    """
    Validate a SQL query using default validator.

    Args:
        sql: SQL query to validate

    Returns:
        ValidationResult object
    """
    validator = SQLValidator()
    return validator.validate(sql)
