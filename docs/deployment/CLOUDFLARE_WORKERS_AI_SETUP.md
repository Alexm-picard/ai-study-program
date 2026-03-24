# Cloudflare Workers AI Setup Guide

## Overview

This guide walks you through setting up Cloudflare Workers AI for the AI Study Platform. Cloudflare Workers AI provides **free** access to LLM and embedding models, making it perfect for zero-cost deployments.

## Cloudflare Workers AI Free Tier

- **LLM Requests**: 10,000 requests per day
- **Embedding Requests**: 10,000 requests per day
- **Models Available**:
  - **LLM**: Llama 2, Mistral, CodeLlama, and more
  - **Embeddings**: BGE-base, BGE-large
- **Cost**: $0/month (within free tier)

Perfect for: Development, demos, small-scale production, portfolio projects

## Step 1: Create Cloudflare Account

1. Go to [https://dash.cloudflare.com/sign-up](https://dash.cloudflare.com/sign-up)
2. Sign up with email address
3. Verify your email
4. Complete account setup

## Step 2: Get Account ID

1. Log in to [Cloudflare Dashboard](https://dash.cloudflare.com)
2. Click on **Workers & Pages** in the left sidebar
3. Your **Account ID** is displayed at the top right
4. Copy and save it (format: `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`)

## Step 3: Create API Token

### Generate API Token

1. Go to [API Tokens](https://dash.cloudflare.com/profile/api-tokens)
2. Click **Create Token**
3. Click **Create Custom Token**
4. Configure token:
   - **Token name**: `ai-study-platform-workers-ai`
   - **Permissions**:
     - Account → Workers AI → Read
     - Account → Workers AI → Edit
   - **Account Resources**: Include → Your Account
   - **Client IP Address Filtering**: (optional) Add your server IPs
   - **TTL**: (optional) Set expiration date

5. Click **Continue to summary**
6. Review permissions
7. Click **Create Token**
8. **Copy the token immediately** (shown only once!)

### Token Format

```
Your API token: xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

⚠️ **Important**: Save this token securely - it won't be shown again!

## Step 4: Test API Access

### Using curl

```bash
# Set variables
export CLOUDFLARE_ACCOUNT_ID="your-account-id"
export CLOUDFLARE_API_TOKEN="your-api-token"

# Test LLM endpoint
curl https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/ai/run/@cf/meta/llama-2-7b-chat-int8 \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Hello, how are you?"}
    ]
  }'
```

Expected response:

```json
{
  "result": {
    "response": "Hello! I'm doing well, thank you for asking. How can I help you today?"
  },
  "success": true,
  "errors": [],
  "messages": []
}
```

### Using Python

Create `scripts/test_cloudflare_ai.py`:

```python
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
        return False

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/meta/llama-2-7b-chat-int8"

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }

    payload = {
        "messages": [
            {"role": "user", "content": "What is 2+2?"}
        ]
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()

        data = response.json()

        if data.get("success"):
            result = data.get("result", {}).get("response", "")
            print(f"✅ LLM test successful")
            print(f"   Response: {result[:100]}...")
            return True
        else:
            print(f"❌ LLM test failed: {data.get('errors')}")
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

    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/@cf/baai/bge-base-en-v1.5"

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }

    payload = {
        "text": ["Hello world", "This is a test"]
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()

        data = response.json()

        if data.get("success"):
            result = data.get("result", {}).get("data", [])
            print(f"✅ Embeddings test successful")
            print(f"   Generated {len(result)} embeddings")
            if result:
                print(f"   Embedding dimension: {len(result[0])}")
            return True
        else:
            print(f"❌ Embeddings test failed: {data.get('errors')}")
            return False

    except Exception as e:
        print(f"❌ Embeddings test failed: {e}")
        return False


def main():
    """Run all tests."""
    print("🧪 Testing Cloudflare Workers AI...\n")

    results = {
        "LLM": test_llm(),
        "Embeddings": test_embeddings()
    }

    print("\n" + "="*50)
    print("Test Results:")
    for service, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {service}: {status}")

    all_passed = all(results.values())

    if all_passed:
        print("\n🎉 All tests passed! Cloudflare Workers AI is ready.")
    else:
        print("\n❌ Some tests failed. Check configuration.")

    return all_passed


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
```

Run the test:

```bash
export CLOUDFLARE_ACCOUNT_ID="your-account-id"
export CLOUDFLARE_API_TOKEN="your-api-token"
python scripts/test_cloudflare_ai.py
```

## Step 5: Available Models

### LLM Models

| Model | ID | Context | Best For |
|-------|-----|---------|----------|
| **Llama 3.1 8B** | `@cf/meta/llama-3.1-8b-instruct` | 8192 | **Recommended** - Best quality |
| Llama 2 7B | `@cf/meta/llama-2-7b-chat-int8` | 4096 | General chat |
| Llama 2 13B | `@cf/meta/llama-2-13b-chat-int8` | 4096 | Better quality |
| Mistral 7B | `@cf/mistral/mistral-7b-instruct-v0.1` | 8192 | Instruction following |
| CodeLlama | `@cf/meta/codellama-7b-instruct-awq` | 4096 | Code generation |

**Note**: This platform uses `@cf/meta/llama-3.1-8b-instruct` for optimal performance.

### Embedding Models

| Model | ID | Dimension | Best For |
|-------|-----|-----------|----------|
| BGE Base | `@cf/baai/bge-base-en-v1.5` | 768 | General embeddings |
| **BGE Large** | `@cf/baai/bge-large-en-v1.5` | 1024 | **Recommended** - Higher quality |
| BGE Small | `@cf/baai/bge-small-en-v1.5` | 384 | Faster, smaller |

**Note**: This platform uses `@cf/baai/bge-large-en-v1.5` (1024 dimensions) for embeddings.

## Step 6: Integrate with Application

### Update Configuration

```python
# config/settings.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Cloudflare Workers AI
    cloudflare_account_id: str
    cloudflare_api_token: str
    cloudflare_llm_model: str = "@cf/meta/llama-3.1-8b-instruct"
    cloudflare_embedding_model: str = "@cf/baai/bge-large-en-v1.5"

    class Config:
        env_file = ".env"


settings = Settings()
```

### Create LLM Service

```python
# services/cloudflare_llm.py
"""Cloudflare Workers AI LLM service."""

import requests
from typing import List, Dict
from config.settings import settings


class CloudflareLLMService:
    """LLM service using Cloudflare Workers AI."""

    def __init__(self):
        self.account_id = settings.cloudflare_account_id
        self.api_token = settings.cloudflare_api_token
        self.model = settings.cloudflare_llm_model
        self.base_url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run"

    def generate_response(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 500
    ) -> str:
        """Generate response from LLM."""
        url = f"{self.base_url}/{self.model}"

        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json"
        }

        payload = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()

        data = response.json()

        if not data.get("success"):
            raise Exception(f"LLM API error: {data.get('errors')}")

        return data["result"]["response"]

    def generate_chat_response(
        self,
        user_message: str,
        system_prompt: str = None,
        context: str = None
    ) -> str:
        """Generate chat response with optional context."""
        messages = []

        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        if context:
            messages.append({
                "role": "system",
                "content": f"Context:\n{context}"
            })

        messages.append({"role": "user", "content": user_message})

        return self.generate_response(messages)
