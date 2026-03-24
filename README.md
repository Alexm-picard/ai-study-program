# AI Study Platform

Transform passive note-taking into active learning through evidence-based pedagogical techniques.

## Overview

The AI Study Platform ingests multimodal study materials (typed notes, handwritten notes, PDFs, lecture audio), processes them into a structured knowledge base using embeddings and vector search, and delivers personalized learning experiences through Socratic questioning, active recall, and spaced repetition.

## Architecture

### Free Production Stack

The platform runs entirely on free-tier services for zero-cost demo/development usage:

- **Backend**: Render (Free tier)
- **Frontend**: Vercel (Free tier)
- **LLM**: Cloudflare Workers AI - `@cf/meta/llama-3.1-8b-instruct` (Free tier)
- **Embeddings**: Cloudflare Workers AI - `@cf/baai/bge-large-en-v1.5` (1024 dimensions, Free tier)
- **Database**: Neon PostgreSQL with pgvector (Free tier: 512MB storage)
- **Cache**: Upstash Redis (Free tier: 10K commands/day)
- **Storage**: AWS S3 (Free tier: 5GB)
- **Queue**: AWS SQS (Free tier: 1M requests/month)
- **NoSQL**: AWS DynamoDB (Free tier: 25GB storage)

### Local Development Stack

- **FastAPI**: Backend API gateway
- **PostgreSQL + pgvector**: Vector database for similarity search
- **Redis**: Semantic caching layer
- **AWS Services**: S3, SQS, DynamoDB (via AWS Free Tier or LocalStack)

## Project Structure

```
.
├── api/              # FastAPI application and routes
├── workers/          # Lambda workers for document processing
├── models/           # Database models and schemas
├── services/         # Business logic layer
├── tests/            # Test suite
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

## Getting Started

### Quick Start Options

Choose your deployment path:

1. **Production Deployment** (Free Tier): Deploy to Render + Vercel with free cloud services
   - See [Free Production Deployment Guide](docs/deployment/FREE_PRODUCTION_DEPLOYMENT.md)
   - Zero cost for demo/development usage
   - Production-ready infrastructure

2. **Local Development**: Run locally with Docker Compose
   - See instructions below
   - Uses local PostgreSQL and Redis
   - Optional: Use AWS Free Tier or LocalStack for AWS services

### Local Development Setup

#### Prerequisites

- Python 3.11+
- Docker and Docker Compose
- Poetry (Python package manager) or pip
- Cloudflare Workers AI account (free)
- AWS account (for free tier services) OR LocalStack for local AWS emulation

#### Installation

1. Clone the repository

2. Create and activate virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   pip install -r requirements-dev.txt  # For development
   ```

4. Copy environment variables:
   ```bash
   cp .env.example .env
   ```

5. Edit `.env` and configure your services:
   ```bash
   # Cloudflare Workers AI (required)
   CLOUDFLARE_ACCOUNT_ID=your-account-id
   CLOUDFLARE_API_TOKEN=your-api-token

   # Database (use local or Neon)
   DATABASE_URL=postgresql://studyuser:studypass@localhost:5432/studydb

   # Redis (use local or Upstash)
   REDIS_URL=redis://localhost:6379

   # AWS Services (use free tier or LocalStack)
   AWS_ACCESS_KEY_ID=your-key
   AWS_SECRET_ACCESS_KEY=your-secret
   AWS_REGION=us-east-1
   ```

6. Start local infrastructure services:
   ```bash
   docker-compose up -d
   ```

7. If using AWS Free Tier, set up AWS services:
   ```bash
   ./scripts/setup-aws-services.sh
   python scripts/test_aws_services.py
   ```

8. Run database migrations:
   ```bash
   alembic upgrade head
   ```

9. Start the development server:
   ```bash
   ./scripts/start-dev.sh
   ```

The API will be available at `http://localhost:8000`

### API Documentation

Once the application is running, visit:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Features

- **Multimodal Document Ingestion**: Upload PDFs, images, audio files, and text documents
- **Intelligent Text Extraction**: OCR for images/PDFs, speech-to-text for audio
- **Vector Search**: Semantic search using pgvector with 1024-dimensional embeddings
- **RAG-Powered Q&A**: Ask questions about your study materials with context-aware answers
- **Semantic Caching**: Reduce costs and latency with intelligent query caching
- **Spaced Repetition**: Automated flashcard scheduling using SM-2 algorithm
- **Multiple Tutoring Modes**: Socratic questioning, direct explanation, active recall
- **Google Drive Integration**: Import documents directly from Google Drive
- **User Isolation**: Complete data privacy with user-scoped queries
- **Storage Quota Management**: Tier-based storage limits and tracking

## Technology Stack

### Backend
- **FastAPI**: Modern Python web framework
- **SQLAlchemy**: ORM with async support
- **Alembic**: Database migrations
- **Pydantic**: Data validation

