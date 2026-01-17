"""Response guardrails and confidence scoring."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from src.database.executor import QueryResult
from src.retrieval.context_retriever import RetrievedContext
from src.validation.sql_validator import ValidationResult
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


class ConfidenceLevel(Enum):
    """Confidence level categories."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    VERY_LOW = "very_low"


@dataclass
class ConfidenceScore:
    """Detailed confidence scoring for a response."""

    overall: float  # 0.0 to 1.0
    level: ConfidenceLevel
    factors: Dict[str, float] = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)

    @classmethod
    def from_score(cls, score: float) -> "ConfidenceScore":
        """Create ConfidenceScore from a numeric score."""
        if score >= 0.8:
            level = ConfidenceLevel.HIGH
        elif score >= 0.6:
            level = ConfidenceLevel.MEDIUM
        elif score >= 0.4:
            level = ConfidenceLevel.LOW
        else:
            level = ConfidenceLevel.VERY_LOW

        return cls(overall=score, level=level)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "overall": self.overall,
            "level": self.level.value,
            "factors": self.factors,
            "reasons": self.reasons,
        }


@dataclass
class GuardrailResult:
    """Result of guardrail checks."""

    passed: bool
    confidence: ConfidenceScore
    warnings: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    should_show_sql: bool = True
    should_request_clarification: bool = False
    clarification_questions: List[str] = field(default_factory=list)


class Guardrails:
    """Implements response guardrails and quality checks."""

    def __init__(
        self,
        min_confidence: float = 0.4,
        require_table_match: bool = True,
    ):
        """
        Initialize guardrails.

        Args:
            min_confidence: Minimum confidence threshold
            require_table_match: Require at least one table match
        """
        self.min_confidence = min_confidence
        self.require_table_match = require_table_match

    def check(
        self,
        question: str,
        context: RetrievedContext,
        validation: ValidationResult,
        result: Optional[QueryResult] = None,
    ) -> GuardrailResult:
        """
        Run guardrail checks on a query pipeline result.

        Args:
            question: Original user question
            context: Retrieved context
            validation: SQL validation result
            result: Optional query execution result

        Returns:
            GuardrailResult object
        """
        warnings = []
        suggestions = []
        factors = {}

        # Calculate confidence from context
        context_confidence = context.confidence_score
        factors["context_relevance"] = context_confidence

        # Check table matching
        if self.require_table_match and not context.relevant_tables:
            warnings.append("No relevant tables found for your question")
            factors["table_match"] = 0.0
        else:
            factors["table_match"] = min(len(context.relevant_tables) / 3, 1.0)

        # Check SQL validation
        if validation.is_valid:
            factors["sql_validity"] = 1.0
        else:
            factors["sql_validity"] = 0.0
            for error in validation.errors:
                warnings.append(f"SQL issue: {error}")

        # Add validation warnings
        for warning in validation.warnings:
            warnings.append(warning)

        # Check query result if available
        if result:
            if result.success:
                factors["execution_success"] = 1.0

                # Check for reasonable result size
                if result.row_count == 0:
                    factors["result_plausibility"] = 0.5
                    suggestions.append("The query returned no results. Try broadening your criteria.")
                elif result.row_count > 1000:
                    factors["result_plausibility"] = 0.7
                    warnings.append("Query returned many results - consider adding filters")
                else:
                    factors["result_plausibility"] = 1.0

                # Check execution time
                if result.execution_time_ms > 5000:
                    warnings.append(f"Query took {result.execution_time_ms:.0f}ms to execute")
                    factors["performance"] = 0.5
                else:
                    factors["performance"] = 1.0

            else:
                factors["execution_success"] = 0.0
                factors["result_plausibility"] = 0.0
                warnings.append(f"Query execution failed: {result.error_message}")

        # Calculate overall confidence
        if factors:
            # Weighted average
            weights = {
                "context_relevance": 0.25,
                "table_match": 0.20,
                "sql_validity": 0.25,
                "execution_success": 0.15,
                "result_plausibility": 0.10,
                "performance": 0.05,
            }

            weighted_sum = 0.0
            total_weight = 0.0
            for factor, score in factors.items():
                weight = weights.get(factor, 0.1)
                weighted_sum += score * weight
                total_weight += weight

            overall = weighted_sum / total_weight if total_weight > 0 else 0.5
        else:
            overall = context_confidence

        # Create confidence score
        confidence = ConfidenceScore.from_score(overall)
        confidence.factors = factors

        # Add reasons based on factors
        if factors.get("context_relevance", 0) < 0.5:
            confidence.reasons.append("Low relevance match between question and database schema")
        if factors.get("sql_validity", 0) < 1.0:
            confidence.reasons.append("SQL query has validation issues")
        if factors.get("result_plausibility", 1.0) < 0.7:
            confidence.reasons.append("Query results may not fully answer the question")

        # Determine if clarification needed
        should_clarify = False
        clarification_questions = []

        if confidence.level == ConfidenceLevel.VERY_LOW:
            should_clarify = True
            clarification_questions.append(
                "Could you rephrase your question or provide more specific details?"
            )

        if not context.relevant_tables:
            should_clarify = True
            clarification_questions.append(
                "I couldn't identify which data you're asking about. "
                "Could you mention specific entities like orders, customers, or products?"
            )

        # Build result
        passed = (
            confidence.overall >= self.min_confidence
            and validation.is_valid
            and (result is None or result.success)
        )

        return GuardrailResult(
            passed=passed,
            confidence=confidence,
            warnings=warnings,
            suggestions=suggestions,
            should_show_sql=confidence.level in (ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM),
            should_request_clarification=should_clarify,
            clarification_questions=clarification_questions,
        )

    def format_confidence_indicator(self, confidence: ConfidenceScore) -> str:
        """Format confidence as a user-friendly indicator."""
        level_icons = {
            ConfidenceLevel.HIGH: "🟢",
            ConfidenceLevel.MEDIUM: "🟡",
            ConfidenceLevel.LOW: "🟠",
            ConfidenceLevel.VERY_LOW: "🔴",
        }

        level_text = {
            ConfidenceLevel.HIGH: "High confidence",
            ConfidenceLevel.MEDIUM: "Medium confidence",
            ConfidenceLevel.LOW: "Low confidence",
            ConfidenceLevel.VERY_LOW: "Very low confidence",
        }

        icon = level_icons.get(confidence.level, "⚪")
        text = level_text.get(confidence.level, "Unknown")

        return f"{icon} {text} ({confidence.overall:.0%})"

    def should_proceed(self, guardrail_result: GuardrailResult) -> bool:
        """Determine if pipeline should proceed based on guardrail results."""
        # Always proceed if passed
        if guardrail_result.passed:
            return True

        # Proceed with warnings for medium confidence
        if guardrail_result.confidence.level in (
            ConfidenceLevel.MEDIUM,
            ConfidenceLevel.LOW,
        ):
            return True

        # Don't proceed for very low confidence
        return False


