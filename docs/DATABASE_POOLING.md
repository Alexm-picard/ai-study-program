# Database Connection Pooling Configuration

This document describes the database connection pooling setup for the AI Study Platform, implementing Requirements 16.1 and 16.2 for performance optimization.

## Overview

The system implements a three-tier connection pooling strategy:

1. **SQLAlchemy Connection Pool** - Application-level pooling
2. **PgBouncer** - Database proxy-level pooling
3. **Read Replicas** - Query load distribution

## Architecture

```
┌─────────────────┐
│  FastAPI App    │
│  (20 conns)     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   PgBouncer     │
│  (1000 clients) │
│  (20 pool/db)   │
└────────┬────────┘
         │
    ┌────┴────┐
    ▼         ▼
┌────────┐ ┌────────┐
│Primary │ │Replica │
│  DB    │ │  DB    │
└────────┘ └────────┘
```

## 1. SQLAlchemy Connection Pool

### Configuration

Located in `models/database.py`:

```python
engine = create_engine(
    settings.database_url,
    poolclass=QueuePool,
    pool_size=20,           # Max permanent connections
    max_overflow=10,        # Additional connections when needed
    pool_timeout=30,        # Wait time for connection (seconds)
    pool_recycle=3600,      # Recycle connections after 1 hour
    pool_pre_ping=True,     # Verify connections before use
)
```

### Key Parameters

- **pool_size**: 20 connections (as specified in requirements)
- **max_overflow**: 10 additional connections for burst traffic
- **pool_timeout**: 30 seconds before raising timeout error
- **pool_recycle**: 3600 seconds (1 hour) to prevent stale connections
- **pool_pre_ping**: Validates connections before use

### Usage

```python
from models.database import get_db, get_read_replica_db

# For write operations (use primary database)
def create_document(db: Session = Depends(get_db)):
    # Write operations here
    pass

# For read operations (use read replica if available)
def get_documents(db: Session = Depends(get_read_replica_db)):
    # Read-only operations here
    pass
```

### Monitoring

Get pool statistics:

```python
from models.database import get_pool_stats

stats = get_pool_stats()
# Returns: {
#   "pool_size": 20,
#   "checked_out": 5,
#   "overflow": 2,
#   "total_connections": 22,
#   "available": 15
# }
```

## 2. PgBouncer Configuration

### Setup

PgBouncer acts as a connection pooler between the application and PostgreSQL, allowing many client connections to share a smaller pool of database connections.

### Configuration Files

- **config/pgbouncer.ini** - Main configuration
- **config/userlist.txt** - User authentication
- **config/docker-compose.pgbouncer.yml** - Docker setup

### Key Settings

```ini
pool_mode = transaction          # Connection per transaction
max_client_conn = 1000          # Maximum client connections
default_pool_size = 20          # Connections per database
min_pool_size = 10              # Minimum kept open
reserve_pool_size = 5           # Emergency connections
server_lifetime = 3600          # Recycle after 1 hour
server_idle_timeout = 600       # Close idle after 10 minutes
query_timeout = 300             # Query timeout (5 minutes)
```

### Pool Modes

- **session**: Connection assigned for entire client session (default)
- **transaction**: Connection assigned per transaction (recommended)
- **statement**: Connection assigned per statement (most aggressive)

We use **transaction mode** for optimal connection reuse in web applications.

### Starting PgBouncer

```bash
# Start with Docker Compose
cd config
docker-compose -f docker-compose.pgbouncer.yml up -d

# Check status
docker logs ai-study-pgbouncer

# Connect through PgBouncer
psql -h localhost -p 6432 -U studyuser studyplatform
```

### Connecting Application to PgBouncer

Update `.env`:

```bash
# Connect through PgBouncer instead of directly to PostgreSQL
DATABASE_URL=postgresql://studyuser:studypass@localhost:6432/studyplatform
```

### Monitoring PgBouncer

Connect to PgBouncer admin console:

```bash
psql -h localhost -p 6432 -U studyuser pgbouncer
```

Useful commands:

```sql
-- Show pool statistics
SHOW POOLS;

-- Show client connections
SHOW CLIENTS;

-- Show server connections
SHOW SERVERS;

-- Show configuration
SHOW CONFIG;

-- Show statistics
SHOW STATS;

-- Reload configuration
RELOAD;
```

## 3. Read Replica Configuration

### Purpose

Read replicas distribute query load, reducing pressure on the primary database and improving response times for read-heavy operations.

### Setup

The read replica is configured using PostgreSQL streaming replication.

#### Configuration Files

- **config/postgres-primary.conf** - Primary database settings
- **config/postgres-replica.conf** - Replica database settings
- **config/setup-replica.sh** - Replica initialization script

#### Starting with Read Replica

```bash
# Start with replica enabled
cd config
docker-compose -f docker-compose.pgbouncer.yml --profile with-replica up -d
```