```

### Create Embedding Service

```python
# services/cloudflare_embeddings.py
"""Cloudflare Workers AI embedding service."""

import requests
from typing import List
from config.settings import settings


class CloudflareEmbeddingService:
    """Embedding service using Cloudflare Workers AI."""

    def __init__(self):
        self.account_id = settings.cloudflare_account_id
        self.api_token = settings.cloudflare_api_token
        self.model = settings.cloudflare_embedding_model
        self.base_url = f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/run"

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        url = f"{self.base_url}/{self.model}"

        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json"
        }

        payload = {"text": texts}

        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()

        data = response.json()

        if not data.get("success"):
            raise Exception(f"Embedding API error: {data.get('errors')}")

        return data["result"]["data"]

    def generate_single_embedding(self, text: str) -> List[float]:
        """Generate embedding for single text."""
        embeddings = self.generate_embeddings([text])
        return embeddings[0]
```

## Step 7: Update Environment Variables

### Local Development

Update `.env`:

```bash
# Cloudflare Workers AI
CLOUDFLARE_ACCOUNT_ID=your-account-id
CLOUDFLARE_API_TOKEN=your-api-token
CLOUDFLARE_LLM_MODEL=@cf/meta/llama-3.1-8b-instruct
CLOUDFLARE_EMBEDDING_MODEL=@cf/baai/bge-large-en-v1.5
```

### Render Deployment

In Render Dashboard → Your Service → Environment:

```bash
CLOUDFLARE_ACCOUNT_ID=your-account-id
CLOUDFLARE_API_TOKEN=your-api-token  # Mark as secret
CLOUDFLARE_LLM_MODEL=@cf/meta/llama-3.1-8b-instruct
CLOUDFLARE_EMBEDDING_MODEL=@cf/baai/bge-large-en-v1.5
```

## Step 8: Migrate from OpenAI

If migrating from OpenAI to Cloudflare:

### Update LLM Service

```python
# services/llm_service.py
from config.settings import settings

