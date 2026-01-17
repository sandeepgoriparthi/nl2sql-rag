"""Pytest configuration and fixtures."""

import pytest
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture(scope="session")
def test_db_path(tmp_path_factory):
    """Create a temporary database path."""
    return tmp_path_factory.mktemp("data") / "test.db"


@pytest.fixture
def sample_schema_context():
    """Sample schema context for testing."""
    return """
    Table: customers
      Description: Customer information
      Columns:
        - customer_id (INTEGER) PRIMARY KEY
        - first_name (VARCHAR)
        - last_name (VARCHAR)
        - email (VARCHAR) UNIQUE
        - created_at (DATETIME)

    Table: orders
      Description: Customer orders
      Columns:
        - order_id (INTEGER) PRIMARY KEY
        - customer_id (INTEGER) REFERENCES customers.customer_id
        - order_date (DATETIME)
        - status (VARCHAR)
        - total_amount (DECIMAL)

    Table: products
      Description: Product catalog
      Columns:
        - product_id (INTEGER) PRIMARY KEY
        - name (VARCHAR)
        - category (VARCHAR)
        - unit_price (DECIMAL)
    """


@pytest.fixture
def sample_business_terms():
    """Sample business terms for testing."""
    return [
        {
            "term": "revenue",
            "sql": "SUM(quantity * unit_price)",
            "tables": ["order_items"],
        },
        {
            "term": "active customers",
            "sql": "customers with orders in last 90 days",
            "tables": ["customers", "orders"],
        },
    ]
