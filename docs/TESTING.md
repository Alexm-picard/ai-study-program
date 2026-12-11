# Testing Infrastructure

This document describes the testing infrastructure for the AI Study Platform, including pytest configuration, coverage reporting, property-based testing, and CI/CD setup.

## Overview

The testing infrastructure includes:

- **pytest** - Test framework with async support
- **pytest-cov** - Coverage reporting
- **Hypothesis** - Property-based testing
- **GitHub Actions** - Automated CI/CD
- **pre-commit** - Code quality hooks
- **Docker Compose** - Test service orchestration

## Quick Start

### Initial Setup

```bash
# Run the setup script
./scripts/setup-testing.sh

# Or manually:
pip install -r requirements-dev.txt
pre-commit install
docker-compose up -d postgres redis
alembic upgrade head
```

### Running Tests

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific test types
make test-unit          # Unit tests only
make test-integration   # Integration tests only
make test-property      # Property-based tests only

# Run specific test file
pytest tests/test_api.py

# Run with verbose output
pytest -vv
```

## Test Structure

```
tests/
├── conftest.py                    # Shared fixtures and configuration
├── hypothesis_settings.py         # Hypothesis profiles
├── test_api.py                    # API endpoint tests
├── test_models.py                 # Database model tests
└── property/                      # Property-based tests
    ├── __init__.py
    ├── test_data_isolation.py     # Property 1: Data Isolation
    ├── test_idempotency.py        # Property 2: Processing Idempotency
    ├── test_embedding_consistency.py  # Property 3: Embedding Consistency
    └── test_spaced_repetition.py  # Property 4: Spaced Repetition
```

## Test Categories

### Unit Tests

Fast, isolated tests for individual functions and classes:

```python
@pytest.mark.unit
def test_user_password_hashing():
    """Test password hashing with bcrypt."""
    password = "SecurePassword123!"
    hashed = hash_password(password)
    assert verify_password(password, hashed)
```

### Integration Tests

Tests that verify components work together:

```python
@pytest.mark.integration
def test_document_upload_and_processing(client):
    """Test complete document upload and processing flow."""
    # Upload document
    response = client.post("/documents/upload", files={"file": file_data})
    assert response.status_code == 202

    # Check processing status
    doc_id = response.json()["documentId"]
    status = client.get(f"/documents/{doc_id}/status")
    assert status.json()["status"] in ["PENDING", "PROCESSING", "COMPLETED"]
```

### Property-Based Tests

Tests that verify universal properties using Hypothesis:

```python
@pytest.mark.property
@given(user_id=st.uuids(), query=st.text(min_size=1, max_size=1000))
def test_data_isolation_property(user_id, query):
    """
    Property 1: Data Isolation
    Validates: Requirements 12.1, 12.2

    For any user_id and query, results should only contain
    chunks belonging to that user.
    """
    results = vector_search(query_embedding, user_id)
    assert all(chunk.user_id == user_id for chunk in results)
```

## Coverage Requirements

- **Enforced floor**: 75% (`--cov-fail-under=75` in `pytest.ini`, `pyproject.toml`, and the CI unit-test step)
- **Measured** (as of 2026-12-10, Python 3.11): 86.89% line coverage of `api/`, `services/`, `workers/`, `models/` from the 1,264 unit + 10 property tests. The CI step passes `--cov=.`, which also counts `eval/`, and reports 82.83% for the same run.
- **Target coverage**: 90%+
- **Critical paths target**: 100% coverage (auth, data isolation, security). Not yet met: `api/auth.py` is at 97% and `api/security.py` at 98%.

Test counts as of 2026-12-10 (`pytest --collect-only -q`): 1,322 total = 1,264 unit + 10 property + 40 integration + 8 benchmarks.

### Viewing Coverage

```bash
# Generate HTML coverage report
make test-cov

# Open in browser
open htmlcov/index.html

# View in terminal
coverage report --show-missing
```

### Coverage Configuration

Coverage is configured in `pyproject.toml`:

```toml
[tool.coverage.run]
source = ["api", "workers", "models", "services"]
omit = ["*/tests/*", "*/test_*.py", "*/__pycache__/*"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise NotImplementedError",
    "if __name__ == .__main__.:",
]
```

## Property-Based Testing

Property-based tests use Hypothesis to generate test cases automatically.

### Hypothesis Profiles

Configure via `HYPOTHESIS_PROFILE` environment variable:

- **dev** (default): 100 examples, normal verbosity
- **ci**: 500 examples, verbose output
- **debug**: 10 examples, debug verbosity
- **quick**: 20 examples, quiet output

```bash
# Run with CI profile
HYPOTHESIS_PROFILE=ci pytest -m property

# Run with debug profile
HYPOTHESIS_PROFILE=debug pytest -m property
```

### Writing Property Tests

```python
from hypothesis import given, strategies as st

@pytest.mark.property
@given(
    interval=st.integers(min_value=1, max_value=365),
    quality=st.integers(min_value=0, max_value=5)
)
def test_spaced_repetition_monotonicity(interval, quality):
    """
    Property 4: Spaced Repetition Monotonicity
    Validates: Requirements 8.6, 8.7, 8.8, 8.9

    Higher quality ratings should result in longer or equal intervals.
    """
    card = create_flashcard(interval=interval)

    result_low = calculate_next_interval(card, quality=3)
    result_high = calculate_next_interval(card, quality=5)

    assert result_high.newInterval >= result_low.newInterval
