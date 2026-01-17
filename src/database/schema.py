"""Schema introspection for database metadata extraction."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from src.config import get_settings
from src.database.connection import get_db_connection
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class ColumnInfo:
    """Information about a database column."""

    name: str
    data_type: str
    nullable: bool
    primary_key: bool
    foreign_key: Optional[str] = None
    description: Optional[str] = None
    sample_values: List[Any] = field(default_factory=list)

    def to_description(self) -> str:
        """Generate a human-readable description of the column."""
        parts = [f"{self.name} ({self.data_type})"]

        if self.primary_key:
            parts.append("PRIMARY KEY")
        if self.foreign_key:
            parts.append(f"REFERENCES {self.foreign_key}")
        if not self.nullable:
            parts.append("NOT NULL")
        if self.description:
            parts.append(f"- {self.description}")
        if self.sample_values:
            samples = ", ".join(str(v) for v in self.sample_values[:3])
            parts.append(f"(e.g., {samples})")

        return " ".join(parts)


@dataclass
class TableInfo:
    """Information about a database table."""

    name: str
    columns: List[ColumnInfo]
    row_count: int = 0
    description: Optional[str] = None
    primary_keys: List[str] = field(default_factory=list)
    foreign_keys: List[Dict[str, str]] = field(default_factory=list)

    def to_schema_string(self) -> str:
        """Generate a schema representation for the table."""
        lines = [f"Table: {self.name}"]

        if self.description:
            lines.append(f"Description: {self.description}")

        lines.append(f"Row count: ~{self.row_count}")
        lines.append("Columns:")

        for col in self.columns:
            lines.append(f"  - {col.to_description()}")

        if self.foreign_keys:
            lines.append("Foreign Keys:")
            for fk in self.foreign_keys:
                lines.append(
                    f"  - {fk['column']} -> {fk['referred_table']}.{fk['referred_column']}"
                )

        return "\n".join(lines)


@dataclass
class DatabaseSchema:
    """Complete database schema information."""

    tables: Dict[str, TableInfo]
    relationships: List[Dict[str, str]]

    def get_table(self, name: str) -> Optional[TableInfo]:
        """Get table info by name."""
        return self.tables.get(name.lower())

    def get_related_tables(self, table_name: str) -> List[str]:
        """Get tables related to the given table via foreign keys."""
        related = set()
        table_lower = table_name.lower()

        for rel in self.relationships:
            if rel["from_table"].lower() == table_lower:
                related.add(rel["to_table"])
            elif rel["to_table"].lower() == table_lower:
                related.add(rel["from_table"])

        return list(related)

    def to_full_schema_string(self) -> str:
        """Generate complete schema documentation."""
        lines = ["DATABASE SCHEMA", "=" * 50, ""]

        for table in self.tables.values():
            lines.append(table.to_schema_string())
            lines.append("")

        if self.relationships:
            lines.append("RELATIONSHIPS")
            lines.append("-" * 30)
            for rel in self.relationships:
                lines.append(
                    f"{rel['from_table']}.{rel['from_column']} -> "
                    f"{rel['to_table']}.{rel['to_column']}"
                )

        return "\n".join(lines)


# Table descriptions for the logistics domain
TABLE_DESCRIPTIONS = {
    "customers": "Customer information including contact details and addresses",
    "warehouses": "Warehouse locations with capacity and address information",
    "products": "Product catalog with SKU, name, category, and pricing",
    "inventory": "Current stock levels per product per warehouse",
    "orders": "Customer orders with status and delivery information",
    "order_items": "Individual line items within orders",
    "shipments": "Shipment tracking with carrier and delivery status",
    "carriers": "Shipping carrier information and service types",
    "suppliers": "Product supplier information and contact details",
}

# Column descriptions for key columns
COLUMN_DESCRIPTIONS = {
    "customers": {
        "customer_id": "Unique customer identifier",
        "email": "Customer email address",
        "created_at": "Account creation date",
    },
    "orders": {
        "order_id": "Unique order identifier",
        "status": "Order status (pending, processing, shipped, delivered, cancelled)",
        "total_amount": "Total order value including tax and shipping",
        "order_date": "Date when order was placed",
    },
    "products": {
        "sku": "Stock Keeping Unit - unique product code",
        "unit_price": "Current selling price per unit",
        "category": "Product category for classification",
    },
    "inventory": {
        "quantity": "Current stock quantity available",
        "reorder_level": "Minimum quantity before reorder is triggered",
    },
    "shipments": {
        "status": "Shipment status (pending, in_transit, delivered, returned)",
        "tracking_number": "Carrier tracking number",
        "estimated_delivery": "Expected delivery date",
        "actual_delivery": "Actual delivery date (if delivered)",
    },
}


class SchemaIntrospector:
    """Introspects database schema and extracts metadata."""

    def __init__(self, engine: Optional[Engine] = None):
        """
        Initialize schema introspector.

        Args:
            engine: SQLAlchemy engine (defaults to global connection)
        """
        if engine is None:
            db = get_db_connection()
            engine = db.engine
        self.engine = engine
        self._schema_cache: Optional[DatabaseSchema] = None

    def get_schema(self, refresh: bool = False) -> DatabaseSchema:
        """
        Get the complete database schema.

        Args:
            refresh: Force refresh of cached schema

        Returns:
            DatabaseSchema object
        """
        if self._schema_cache is not None and not refresh:
            return self._schema_cache

        logger.info("introspecting_database_schema")

        inspector = inspect(self.engine)
        settings = get_settings()
        allowed_tables = set(settings.allowed_tables_list)

        tables = {}
        relationships = []

        for table_name in inspector.get_table_names():
            # Filter to allowed tables
            if allowed_tables and table_name.lower() not in allowed_tables:
                continue

            table_info = self._introspect_table(inspector, table_name)
            tables[table_name.lower()] = table_info

            # Collect relationships
            for fk in table_info.foreign_keys:
                relationships.append({
                    "from_table": table_name,
                    "from_column": fk["column"],
                    "to_table": fk["referred_table"],
                    "to_column": fk["referred_column"],
                })

        self._schema_cache = DatabaseSchema(tables=tables, relationships=relationships)
        logger.info("schema_introspection_complete", table_count=len(tables))

        return self._schema_cache

    def _introspect_table(self, inspector, table_name: str) -> TableInfo:
        """Introspect a single table."""
        # Get columns
        columns = []
        pk_columns = set(inspector.get_pk_constraint(table_name).get("constrained_columns", []))

        # Get foreign keys
        fk_map = {}
        for fk in inspector.get_foreign_keys(table_name):
            for i, col in enumerate(fk["constrained_columns"]):
                fk_map[col] = {
                    "referred_table": fk["referred_table"],
                    "referred_column": fk["referred_columns"][i],
                }

        # Process columns
        for col in inspector.get_columns(table_name):
            col_name = col["name"]

            # Get sample values
            sample_values = self._get_sample_values(table_name, col_name)

            # Get description
            description = COLUMN_DESCRIPTIONS.get(table_name.lower(), {}).get(col_name.lower())

            fk_ref = fk_map.get(col_name)
            fk_string = None
            if fk_ref:
                fk_string = f"{fk_ref['referred_table']}.{fk_ref['referred_column']}"

            columns.append(ColumnInfo(
                name=col_name,
                data_type=str(col["type"]),
                nullable=col.get("nullable", True),
                primary_key=col_name in pk_columns,
                foreign_key=fk_string,
                description=description,
                sample_values=sample_values,
            ))

        # Get row count
        row_count = self._get_row_count(table_name)

        # Get foreign keys list
        foreign_keys = []
        for fk in inspector.get_foreign_keys(table_name):
            for i, col in enumerate(fk["constrained_columns"]):
                foreign_keys.append({
                    "column": col,
                    "referred_table": fk["referred_table"],
                    "referred_column": fk["referred_columns"][i],
                })

        return TableInfo(
            name=table_name,
            columns=columns,
            row_count=row_count,
            description=TABLE_DESCRIPTIONS.get(table_name.lower()),
            primary_keys=list(pk_columns),
            foreign_keys=foreign_keys,
        )

    def _get_sample_values(self, table_name: str, column_name: str, limit: int = 5) -> List[Any]:
        """Get sample values for a column."""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(
                    text(f'SELECT DISTINCT "{column_name}" FROM "{table_name}" LIMIT {limit}')
                )
                return [row[0] for row in result if row[0] is not None]
        except Exception as e:
            logger.warning("sample_values_error", table=table_name, column=column_name, error=str(e))
            return []

    def _get_row_count(self, table_name: str) -> int:
        """Get approximate row count for a table."""
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(f'SELECT COUNT(*) FROM "{table_name}"'))
                return result.scalar() or 0
        except Exception as e:
            logger.warning("row_count_error", table=table_name, error=str(e))
            return 0

    def get_table_names(self) -> List[str]:
        """Get list of allowed table names."""
        schema = self.get_schema()
        return list(schema.tables.keys())

    def get_column_names(self, table_name: str) -> List[str]:
        """Get column names for a table."""
        schema = self.get_schema()
        table = schema.get_table(table_name)
        if table:
            return [col.name for col in table.columns]
        return []

    def validate_table_name(self, table_name: str) -> bool:
        """Check if table name is valid and allowed."""
        schema = self.get_schema()
        return table_name.lower() in schema.tables

    def validate_column_name(self, table_name: str, column_name: str) -> bool:
        """Check if column name is valid for a table."""
        columns = self.get_column_names(table_name)
        return column_name.lower() in [c.lower() for c in columns]
