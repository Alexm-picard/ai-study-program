"""
Script to create the Supabase Storage 'documents' bucket with private access.

Run this once during initial setup:
    python scripts/setup_supabase_storage.py
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from supabase import Client, create_client

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")


def setup_storage_bucket():
    """Create the 'documents' bucket in Supabase Storage with private access."""
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_service_role_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not supabase_url or not supabase_service_role_key:
        print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set.")
        sys.exit(1)

    # Use service role key for admin operations
    client: Client = create_client(supabase_url, supabase_service_role_key)

    bucket_name = "documents"

    try:
        # Check if bucket already exists
        buckets = client.storage.list_buckets()
        existing = [b.name for b in buckets]

        if bucket_name in existing:
            print(f"Bucket '{bucket_name}' already exists.")
            return

        # Create private bucket (public=False means private access)
        client.storage.create_bucket(
            bucket_name,
            options={
                "public": False,
                "allowed_mime_types": [
                    "application/pdf",
                    "image/png",
                    "image/jpeg",
                    "audio/mpeg",
                    "audio/wav",
                    "audio/x-wav",
                    "text/plain",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ],
            },
        )
        print(f"Bucket '{bucket_name}' created with private access.")

    except Exception as e:
        print(f"ERROR creating bucket: {e}")
        sys.exit(1)


if __name__ == "__main__":
    setup_storage_bucket()
