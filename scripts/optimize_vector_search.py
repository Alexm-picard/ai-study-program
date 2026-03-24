#!/usr/bin/env python3
"""
Script to optimize vector search performance.

This script provides utilities for:
1. Running the partitioning migration
2. Analyzing query performance
3. Monitoring partition health
4. Refreshing statistics

Usage:
    python scripts/optimize_vector_search.py --analyze
    python scripts/optimize_vector_search.py --partition-info
    python scripts/optimize_vector_search.py --refresh-stats
    python scripts/optimize_vector_search.py --query-plan --user-id <uuid>
"""

import argparse
import sys
from uuid import UUID

from sqlalchemy.orm import Session

from models.database import get_db
from services.vector_search import (
    get_query_plan,
    get_partition_info,
    refresh_query_stats,
    get_user_chunk_stats,
    optimize_table_statistics,
)


def analyze_performance(db: Session) -> None:
    """Analyze vector search performance."""
    print("=== Vector Search Performance Analysis ===\n")

    # Get partition information
    print("Partition Information:")
    partition_info = get_partition_info(db)
    for partition in partition_info["partitions"]:
        print(f"  {partition['table']}: {partition['row_count']} rows, {partition['size']}")

    print("\n" + "=" * 50 + "\n")


def show_partition_info(db: Session) -> None:
    """Show detailed partition information."""
    print("=== Chunks Table Partition Information ===\n")

    partition_info = get_partition_info(db)

    total_rows = 0
    for partition in partition_info["partitions"]:
        print(f"Partition: {partition['table']}")
        print(f"  Schema: {partition['schema']}")
        print(f"  Size: {partition['size']}")
        print(f"  Rows: {partition['row_count']}")
        print()

        if partition["row_count"]:
            total_rows += partition["row_count"]

    print(f"Total rows across all partitions: {total_rows}")
    print("\n" + "=" * 50 + "\n")


def show_query_plan(db: Session, user_id: UUID) -> None:
    """Show query execution plan for a user."""
    print(f"=== Query Execution Plan for User {user_id} ===\n")

    # Generate a sample embedding (all zeros for demonstration)
    sample_embedding = [0.0] * 1536

    plan = get_query_plan(
        query_embedding=sample_embedding,
        user_id=user_id,
        db=db,
        top_k=10,
        similarity_threshold=0.7,
    )

    print(plan)
    print("\n" + "=" * 50 + "\n")

    # Show user statistics
    print("User Chunk Statistics:")
    stats = get_user_chunk_stats(user_id, db)
    print(f"  Chunk count: {stats['chunk_count']}")
    print(f"  Avg token count: {stats['avg_token_count']:.2f}")
    print(f"  Last chunk created: {stats['last_chunk_created']}")
    print()


def refresh_statistics(db: Session) -> None:
    """Refresh table statistics and materialized views."""
    print("=== Refreshing Statistics ===\n")

    print("Updating table statistics...")
    optimize_table_statistics(db)
    print("✓ Table statistics updated")

    print("\nRefreshing materialized views...")
    refresh_query_stats(db)
    print("✓ Materialized views refreshed")

    print("\n" + "=" * 50 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Optimize and monitor vector search performance")

    parser.add_argument(
        "--analyze",
        action="store_true",
        help="Analyze vector search performance",
    )

    parser.add_argument(
        "--partition-info",
        action="store_true",
        help="Show partition information",
    )

    parser.add_argument(
        "--query-plan",
        action="store_true",
        help="Show query execution plan (requires --user-id)",
    )

    parser.add_argument(
        "--user-id",
        type=str,
        help="User ID for query plan analysis",
    )

    parser.add_argument(
        "--refresh-stats",
        action="store_true",
        help="Refresh table statistics and materialized views",
    )

    args = parser.parse_args()

    # Validate arguments
    if args.query_plan and not args.user_id:
        print("Error: --query-plan requires --user-id")
        sys.exit(1)

    if not any([args.analyze, args.partition_info, args.query_plan, args.refresh_stats]):
        parser.print_help()
        sys.exit(1)

    # Get database session
    db = next(get_db())

    try:
        if args.analyze:
            analyze_performance(db)

        if args.partition_info:
            show_partition_info(db)

        if args.query_plan:
            user_id = UUID(args.user_id)
            show_query_plan(db, user_id)

        if args.refresh_stats:
            refresh_statistics(db)

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

    finally:
        db.close()


if __name__ == "__main__":
    main()
