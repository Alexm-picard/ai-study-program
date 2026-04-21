"""Test Upstash Redis connection and operations."""

import os
import sys
from urllib.parse import urlparse

import redis


def test_connection():
    """Test Redis connection and operations."""
    redis_url = os.getenv("REDIS_URL")

    if not redis_url:
        print("❌ REDIS_URL environment variable not set")
        print("\nUsage:")
        print('  export REDIS_URL="rediss://default:password@host:6379"')
        print("  python scripts/test_upstash_connection.py")
        return False

    # Parse URL to show connection info
    parsed = urlparse(redis_url)
    print(f"🔗 Connecting to: {parsed.hostname}...")

    try:
        # Connect to Redis
        client = redis.from_url(
            redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5
        )

        # Test PING
        response = client.ping()
        if response:
            print("✅ Connected to Redis")

        # Test SET/GET
        test_key = "test:connection"
        test_value = "Hello from AI Study Platform"

        client.set(test_key, test_value, ex=60)  # Expire in 60 seconds
        retrieved = client.get(test_key)

        if retrieved == test_value:
            print("✅ SET/GET operations working")
        else:
            print("❌ SET/GET operations failed")
            return False

        # Test TTL
        ttl = client.ttl(test_key)
        print(f"✅ TTL operations working (expires in {ttl}s)")

        # Test DELETE
        client.delete(test_key)
        if not client.exists(test_key):
            print("✅ DELETE operations working")

        # Test Hash operations (for semantic cache)
        cache_key = "cache:test"
        client.hset(
            cache_key,
            mapping={"query": "test query", "response": "test response", "similarity": "0.95"},
        )

        cache_data = client.hgetall(cache_key)
        if cache_data:
            print("✅ Hash operations working (for semantic cache)")

        client.delete(cache_key)

        # Get database info
        info = client.info()
        print("\n📊 Redis Info:")
        print(f"   Version: {info.get('redis_version', 'unknown')}")
        print(f"   Used memory: {info.get('used_memory_human', 'unknown')}")
        print(f"   Connected clients: {info.get('connected_clients', 0)}")
        print(f"   Total commands: {info.get('total_commands_processed', 0)}")

        # Check if eviction policy is set correctly
        try:
            config = client.config_get("maxmemory-policy")
            if config:
                policy = config.get("maxmemory-policy", "unknown")
                print(f"   Eviction policy: {policy}")
                if policy != "allkeys-lru":
                    print("   ⚠️  Consider setting eviction policy to 'allkeys-lru'")
        except redis.ResponseError:
            # Upstash may not allow CONFIG GET
            print("   Eviction policy: (unable to check)")

        client.close()

        print("\n🎉 All tests passed! Redis is ready.")
        return True

    except redis.ConnectionError as e:
        print(f"❌ Connection failed: {e}")
        print("\nTroubleshooting:")
        print("1. Check REDIS_URL is correct")
        print("2. Verify TLS is enabled (rediss:// not redis://)")
        print("3. Check password is correct")
        print("4. Verify network connectivity")
        return False

    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback

        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = test_connection()
    sys.exit(0 if success else 1)