#### Application Configuration

Update `.env`:

```bash
# Primary database (for writes)
DATABASE_URL=postgresql://studyuser:studypass@localhost:6432/studyplatform

# Read replica (for reads)
DATABASE_READ_REPLICA_URL=postgresql://studyuser:studypass@localhost:5433/studyplatform
```

### Usage Pattern

```python
from fastapi import Depends
from sqlalchemy.orm import Session
from models.database import get_db, get_read_replica_db

# Write operations - use primary
@app.post("/documents")
def create_document(db: Session = Depends(get_db)):
    # INSERT, UPDATE, DELETE operations
    pass

# Read operations - use replica
@app.get("/documents")
def list_documents(db: Session = Depends(get_read_replica_db)):
    # SELECT operations only
    pass

# Complex queries - use replica
@app.post("/study/query")
def rag_query(db: Session = Depends(get_read_replica_db)):
    # Vector search and other read operations
    pass
```

### Monitoring Replication

Check replication status on primary:

```sql
SELECT * FROM pg_stat_replication;
```

Check replication lag on replica:

```sql
SELECT
    now() - pg_last_xact_replay_timestamp() AS replication_lag;
```

## Performance Targets

Based on Requirements 16.1 and 16.2:

| Operation | Target Latency | Configuration Impact |
|-----------|---------------|---------------------|
| Document Upload API | < 500ms | SQLAlchemy pool + PgBouncer |
| RAG Query (cache hit) | < 2 seconds | Read replica + connection pooling |
| RAG Query (cache miss) | < 5 seconds | Read replica for vector search |
| Vector Search | < 500ms | Read replica + HNSW index |
| Flashcard Retrieval | < 200ms | Read replica + DynamoDB |
| Review Submission | < 100ms | Primary DB + optimized pool |

## Troubleshooting

### Connection Pool Exhausted

**Symptom**: `TimeoutError: QueuePool limit of size 20 overflow 10 reached`

**Solutions**:
1. Check for connection leaks (unclosed sessions)
2. Increase `pool_size` or `max_overflow`
3. Reduce `pool_timeout` to fail faster
4. Enable PgBouncer to handle more clients

### PgBouncer Connection Issues

**Symptom**: `FATAL: no more connections allowed`

**Solutions**:
1. Increase `max_client_conn` in pgbouncer.ini
2. Increase `default_pool_size` for more database connections
3. Check `max_connections` in PostgreSQL configuration

### Replication Lag

**Symptom**: Read replica returns stale data

**Solutions**:
1. Check network connectivity between primary and replica
2. Increase `wal_keep_size` on primary
3. Monitor `pg_stat_replication` for lag
4. Consider using synchronous replication for critical reads

### High Connection Count

**Symptom**: PostgreSQL `max_connections` reached

**Solutions**:
1. Ensure PgBouncer is being used
2. Check for connection leaks in application code
3. Reduce `pool_size` in SQLAlchemy
4. Enable connection recycling (`pool_recycle`)

## Best Practices

1. **Always use connection pooling** - Never create connections per request
2. **Close sessions properly** - Use context managers or dependency injection
3. **Use read replicas for queries** - Reduce load on primary database
4. **Monitor pool statistics** - Track connection usage and adjust as needed
5. **Set appropriate timeouts** - Prevent hanging connections
6. **Recycle connections** - Prevent stale connection issues
7. **Use PgBouncer in production** - Handle connection spikes efficiently
8. **Test under load** - Verify pool settings handle peak traffic

## Production Deployment

### AWS Aurora PostgreSQL

For production deployment on AWS Aurora:

1. **Primary Instance**: db.r6g.xlarge or larger
2. **Read Replicas**: 2+ instances for high availability
3. **Connection Pooling**: Use RDS Proxy or PgBouncer
4. **Monitoring**: Enable Enhanced Monitoring and Performance Insights

### Environment Variables

```bash
# Production settings
DATABASE_URL=postgresql://user:pass@aurora-cluster.region.rds.amazonaws.com:5432/studyplatform
DATABASE_READ_REPLICA_URL=postgresql://user:pass@aurora-cluster-ro.region.rds.amazonaws.com:5432/studyplatform

# Connection pool settings (already configured in code)
# pool_size=20, max_overflow=10, pool_recycle=3600
```

### Monitoring Alerts

Set up alerts for:
- Connection pool utilization > 80%
- PgBouncer client connections > 800
- Replication lag > 10 seconds
- Query latency P95 > 5 seconds

## References

- [SQLAlchemy Connection Pooling](https://docs.sqlalchemy.org/en/14/core/pooling.html)
- [PgBouncer Documentation](https://www.pgbouncer.org/usage.html)
- [PostgreSQL Replication](https://www.postgresql.org/docs/current/warm-standby.html)
- [AWS Aurora Best Practices](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.BestPractices.html)
