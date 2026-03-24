# Monitoring and Alerting

This document describes the monitoring and alerting setup for the AI Study Platform.

## Overview

The platform uses a comprehensive monitoring stack:
- **CloudWatch**: Metrics, logs, dashboards, and alarms
- **Sentry**: Error tracking and performance monitoring
- **X-Ray**: Distributed tracing (optional)
- **SNS**: Alert notifications

## CloudWatch Dashboard

### Access

Navigate to: `https://console.aws.amazon.com/cloudwatch/home?region=us-east-1#dashboards:name=ai-study-platform-{environment}`

Or use the URL from CDK output after deployment.

### Widgets

The dashboard includes the following widgets:

#### API Gateway Metrics
- Request count (total, 4xx, 5xx errors)
- Latency (P50, P95, P99)
- Integration latency
- Cache hit/miss ratio

#### Lambda Metrics
- Invocations
- Errors and throttles
- Duration (average, P95, P99)
- Concurrent executions
- Memory utilization

#### SQS Metrics
- Queue depth (visible messages)
- Messages sent/received
- Age of oldest message
- Dead letter queue depth

#### Database Metrics
- Database connections
- CPU utilization
- Read/write IOPS
- Storage usage
- Replication lag (for read replicas)

#### Redis Metrics
- CPU utilization
- Memory usage
- Cache hit rate
- Evictions
- Network bytes in/out

## Alarms

### Critical Alarms

#### High Error Rate
- **Metric**: API Gateway 5xx errors
- **Threshold**: > 10 errors in 10 minutes
- **Action**: SNS notification to on-call team

#### High Latency
- **Metric**: API Gateway latency P95
- **Threshold**: > 5 seconds
- **Action**: SNS notification

#### Lambda Errors
- **Metric**: Lambda function errors
- **Threshold**: > 5 errors in 10 minutes
- **Action**: SNS notification

#### Queue Backlog
- **Metric**: SQS visible messages
- **Threshold**: > 100 messages
- **Action**: SNS notification

#### High Database Connections
- **Metric**: RDS database connections
- **Threshold**: > 800 (80% of max)
- **Action**: SNS notification

### Warning Alarms

#### Elevated 4xx Errors
- **Metric**: API Gateway 4xx errors
- **Threshold**: > 50 errors in 10 minutes
- **Action**: Log to CloudWatch

#### Lambda Throttles
- **Metric**: Lambda throttles
- **Threshold**: > 10 throttles in 10 minutes
- **Action**: SNS notification

#### Cache Miss Rate
- **Metric**: Redis cache hit rate
- **Threshold**: < 30%
- **Action**: Log to CloudWatch

## Sentry Integration

### Setup

1. Create Sentry project at https://sentry.io
2. Get DSN from project settings
3. Store DSN in Secrets Manager:
```bash
aws secretsmanager create-secret \
  --name ai-study-platform/staging/sentry-dsn \
  --secret-string "https://xxx@sentry.io/xxx"
```

### Features

- **Error Tracking**: Automatic capture of exceptions
- **Performance Monitoring**: Transaction tracing
- **Release Tracking**: Track deployments
- **User Context**: Associate errors with users
- **Breadcrumbs**: Event trail leading to errors

### Usage in Code

```python
import sentry_sdk
from sentry_sdk.integrations.aws_lambda import AwsLambdaIntegration

sentry_sdk.init(
    dsn=os.getenv('SENTRY_DSN'),
    environment=os.getenv('SENTRY_ENVIRONMENT'),
    traces_sample_rate=0.1,
    integrations=[AwsLambdaIntegration()],
)

# Errors are automatically captured
# Manual capture:
try:
    risky_operation()
except Exception as e:
    sentry_sdk.capture_exception(e)
```

## Log Aggregation

### CloudWatch Logs

All application logs are sent to CloudWatch Logs with the following structure:

- `/aws/lambda/ai-study-platform-processor-{environment}`: Lambda function logs
- `/aws/rds/cluster/ai-study-platform-{environment}`: Database logs
- `/aws/elasticache/ai-study-platform-{environment}`: Redis logs

### Log Retention

- **Staging**: 7 days
- **Production**: 30 days
- **Audit logs**: 7 years (compliance requirement)

### Log Insights Queries

#### Find errors in last hour
```
fields @timestamp, @message
| filter @message like /ERROR/
| sort @timestamp desc
| limit 100
```

#### API latency analysis
```
fields @timestamp, duration
| filter @type = "REPORT"
| stats avg(duration), max(duration), pct(duration, 95) by bin(5m)
```

