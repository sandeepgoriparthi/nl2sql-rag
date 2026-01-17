#!/usr/bin/env python3
"""Generate and store schema embeddings."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import argparse

from src.config import get_settings
from src.embeddings.schema_embedder import SchemaEmbedder
from src.embeddings.vector_store import VectorStore
from src.embeddings.business_glossary import BusinessGlossary
from src.database.schema import SchemaIntrospector
from src.utils.logging_config import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)


def embed_schema(clear_existing: bool = False) -> None:
    """
    Generate and store schema embeddings.

    Args:
        clear_existing: Whether to clear existing embeddings first
    """
    settings = get_settings()

    print("Schema Embedding Generator")
    print("=" * 50)

    # Initialize components
    print("\n1. Initializing components...")
    introspector = SchemaIntrospector()
    embedder = SchemaEmbedder(introspector=introspector)
    vector_store = VectorStore()
    glossary = BusinessGlossary()

    # Clear existing if requested
    if clear_existing:
        print("\n2. Clearing existing embeddings...")
        vector_store.clear_collection()
        logger.info("embeddings_cleared")

    # Get schema information
    print("\n3. Introspecting database schema...")
    schema = introspector.get_schema()
    print(f"   Found {len(schema.tables)} tables")
    print(f"   Found {len(schema.relationships)} relationships")

    # Generate schema documents
    print("\n4. Generating schema documents...")
    documents = embedder.generate_schema_documents()
    print(f"   Generated {len(documents)} documents")

    # Generate embeddings
    print("\n5. Generating embeddings...")
    ids, embeddings, metadatas = embedder.embed_documents(documents)
    print(f"   Generated {len(embeddings)} embeddings")
    print(f"   Embedding dimension: {len(embeddings[0])}")

    # Store in vector database
    print("\n6. Storing in vector database...")
    vector_store.add_documents(
        ids=ids,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    # Add glossary terms
    print("\n7. Adding business glossary terms...")
    glossary_docs = glossary.to_embedding_documents()
    if glossary_docs:
        glossary_ids = [d["id"] for d in glossary_docs]
        glossary_contents = [d["content"] for d in glossary_docs]
        glossary_metadatas = [d["metadata"] for d in glossary_docs]

        glossary_embeddings = embedder.model.encode(
            glossary_contents, convert_to_numpy=True
        ).tolist()

        vector_store.add_documents(
            ids=glossary_ids,
            embeddings=glossary_embeddings,
            metadatas=glossary_metadatas,
        )
        print(f"   Added {len(glossary_docs)} glossary terms")

    # Print summary
    stats = vector_store.get_collection_stats()
    print("\n" + "=" * 50)
    print("Embedding Generation Complete")
    print("=" * 50)
    print(f"Collection: {stats['name']}")
    print(f"Total documents: {stats['count']}")
    print(f"Persist directory: {stats['persist_dir']}")
    print("=" * 50)

    # Test search
    print("\n8. Testing similarity search...")
    test_queries = [
        "customer orders",
        "product inventory",
        "shipment tracking",
    ]

    for query in test_queries:
        results = vector_store.search_by_text(query, embedder, n_results=3)
        print(f"\n   Query: '{query}'")
        for i, result in enumerate(results[:3]):
            doc_type = result.get("metadata", {}).get("doc_type", "unknown")
            distance = result.get("distance", 0)
            doc_id = result.get("id", "unknown")
            print(f"   {i+1}. [{doc_type}] {doc_id} (distance: {distance:.3f})")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Generate schema embeddings for NL2SQL"
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear existing embeddings before generating",
    )

    args = parser.parse_args()

    try:
        embed_schema(clear_existing=args.clear)
        print("\nEmbedding generation successful!")
    except Exception as e:
        logger.error("embedding_failed", error=str(e))
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
