# Quick Start Guide

Get the AI Study Platform running locally in 5 minutes.

## Prerequisites

- Docker and Docker Compose
- Python 3.11+
- Git

## Setup Steps

### 1. Clone and Setup Environment

```bash
# Clone the repository
git clone https://github.com/Alexm-picard/ai-study-program
cd ai-study-program

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy environment template
cp .env.example .env

# Edit .env and set your OpenAI API key
# OPENAI_API_KEY=sk-your-key-here
```

### 3. Start Infrastructure

```bash
# Start all services (Postgres, Redis, LocalStack, DynamoDB Admin)
docker-compose up -d

# Wait 30 seconds for LocalStack to initialize
sleep 30

# Verify all services are running
python scripts/verify-aws-setup.py
```

You should see:
```
✓ All checks passed! AWS services are properly configured.
```

### 4. Initialize Database

```bash
# Run database migrations
alembic upgrade head
```

### 5. Start Development Server

```bash
# Start the FastAPI server
./scripts/start-dev.sh
```

Or manually:
```bash
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Verify Installation

Open your browser:

- **API Documentation**: http://localhost:8000/docs
- **DynamoDB Admin**: http://localhost:8001

Test the health endpoint:
```bash
curl http://localhost:8000/health
```

## What's Running?

| Service | Port | Purpose |
|---------|------|---------|
| FastAPI | 8000 | Main API server |
| PostgreSQL | 5432 | Database with pgvector |
| Redis | 6379 | Caching layer |
| LocalStack | 4566 | AWS services (S3, SQS, DynamoDB) |
| DynamoDB Admin | 8001 | DynamoDB web UI |

## Common Commands

### View Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f localstack
docker-compose logs -f postgres
```

### Restart Services
```bash
# Restart all
docker-compose restart

# Restart specific service
docker-compose restart localstack
```

### Stop Services
```bash
# Stop all (keeps data)
docker-compose stop

# Stop and remove (keeps volumes)
docker-compose down

# Stop and remove everything (DESTRUCTIVE)
docker-compose down -v
```

### Database Operations
```bash
# Create new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# Connect to database
psql postgresql://studyuser:studypass@localhost:5432/studyplatform
```

### AWS Service Testing
```bash
# List S3 buckets
aws --endpoint-url=http://localhost:4566 s3 ls

# List SQS queues
aws --endpoint-url=http://localhost:4566 sqs list-queues

# List DynamoDB tables
aws --endpoint-url=http://localhost:4566 dynamodb list-tables

# Scan flashcards table
aws --endpoint-url=http://localhost:4566 dynamodb scan --table-name flashcards
```

## Troubleshooting

### LocalStack Not Starting

**Problem**: Verification script fails with connection errors

**Solution**:
```bash
# Check if LocalStack is running
docker-compose ps localstack

# View LocalStack logs
docker-compose logs localstack

# Restart LocalStack
docker-compose restart localstack

# Wait and verify
sleep 30
python scripts/verify-aws-setup.py
```

### Database Connection Error

**Problem**: Cannot connect to PostgreSQL

**Solution**:
```bash
# Check if Postgres is running
docker-compose ps postgres

# Check Postgres logs
docker-compose logs postgres

# Restart Postgres
docker-compose restart postgres

# Test connection
psql postgresql://studyuser:studypass@localhost:5432/studyplatform
```

### Port Already in Use

**Problem**: Error binding to port 5432, 6379, 4566, or 8000

**Solution**:
```bash
# Find what's using the port (example for 5432)
lsof -i :5432

# Kill the process or change the port in docker-compose.yml
```

### OpenAI API Key Not Set

**Problem**: Error about missing OPENAI_API_KEY

**Solution**:
```bash
# Edit .env file
nano .env

# Set your API key
OPENAI_API_KEY=sk-your-actual-key-here

# Restart the server
```

## Next Steps

1. **Read the Documentation**
   - [Infrastructure Guide](INFRASTRUCTURE.md) - Detailed service configuration
   - [API Documentation](http://localhost:8000/docs) - Interactive API docs

2. **Run Tests**
   ```bash
   pytest
   pytest --cov=. --cov-report=html
   ```

3. **Start Development**
   - Review the architecture in `docs/ARCHITECTURE.md`
   - Check `CLAUDE.md` for project conventions and stack details

## Getting Help

- Check the [Infrastructure Guide](INFRASTRUCTURE.md) for detailed configuration
- Review logs: `docker-compose logs -f`
- Run verification: `python scripts/verify-aws-setup.py`
- Check service status: `docker-compose ps`
