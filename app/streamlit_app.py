"""Streamlit chat interface for NL2SQL RAG system."""

import os
import sys
from pathlib import Path

# Fix PyTorch DLL issues on Windows - must be set before importing torch
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

# Import torch first to ensure env var is applied
import torch

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
from datetime import datetime

from src.pipeline.orchestrator import NL2SQLPipeline, ResponseType
from src.utils.logging_config import setup_logging


# Initialize logging
setup_logging()


# Page configuration
st.set_page_config(
    page_title="NL2SQL Assistant",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)


# Custom CSS
st.markdown("""
<style>
    .stApp {
        max-width: 1200px;
        margin: 0 auto;
    }
    .sql-code {
        background-color: #1e1e1e;
        padding: 10px;
        border-radius: 5px;
        font-family: monospace;
    }
    .confidence-high { color: #28a745; }
    .confidence-medium { color: #ffc107; }
    .confidence-low { color: #fd7e14; }
    .confidence-very-low { color: #dc3545; }
    .chat-message {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
    }
    .user-message {
        background-color: #e3f2fd;
    }
    .assistant-message {
        background-color: #f5f5f5;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_pipeline() -> NL2SQLPipeline:
    """Get or create the pipeline instance."""
    pipeline = NL2SQLPipeline()
    # Initialize embeddings if needed
    pipeline.initialize()
    return pipeline


def format_confidence_badge(confidence) -> str:
    """Format confidence as a colored badge."""
    if not confidence:
        return ""

    level = confidence.level.value
    score = confidence.overall

    color_map = {
        "high": "green",
        "medium": "orange",
        "low": "red",
        "very_low": "darkred",
    }
    color = color_map.get(level, "gray")

    return f":{color}[{level.replace('_', ' ').title()} ({score:.0%})]"


def display_result(response) -> None:
    """Display pipeline response in the UI."""
    # Display answer
    st.markdown(response.answer)

    # Create expandable sections for details
    col1, col2 = st.columns([2, 1])

    with col1:
        # Show SQL query if available
        if response.sql_query:
            with st.expander("📝 SQL Query", expanded=False):
                st.code(response.sql_query, language="sql")

        # Show results table if available
        if response.query_result and response.query_result.success and response.query_result.row_count > 0:
            with st.expander(f"📊 Results ({response.query_result.row_count} rows)", expanded=True):
                df = response.query_result.to_dataframe()
                st.dataframe(df, use_container_width=True)

    with col2:
        # Show confidence
        if response.confidence:
            st.metric(
                "Confidence",
                f"{response.confidence.overall:.0%}",
                delta=response.confidence.level.value.replace("_", " ").title(),
            )

        # Show metadata
        if response.metadata:
            with st.expander("ℹ️ Details"):
                if "processing_time_ms" in response.metadata:
                    st.write(f"Processing time: {response.metadata['processing_time_ms']:.0f}ms")
                if "tables_used" in response.metadata:
                    st.write(f"Tables: {', '.join(response.metadata['tables_used'])}")

        # Show warnings
        if response.guardrail_result and response.guardrail_result.warnings:
            with st.expander("⚠️ Warnings"):
                for warning in response.guardrail_result.warnings:
                    st.warning(warning)


def main():
    """Main Streamlit application."""
    # Header
    st.title("🔍 NL2SQL Assistant")
    st.markdown("Ask questions about your logistics data in natural language.")

    # Sidebar
    with st.sidebar:
        st.header("About")
        st.markdown("""
        This assistant converts natural language questions into SQL queries
        and provides insights from your logistics database.

        **Available Data:**
        - Customers & Orders
        - Products & Inventory
        - Warehouses
        - Shipments & Carriers
        - Suppliers
        """)

        st.divider()

        # Example queries
        st.header("Example Questions")
        example_queries = [
            "How many orders were placed last month?",
            "What are our top 5 products by revenue?",
            "Which warehouse has the lowest inventory?",
            "Show me customers with the most orders",
            "What is the average order value?",
            "List late shipments and their carriers",
            "Which products need to be restocked?",
        ]

        for query in example_queries:
            if st.button(query, key=f"example_{hash(query)}"):
                st.session_state.example_query = query

        st.divider()

        # System status
        st.header("System Status")
        try:
            pipeline = get_pipeline()
            health = pipeline.health_check()

            if health.get("healthy"):
                st.success("✅ System Ready")
            else:
                st.warning("⚠️ System Degraded")

            with st.expander("Details"):
                st.write(f"Database: {'✅' if health.get('database_connected') else '❌'}")
                st.write(f"Embeddings: {'✅' if health.get('embeddings_initialized') else '❌'}")
                st.write(f"LLM: {'✅' if health.get('llm_available') else '❌'}")

        except Exception as e:
            st.error(f"System Error: {str(e)}")

    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Display chat history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant" and "response" in message:
                display_result(message["response"])
            else:
                st.markdown(message["content"])

    # Handle example query selection
    if "example_query" in st.session_state:
        query = st.session_state.example_query
        del st.session_state.example_query
        st.session_state.pending_query = query

    # Chat input
    if prompt := st.chat_input("Ask a question about your data..."):
        st.session_state.pending_query = prompt

    # Process pending query
    if "pending_query" in st.session_state:
        query = st.session_state.pending_query
        del st.session_state.pending_query

        # Add user message to history
        st.session_state.messages.append({"role": "user", "content": query})

        # Display user message
        with st.chat_message("user"):
            st.markdown(query)

        # Process query
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    pipeline = get_pipeline()
                    response = pipeline.process_query(query)

                    # Display response
                    display_result(response)

                    # Add to history
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": response.answer,
                        "response": response,
                    })

                except Exception as e:
                    error_msg = f"Sorry, I encountered an error: {str(e)}"
                    st.error(error_msg)
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": error_msg,
                    })

    # Footer
    st.divider()
    st.markdown(
        "<div style='text-align: center; color: gray;'>"
        "NL2SQL RAG System | Powered by LangChain & Ollama"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
