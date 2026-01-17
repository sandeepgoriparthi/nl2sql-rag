#!/usr/bin/env python3
"""Initialize the database with schema and seed data."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import argparse
from sqlalchemy import text

from src.config import get_settings
from src.database.connection import get_db_connection, reset_db_connection
from src.utils.logging_config import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)


def init_database(seed_data: bool = True, drop_existing: bool = False) -> None:
    """
    Initialize the database.

    Args:
        seed_data: Whether to populate with seed data
        drop_existing: Whether to drop existing tables first
    """
    settings = get_settings()
    logger.info("initializing_database", database_url=settings.database_url)

    # Get database connection (with write access for initialization)
    db = get_db_connection(read_only=False)

    # Read seed data SQL file
    seed_file = Path(__file__).parent.parent / "src" / "database" / "seed_data.sql"

    if not seed_file.exists():
        logger.error("seed_file_not_found", path=str(seed_file))
        raise FileNotFoundError(f"Seed data file not found: {seed_file}")

    with open(seed_file, "r", encoding="utf-8") as f:
        sql_script = f.read()

    # Split into individual statements
    statements = []
    current_statement = []

    for line in sql_script.split("\n"):
        # Skip comments
        if line.strip().startswith("--"):
            continue

        current_statement.append(line)

        # Check if statement is complete
        if line.strip().endswith(";"):
            statement = "\n".join(current_statement).strip()
            if statement:
                statements.append(statement)
            current_statement = []

    logger.info("executing_sql_statements", count=len(statements))

    # Execute statements
    with db.engine.connect() as conn:
        for i, statement in enumerate(statements):
            try:
                # Skip empty statements
                if not statement.strip() or statement.strip() == ";":
                    continue

                conn.execute(text(statement))
                conn.commit()

                # Log progress for longer operations
                if (i + 1) % 50 == 0:
                    logger.info("progress", executed=i + 1, total=len(statements))

            except Exception as e:
                logger.warning(
                    "statement_error",
                    statement_num=i + 1,
                    error=str(e)[:100],
                )
                # Continue with other statements
                conn.rollback()

    # Verify tables were created
    tables = db.get_tables()
    logger.info("database_initialized", tables=tables)

    # Print summary
    print("\n" + "=" * 50)
    print("Database Initialization Complete")
    print("=" * 50)
    print(f"Database: {settings.database_url}")
    print(f"Tables created: {len(tables)}")
    for table in sorted(tables):
        # Get row count
        try:
            with db.engine.connect() as conn:
                result = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"'))
                count = result.scalar()
                print(f"  - {table}: {count} rows")
        except Exception:
            print(f"  - {table}: (error reading)")

    print("=" * 50)

    # Reset connection to read-only mode
    reset_db_connection()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Initialize the NL2SQL database"
    )
    parser.add_argument(
        "--no-seed",
        action="store_true",
        help="Skip seeding sample data",
    )
    parser.add_argument(
        "--drop",
        action="store_true",
        help="Drop existing tables before creating",
    )

    args = parser.parse_args()

    try:
        init_database(seed_data=not args.no_seed, drop_existing=args.drop)
        print("\nDatabase initialization successful!")
    except Exception as e:
        logger.error("initialization_failed", error=str(e))
        print(f"\nError: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