#### Failed document processing
```
fields @timestamp, documentId, errorMessage
| filter status = "FAILED"
| sort @timestamp desc
```

## Custom Metrics

### Application Metrics

The application publishes custom metrics to CloudWatch:

```python
import boto3

cloudwatch = boto3.client('cloudwatch')

def publish_metric(metric_name: str, value: float, unit: str = 'Count'):
    """Publish custom metric to CloudWatch."""
    cloudwatch.put_metric_data(
        Namespace='AI-Study-Platform',
        MetricData=[
            {
                'MetricName': metric_name,
                'Value': value,
                'Unit': unit,
                'Timestamp': datetime.utcnow(),
            }
        ]
    )

# Example usage
publish_metric('CacheHitRate', 0.85, 'Percent')
publish_metric('DocumentProcessingTime', 45.2, 'Seconds')
publish_metric('EmbeddingCost', 0.0023, 'None')
```

### Key Metrics

- `CacheHitRate`: Semantic cache hit rate (target: >40%)
- `DocumentProcessingTime`: Average processing time per document
- `EmbeddingCost`: Cost per embedding generation
- `LLMCost`: Cost per LLM query
- `VectorSearchRecall`: Recall@10 for vector search
- `FlashcardRetentionRate`: User retention rate after 30 days

## Alert Routing

### SNS Topic

Alarms are sent to SNS topic: `ai-study-platform-alarms-{environment}`

### Subscriptions

1. **Email**: Immediate notifications to on-call team
2. **Slack**: Integration via webhook (optional)
3. **PagerDuty**: Critical alerts for production (optional)

### Setting up Slack Integration

```bash
# Create Slack webhook at https://api.slack.com/messaging/webhooks
# Subscribe to SNS topic
aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:ACCOUNT:ai-study-platform-alarms-production \
  --protocol https \
  --notification-endpoint https://hooks.slack.com/services/YOUR/WEBHOOK/URL
```

## Performance Monitoring

### Key Performance Indicators (KPIs)

| Metric | Target | Critical Threshold |
|--------|--------|-------------------|
| API Latency P95 | < 2s | > 5s |
| Error Rate | < 0.1% | > 1% |
| Cache Hit Rate | > 40% | < 30% |
| Document Processing Success | > 95% | < 90% |
| Database Connection Pool | < 70% | > 80% |
| Lambda Cold Start Rate | < 5% | > 10% |

### Monitoring Checklist

Daily:
- [ ] Review CloudWatch dashboard
- [ ] Check alarm history
- [ ] Review Sentry errors

Weekly:
- [ ] Analyze performance trends
- [ ] Review cost metrics
- [ ] Check log retention policies

Monthly:
- [ ] Review and update alarm thresholds
- [ ] Analyze user behavior patterns
- [ ] Optimize resource allocation

## Troubleshooting

### High Error Rate

1. Check Sentry for error details
2. Review CloudWatch Logs for stack traces
3. Check recent deployments
4. Verify external service availability (OpenAI, AWS services)

### High Latency

1. Check database query performance
2. Review cache hit rate
3. Check Lambda cold starts
4. Verify network connectivity

### Queue Backlog

1. Check Lambda concurrency limits
2. Review processing errors in DLQ
3. Verify SQS visibility timeout
4. Check document processing success rate

### Database Connection Issues

1. Check connection pool utilization
2. Review long-running queries
3. Verify security group rules
4. Check database CPU and memory

## Runbooks

### Incident Response

1. **Acknowledge**: Acknowledge alarm in PagerDuty/Slack
2. **Assess**: Check CloudWatch dashboard and Sentry
3. **Mitigate**: Apply immediate fix or rollback
4. **Communicate**: Update status page and stakeholders
5. **Resolve**: Verify fix and close incident
6. **Post-mortem**: Document root cause and prevention

### Rollback Procedure

```bash
# Rollback Lambda function
aws lambda update-function-code \
  --function-name ai-study-platform-processor-production \
  --s3-bucket deployments \
  --s3-key previous-version.zip

# Rollback database migration
alembic downgrade -1

# Rollback frontend
aws s3 sync s3://backups/frontend-previous/ s3://ai-study-platform-frontend-production/
aws cloudfront create-invalidation --distribution-id XXX --paths "/*"
```

## References

- [CloudWatch Documentation](https://docs.aws.amazon.com/cloudwatch/)
- [Sentry Documentation](https://docs.sentry.io/)
- [AWS X-Ray Documentation](https://docs.aws.amazon.com/xray/)
- [SNS Documentation](https://docs.aws.amazon.com/sns/)
