"""Response generation from SQL query results."""

from typing import Optional, AsyncIterator
import asyncio

from langchain_core.language_models import BaseLLM
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_community.llms import Ollama

from src.config import get_settings
from src.database.executor import QueryResult
from src.retrieval.context_retriever import RetrievedContext
from src.generation.prompts.answer_synthesis import (
    ANSWER_SYNTHESIS_SYSTEM_PROMPT,
    ANSWER_SYNTHESIS_PROMPT,
    ANSWER_WITH_INSIGHTS_PROMPT,
    ERROR_RESPONSE_PROMPT,
    EMPTY_RESULTS_PROMPT,
    NO_CONTEXT_RESPONSE,
)
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


class ResponseGenerator:
    """Generates natural language responses from SQL query results."""

    def __init__(self, llm: Optional[BaseLLM] = None):
        """
        Initialize response generator.

        Args:
            llm: LangChain LLM instance
        """
        self.settings = get_settings()
        self._llm = llm

    @property
    def llm(self) -> BaseLLM:
        """Get or create the LLM instance."""
        if self._llm is None:
            self._llm = self._create_llm()
        return self._llm

    def _create_llm(self) -> BaseLLM:
        """Create the LLM instance based on configuration."""
        llm = Ollama(
            model=self.settings.ollama_model,
            base_url=self.settings.ollama_base_url,
            temperature=0.3,  # Slight creativity for natural responses
            system=ANSWER_SYNTHESIS_SYSTEM_PROMPT,
        )
        return llm

    def generate(
        self,
        question: str,
        sql_query: str,
        result: QueryResult,
        context: Optional[RetrievedContext] = None,
        include_insights: bool = False,
    ) -> str:
        """
        Generate natural language response from query results.

        Args:
            question: Original user question
            sql_query: Executed SQL query
            result: Query execution result
            context: Optional retrieved context
            include_insights: Whether to include analysis insights

        Returns:
            Natural language response
        """
        logger.info("generating_response", question=question[:100])

        # Handle error cases
        if not result.success:
            return self._generate_error_response(question, sql_query, result.error_message)

        # Handle empty results
        if result.row_count == 0:
            return self._generate_empty_response(question, sql_query)

        # Format results for prompt
        results_str = self._format_results_for_prompt(result)

        # Select prompt template
        if include_insights:
            prompt_template = ANSWER_WITH_INSIGHTS_PROMPT
            prompt = PromptTemplate(
                template=prompt_template,
                input_variables=["question", "sql_query", "results", "row_count", "execution_time"],
            )
            chain = prompt | self.llm | StrOutputParser()
            response = chain.invoke({
                "question": question,
                "sql_query": sql_query,
                "results": results_str,
                "row_count": result.row_count,
                "execution_time": f"{result.execution_time_ms:.1f}",
            })
        else:
            prompt = PromptTemplate(
                template=ANSWER_SYNTHESIS_PROMPT,
                input_variables=["question", "sql_query", "results"],
            )
            chain = prompt | self.llm | StrOutputParser()
            response = chain.invoke({
                "question": question,
                "sql_query": sql_query,
                "results": results_str,
            })

        logger.info("response_generated", response_length=len(response))
        return response

    async def generate_async(
        self,
        question: str,
        sql_query: str,
        result: QueryResult,
        context: Optional[RetrievedContext] = None,
    ) -> str:
        """Generate response asynchronously."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, lambda: self.generate(question, sql_query, result, context)
        )

    async def generate_stream(
        self,
        question: str,
        sql_query: str,
        result: QueryResult,
    ) -> AsyncIterator[str]:
        """
        Generate response with streaming output.

        Args:
            question: Original user question
            sql_query: Executed SQL query
            result: Query execution result

        Yields:
            Response tokens as they're generated
        """
        if not result.success:
            yield self._generate_error_response(question, sql_query, result.error_message)
            return

        if result.row_count == 0:
            yield self._generate_empty_response(question, sql_query)
            return

        results_str = self._format_results_for_prompt(result)
        formatted_prompt = ANSWER_SYNTHESIS_PROMPT.format(
            question=question,
            sql_query=sql_query,
            results=results_str,
        )

        async for chunk in self.llm.astream(formatted_prompt):
            yield chunk

    def _format_results_for_prompt(
        self,
        result: QueryResult,
        max_rows: int = 50,
    ) -> str:
        """Format query results for inclusion in prompt."""
        if not result.rows:
            return "No data returned."

        lines = []

        # Header
        lines.append("| " + " | ".join(result.columns) + " |")
        lines.append("| " + " | ".join(["---"] * len(result.columns)) + " |")

        # Rows (limit for prompt size)
        display_rows = result.rows[:max_rows]
        for row in display_rows:
            formatted_values = []
            for val in row:
                if val is None:
                    formatted_values.append("NULL")
                elif isinstance(val, float):
                    formatted_values.append(f"{val:.2f}")
                else:
                    str_val = str(val)
                    if len(str_val) > 50:
                        str_val = str_val[:47] + "..."
                    formatted_values.append(str_val)
            lines.append("| " + " | ".join(formatted_values) + " |")

        if result.row_count > max_rows:
            lines.append(f"\n... and {result.row_count - max_rows} more rows")

        return "\n".join(lines)

    def _generate_error_response(
        self,
        question: str,
        sql_query: str,
        error_message: str,
    ) -> str:
        """Generate response for query errors."""
        prompt = PromptTemplate(
            template=ERROR_RESPONSE_PROMPT,
            input_variables=["question", "sql_query", "error_message"],
        )
        chain = prompt | self.llm | StrOutputParser()
        return chain.invoke({
            "question": question,
            "sql_query": sql_query,
            "error_message": error_message,
        })

    def _generate_empty_response(
        self,
        question: str,
        sql_query: str,
    ) -> str:
        """Generate response for empty results."""
        prompt = PromptTemplate(
            template=EMPTY_RESULTS_PROMPT,
            input_variables=["question", "sql_query"],
        )
        chain = prompt | self.llm | StrOutputParser()
        return chain.invoke({
            "question": question,
            "sql_query": sql_query,
        })

    def generate_simple_response(
        self,
        question: str,
        result: QueryResult,
    ) -> str:
        """
        Generate a simple response without LLM for basic queries.

        Args:
            question: Original user question
            result: Query execution result

        Returns:
            Simple formatted response
        """
        if not result.success:
            return f"Sorry, I encountered an error: {result.error_message}"

        if result.row_count == 0:
            return "No results found matching your query."

        # For single value results
        if result.row_count == 1 and len(result.columns) == 1:
            value = result.rows[0][0]
            return f"The answer is: **{value}**"

        # For simple aggregations
        if result.row_count == 1 and len(result.columns) <= 3:
            parts = []
            for col, val in zip(result.columns, result.rows[0]):
                if isinstance(val, float):
                    parts.append(f"**{col}**: {val:,.2f}")
                else:
                    parts.append(f"**{col}**: {val}")
            return "\n".join(parts)

        # For tabular results
        return result.to_markdown_table()

    def generate_no_context_response(self, question: str) -> str:
        """Generate response when no relevant context was found."""
        return NO_CONTEXT_RESPONSE.format(question=question)


def create_response_generator(
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> ResponseGenerator:
    """
    Factory function to create response generator.

    Args:
        model: Optional model name override
        base_url: Optional base URL override

    Returns:
        ResponseGenerator instance
    """
    settings = get_settings()

    llm = Ollama(
        model=model or settings.ollama_model,
        base_url=base_url or settings.ollama_base_url,
        temperature=0.3,
        system=ANSWER_SYNTHESIS_SYSTEM_PROMPT,
    )

    return ResponseGenerator(llm=llm)
