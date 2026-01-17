#!/usr/bin/env python3
"""Test the NL2SQL pipeline with sample queries."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import argparse
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.syntax import Syntax

from src.pipeline.orchestrator import NL2SQLPipeline, ResponseType
from src.utils.logging_config import setup_logging

setup_logging()
console = Console()


# Test queries covering different scenarios
TEST_QUERIES = [
    # Simple aggregations
    ("How many customers do we have?", "Simple count"),
    ("What is the total number of orders?", "Simple count"),

    # Filtering
    ("How many orders were placed last month?", "Date filtering"),
    ("Show me pending orders", "Status filtering"),

    # Top-N queries
    ("What are our top 5 products by revenue?", "Top-N with aggregation"),
    ("Who are our top 10 customers by order count?", "Top-N with join"),

    # Joins
    ("Which warehouse has the lowest inventory?", "Aggregation with join"),
    ("Show me late shipments and their carriers", "Join with filtering"),

    # Complex queries
    ("What is the average order value by month?", "Temporal aggregation"),
    ("Which products need to be restocked?", "Business logic"),

    # Edge cases
    ("What is our revenue?", "Ambiguous - revenue definition"),
    ("Show me everything", "Too vague"),
]


def run_test_query(pipeline: NL2SQLPipeline, query: str, description: str) -> dict:
    """Run a single test query and return results."""
    console.print(f"\n[bold cyan]Query:[/bold cyan] {query}")
    console.print(f"[dim]({description})[/dim]")

    try:
        response = pipeline.process_query(query)

        result = {
            "query": query,
            "description": description,
            "success": response.response_type == ResponseType.SUCCESS,
            "response_type": response.response_type.value,
            "confidence": response.confidence.overall if response.confidence else None,
            "sql": response.sql_query,
            "row_count": response.query_result.row_count if response.query_result else 0,
            "answer": response.answer[:200] + "..." if len(response.answer) > 200 else response.answer,
        }

        # Display results
        if response.sql_query:
            console.print("\n[bold green]Generated SQL:[/bold green]")
            syntax = Syntax(response.sql_query, "sql", theme="monokai", line_numbers=False)
            console.print(syntax)

        if response.confidence:
            level = response.confidence.level.value
            color = {"high": "green", "medium": "yellow", "low": "orange", "very_low": "red"}.get(level, "white")
            console.print(f"\n[bold]Confidence:[/bold] [{color}]{response.confidence.overall:.0%} ({level})[/{color}]")

        if response.query_result and response.query_result.success:
            console.print(f"[bold]Results:[/bold] {response.query_result.row_count} rows")

        console.print(f"\n[bold]Answer:[/bold]\n{response.answer[:500]}")

        return result

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}")
        return {
            "query": query,
            "description": description,
            "success": False,
            "error": str(e),
        }


def run_all_tests(pipeline: NL2SQLPipeline) -> list:
    """Run all test queries."""
    results = []

    for query, description in TEST_QUERIES:
        console.print("\n" + "=" * 60)
        result = run_test_query(pipeline, query, description)
        results.append(result)
        console.print("=" * 60)

    return results


def print_summary(results: list) -> None:
    """Print test summary."""
    console.print("\n")
    console.print(Panel("[bold]Test Summary[/bold]", expand=False))

    table = Table(show_header=True, header_style="bold")
    table.add_column("Query", max_width=40)
    table.add_column("Status")
    table.add_column("Confidence")
    table.add_column("Rows")

    success_count = 0
    for result in results:
        status = "[green]PASS[/green]" if result.get("success") else "[red]FAIL[/red]"
        confidence = f"{result.get('confidence', 0):.0%}" if result.get("confidence") else "-"
        rows = str(result.get("row_count", "-"))

        table.add_row(
            result["query"][:40],
            status,
            confidence,
            rows,
        )

        if result.get("success"):
            success_count += 1

    console.print(table)
    console.print(f"\n[bold]Results:[/bold] {success_count}/{len(results)} tests passed")


def interactive_mode(pipeline: NL2SQLPipeline) -> None:
    """Run in interactive mode."""
    console.print("\n[bold]Interactive Mode[/bold]")
    console.print("Enter queries to test. Type 'quit' to exit.\n")

    while True:
        try:
            query = console.input("[bold cyan]Query> [/bold cyan]")

            if query.lower() in ("quit", "exit", "q"):
                break

            if not query.strip():
                continue

            run_test_query(pipeline, query, "Interactive")

        except KeyboardInterrupt:
            break

    console.print("\nGoodbye!")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Test the NL2SQL pipeline"
    )
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Run in interactive mode",
    )
    parser.add_argument(
        "--query", "-q",
        type=str,
        help="Run a single query",
    )

    args = parser.parse_args()

    console.print(Panel("[bold]NL2SQL Pipeline Tester[/bold]", expand=False))

    # Initialize pipeline
    console.print("\nInitializing pipeline...")
    try:
        pipeline = NL2SQLPipeline()
        pipeline.initialize()
        console.print("[green]Pipeline ready![/green]")
    except Exception as e:
        console.print(f"[red]Failed to initialize pipeline: {e}[/red]")
        sys.exit(1)

    # Run tests
    if args.query:
        run_test_query(pipeline, args.query, "Command line")
    elif args.interactive:
        interactive_mode(pipeline)
    else:
        results = run_all_tests(pipeline)
        print_summary(results)


if __name__ == "__main__":
    main()
