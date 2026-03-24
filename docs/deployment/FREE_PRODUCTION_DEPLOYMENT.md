# Free Production Deployment Guide

## Overview

This master guide walks you through deploying the entire AI Study Platform to free-tier production services. Follow these steps in order for a complete zero-cost deployment.

## Total Cost: $0/month

All services used are completely free within their generous free tiers:

| Service | Purpose | Free Tier | Cost |
|---------|---------|-----------|------|
| Neon PostgreSQL | Database + pgvector | 0.5 GB storage | $0 |
| Upstash Redis | Caching | 256 MB, 10K commands/day | $0 |
| AWS S3 | Document storage | 5 GB, 20K GET, 2K PUT | $0 |
| AWS SQS | Message queue | 1M requests/month | $0 |
| AWS DynamoDB | Flashcards | 25 GB, 25 RCU/WCU | $0 |
| Cloudflare Workers AI | LLM + Embeddings | 10K requests/day | $0 |
| Render | Backend hosting | 750 hours/month | $0 |
| Vercel | Frontend hosting | 100 GB bandwidth | $0 |
| **Total** | | | **$0/month** |

## Prerequisites

- GitHub account
- Email address for service signups
- Basic command line knowledge
- 2-3 hours for complete setup

## Deployment Checklist

- [ ] 1. Set up Neon PostgreSQL
- [ ] 2. Set up Upstash Redis
- [ ] 3. Configure AWS services (S3, SQS, DynamoDB)
- [ ] 4. Configure Cloudflare Workers AI
- [ ] 5. Deploy backend to Render
- [ ] 6. Deploy frontend to Vercel
- [ ] 7. Run database migrations
- [ ] 8. Test end-to-end functionality

## Step-by-Step Deployment

### Step 1: Set Up Neon PostgreSQL (15 minutes)

**Purpose**: Database with pgvector for vector similarity search

**Guide**: [NEON_POSTGRESQL_SETUP.md](./NEON_POSTGRESQL_SETUP.md)