if settings.use_cloudflare:
    from services.cloudflare_llm import CloudflareLLMService as LLMService
else:
    from services.openai_llm import OpenAILLMService as LLMService

llm_service = LLMService()
```

### Update Embedding Service

```python
# services/embedding_service.py
from config.settings import settings

if settings.use_cloudflare:
    from services.cloudflare_embeddings import CloudflareEmbeddingService as EmbeddingService
else:
    from services.openai_embeddings import OpenAIEmbeddingService as EmbeddingService

embedding_service = EmbeddingService()
```

### Update Database Schema

If using different embedding dimensions:

```python
# Cloudflare BGE-large: 1024 dimensions (recommended)
# Cloudflare BGE-base: 768 dimensions
# OpenAI ada-002: 1536 dimensions

# Update Alembic migration
def upgrade():
    # Change vector dimension from 1536 to 1024
    op.execute("ALTER TABLE chunks ALTER COLUMN embedding TYPE vector(1024)")

def downgrade():
    # Revert to OpenAI dimensions
    op.execute("ALTER TABLE chunks ALTER COLUMN embedding TYPE vector(1536)")
```

## Step 9: Monitor Usage

### Check Usage in Dashboard

1. Go to [Cloudflare Dashboard](https://dash.cloudflare.com)
2. Click **Workers & Pages** → **AI**
3. View metrics:
   - **Requests**: Daily request count
   - **Models**: Usage by model
   - **Errors**: Failed requests

### Implement Usage Tracking

```python
# services/usage_tracker.py
"""Track Cloudflare Workers AI usage."""

from datetime import datetime
from redis import Redis


class UsageTracker:
    """Track API usage to stay within free tier."""

    def __init__(self, redis: Redis):
        self.redis = redis
        self.daily_limit = 10000

    def track_request(self, request_type: str):
        """Track API request."""
        today = datetime.utcnow().strftime("%Y-%m-%d")
        key = f"usage:{request_type}:{today}"

        count = self.redis.incr(key)

        # Set expiry for cleanup
        if count == 1:
            self.redis.expire(key, 172800)  # 2 days

        # Check if approaching limit
        if count > self.daily_limit * 0.8:
            print(f"⚠️  Warning: {count}/{self.daily_limit} {request_type} requests used today")

        return count

    def get_usage(self, request_type: str) -> int:
        """Get current usage."""
        today = datetime.utcnow().strftime("%Y-%m-%d")
        key = f"usage:{request_type}:{today}"

        count = self.redis.get(key)
        return int(count) if count else 0
```

## Step 10: Optimize for Free Tier

### 1. Implement Caching

```python
# Cache LLM responses
from functools import lru_cache

@lru_cache(maxsize=1000)
def get_cached_response(prompt: str) -> str:
    return llm_service.generate_response(prompt)
```

### 2. Batch Embeddings

```python
# Generate embeddings in batches
def generate_embeddings_batch(texts: List[str], batch_size: int = 100):
    """Generate embeddings in batches."""
    embeddings = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        batch_embeddings = embedding_service.generate_embeddings(batch)
        embeddings.extend(batch_embeddings)

    return embeddings
```

### 3. Use Smaller Models

For faster responses and lower usage:

```python
# Use smaller embedding model
CLOUDFLARE_EMBEDDING_MODEL=@cf/baai/bge-small-en-v1.5  # 384 dimensions
```

### 4. Implement Rate Limiting

```python
# Limit requests per user
from fastapi import HTTPException

