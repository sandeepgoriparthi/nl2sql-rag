"""Business glossary mapping business terms to SQL expressions."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any

from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class BusinessTerm:
    """A business term with its SQL mapping."""

    term: str
    description: str
    sql_expression: str
    related_tables: List[str]
    category: str
    synonyms: List[str]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "term": self.term,
            "description": self.description,
            "sql_expression": self.sql_expression,
            "related_tables": self.related_tables,
            "category": self.category,
            "synonyms": self.synonyms,
        }


# Predefined business glossary for logistics domain
LOGISTICS_GLOSSARY: List[BusinessTerm] = [
    # Revenue and Financial Terms
    BusinessTerm(
        term="revenue",
        description="Total revenue from order items",
        sql_expression="SUM(oi.quantity * oi.unit_price)",
        related_tables=["order_items", "orders"],
        category="financial",
        synonyms=["sales", "income", "earnings", "total sales"],
    ),
    BusinessTerm(
        term="total order value",
        description="The total amount of an order including tax and shipping",
        sql_expression="orders.total_amount",
        related_tables=["orders"],
        category="financial",
        synonyms=["order total", "order amount", "order value"],
    ),
    BusinessTerm(
        term="average order value",
        description="Average value of orders",
        sql_expression="AVG(orders.total_amount)",
        related_tables=["orders"],
        category="financial",
        synonyms=["AOV", "avg order", "mean order value"],
    ),
    BusinessTerm(
        term="profit margin",
        description="Difference between selling price and cost",
        sql_expression="(p.unit_price - p.cost_price) / p.unit_price * 100",
        related_tables=["products"],
        category="financial",
        synonyms=["margin", "profit percentage"],
    ),

    # Customer Terms
    BusinessTerm(
        term="active customers",
        description="Customers who have placed orders in the last 90 days",
        sql_expression="customers with orders WHERE order_date >= date('now', '-90 days')",
        related_tables=["customers", "orders"],
        category="customer",
        synonyms=["recent customers", "engaged customers"],
    ),
    BusinessTerm(
        term="new customers",
        description="Customers who registered in the last 30 days",
        sql_expression="customers WHERE created_at >= date('now', '-30 days')",
        related_tables=["customers"],
        category="customer",
        synonyms=["recent signups", "new users"],
    ),
    BusinessTerm(
        term="customer count",
        description="Total number of unique customers",
        sql_expression="COUNT(DISTINCT customer_id)",
        related_tables=["customers", "orders"],
        category="customer",
        synonyms=["number of customers", "total customers"],
    ),

    # Order Terms
    BusinessTerm(
        term="pending orders",
        description="Orders that have not yet been processed",
        sql_expression="orders WHERE status = 'pending'",
        related_tables=["orders"],
        category="order",
        synonyms=["unprocessed orders", "waiting orders"],
    ),
    BusinessTerm(
        term="completed orders",
        description="Orders that have been delivered",
        sql_expression="orders WHERE status = 'delivered'",
        related_tables=["orders"],
        category="order",
        synonyms=["delivered orders", "fulfilled orders"],
    ),
    BusinessTerm(
        term="cancelled orders",
        description="Orders that were cancelled",
        sql_expression="orders WHERE status = 'cancelled'",
        related_tables=["orders"],
        category="order",
        synonyms=["canceled orders", "void orders"],
    ),
    BusinessTerm(
        term="order count",
        description="Total number of orders",
        sql_expression="COUNT(*) FROM orders",
        related_tables=["orders"],
        category="order",
        synonyms=["number of orders", "total orders"],
    ),

    # Inventory Terms
    BusinessTerm(
        term="low stock",
        description="Products with quantity below reorder level",
        sql_expression="inventory WHERE quantity <= reorder_level",
        related_tables=["inventory", "products"],
        category="inventory",
        synonyms=["low inventory", "needs reorder", "stock alert"],
    ),
    BusinessTerm(
        term="out of stock",
        description="Products with zero quantity",
        sql_expression="inventory WHERE quantity = 0",
        related_tables=["inventory", "products"],
        category="inventory",
        synonyms=["no stock", "unavailable", "sold out"],
    ),
    BusinessTerm(
        term="total inventory",
        description="Sum of all product quantities across warehouses",
        sql_expression="SUM(inventory.quantity)",
        related_tables=["inventory"],
        category="inventory",
        synonyms=["stock level", "inventory count", "total stock"],
    ),
    BusinessTerm(
        term="inventory value",
        description="Total value of inventory at cost",
        sql_expression="SUM(i.quantity * p.cost_price)",
        related_tables=["inventory", "products"],
        category="inventory",
        synonyms=["stock value", "inventory worth"],
    ),

    # Shipping Terms
    BusinessTerm(
        term="late shipments",
        description="Shipments delivered after estimated delivery date",
        sql_expression="shipments WHERE actual_delivery > estimated_delivery",
        related_tables=["shipments"],
        category="shipping",
        synonyms=["delayed shipments", "overdue deliveries"],
    ),
    BusinessTerm(
        term="in transit",
        description="Shipments currently being delivered",
        sql_expression="shipments WHERE status = 'in_transit'",
        related_tables=["shipments"],
        category="shipping",
        synonyms=["shipping", "en route", "on the way"],
    ),
    BusinessTerm(
        term="delivery rate",
        description="Percentage of orders successfully delivered",
        sql_expression="COUNT(CASE WHEN status = 'delivered' THEN 1 END) * 100.0 / COUNT(*)",
        related_tables=["shipments"],
        category="shipping",
        synonyms=["fulfillment rate", "delivery success rate"],
    ),
    BusinessTerm(
        term="average delivery time",
        description="Average days from shipping to delivery",
        sql_expression="AVG(julianday(actual_delivery) - julianday(shipped_date))",
        related_tables=["shipments"],
        category="shipping",
        synonyms=["delivery duration", "shipping time"],
    ),

    # Product Terms
    BusinessTerm(
        term="top products",
        description="Best selling products by quantity or revenue",
        sql_expression="products ORDER BY total_quantity_sold DESC",
        related_tables=["products", "order_items"],
        category="product",
        synonyms=["best sellers", "popular products", "top selling"],
    ),
    BusinessTerm(
        term="product categories",
        description="Distinct product category groupings",
        sql_expression="DISTINCT category FROM products",
        related_tables=["products"],
        category="product",
        synonyms=["categories", "product types"],
    ),

    # Time-based Terms
    BusinessTerm(
        term="last month",
        description="Previous calendar month",
        sql_expression="WHERE date >= date('now', 'start of month', '-1 month') AND date < date('now', 'start of month')",
        related_tables=[],
        category="time",
        synonyms=["previous month", "prior month"],
    ),
    BusinessTerm(
        term="this month",
        description="Current calendar month",
        sql_expression="WHERE date >= date('now', 'start of month')",
        related_tables=[],
        category="time",
        synonyms=["current month", "mtd"],
    ),
    BusinessTerm(
        term="last year",
        description="Previous calendar year",
        sql_expression="WHERE date >= date('now', 'start of year', '-1 year') AND date < date('now', 'start of year')",
        related_tables=[],
        category="time",
        synonyms=["previous year", "prior year"],
    ),
    BusinessTerm(
        term="year to date",
        description="From start of current year to now",
        sql_expression="WHERE date >= date('now', 'start of year')",
        related_tables=[],
        category="time",
        synonyms=["YTD", "this year"],
    ),

    # Warehouse Terms
    BusinessTerm(
        term="warehouse capacity",
        description="Total storage capacity of warehouses",
        sql_expression="warehouses.capacity",
        related_tables=["warehouses"],
        category="warehouse",
        synonyms=["storage capacity", "warehouse size"],
    ),
    BusinessTerm(
        term="warehouse utilization",
        description="Percentage of warehouse capacity being used",
        sql_expression="SUM(i.quantity) * 100.0 / w.capacity",
        related_tables=["warehouses", "inventory"],
        category="warehouse",
        synonyms=["capacity utilization", "warehouse usage"],
    ),
]


class BusinessGlossary:
    """Manages business term definitions and lookups."""

    def __init__(self, custom_terms: Optional[List[BusinessTerm]] = None):
        """
        Initialize business glossary.

        Args:
            custom_terms: Optional additional terms to include
        """
        self.terms: Dict[str, BusinessTerm] = {}
        self._synonym_map: Dict[str, str] = {}

        # Load default glossary
        for term in LOGISTICS_GLOSSARY:
            self.add_term(term)

        # Add custom terms
        if custom_terms:
            for term in custom_terms:
                self.add_term(term)

        logger.info("business_glossary_initialized", term_count=len(self.terms))

    def add_term(self, term: BusinessTerm) -> None:
        """Add a term to the glossary."""
        term_key = term.term.lower()
        self.terms[term_key] = term

        # Map synonyms
        for synonym in term.synonyms:
            self._synonym_map[synonym.lower()] = term_key

    def get_term(self, term_name: str) -> Optional[BusinessTerm]:
        """
        Get a term by name or synonym.

        Args:
            term_name: Term name or synonym

        Returns:
            BusinessTerm or None
        """
        term_lower = term_name.lower()

        # Direct lookup
        if term_lower in self.terms:
            return self.terms[term_lower]

        # Synonym lookup
        if term_lower in self._synonym_map:
            return self.terms[self._synonym_map[term_lower]]

        return None

    def find_matching_terms(self, query: str) -> List[BusinessTerm]:
        """
        Find terms that match words in the query.

        Args:
            query: User query text

        Returns:
            List of matching BusinessTerm objects
        """
        query_lower = query.lower()
        matches = []
        seen_terms = set()

        # Check for term matches
        for term_key, term in self.terms.items():
            if term_key in query_lower and term_key not in seen_terms:
                matches.append(term)
                seen_terms.add(term_key)
                continue

            # Check synonyms
            for synonym in term.synonyms:
                if synonym.lower() in query_lower and term_key not in seen_terms:
                    matches.append(term)
                    seen_terms.add(term_key)
                    break

        logger.debug("glossary_matches_found", query=query[:50], count=len(matches))
        return matches

    def get_terms_for_tables(self, table_names: List[str]) -> List[BusinessTerm]:
        """
        Get terms related to specific tables.

        Args:
            table_names: List of table names

        Returns:
            List of related BusinessTerm objects
        """
        table_set = set(t.lower() for t in table_names)
        matches = []

        for term in self.terms.values():
            term_tables = set(t.lower() for t in term.related_tables)
            if term_tables & table_set:
                matches.append(term)

        return matches

    def get_terms_by_category(self, category: str) -> List[BusinessTerm]:
        """
        Get all terms in a category.

        Args:
            category: Category name

        Returns:
            List of BusinessTerm objects
        """
        return [t for t in self.terms.values() if t.category == category]

    def format_matching_terms(self, terms: List[BusinessTerm]) -> str:
        """
        Format matching terms for prompt injection.

        Args:
            terms: List of matching terms

        Returns:
            Formatted string for prompt
        """
        if not terms:
            return ""

        lines = ["BUSINESS DEFINITIONS:"]
        for term in terms:
            lines.append(f"- {term.term}: {term.description}")
            lines.append(f"  SQL hint: {term.sql_expression}")

        return "\n".join(lines)

    def get_all_terms(self) -> List[BusinessTerm]:
        """Get all terms in the glossary."""
        return list(self.terms.values())

    def to_embedding_documents(self) -> List[Dict[str, Any]]:
        """
        Convert glossary terms to documents for embedding.

        Returns:
            List of document dictionaries
        """
        documents = []
        for term in self.terms.values():
            doc = {
                "id": f"glossary_{term.term.replace(' ', '_')}",
                "content": f"{term.term}: {term.description}. {term.sql_expression}",
                "metadata": {
                    "term": term.term,
                    "category": term.category,
                    "related_tables": ",".join(term.related_tables),
                    "doc_type": "glossary",
                },
            }
            documents.append(doc)
        return documents