**Quick Steps**:
1. Create account at [neon.tech](https://neon.tech)
2. Create project: `ai-study-platform`
3. Copy connection string
4. Enable pgvector extension
5. Test connection

**Save for later**:
```bash
DATABASE_URL=postgresql://user:pass@ep-xxx.us-east-2.aws.neon.tech/neondb?sslmode=require
```

### Step 2: Set Up Upstash Redis (10 minutes)

**Purpose**: Semantic caching to reduce LLM costs

**Guide**: [UPSTASH_REDIS_SETUP.md](./UPSTASH_REDIS_SETUP.md)

**Quick Steps**:
1. Create account at [upstash.com](https://upstash.com)
2. Create database: `ai-study-platform-cache`
3. Copy connection string
4. Test connection

**Save for later**:
```bash
REDIS_URL=rediss://default:pass@endpoint.upstash.io:6379
```

### Step 3: Configure AWS Services (20 minutes)

**Purpose**: Document storage (S3), processing queue (SQS), flashcards (DynamoDB)

**Guide**: [AWS_FREE_TIER_SETUP.md](./AWS_FREE_TIER_SETUP.md)

**Quick Steps**:
1. Create AWS account (if needed)
2. Configure AWS CLI
3. Run setup script:
```bash
./scripts/setup-aws-services.sh
```
4. Test services:
```bash
python scripts/test_aws_services.py
```

**Save for later**:
```bash
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
S3_BUCKET_NAME=ai-study-platform-docs-...
SQS_QUEUE_NAME=document-processing-queue
DYNAMODB_FLASHCARDS_TABLE=flashcards
DYNAMODB_IDEMPOTENCY_TABLE=processing-idempotency
```

### Step 4: Configure Cloudflare Workers AI (10 minutes)

**Purpose**: Free LLM and embedding models

**Guide**: [CLOUDFLARE_WORKERS_AI_SETUP.md](./CLOUDFLARE_WORKERS_AI_SETUP.md)

**Quick Steps**:
1. Create account at [cloudflare.com](https://dash.cloudflare.com/sign-up)
2. Get Account ID from dashboard
3. Create API token with Workers AI permissions
4. Test access:
```bash
python scripts/test_cloudflare_ai.py
```

**Save for later**:
```bash
CLOUDFLARE_ACCOUNT_ID=...
CLOUDFLARE_API_TOKEN=...
```

### Step 5: Deploy Backend to Render (20 minutes)

**Purpose**: Host FastAPI backend

**Guide**: [RENDER_DEPLOYMENT.md](./RENDER_DEPLOYMENT.md)

**Quick Steps**:
1. Create account at [render.com](https://render.com)
2. Connect GitHub repository
3. Create Web Service from `render.yaml`
4. Add all environment variables from Steps 1-4
5. Deploy and wait for build
6. Run database migrations in Render Shell:
```bash
alembic upgrade head
```
7. Test health endpoint:
```bash
curl https://your-app.onrender.com/health
```

**Save for later**:
```bash
BACKEND_URL=https://your-app.onrender.com
```

### Step 6: Deploy Frontend to Vercel (15 minutes)

**Purpose**: Host React frontend

**Guide**: [VERCEL_DEPLOYMENT.md](./VERCEL_DEPLOYMENT.md)

**Quick Steps**:
1. Create account at [vercel.com](https://vercel.com)
2. Import GitHub repository
3. Configure build settings:
   - Build Command: `cd frontend && npm run build`
   - Output Directory: `frontend/dist`
4. Add environment variable:
```bash
VITE_API_URL=https://your-app.onrender.com
```
5. Deploy and wait for build
6. Test frontend:
```bash
open https://your-app.vercel.app
```

### Step 7: Verify Deployment (10 minutes)

**Test each component**:

1. **Database**:
```bash
export DATABASE_URL="your-neon-url"
python scripts/test_neon_connection.py
```

2. **Redis**:
```bash
export REDIS_URL="your-upstash-url"
python scripts/test_upstash_connection.py
```

3. **AWS Services**:
```bash
export S3_BUCKET_NAME="your-bucket"
python scripts/test_aws_services.py
```

4. **Cloudflare AI**:
```bash
export CLOUDFLARE_ACCOUNT_ID="your-id"
export CLOUDFLARE_API_TOKEN="your-token"
python scripts/test_cloudflare_ai.py
```

5. **Backend API**:
```bash
curl https://your-app.onrender.com/health
```

6. **Frontend**:
```bash
open https://your-app.vercel.app
```

### Step 8: End-to-End Testing (15 minutes)

**Test complete user flow**:

1. **Register User**:
   - Go to frontend
   - Click "Sign Up"
   - Create account

2. **Upload Document**:
   - Login
   - Upload a PDF or text file
   - Wait for processing (check backend logs)

3. **Ask Question**:
   - Go to Study page
   - Ask a question about your document
   - Verify AI response

4. **Review Flashcards**:
   - Go to Flashcards page
   - Review generated flashcards
   - Submit answers

5. **Check Logs**:
   - Render: Check backend logs for errors
   - Vercel: Check frontend logs
   - Browser: Check console for errors

## Environment Variables Summary

Create a `.env.production` file with all variables:

```bash
# Database
DATABASE_URL=postgresql://user:pass@ep-xxx.us-east-2.aws.neon.tech/neondb?sslmode=require

# Redis
REDIS_URL=rediss://default:pass@endpoint.upstash.io:6379

# AWS
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
S3_BUCKET_NAME=ai-study-platform-docs-...
SQS_QUEUE_NAME=document-processing-queue
DYNAMODB_FLASHCARDS_TABLE=flashcards
DYNAMODB_IDEMPOTENCY_TABLE=processing-idempotency

# Cloudflare Workers AI
CLOUDFLARE_ACCOUNT_ID=...
CLOUDFLARE_API_TOKEN=...

# Application
ENVIRONMENT=production
SECRET_KEY=your-secret-key-here-change-in-production
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=30

# Storage Limits
FREE_TIER_STORAGE_LIMIT=104857600
PREMIUM_TIER_STORAGE_LIMIT=10737418240

# Rate Limiting
RATE_LIMIT_PER_MINUTE=100
UPLOAD_RATE_LIMIT_PER_HOUR=10
```

## Monitoring and Maintenance

### Daily Checks

1. **Render Dashboard**: Check backend is running
2. **Vercel Dashboard**: Check frontend is deployed
3. **Neon Dashboard**: Monitor database size (< 0.5 GB)
4. **Upstash Dashboard**: Monitor Redis usage (< 10K commands/day)
5. **AWS Console**: Check S3 storage (< 5 GB)
6. **Cloudflare Dashboard**: Monitor AI requests (< 10K/day)

### Weekly Tasks

1. Check error logs in Render
2. Review Vercel analytics
3. Monitor AWS costs (should be $0)
4. Test critical user flows

### Monthly Tasks

1. Review all service usage
2. Rotate credentials (every 90 days)
3. Update dependencies
4. Backup database

## Staying Within Free Tiers

### Neon PostgreSQL (0.5 GB limit)

- Delete old documents regularly
- Run `VACUUM` to reclaim space
- Monitor with: `SELECT pg_size_pretty(pg_database_size('neondb'))`

### Upstash Redis (10K commands/day)

- Implement caching strategically
- Use appropriate TTLs
- Monitor daily usage in dashboard

### AWS S3 (5 GB limit)

- Compress files before upload
- Delete old documents
- Use lifecycle policies

### Cloudflare Workers AI (10K requests/day)

- Implement semantic caching
- Batch embedding requests
- Rate limit users

### Render (750 hours/month)

- Use UptimeRobot to prevent sleep
- Optimize startup time
- Monitor memory usage (< 512 MB)

### Vercel (100 GB bandwidth)

- Optimize images
- Enable caching
- Use code splitting

## Troubleshooting

### Backend Not Responding

1. Check Render logs for errors
2. Verify all environment variables are set
3. Test database connection
4. Check if service is sleeping (free tier)

### Frontend Not Loading

1. Check Vercel deployment status
2. Verify build succeeded
3. Check browser console for errors
4. Verify API URL is correct

### Database Connection Failed

1. Check Neon database is active
2. Verify connection string is correct
3. Check SSL mode: `?sslmode=require`
4. Test with `psql` command

### API Calls Failing

1. Check CORS settings in backend
2. Verify frontend has correct API URL
3. Check network tab in browser
4. Test API directly with curl

### Document Processing Stuck

1. Check SQS queue has messages
2. Verify worker service is running
3. Check AWS credentials are correct
4. Review worker logs in Render

## Upgrading to Paid Plans

When you outgrow free tiers:

| Service | Upgrade Trigger | Cost |
|---------|----------------|------|
| Neon | > 0.5 GB storage | $19/mo |
| Upstash | > 10K commands/day | $10/mo |
| AWS | > Free tier limits | Variable |
| Cloudflare | > 10K requests/day | $0.01/1K |
| Render | Need always-on | $7/mo |
| Vercel | > 100 GB bandwidth | $20/mo |

## Security Checklist

- [ ] All secrets in environment variables
- [ ] HTTPS enabled (automatic)
- [ ] CORS configured correctly
- [ ] Rate limiting enabled
- [ ] Database encryption enabled
- [ ] API tokens rotated regularly
- [ ] Monitoring and alerts set up

## Performance Optimization

1. **Database**: Add indexes, use connection pooling
2. **Redis**: Implement caching, set appropriate TTLs
3. **Backend**: Enable Gzip, optimize queries
4. **Frontend**: Code splitting, image optimization
5. **CDN**: Use Vercel's Edge Network (automatic)

## Backup Strategy

1. **Database**: Neon automatic backups (7 days)
2. **Documents**: S3 versioning enabled
3. **Code**: Git repository
4. **Configuration**: Document all environment variables

## Next Steps

After successful deployment:

1. ✅ Set up custom domain (optional)
2. ✅ Configure Google OAuth (optional)
3. ✅ Enable analytics (Vercel Analytics)
4. ✅ Set up monitoring alerts
5. ✅ Document for your team
6. ✅ Share with users!

## Support Resources

- **Neon**: [docs.neon.tech](https://docs.neon.tech)
- **Upstash**: [docs.upstash.com](https://docs.upstash.com)
- **AWS**: [docs.aws.amazon.com](https://docs.aws.amazon.com)
- **Cloudflare**: [developers.cloudflare.com](https://developers.cloudflare.com)
- **Render**: [render.com/docs](https://render.com/docs)
- **Vercel**: [vercel.com/docs](https://vercel.com/docs)

## Conclusion

You now have a fully functional AI Study Platform running on 100% free infrastructure! 🎉

The platform can handle:
- Hundreds of users
- Thousands of documents
- Millions of API requests per month

All for **$0/month**.

Perfect for:
- Portfolio projects
- Demos and presentations
- MVP validation
- Learning and experimentation
- Small-scale production use

When you're ready to scale, each service has clear upgrade paths with transparent pricing.

Happy deploying! 🚀
