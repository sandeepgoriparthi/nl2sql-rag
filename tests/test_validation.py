"""Tests for SQL validation."""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.validation.sql_validator import SQLValidator, ValidationResult


class TestSQLValidator:
    """Test cases for SQL validation."""

    @pytest.fixture
    def validator(self):
        """Create validator for testing."""
        return SQLValidator(
            allowed_tables={"orders", "customers", "products"},
        )

    def test_valid_select_query(self, validator):
        """Test validation of valid SELECT query."""
        sql = "SELECT * FROM orders WHERE status = 'pending'"
        result = validator.validate(sql)

        assert result.is_valid
        assert len(result.errors) == 0

    def test_invalid_delete_query(self, validator):
        """Test that DELETE queries are rejected."""
        sql = "DELETE FROM orders WHERE id = 1"
        result = validator.validate(sql)

        assert not result.is_valid
        assert any("DELETE" in err.upper() for err in result.errors)

    def test_invalid_drop_query(self, validator):
        """Test that DROP queries are rejected."""
        sql = "DROP TABLE orders"
        result = validator.validate(sql)

        assert not result.is_valid

    def test_invalid_update_query(self, validator):
        """Test that UPDATE queries are rejected."""
        sql = "UPDATE orders SET status = 'cancelled'"
        result = validator.validate(sql)

        assert not result.is_valid

    def test_table_not_allowed(self, validator):
        """Test that non-allowed tables are flagged."""
        sql = "SELECT * FROM secret_data"
        result = validator.validate(sql)

        assert not result.is_valid
        assert any("not in the allowed list" in err for err in result.errors)

    def test_sql_injection_pattern(self, validator):
        """Test detection of SQL injection patterns."""
        sql = "SELECT * FROM orders WHERE id = 1; DROP TABLE orders--"
        result = validator.validate(sql)

        # Should catch multiple statements
        assert not result.is_valid

    def test_multiple_statements_rejected(self, validator):
        """Test that multiple SQL statements are rejected."""
        sql = "SELECT * FROM orders; SELECT * FROM customers"
        result = validator.validate(sql)

        assert not result.is_valid
        assert any("Multiple" in err for err in result.errors)

    def test_extract_tables(self, validator):
        """Test table extraction from SQL."""
        sql = """
        SELECT o.id, c.name
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        """
        result = validator.validate(sql)

        assert "orders" in result.detected_tables
        assert "customers" in result.detected_tables

    def test_warning_no_limit(self, validator):
        """Test warning for queries without LIMIT."""
        sql = "SELECT * FROM orders"
        result = validator.validate(sql)

        assert any("LIMIT" in w for w in result.warnings)

    def test_is_safe_method(self, validator):
        """Test the is_safe convenience method."""
        assert validator.is_safe("SELECT * FROM orders LIMIT 10")
        assert not validator.is_safe("DELETE FROM orders")


class TestValidationResult:
    """Test ValidationResult class."""

    def test_add_error(self):
        """Test adding errors to result."""
        result = ValidationResult(is_valid=True)
        result.add_error("Test error")

        assert not result.is_valid
        assert "Test error" in result.errors

    def test_add_warning(self):
        """Test adding warnings to result."""
        result = ValidationResult(is_valid=True)
        result.add_warning("Test warning")

        assert result.is_valid  # Warnings don't invalidate
        assert "Test warning" in result.warnings