```

## CI/CD Pipeline

### GitHub Actions Workflows

#### Main CI Workflow (`.github/workflows/ci.yml`)

Runs on every push and pull request:

1. **Linting**: black, ruff
2. **Type checking**: mypy
3. **Tests**: pytest with coverage
4. **Coverage upload**: Codecov

```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres: ...
      redis: ...
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
      - name: Run tests
        run: pytest --cov
```

#### Property Tests Workflow (`.github/workflows/property-tests.yml`)

Runs on push, PR, and nightly schedule:

- More thorough property testing (500 examples)
- Runs nightly at 2 AM UTC
- Uploads test artifacts

### CI Environment Variables

Required secrets in GitHub repository settings:

- `CODECOV_TOKEN` - For coverage uploads (optional)

Environment variables set in CI:

```yaml
env:
  DATABASE_URL: postgresql://testuser:testpass@localhost:5432/testdb
  REDIS_URL: redis://localhost:6379/0
  AWS_ACCESS_KEY_ID: test
  AWS_SECRET_ACCESS_KEY: test
  OPENAI_API_KEY: test-key
  JWT_SECRET_KEY: test-secret-key-for-ci
```

## Pre-commit Hooks

Pre-commit hooks run automatically before each commit.

### Installation

```bash
# Install hooks
make pre-commit

# Or manually
pre-commit install
```

### Hooks Configured

1. **Trailing whitespace removal**
2. **End-of-file fixer**
3. **YAML/JSON validation**
4. **Large file detection** (max 1MB)
5. **Private key detection**
6. **Black formatting**
7. **Ruff linting**
8. **Mypy type checking**

### Running Manually

```bash
# Run on all files
pre-commit run --all-files

# Run specific hook
pre-commit run black --all-files

# Skip hooks for a commit
git commit --no-verify
```

## Test Services

### Docker Compose Services

```yaml
services:
  postgres:
    image: ankane/pgvector:latest
    ports: ["5432:5432"]

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

  localstack:
    image: localstack/localstack
    ports: ["4566:4566"]
```

### Starting Services

```bash
# Start all services
docker-compose up -d

# Start specific service
docker-compose up -d postgres

# View logs
docker-compose logs -f postgres

# Stop services
docker-compose down
```

## Debugging Tests

### Verbose Output

```bash
# Very verbose
pytest -vv

# Show print statements
pytest -s

# Show local variables on failure
pytest -l
```

### Debugging with pdb

```bash
# Drop into debugger on failure
pytest --pdb

# Drop into debugger at start of test
pytest --trace
```

### Debugging Property Tests

```bash
# Run with debug profile
HYPOTHESIS_PROFILE=debug pytest -m property -vv

# Show generated examples
pytest -m property --hypothesis-show-statistics
```

## Best Practices

### Test Organization

1. **One test file per module**: `test_<module>.py`
2. **Group related tests**: Use test classes
3. **Descriptive names**: `test_user_cannot_access_other_users_documents`
4. **Arrange-Act-Assert**: Clear test structure

### Test Data

1. **Use fixtures**: Share setup code
2. **Factory functions**: Generate test data
3. **Realistic data**: Use Hypothesis strategies
4. **Clean up**: Ensure tests don't leave artifacts

### Mocking

1. **Mock external services**: Don't make real API calls
2. **Mock at boundaries**: Mock at service layer, not internals
3. **Verify interactions**: Use `assert_called_once_with()`
4. **Reset mocks**: Use `pytest.fixture(autouse=True)`

### Performance

1. **Fast unit tests**: < 100ms per test
2. **Parallel execution**: Use `pytest-xdist`
3. **Database transactions**: Rollback after each test
4. **Lazy fixtures**: Use `@pytest.fixture(scope="session")`

## Troubleshooting

### Tests Fail Locally

```bash
# Ensure services are running
docker-compose ps

# Check database connection
psql postgresql://testuser:testpass@localhost:5432/testdb

# Reset database
docker-compose down -v
docker-compose up -d
alembic upgrade head
```

### Coverage Too Low

```bash
# Find uncovered lines
coverage report --show-missing

# Generate HTML report
make test-cov
open htmlcov/index.html
```

### Property Tests Fail

```bash
# Run with debug profile
HYPOTHESIS_PROFILE=debug pytest -m property -vv

# Save failing example
pytest -m property --hypothesis-seed=<seed>
```

### Pre-commit Hooks Fail

```bash
# Run hooks manually
pre-commit run --all-files

# Update hooks
pre-commit autoupdate

# Skip hooks temporarily
git commit --no-verify
```

## Resources

- [pytest documentation](https://docs.pytest.org/)
- [Hypothesis documentation](https://hypothesis.readthedocs.io/)
- [pytest-cov documentation](https://pytest-cov.readthedocs.io/)
- [pre-commit documentation](https://pre-commit.com/)
- [GitHub Actions documentation](https://docs.github.com/en/actions)
