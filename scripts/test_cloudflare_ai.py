"""Test Cloudflare Workers AI access."""

import os
import sys

import requests


def test_llm():
    """Test LLM endpoint."""
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN")

    if not account_id or not api_token:
        print("❌ CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN not set")
        print("\nUsage:")
        print('  export CLOUDFLARE_ACCOUNT_ID="your-account-id"')
        print('  export CLOUDFLARE_API_TOKEN="your-api-token"')
        print("  python scripts/test_cloudflare_ai.py")
        return False

    print("🔗 Testing LLM endpoint...")

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/meta/llama-2-7b-chat-int8"

    headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}

    payload = {"messages": [{"role": "user", "content": "What is 2+2? Answer in one sentence."}]}

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()

        data = response.json()

        if data.get("success"):
            result = data.get("result", {}).get("response", "")
            print("✅ LLM test successful")
            print("   Model: Llama 2 7B")
            print(f"   Response: {result[:150]}...")
            return True
        else:
            errors = data.get("errors", [])
            print(f"❌ LLM test failed: {errors}")
            return False

    except requests.exceptions.Timeout:
        print("❌ LLM test failed: Request timeout (>30s)")
        return False
    except requests.exceptions.HTTPError as e:
        print(f"❌ LLM test failed: HTTP {e.response.status_code}")
        if e.response.status_code == 401:
            print("   Check your API token is correct and has Workers AI permissions")
        elif e.response.status_code == 404:
            print("   Check your account ID is correct")
        return False
    except Exception as e:
        print(f"❌ LLM test failed: {e}")
        return False


def test_embeddings():
    """Test embeddings endpoint."""
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN")

    if not account_id or not api_token:
        print("❌ CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN not set")
        return False

    print("\n🔗 Testing embeddings endpoint...")

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/baai/bge-base-en-v1.5"

    headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}

    payload = {"text": ["Hello world", "This is a test", "Machine learning is fascinating"]}

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()

        data = response.json()

        if data.get("success"):
            result = data.get("result", {}).get("data", [])
            print("✅ Embeddings test successful")
            print("   Model: BGE Base EN v1.5")
            print(f"   Generated {len(result)} embeddings")
            if result:
                print(f"   Embedding dimension: {len(result[0])}")
                print(
                    f"   Sample values: [{result[0][0]:.4f}, {result[0][1]:.4f}, {result[0][2]:.4f}, ...]"
                )
            return True
        else:
            errors = data.get("errors", [])
            print(f"❌ Embeddings test failed: {errors}")
            return False

    except requests.exceptions.Timeout:
        print("❌ Embeddings test failed: Request timeout (>30s)")
        return False
    except requests.exceptions.HTTPError as e:
        print(f"❌ Embeddings test failed: HTTP {e.response.status_code}")
        return False
    except Exception as e:
        print(f"❌ Embeddings test failed: {e}")
        return False


def main():
    """Run all tests."""
    print("🧪 Testing Cloudflare Workers AI...\n")

    results = {"LLM": test_llm(), "Embeddings": test_embeddings()}

    print("\n" + "=" * 50)
    print("Test Results:")
    for service, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {service}: {status}")

    all_passed = all(results.values())

    if all_passed:
        print("\n🎉 All tests passed! Cloudflare Workers AI is ready.")
        print("\n📝 Next steps:")
        print("1. Add credentials to .env file")
        print("2. Update application to use Cloudflare services")
        print("3. Deploy to Render with environment variables")
    else:
        print("\n❌ Some tests failed. Check configuration.")
        print("\nTroubleshooting:")
        print("1. Verify CLOUDFLARE_ACCOUNT_ID is correct")
        print("2. Verify CLOUDFLARE_API_TOKEN has Workers AI permissions")
        print("3. Check https://dash.cloudflare.com for account details")

    return all_passed


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
