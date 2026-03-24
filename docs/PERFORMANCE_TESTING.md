# Performance Testing Guide

This document describes the performance testing strategy and tools for the AI Study Platform.

## Performance Requirements

The system must meet the following performance requirements:

### Latency Requirements

| Requirement | Metric | Target | Validation |
|------------|--------|--------|------------|
| 16.1 | Document upload API response | < 500ms | P95 latency |
| 16.2 | RAG query with cache hit | < 2 seconds | P95 latency |
| 16.3 | RAG query with cache miss | < 5 seconds | P95 latency |
| 16.4 | Vector search (top-10) | < 500ms | P95 latency |
| 16.5 | Flashcard due query | < 200ms | P95 latency |
| 16.6 | Flashcard review submission | < 100ms | P95 latency |

### Throughput Requirements

| Requirement | Metric | Target |
|------------|--------|--------|
| 16.8 | Concurrent RAG queries | 1,000 queries/second |
| 16.9 | Concurrent flashcard reviews | 5,000 reviews/second |
| 16.10 | Concurrent document processing | 100 Lambda workers |

### Cache Performance

| Requirement | Metric | Target |
|------------|--------|--------|
| 17.2 | Semantic cache hit rate | ≥ 40% |

## Testing Tools

### 1. Unit Performance Tests (`tests/test_performance.py`)

Automated performance tests that run as part of the test suite:

```bash
# Run all performance tests
pytest tests/test_performance.py -v

# Run specific test class
pytest tests/test_performance.py::TestVectorSearchPerformance -v

# Run with detailed output
pytest tests/test_performance.py -v -s
```

**Test Coverage:**
- Document upload latency
- Vector search latency with various dataset sizes
- Cache hit/miss latency
- Cache hit rate tracking
- RAG query end-to-end latency (requires mocks)

### 2. Load Testing Script (`tests/load_test.py`)

Standalone script for load testing against a running API:

```bash
# Test document upload with 50 concurrent users for 60 seconds
python tests/load_test.py --test-type upload --concurrent 50 --duration 60

# Test RAG queries with cache misses
python tests/load_test.py --test-type query --concurrent 100 --duration 120

# Test RAG queries with cache hits
python tests/load_test.py --test-type query_cached --concurrent 100 --duration 60

# Test flashcard reviews
python tests/load_test.py --test-type review --concurrent 200 --duration 60

# Throughput test: target 1000 requests/second
python tests/load_test.py --test-type throughput --target-rps 1000 --duration 60

# Test against production (with auth)
python tests/load_test.py \
  --test-type query \
  --concurrent 100 \
  --duration 300 \
  --base-url https://api.example.com \
  --auth-token "your-token-here"
```

**Load Test Output:**
```
LOAD TEST RESULTS
============================================================
Total Requests:       6000
Successful:           5994
Failed:               6
Error Rate:           0.10%
Duration:             60.23s
Throughput:           99.62 req/s

Latency Statistics:
  Average:            245.32ms
  Median (P50):       198.45ms
  P95:                456.78ms
  P99:                892.34ms
  Min:                45.12ms
  Max:                1234.56ms
============================================================

Validation:
  ✓ Error rate (0.10%) is acceptable
  ✓ P95 latency (456.78ms) is acceptable
```

## Performance Testing Strategy

### 1. Development Testing

Run unit performance tests during development:

```bash
# Quick performance check
pytest tests/test_performance.py -k "test_vector_search_latency" -v

# Full performance suite
pytest tests/test_performance.py -v
```

### 2. Pre-Deployment Testing

Before deploying to production, run comprehensive load tests:

```bash
# Start local API server
uvicorn api.main:app --host 0.0.0.0 --port 8000

# In another terminal, run load tests
./scripts/run_load_tests.sh
```

### 3. Production Monitoring

Monitor performance metrics in production:

- CloudWatch dashboards for API latency
- Custom metrics for cache hit rate
- Alerting for performance degradation

## Performance Optimization Checklist

### Database Optimization

- [x] Connection pooling configured (20 connections)
- [x] PgBouncer for connection management
- [x] Read replicas for query distribution
- [x] HNSW index on vector embeddings
- [x] Partitioning by user_id for data isolation
- [x] Regular ANALYZE and VACUUM

### Caching Optimization

- [x] Redis cluster with 3 shards
- [x] LRU eviction policy
- [x] Exact match cache for common queries
- [x] Semantic cache with 0.95 similarity threshold
- [x] TTL of 3600 seconds (1 hour)

### API Optimization

- [x] Async request handling with FastAPI
- [x] Connection pooling for external services
- [x] Request timeout configuration
- [x] Rate limiting per user
- [x] Response compression

### Vector Search Optimization

- [x] HNSW index for approximate nearest neighbor
- [x] Batch embedding generation (100 chunks)
- [x] User-scoped filtering at query level
- [x] Similarity threshold filtering (0.7 default)
- [x] Top-K limiting (10 default)

