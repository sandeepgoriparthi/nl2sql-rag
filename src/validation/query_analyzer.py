"""Query analysis for intent detection and complexity estimation."""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from src.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class QueryIntent:
    """Analyzed intent of a user query."""

    query_type: str  # aggregation, lookup, comparison, list, etc.
    entities: List[str]  # Detected entity references
    time_reference: Optional[str]  # Detected time period
    filters: List[str]  # Detected filter conditions
    aggregations: List[str]  # Detected aggregation functions
    complexity: str  # simple, moderate, complex
    needs_clarification: bool
    clarification_questions: List[str] = field(default_factory=list)
    confidence: float = 0.8

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "query_type": self.query_type,
            "entities": self.entities,
            "time_reference": self.time_reference,
            "filters": self.filters,
            "aggregations": self.aggregations,
            "complexity": self.complexity,
            "needs_clarification": self.needs_clarification,
            "clarification_questions": self.clarification_questions,
            "confidence": self.confidence,
        }


class QueryAnalyzer:
    """Analyzes natural language queries for intent and structure."""

    def __init__(self):
        """Initialize query analyzer with pattern definitions."""
        # Query type patterns
        self.type_patterns = {
            "count": [r"\bhow many\b", r"\bcount\b", r"\bnumber of\b", r"\btotal\b"],
            "sum": [r"\btotal\b", r"\bsum\b", r"\bhow much\b"],
            "average": [r"\baverage\b", r"\bavg\b", r"\bmean\b"],
            "max": [r"\bmaximum\b", r"\bmax\b", r"\bhighest\b", r"\btop\b"],
            "min": [r"\bminimum\b", r"\bmin\b", r"\blowest\b", r"\bbottom\b"],
            "list": [r"\bshow\b", r"\blist\b", r"\bdisplay\b", r"\bget\b"],
            "comparison": [r"\bcompare\b", r"\bversus\b", r"\bvs\b", r"\bdifference\b"],
        }

        # Entity patterns (logistics domain)
        self.entity_patterns = {
            "orders": [r"\border[s]?\b", r"\bpurchase[s]?\b"],
            "customers": [r"\bcustomer[s]?\b", r"\bclient[s]?\b", r"\bbuyer[s]?\b"],
            "products": [r"\bproduct[s]?\b", r"\bitem[s]?\b", r"\bsku\b"],
            "inventory": [r"\binventory\b", r"\bstock\b"],
            "shipments": [r"\bshipment[s]?\b", r"\bdelivery\b", r"\bdeliveries\b"],
            "warehouses": [r"\bwarehouse[s]?\b", r"\bstorage\b", r"\bdepot[s]?\b"],
            "carriers": [r"\bcarrier[s]?\b", r"\bshipper[s]?\b"],
            "suppliers": [r"\bsupplier[s]?\b", r"\bvendor[s]?\b"],
        }

        # Time patterns
        self.time_patterns = {
            "today": r"\btoday\b",
            "yesterday": r"\byesterday\b",
            "this_week": r"\bthis week\b",
            "last_week": r"\blast week\b",
            "this_month": r"\bthis month\b",
            "last_month": r"\blast month\b",
            "this_year": r"\bthis year\b",
            "last_year": r"\blast year\b",
            "last_n_days": r"\blast (\d+) days?\b",
            "specific_date": r"\b(\d{4}-\d{2}-\d{2})\b",
        }

        # Filter patterns
        self.filter_keywords = [
            r"\bwhere\b", r"\bwith\b", r"\bfor\b", r"\bin\b",
            r"\bgreater than\b", r"\bless than\b", r"\bmore than\b",
            r"\babove\b", r"\bbelow\b", r"\bbetween\b",
        ]

    def analyze(self, query: str) -> QueryIntent:
        """
        Analyze a user query to determine intent.

        Args:
            query: Natural language query

        Returns:
            QueryIntent object with analysis results
        """
        query_lower = query.lower()

        # Detect query type
        query_type = self._detect_query_type(query_lower)

        # Detect entities
        entities = self._detect_entities(query_lower)

        # Detect time reference
        time_reference = self._detect_time_reference(query_lower)

        # Detect filters
        filters = self._detect_filters(query_lower)

        # Detect aggregations
        aggregations = self._detect_aggregations(query_lower)

        # Determine complexity
        complexity = self._assess_complexity(
            query_type, entities, time_reference, filters, aggregations
        )

        # Check if clarification needed
        needs_clarification, questions = self._check_clarification_needed(
            query_lower, entities, query_type
        )

        # Calculate confidence
        confidence = self._calculate_confidence(entities, query_type)

        return QueryIntent(
            query_type=query_type,
            entities=entities,
            time_reference=time_reference,
            filters=filters,
            aggregations=aggregations,
            complexity=complexity,
            needs_clarification=needs_clarification,
            clarification_questions=questions,
            confidence=confidence,
        )

    def _detect_query_type(self, query: str) -> str:
        """Detect the type of query."""
        for query_type, patterns in self.type_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query, re.IGNORECASE):
                    return query_type
        return "lookup"

    def _detect_entities(self, query: str) -> List[str]:
        """Detect entity references in the query."""
        entities = []
        for entity, patterns in self.entity_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query, re.IGNORECASE):
                    entities.append(entity)
                    break
        return list(set(entities))

    def _detect_time_reference(self, query: str) -> Optional[str]:
        """Detect time references in the query."""
        for time_ref, pattern in self.time_patterns.items():
            match = re.search(pattern, query, re.IGNORECASE)
            if match:
                if time_ref == "last_n_days":
                    return f"last_{match.group(1)}_days"
                return time_ref
        return None

    def _detect_filters(self, query: str) -> List[str]:
        """Detect filter conditions in the query."""
        filters = []
        for pattern in self.filter_keywords:
            if re.search(pattern, query, re.IGNORECASE):
                # Extract the filter context
                match = re.search(f"{pattern}\\s+(\\w+)", query, re.IGNORECASE)
                if match:
                    filters.append(match.group(0))
        return filters

    def _detect_aggregations(self, query: str) -> List[str]:
        """Detect aggregation operations."""
        aggregations = []
        agg_patterns = {
            "COUNT": [r"\bcount\b", r"\bhow many\b", r"\bnumber of\b"],
            "SUM": [r"\bsum\b", r"\btotal\b"],
            "AVG": [r"\baverage\b", r"\bavg\b", r"\bmean\b"],
            "MAX": [r"\bmax\b", r"\bhighest\b", r"\btop\b"],
            "MIN": [r"\bmin\b", r"\blowest\b", r"\bbottom\b"],
        }

        for agg_func, patterns in agg_patterns.items():
            for pattern in patterns:
                if re.search(pattern, query, re.IGNORECASE):
                    aggregations.append(agg_func)
                    break

        return list(set(aggregations))

    def _assess_complexity(
        self,
        query_type: str,
        entities: List[str],
        time_reference: Optional[str],
        filters: List[str],
        aggregations: List[str],
    ) -> str:
        """Assess query complexity."""
        score = 0

        # Multiple entities suggest joins
        score += len(entities)

        # Time filters add complexity
        if time_reference:
            score += 1

        # Multiple filters
        score += len(filters)

        # Multiple aggregations
        score += len(aggregations)

        # Comparison queries are complex
        if query_type == "comparison":
            score += 2

        if score <= 2:
            return "simple"
        elif score <= 4:
            return "moderate"
        else:
            return "complex"

    def _check_clarification_needed(
        self,
        query: str,
        entities: List[str],
        query_type: str,
    ) -> tuple[bool, List[str]]:
        """Check if clarification is needed."""
        questions = []

        # No entities detected
        if not entities:
            questions.append(
                "Could you specify what data you're looking for? "
                "(e.g., orders, customers, products)"
            )

        # Ambiguous terms
        if "everything" in query or "all" in query:
            if len(entities) > 1 or not entities:
                questions.append(
                    "Could you be more specific about what you'd like to see?"
                )

        # Vague comparison
        if query_type == "comparison" and len(entities) < 2:
            questions.append("What would you like to compare?")

        return len(questions) > 0, questions

    def _calculate_confidence(
        self,
        entities: List[str],
        query_type: str,
    ) -> float:
        """Calculate confidence in the analysis."""
        confidence = 0.5

        # Entity detection boosts confidence
        if entities:
            confidence += 0.2 * min(len(entities), 2)

        # Known query type boosts confidence
        if query_type != "lookup":
            confidence += 0.1

        return min(confidence, 1.0)
