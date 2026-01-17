"""Utility helper functions for the NL2SQL RAG system."""

import re
from typing import Any, Dict, List, Optional

import sqlparse


def format_sql(sql: str, dialect: str = "sqlite") -> str:
    """
    Format SQL query for better readability.

    Args:
        sql: Raw SQL query string
        dialect: SQL dialect (sqlite, postgresql)

    Returns:
        Formatted SQL string
    """
    return sqlparse.format(
        sql,
        reindent=True,
        keyword_case="upper",
        identifier_case="lower",
        strip_comments=False,
    )


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """
    Truncate text to maximum length.

    Args:
        text: Text to truncate
        max_length: Maximum length including suffix
        suffix: Suffix to append if truncated

    Returns:
        Truncated text
    """
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def clean_sql_response(response: str) -> str:
    """
    Extract SQL from LLM response, removing markdown code blocks and explanations.

    Args:
        response: Raw LLM response

    Returns:
        Cleaned SQL query
    """
    response = response.strip()

    # Try to find SQL within ```sql ... ``` or ``` ... ``` blocks
    # This regex finds code blocks and extracts their content
    code_block_pattern = r'```(?:sql)?\s*\n?(.*?)```'
    matches = re.findall(code_block_pattern, response, re.DOTALL | re.IGNORECASE)

    if matches:
        # Use the first code block that looks like SQL
        for match in matches:
            sql = match.strip()
            # Check if it looks like SQL (starts with a SQL keyword)
            sql_keywords = ('select', 'with', 'insert', 'update', 'delete', 'create', 'alter', 'drop')
            if sql.lower().startswith(sql_keywords):
                sql = sql.rstrip(";")
                return sql

        # If no match starts with SQL keyword, use the first one
        sql = matches[0].strip().rstrip(";")
        return sql

    # No code block found - check if response starts with SQL directly
    sql = response
    sql_keywords = ('select', 'with', 'insert', 'update', 'delete', 'create', 'alter', 'drop')

    # If response starts with SQL keyword, use it directly
    if sql.lower().startswith(sql_keywords):
        # Find where the SQL might end (look for explanation markers)
        end_markers = ['\n\n###', '\n\nexplanation', '\n\nnote:', '\n\nthis query']
        for marker in end_markers:
            idx = sql.lower().find(marker)
            if idx > 0:
                sql = sql[:idx]
                break
        return sql.strip().rstrip(";")

    # Try to extract SQL by finding SELECT/WITH statement
    sql_start_pattern = r'\b(SELECT|WITH)\b'
    match = re.search(sql_start_pattern, response, re.IGNORECASE)
    if match:
        sql = response[match.start():]
        # Find where SQL ends
        end_markers = ['\n```', '\n\n###', '\n\nexplanation', '\n\nnote:']
        for marker in end_markers:
            idx = sql.lower().find(marker)
            if idx > 0:
                sql = sql[:idx]
                break
        return sql.strip().rstrip(";")

    # Fallback: return cleaned response
    return response.strip().rstrip(";")


def extract_table_names(sql: str) -> List[str]:
    """
    Extract table names from a SQL query.

    Args:
        sql: SQL query string

    Returns:
        List of table names found in the query
    """
    # Parse the SQL
    parsed = sqlparse.parse(sql)
    if not parsed:
        return []

    tables = []
    for statement in parsed:
        # Extract tokens
        from_seen = False
        join_seen = False

        for token in statement.tokens:
            # Check for FROM keyword
            if token.ttype is sqlparse.tokens.Keyword:
                token_upper = token.value.upper()
                if token_upper == "FROM":
                    from_seen = True
                    join_seen = False
                elif "JOIN" in token_upper:
                    join_seen = True
                    from_seen = False
                elif token_upper in ("WHERE", "GROUP", "ORDER", "LIMIT", "HAVING"):
                    from_seen = False
                    join_seen = False

            # Extract table name after FROM or JOIN
            elif from_seen or join_seen:
                if token.ttype is None:  # Identifier
                    # Get the actual table name (handle aliases)
                    name = token.get_real_name() or str(token).split()[0]
                    name = name.strip('`"[]')
                    if name and name.lower() not in ("select", "from", "where", "and", "or"):
                        tables.append(name)
                    from_seen = False
                    join_seen = False

    return list(set(tables))


def format_results_as_table(
    columns: List[str],
    rows: List[tuple],
    max_col_width: int = 30,
) -> str:
    """
    Format query results as an ASCII table.

    Args:
        columns: Column names
        rows: Result rows
        max_col_width: Maximum column width

    Returns:
        Formatted ASCII table string
    """
    if not columns or not rows:
        return "No results found."

    # Calculate column widths
    col_widths = []
    for i, col in enumerate(columns):
        max_width = len(str(col))
        for row in rows[:50]:  # Sample first 50 rows for width
            if i < len(row):
                max_width = max(max_width, len(str(row[i])))
        col_widths.append(min(max_width, max_col_width))

    # Build table
    lines = []

    # Header
    header = " | ".join(
        str(col)[:width].ljust(width)
        for col, width in zip(columns, col_widths)
    )
    lines.append(header)
    lines.append("-" * len(header))

    # Rows
    for row in rows:
        row_str = " | ".join(
            truncate_text(str(val), width).ljust(width)
            for val, width in zip(row, col_widths)
        )
        lines.append(row_str)

    return "\n".join(lines)


def sanitize_identifier(name: str) -> str:
    """
    Sanitize a SQL identifier (table or column name).

    Args:
        name: Raw identifier name

    Returns:
        Sanitized identifier safe for SQL
    """
    # Remove any non-alphanumeric characters except underscore
    sanitized = re.sub(r"[^\w]", "_", name)
    # Ensure it doesn't start with a number
    if sanitized and sanitized[0].isdigit():
        sanitized = "_" + sanitized
    return sanitized.lower()


def parse_natural_date(text: str) -> Optional[str]:
    """
    Parse natural language date references to SQL date expressions.

    Args:
        text: Natural language text containing date references

    Returns:
        SQL date expression or None
    """
    text_lower = text.lower()

    # Common date patterns
    patterns = {
        r"last\s+month": "date('now', '-1 month')",
        r"this\s+month": "date('now', 'start of month')",
        r"last\s+week": "date('now', '-7 days')",
        r"this\s+week": "date('now', 'weekday 0', '-7 days')",
        r"yesterday": "date('now', '-1 day')",
        r"today": "date('now')",
        r"last\s+year": "date('now', '-1 year')",
        r"this\s+year": "date('now', 'start of year')",
        r"last\s+(\d+)\s+days?": lambda m: f"date('now', '-{m.group(1)} days')",
    }

    for pattern, replacement in patterns.items():
        if re.search(pattern, text_lower):
            if callable(replacement):
                match = re.search(pattern, text_lower)
                if match:
                    return replacement(match)
            return replacement

    return None