## Benchmarking Results

### Baseline Performance (Local Development)

| Operation | P50 | P95 | P99 |
|-----------|-----|-----|-----|
| Document upload | 45ms | 120ms | 180ms |
| Vector search (100 chunks) | 25ms | 45ms | 65ms |
| Vector search (1000 chunks) | 85ms | 150ms | 220ms |
| Cache hit | 5ms | 15ms | 25ms |
| Cache miss | 8ms | 20ms | 35ms |

### Production Performance (Expected)

| Operation | P50 | P95 | P99 |
|-----------|-----|-----|-----|
| Document upload | 100ms | 300ms | 450ms |
| Vector search | 150ms | 350ms | 480ms |
| RAG query (cache hit) | 500ms | 1500ms | 1900ms |
| RAG query (cache miss) | 2500ms | 4200ms | 4800ms |
| Flashcard review | 30ms | 80ms | 95ms |

## Troubleshooting Performance Issues

### High Latency

**Symptoms:**
- P95 latency exceeds thresholds
- Slow response times reported by users

**Diagnosis:**
```bash
# Check database query performance
psql -c "SELECT * FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 10;"

# Check connection pool utilization
psql -c "SELECT count(*) FROM pg_stat_activity;"

# Check cache hit rate
redis-cli INFO stats | grep hit_rate
```

**Solutions:**
- Add database indexes
- Increase connection pool size
- Optimize slow queries
- Scale read replicas
- Increase cache TTL

### Low Cache Hit Rate

**Symptoms:**
- Cache hit rate < 30%
- High LLM API costs

**Diagnosis:**
```bash
# Check cache statistics
curl http://localhost:8000/api/metrics/cache

# Check cache size
redis-cli DBSIZE
```

**Solutions:**
- Increase cache TTL
- Lower similarity threshold (0.95 → 0.90)
- Increase cache memory limit
- Implement query normalization
- Pre-warm cache with common queries

### High Error Rate

**Symptoms:**
- Error rate > 1%
- 500/503 errors in logs

**Diagnosis:**
```bash
# Check error logs
tail -f logs/api.log | grep ERROR

# Check database connections
psql -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY state;"

# Check Redis health
redis-cli PING
```

**Solutions:**
- Implement circuit breaker pattern
- Add retry logic with exponential backoff
- Scale database connections
- Add health checks
- Implement graceful degradation

## Performance Testing Best Practices

### 1. Test Realistic Scenarios

- Use realistic data sizes (documents, chunks, queries)
- Simulate actual user behavior patterns
- Test with production-like data distribution

### 2. Measure What Matters

- Focus on P95/P99 latency, not just averages
- Track error rates alongside latency
- Monitor resource utilization (CPU, memory, connections)

### 3. Test Under Load

- Test with concurrent users, not sequential requests
- Gradually increase load to find breaking points
- Test sustained load, not just burst traffic

### 4. Automate Testing

- Run performance tests in CI/CD pipeline
- Set up automated alerts for regressions
- Track performance trends over time

### 5. Test in Production-Like Environment

- Use same database configuration
- Use same network topology
- Use same resource limits

## Continuous Performance Monitoring

### Metrics to Track

1. **API Latency**
   - P50, P95, P99 for each endpoint
   - Track trends over time
   - Alert on regressions

2. **Cache Performance**
   - Hit rate percentage
   - Average lookup time
   - Eviction rate

3. **Database Performance**
   - Query execution time
   - Connection pool utilization
   - Index usage statistics

4. **System Resources**
   - CPU utilization
   - Memory usage
   - Network throughput
   - Disk I/O

### Alerting Thresholds

```yaml
alerts:
  - name: high_api_latency
    condition: p95_latency > 5000ms
    severity: critical

  - name: low_cache_hit_rate
    condition: hit_rate < 30%
    severity: warning

  - name: high_error_rate
    condition: error_rate > 1%
    severity: critical

  - name: database_connection_pool_high
    condition: pool_utilization > 80%
    severity: warning
```

## Performance Testing Roadmap

### Phase 1: Baseline (Completed)
- [x] Unit performance tests
- [x] Load testing script
- [x] Performance documentation

### Phase 2: Integration (In Progress)
- [ ] CI/CD integration
- [ ] Automated regression detection
- [ ] Performance dashboards

### Phase 3: Advanced (Planned)
- [ ] Chaos engineering tests
- [ ] Multi-region load testing
- [ ] Performance profiling tools
- [ ] Automated optimization recommendations

## References

- [Requirements Document](../requirements.md) - Performance requirements
- [Design Document](../design.md) - Performance considerations
- [Monitoring Guide](./MONITORING.md) - Production monitoring
- [Database Optimization](./DATABASE_POOLING.md) - Database performance
- [Vector Search Optimization](./VECTOR_SEARCH_OPTIMIZATION.md) - Search performance
- [Caching Strategy](./TASK_16.3_SUMMARY.md) - Cache optimization