### AI/ML
- **Cloudflare Workers AI**: LLM inference and embeddings
- **pgvector**: Vector similarity search
- **Semantic caching**: Cost optimization

### Infrastructure
- **Neon PostgreSQL**: Serverless Postgres with pgvector
- **Upstash Redis**: Serverless Redis
- **AWS S3**: Object storage
- **AWS SQS**: Message queue
- **AWS DynamoDB**: NoSQL database
- **Render**: Backend hosting
- **Vercel**: Frontend hosting

## Infrastructure

### Production Deployment

For production deployment on free-tier services, see:
- [Free Production Deployment Guide](docs/deployment/FREE_PRODUCTION_DEPLOYMENT.md) - Complete deployment walkthrough
- [Cloudflare Workers AI Setup](docs/deployment/CLOUDFLARE_WORKERS_AI_SETUP.md) - LLM and embeddings
- [Neon PostgreSQL Setup](docs/deployment/NEON_POSTGRESQL_SETUP.md) - Vector database
- [Upstash Redis Setup](docs/deployment/UPSTASH_REDIS_SETUP.md) - Caching layer
- [AWS Free Tier Setup](docs/deployment/AWS_FREE_TIER_SETUP.md) - S3, SQS, DynamoDB
- [Render Deployment](docs/deployment/RENDER_DEPLOYMENT.md) - Backend hosting
- [Vercel Deployment](docs/deployment/VERCEL_DEPLOYMENT.md) - Frontend hosting

### Local Development

For detailed information about the local development infrastructure, see [Infrastructure Setup Guide](docs/INFRASTRUCTURE.md).

#### Quick Service Access

- **PostgreSQL**: `localhost:5432` (user: studyuser, password: studypass)
- **Redis**: `localhost:6379`
- **AWS Services**: Via AWS Free Tier or LocalStack at `http://localhost:4566`

#### Verify Services

```bash
# Check all services are running
docker-compose ps

# Verify AWS services setup (if using AWS Free Tier)
python scripts/test_aws_services.py

# View service logs
docker-compose logs -f
```

## Development

### Running Tests

```bash
poetry run pytest
```

### Code Formatting

```bash
poetry run black .
poetry run ruff check .
```

### Type Checking

```bash
poetry run mypy .
```

## Local Services

The Docker Compose setup provides:

- **PostgreSQL** (port 5432): Database with pgvector extension
- **Redis** (port 6379): Caching layer

For AWS services (S3, SQS, DynamoDB), you can use:
- **AWS Free Tier**: Real AWS services with generous free tier limits
- **LocalStack** (optional): Local AWS emulation for offline development

See [AWS Free Tier Setup](docs/deployment/AWS_FREE_TIER_SETUP.md) for configuration details.

## Deployment

### Zero-Cost Production Deployment

Deploy the entire platform on free-tier services:

```bash
# 1. Set up Cloudflare Workers AI
# See: docs/deployment/CLOUDFLARE_WORKERS_AI_SETUP.md

# 2. Set up Neon PostgreSQL
# See: docs/deployment/NEON_POSTGRESQL_SETUP.md

# 3. Set up Upstash Redis
# See: docs/deployment/UPSTASH_REDIS_SETUP.md

# 4. Set up AWS Free Tier services
./scripts/setup-aws-services.sh

# 5. Deploy backend to Render
# See: docs/deployment/RENDER_DEPLOYMENT.md

# 6. Deploy frontend to Vercel
# See: docs/deployment/VERCEL_DEPLOYMENT.md
```

Complete guide: [Free Production Deployment](docs/deployment/FREE_PRODUCTION_DEPLOYMENT.md)

### Migration from LocalStack

If you're migrating from the old LocalStack setup:

1. Review [Embedding Migration Guide](docs/EMBEDDING_MIGRATION_GUIDE.md)
2. Follow [Migration Verification](docs/MIGRATION_VERIFICATION_RESULTS.md)
3. See [Task 4 Summary](docs/TASK_4_LOCALSTACK_REMOVAL_SUMMARY.md) for details

## Cost Analysis

The platform is designed for zero-cost demo/development usage:

- **Cloudflare Workers AI**: 10,000 free requests/day
- **Neon PostgreSQL**: 512MB storage, 1 project free
- **Upstash Redis**: 10,000 commands/day free
- **AWS S3**: 5GB storage, 20,000 GET requests/month free
- **AWS SQS**: 1M requests/month free
- **AWS DynamoDB**: 25GB storage, 25 read/write capacity units free
- **Render**: 750 hours/month free (1 instance)
- **Vercel**: Unlimited deployments for personal projects

See [Cost Analysis](docs/COST_ANALYSIS.md) for detailed breakdown and [Zero Cost Demo Setup](docs/ZERO_COST_DEMO_SETUP.md) for optimization tips.

## License

Proprietary - All rights reserved
