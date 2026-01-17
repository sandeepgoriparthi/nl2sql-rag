"""Main pipeline orchestration for NL2SQL processing."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Optional

from src.config import get_settings
from src.database.executor import QueryExecutor, QueryResult
from src.retrieval.context_retriever import ContextRetriever, RetrievedContext
from src.generation.sql_generator import SQLGenerator
from src.generation.response_generator import ResponseGenerator
from src.validation.sql_validator import SQLValidator, ValidationResult
from src.validation.guardrails import Guardrails, GuardrailResult, ConfidenceScore
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


class ResponseType(Enum):
    """Type of pipeline response."""

    SUCCESS = "success"
    ERROR = "error"
    CLARIFICATION = "clarification"
    NO_RESULTS = "no_results"
    LOW_CONFIDENCE = "low_confidence"


@dataclass
class PipelineResponse:
    """Response from the NL2SQL pipeline."""

    response_type: ResponseType
    answer: str
    sql_query: Optional[str] = None
    query_result: Optional[QueryResult] = None
    confidence: Optional[ConfidenceScore] = None
    context: Optional[RetrievedContext] = None
    validation: Optional[ValidationResult] = None
    guardrail_result: Optional[GuardrailResult] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "response_type": self.response_type.value,
            "answer": self.answer,
            "sql_query": self.sql_query,
            "query_result": self.query_result.to_dict() if self.query_result else None,
            "confidence": self.confidence.to_dict() if self.confidence else None,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat(),
        }


class NL2SQLPipeline:
    """Orchestrates the complete NL2SQL processing pipeline."""

    def __init__(
        self,
        context_retriever: Optional[ContextRetriever] = None,
        sql_generator: Optional[SQLGenerator] = None,
        response_generator: Optional[ResponseGenerator] = None,
        sql_validator: Optional[SQLValidator] = None,
        query_executor: Optional[QueryExecutor] = None,
        guardrails: Optional[Guardrails] = None,
    ):
        """
        Initialize the pipeline.

        Args:
            context_retriever: Context retrieval component
            sql_generator: SQL generation component
            response_generator: Response generation component
            sql_validator: SQL validation component
            query_executor: Query execution component
            guardrails: Guardrails component
        """
        self.context_retriever = context_retriever or ContextRetriever()
        self.sql_generator = sql_generator or SQLGenerator()
        self.response_generator = response_generator or ResponseGenerator()
        self.sql_validator = sql_validator or SQLValidator()
        self.query_executor = query_executor or QueryExecutor()
        self.guardrails = guardrails or Guardrails()

        self._query_history: List[Dict[str, Any]] = []

    def process_query(self, question: str) -> PipelineResponse:
        """
        Process a natural language query through the full pipeline.

        Args:
            question: User's natural language question

        Returns:
            PipelineResponse object
        """
        logger.info("pipeline_started", question=question[:100])
        start_time = datetime.now()

        try:
            # Step 1: Retrieve context
            context = self.context_retriever.get_context(question)
            logger.info(
                "context_retrieved",
                tables=len(context.relevant_tables),
                confidence=context.confidence_score,
            )

            # Check if context is sufficient
            if not context.relevant_tables and context.confidence_score < 0.3:
                return self._create_low_confidence_response(question, context)

            # Step 2: Generate SQL
            sql_query = self.sql_generator.generate(question, context)
            logger.info("sql_generated", sql_length=len(sql_query))

            # Step 3: Validate SQL
            validation = self.sql_validator.validate(sql_query)
            logger.info("sql_validated", is_valid=validation.is_valid)

            if not validation.is_valid:
                return self._create_validation_error_response(
                    question, sql_query, validation, context
                )

            # Step 4: Execute query
            query_result = self.query_executor.execute(sql_query)
            logger.info(
                "query_executed",
                success=query_result.success,
                row_count=query_result.row_count,
            )

            # Step 5: Run guardrails
            guardrail_result = self.guardrails.check(
                question, context, validation, query_result
            )

            # Step 6: Generate response
            if query_result.success:
                if query_result.row_count == 0:
                    answer = self.response_generator.generate(
                        question, sql_query, query_result, context
                    )
                    response = PipelineResponse(
                        response_type=ResponseType.NO_RESULTS,
                        answer=answer,
                        sql_query=sql_query,
                        query_result=query_result,
                        confidence=guardrail_result.confidence,
                        context=context,
                        validation=validation,
                        guardrail_result=guardrail_result,
                    )
                else:
                    answer = self.response_generator.generate(
                        question, sql_query, query_result, context,
                        include_insights=guardrail_result.confidence.level.value == "high",
                    )
                    response = PipelineResponse(
                        response_type=ResponseType.SUCCESS,
                        answer=answer,
                        sql_query=sql_query,
                        query_result=query_result,
                        confidence=guardrail_result.confidence,
                        context=context,
                        validation=validation,
                        guardrail_result=guardrail_result,
                    )
            else:
                return self._create_execution_error_response(
                    question, sql_query, query_result, context, validation
                )

            # Add metadata
            processing_time = (datetime.now() - start_time).total_seconds() * 1000
            response.metadata["processing_time_ms"] = processing_time
            response.metadata["tables_used"] = context.relevant_tables

            # Log to history
            self._log_query(question, response)

            logger.info(
                "pipeline_completed",
                response_type=response.response_type.value,
                processing_time_ms=processing_time,
            )

            return response

        except Exception as e:
            logger.error("pipeline_error", error=str(e))
            return PipelineResponse(
                response_type=ResponseType.ERROR,
                answer=f"I encountered an error processing your question: {str(e)}",
                metadata={"error": str(e)},
            )

    async def process_query_async(self, question: str) -> PipelineResponse:
        """Process query asynchronously."""
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, lambda: self.process_query(question)
        )

    async def process_query_stream(
        self,
        question: str,
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Process query with streaming updates.

        Yields status updates and final response.
        """
        yield {"status": "retrieving_context", "message": "Finding relevant data..."}

        # Retrieve context
        context = self.context_retriever.get_context(question)
        yield {
            "status": "context_retrieved",
            "tables": context.relevant_tables,
            "confidence": context.confidence_score,
        }

        if not context.relevant_tables and context.confidence_score < 0.3:
            yield {
                "status": "complete",
                "response": self._create_low_confidence_response(question, context),
            }
            return

        yield {"status": "generating_sql", "message": "Generating SQL query..."}

        # Generate SQL
        sql_query = self.sql_generator.generate(question, context)
        yield {"status": "sql_generated", "sql": sql_query}

        # Validate
        validation = self.sql_validator.validate(sql_query)
        if not validation.is_valid:
            yield {
                "status": "complete",
                "response": self._create_validation_error_response(
                    question, sql_query, validation, context
                ),
            }
            return

        yield {"status": "executing_query", "message": "Running query..."}

        # Execute
        query_result = self.query_executor.execute(sql_query)
        yield {
            "status": "query_executed",
            "success": query_result.success,
            "row_count": query_result.row_count,
        }

        yield {"status": "generating_response", "message": "Preparing answer..."}

        # Generate response
        if query_result.success:
            answer = self.response_generator.generate(
                question, sql_query, query_result, context
            )
            guardrail_result = self.guardrails.check(
                question, context, validation, query_result
            )

            response = PipelineResponse(
                response_type=ResponseType.SUCCESS if query_result.row_count > 0 else ResponseType.NO_RESULTS,
                answer=answer,
                sql_query=sql_query,
                query_result=query_result,
                confidence=guardrail_result.confidence,
                context=context,
                validation=validation,
                guardrail_result=guardrail_result,
            )
        else:
            response = self._create_execution_error_response(
                question, sql_query, query_result, context, validation
            )

        yield {"status": "complete", "response": response}

    def _create_low_confidence_response(
        self,
        question: str,
        context: RetrievedContext,
    ) -> PipelineResponse:
        """Create response for low confidence context."""
        answer = self.response_generator.generate_no_context_response(question)
        return PipelineResponse(
            response_type=ResponseType.LOW_CONFIDENCE,
            answer=answer,
            confidence=ConfidenceScore.from_score(context.confidence_score),
            context=context,
        )

    def _create_validation_error_response(
        self,
        question: str,
        sql_query: str,
        validation: ValidationResult,
        context: RetrievedContext,
    ) -> PipelineResponse:
        """Create response for SQL validation errors."""
        error_msg = "; ".join(validation.errors)
        answer = (
            f"I generated a SQL query but it didn't pass validation: {error_msg}\n\n"
            f"Could you try rephrasing your question?"
        )
        return PipelineResponse(
            response_type=ResponseType.ERROR,
            answer=answer,
            sql_query=sql_query,
            validation=validation,
            context=context,
            metadata={"validation_errors": validation.errors},
        )

    def _create_execution_error_response(
        self,
        question: str,
        sql_query: str,
        query_result: QueryResult,
        context: RetrievedContext,
        validation: ValidationResult,
    ) -> PipelineResponse:
        """Create response for query execution errors."""
        answer = (
            f"The query couldn't be executed: {query_result.error_message}\n\n"
            f"This might be due to a mismatch between the question and available data."
        )
        return PipelineResponse(
            response_type=ResponseType.ERROR,
            answer=answer,
            sql_query=sql_query,
            query_result=query_result,
            context=context,
            validation=validation,
        )

    def _log_query(self, question: str, response: PipelineResponse) -> None:
        """Log query to history."""
        self._query_history.append({
            "question": question,
            "response_type": response.response_type.value,
            "sql_query": response.sql_query,
            "timestamp": response.timestamp.isoformat(),
            "confidence": response.confidence.overall if response.confidence else None,
        })

        # Keep only last 100 queries
        if len(self._query_history) > 100:
            self._query_history = self._query_history[-100:]

    def get_query_history(self) -> List[Dict[str, Any]]:
        """Get recent query history."""
        return self._query_history.copy()

    def initialize(self) -> bool:
        """
        Initialize the pipeline (create embeddings if needed).

        Returns:
            True if initialization successful
        """
        if not self.context_retriever.is_initialized():
            logger.info("initializing_embeddings")
            self.context_retriever.refresh_embeddings()
            return True
        return False

    def health_check(self) -> Dict[str, Any]:
        """Check pipeline health."""
        checks = {
            "embeddings_initialized": self.context_retriever.is_initialized(),
            "database_connected": False,
            "llm_available": False,
        }

        # Check database
        try:
            from src.database.connection import get_db_connection
            db = get_db_connection()
            checks["database_connected"] = db.test_connection()
        except Exception as e:
            checks["database_error"] = str(e)

        # Check LLM (simple test)
        try:
            # Quick generation test
            test_response = self.sql_generator.llm.invoke("SELECT 1")
            checks["llm_available"] = True
        except Exception as e:
            checks["llm_error"] = str(e)

        checks["healthy"] = all([
            checks["embeddings_initialized"],
            checks["database_connected"],
            checks["llm_available"],
        ])

        return checks


# Factory function
def create_pipeline() -> NL2SQLPipeline:
    """Create a configured pipeline instance."""
    return NL2SQLPipeline()
