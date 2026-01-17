"""SQL query generation using LLM."""

from typing import Optional, AsyncIterator, Callable
import asyncio

from langchain_core.language_models import BaseLLM
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_community.llms import Ollama

from src.config import get_settings
from src.retrieval.context_retriever import RetrievedContext
from src.generation.prompts.sql_generation import (
    SQL_GENERATION_SYSTEM_PROMPT,
    SQL_GENERATION_PROMPT,
    SQL_GENERATION_WITH_EXAMPLES_PROMPT,
)
from src.utils.helpers import clean_sql_response, format_sql
from src.utils.logging_config import get_logger

logger = get_logger(__name__)


class SQLGenerator:
    """Generates SQL queries from natural language using LLM."""

    def __init__(
        self,
        llm: Optional[BaseLLM] = None,
        use_examples: bool = True,
    ):
        """
        Initialize SQL generator.

        Args:
            llm: LangChain LLM instance
            use_examples: Whether to include example queries in prompt
        """
        self.settings = get_settings()
        self._llm = llm
        self.use_examples = use_examples

    @property
    def llm(self) -> BaseLLM:
        """Get or create the LLM instance."""
        if self._llm is None:
            self._llm = self._create_llm()
        return self._llm

    def _create_llm(self) -> BaseLLM:
        """Create the LLM instance based on configuration."""
        logger.info(
            "creating_llm",
            model=self.settings.ollama_model,
            base_url=self.settings.ollama_base_url,
        )

        # Use Ollama as the default LLM
        llm = Ollama(
            model=self.settings.ollama_model,
            base_url=self.settings.ollama_base_url,
            temperature=0.0,  # Deterministic for SQL generation
            system=SQL_GENERATION_SYSTEM_PROMPT,
        )

        return llm

    def generate(
        self,
        question: str,
        context: RetrievedContext,
    ) -> str:
        """
        Generate SQL query from natural language question.

        Args:
            question: User's natural language question
            context: Retrieved context with schema and business definitions

        Returns:
            Generated SQL query string
        """
        logger.info("generating_sql", question=question[:100])

        # Select prompt template
        if self.use_examples:
            prompt_template = SQL_GENERATION_WITH_EXAMPLES_PROMPT
        else:
            prompt_template = SQL_GENERATION_PROMPT

        # Create prompt
        prompt = PromptTemplate(
            template=prompt_template,
            input_variables=["context", "question"],
        )

        # Build chain
        chain = prompt | self.llm | StrOutputParser()

        # Generate
        context_str = context.to_prompt_context()
        response = chain.invoke({
            "context": context_str,
            "question": question,
        })

        # Clean and format the SQL
        sql = clean_sql_response(response)
        sql = format_sql(sql)

        logger.info("sql_generated", sql_length=len(sql))
        return sql

    async def generate_async(
        self,
        question: str,
        context: RetrievedContext,
    ) -> str:
        """
        Generate SQL query asynchronously.

        Args:
            question: User's natural language question
            context: Retrieved context

        Returns:
            Generated SQL query string
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, lambda: self.generate(question, context)
        )

    async def generate_stream(
        self,
        question: str,
        context: RetrievedContext,
    ) -> AsyncIterator[str]:
        """
        Generate SQL query with streaming output.

        Args:
            question: User's natural language question
            context: Retrieved context

        Yields:
            SQL query tokens as they're generated
        """
        logger.info("generating_sql_stream", question=question[:100])

        # Select prompt template
        if self.use_examples:
            prompt_template = SQL_GENERATION_WITH_EXAMPLES_PROMPT
        else:
            prompt_template = SQL_GENERATION_PROMPT

        # Format prompt
        context_str = context.to_prompt_context()
        formatted_prompt = prompt_template.format(
            context=context_str,
            question=question,
        )

        # Stream from LLM
        full_response = ""
        async for chunk in self.llm.astream(formatted_prompt):
            full_response += chunk
            yield chunk

        # Log completion
        logger.info("sql_stream_complete", response_length=len(full_response))

    def generate_with_retry(
        self,
        question: str,
        context: RetrievedContext,
        max_retries: int = 2,
        validation_fn: Optional[Callable[[str], bool]] = None,
    ) -> str:
        """
        Generate SQL with retry on validation failure.

        Args:
            question: User's natural language question
            context: Retrieved context
            max_retries: Maximum retry attempts
            validation_fn: Function to validate generated SQL

        Returns:
            Generated SQL query string
        """
        last_error = None

        for attempt in range(max_retries + 1):
            try:
                sql = self.generate(question, context)

                # Validate if function provided
                if validation_fn and not validation_fn(sql):
                    raise ValueError("SQL validation failed")

                return sql

            except Exception as e:
                last_error = e
                logger.warning(
                    "sql_generation_retry",
                    attempt=attempt + 1,
                    error=str(e),
                )

        # All retries failed
        raise RuntimeError(f"SQL generation failed after {max_retries + 1} attempts: {last_error}")

    def generate_multiple(
        self,
        question: str,
        context: RetrievedContext,
        n: int = 3,
    ) -> list[str]:
        """
        Generate multiple SQL query candidates.

        Args:
            question: User's natural language question
            context: Retrieved context
            n: Number of candidates to generate

        Returns:
            List of generated SQL queries
        """
        # Temporarily increase temperature for diversity
        original_temp = getattr(self.llm, 'temperature', 0.0)

        queries = []
        try:
            # First query at low temperature
            queries.append(self.generate(question, context))

            # Additional queries at higher temperature
            if hasattr(self.llm, 'temperature'):
                self.llm.temperature = 0.3

            for _ in range(n - 1):
                sql = self.generate(question, context)
                if sql not in queries:
                    queries.append(sql)

        finally:
            # Restore temperature
            if hasattr(self.llm, 'temperature'):
                self.llm.temperature = original_temp

        return queries


def create_sql_generator(
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> SQLGenerator:
    """
    Factory function to create SQL generator.

    Args:
        model: Optional model name override
        base_url: Optional base URL override

    Returns:
        SQLGenerator instance
    """
    settings = get_settings()

    llm = Ollama(
        model=model or settings.ollama_model,
        base_url=base_url or settings.ollama_base_url,
        temperature=0.0,
        system=SQL_GENERATION_SYSTEM_PROMPT,
    )

    return SQLGenerator(llm=llm)