class QueryAnalyzer:
    """Analyzes user queries for intent and complexity."""

    def __init__(self):
        """Initialize query analyzer."""
        # Keywords indicating different query types
        self.aggregation_keywords = {
            "count", "total", "sum", "average", "avg", "max", "min",
            "how many", "how much", "number of",
        }
        self.comparison_keywords = {
            "compare", "versus", "vs", "difference", "between",
            "more than", "less than", "greater", "smaller",
        }
        self.time_keywords = {
            "today", "yesterday", "last week", "last month", "this year",
            "last year", "recent", "latest", "oldest", "newest",
        }
        self.ranking_keywords = {
            "top", "bottom", "best", "worst", "highest", "lowest",
            "most", "least", "rank", "ranking",
        }

    def analyze(self, query: str) -> Dict[str, Any]:
        """
        Analyze a user query.

        Args:
            query: User's natural language query

        Returns:
            Analysis results dictionary
        """
        query_lower = query.lower()

        analysis = {
            "is_aggregation": any(kw in query_lower for kw in self.aggregation_keywords),
            "is_comparison": any(kw in query_lower for kw in self.comparison_keywords),
            "has_time_filter": any(kw in query_lower for kw in self.time_keywords),
            "is_ranking": any(kw in query_lower for kw in self.ranking_keywords),
            "is_question": query.strip().endswith("?"),
            "word_count": len(query.split()),
            "complexity": "simple",
        }

        # Determine complexity
        complexity_score = sum([
            analysis["is_aggregation"],
            analysis["is_comparison"],
            analysis["has_time_filter"],
            analysis["is_ranking"],
            analysis["word_count"] > 15,
        ])

        if complexity_score >= 3:
            analysis["complexity"] = "complex"
        elif complexity_score >= 2:
            analysis["complexity"] = "moderate"
        else:
            analysis["complexity"] = "simple"

        return analysis