async def check_rate_limit(user_id: str):
    """Check if user has exceeded rate limit."""
    count = usage_tracker.get_usage(f"user:{user_id}")

    if count > 100:  # 100 requests per day per user
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again tomorrow."
        )
```

## Troubleshooting

### Issue: Authentication Failed

**Symptom**: `401 Unauthorized` or `Invalid API token`

**Solutions**:
1. Verify API token is correct
2. Check token hasn't expired
3. Verify token has Workers AI permissions
4. Regenerate token if needed

### Issue: Model Not Found

**Symptom**: `404 Not Found` or `Model not available`

**Solutions**:
1. Verify model ID is correct (check available models)
2. Ensure model is available in your region
3. Try alternative model

### Issue: Rate Limit Exceeded

**Symptom**: `429 Too Many Requests`

**Solutions**:
1. Check daily usage in dashboard
2. Implement caching to reduce requests
3. Batch requests when possible
4. Consider upgrading to paid plan

### Issue: Slow Response Times

**Symptom**: Requests take > 10 seconds

**Solutions**:
1. Use smaller models (7B instead of 13B)
2. Reduce max_tokens parameter
3. Implement timeout handling
4. Use caching for common queries

### Issue: Embedding Dimension Mismatch

**Symptom**: `dimension mismatch` error in database

**Solutions**:
1. Check embedding model dimension
2. Update database schema to match
3. Run migration to change vector dimension
4. Regenerate all embeddings with new model

## Security Best Practices

1. **Protect API token**: Never commit to version control
2. **Use environment variables**: Store credentials securely
3. **Rotate tokens**: Change tokens every 90 days
4. **Limit token permissions**: Only grant necessary permissions
5. **Monitor usage**: Check for unusual activity
6. **Implement rate limiting**: Prevent abuse
7. **Use HTTPS**: Always use secure connections

## Cost Optimization

Free tier is sufficient for:
- Development and testing
- Small demos (< 1000 users)
- Portfolio projects
- Proof of concepts

To stay within free tier:
1. **Monitor usage**: Check dashboard daily
2. **Implement caching**: Reduce duplicate requests
3. **Batch operations**: Combine multiple requests
4. **Use smaller models**: Faster and counts as fewer requests
5. **Rate limit users**: Prevent abuse

## Upgrading to Paid Plan

When you need more resources:

| Plan | Requests/Day | Price |
|------|--------------|-------|
| Free | 10,000 | $0/mo |
| Paid | Unlimited | $0.01 per 1,000 requests |

Benefits of paid plan:
- Unlimited requests
- Higher rate limits
- Priority support
- Advanced models

## Comparison with OpenAI

| Feature | Cloudflare | OpenAI |
|---------|-----------|--------|
| Free tier | 10,000 req/day | $0 credit |
| LLM quality | Excellent (Llama 3.1) | Excellent (GPT-4) |
| Embedding dim | 1024 | 1536 |
| Latency | ~2-3s | ~1-2s |
| Cost (paid) | $0.01/1K | $0.10/1K |

**Recommendation**: Use Cloudflare for demos and development, consider OpenAI for production if quality is critical.

## Next Steps

After setting up Cloudflare Workers AI:

1. ✅ Test LLM and embedding endpoints
2. ✅ Update application to use Cloudflare services
3. ✅ Run database migrations if changing embedding dimensions
4. ✅ Deploy updated application to Render
5. ✅ Monitor usage and optimize

## Resources

- [Cloudflare Workers AI Documentation](https://developers.cloudflare.com/workers-ai/)
- [Available Models](https://developers.cloudflare.com/workers-ai/models/)
- [API Reference](https://developers.cloudflare.com/api/operations/workers-ai-post-run)
- [Pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)

## Support

- **Cloudflare Support**: [support.cloudflare.com](https://support.cloudflare.com)
- **Community**: [Cloudflare Discord](https://discord.gg/cloudflaredev)
- **Documentation**: [developers.cloudflare.com](https://developers.cloudflare.com)
- **Status**: [cloudflarestatus.com](https://cloudflarestatus.com)
