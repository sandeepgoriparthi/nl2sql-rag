#!/usr/bin/env python3
"""Wrapper script to run tests with proper environment setup."""

import os
import sys

# Fix PyTorch DLL issues on Windows
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

# Now import torch first to ensure it loads with the env var
import torch
print(f"PyTorch loaded: {torch.__version__}")

# Add src to path
sys.path.insert(0, '.')

# Now import the rest
from src.pipeline.orchestrator import NL2SQLPipeline, ResponseType

def main():
    print("\nInitializing pipeline...")
    pipeline = NL2SQLPipeline()
    pipeline.initialize()
    print("Pipeline ready!")

    # Test queries
    test_queries = [
        "How many orders do we have?",
        "What are the top 5 products by revenue?",
        "Show me pending orders",
        "Which warehouse has the lowest inventory?",
    ]

    for query in test_queries:
        print(f"\n{'='*60}")
        print(f"Query: {query}")
        print('='*60)

        response = pipeline.process_query(query)

        print(f"\nResponse type: {response.response_type.value}")
        if response.confidence:
            print(f"Confidence: {response.confidence.overall:.0%} ({response.confidence.level.value})")

        if response.sql_query:
            print(f"\nSQL:\n{response.sql_query}")

        if response.query_result and response.query_result.success:
            print(f"\nResults: {response.query_result.row_count} rows")

        print(f"\nAnswer:\n{response.answer[:500]}")

if __name__ == "__main__":
    main()
