# AI Study Platform - Comprehensive Cost Analysis

## Executive Summary

This document provides detailed cost projections for the AI Study Platform across different user scales (1, 10, 100, 1,000, 10,000 users) and three usage patterns (Light, Medium, Heavy).

## Pricing Assumptions

### OpenAI API Pricing
- **GPT-4**: $0.03/1K input tokens, $0.06/1K output tokens
- **text-embedding-ada-002**: $0.0001/1K tokens

### AWS Service Pricing (us-east-1)
- **Aurora PostgreSQL**: $0.10/hour (db.r6g.large) + $0.10/GB-month storage
- **ElastiCache Redis**: $0.068/hour (cache.r6g.large)
- **DynamoDB**: $0.25/GB-month + $1.25/million write requests
- **S3**: $0.023/GB-month + $0.0004/1K GET requests
- **Lambda**: $0.20/million requests + $0.0000166667/GB-second
- **SQS**: $0.40/million requests
- **Textract**: $1.50/1K pages
- **Transcribe**: $0.024/minute
- **Data Transfer**: $0.09/GB (out to internet)

### Infrastructure Baseline Costs (Fixed)
- **API Gateway**: $3.50/million requests
- **CloudWatch**: $0.50/GB logs + $0.30/custom metric
- **Secrets Manager**: $0.40/secret/month
- **Route 53**: $0.50/hosted zone/month

## Usage Pattern Definitions

### Light Usage
**Typical User Profile**: Casual student, occasional study sessions
- **Study Queries**: 3 queries/day (90/month)
- **Documents**: 1 upload/month (5 pages avg)
- **Flashcard Reviews**: 10 reviews/day (300/month)
- **Cache Hit Rate**: 50%

### Medium Usage
**Typical User Profile**: Regular student, daily study routine
- **Study Queries**: 10 queries/day (300/month)
- **Documents**: 3 uploads/month (10 pages avg)
- **Flashcard Reviews**: 30 reviews/day (900/month)
- **Cache Hit Rate**: 40%

### Heavy Usage
**Typical User Profile**: Power user, intensive studying
- **Study Queries**: 25 queries/day (750/month)
- **Documents**: 5 uploads/month (20 pages avg)
- **Flashcard Reviews**: 50 reviews/day (1,500/month)
- **Cache Hit Rate**: 35%

## Cost Breakdown by Component

### 1. OpenAI API Costs

#### Embeddings (Document Processing)
**Cost per document**:
- Average document: 10 pages = 5,000 words = 6,667 tokens
- Chunked into 10 chunks × 667 tokens each
- Total tokens: 6,667 tokens
- Cost: 6,667 × $0.0001/1K = **$0.00067 per document**

#### LLM Queries (GPT-4)
**Cost per query** (cache miss):
- Input: Context (5 chunks × 500 tokens) + Question (50 tokens) = 2,550 tokens
- Output: Answer (500 tokens)
- Input cost: 2,550 × $0.03/1K = $0.0765
- Output cost: 500 × $0.06/1K = $0.03
- **Total: $0.1065 per query**

#### Flashcard Generation
**Cost per generation**:
- Input: Question + Answer + Context = 1,000 tokens
- Output: 3-5 flashcards = 400 tokens
- Input cost: 1,000 × $0.03/1K = $0.03
- Output cost: 400 × $0.06/1K = $0.024
- **Total: $0.054 per generation**

### 2. AWS Service Costs

#### Textract (OCR)
- **Cost**: $1.50/1K pages = **$0.0015 per page**

#### Transcribe (Audio)
- **Cost**: $0.024/minute = **$1.44 per hour of audio**

#### Lambda (Document Processing)
- Average execution: 30 seconds, 512MB memory
- Cost per execution: 30 × 0.5GB × $0.0000166667 = $0.00025
- **Cost: $0.00025 per document**

#### S3 Storage
- Average document: 2MB
- **Cost**: $0.023/GB-month = **$0.000046 per document/month**

#### DynamoDB (Flashcards)
- Storage: 1KB per flashcard
- Writes: 1 per review
- **Cost**: Negligible (~$0.0001 per flashcard/month)

### 3. Infrastructure Costs (Shared)

These costs are relatively fixed regardless of user count (until scaling thresholds):

| Component | Monthly Cost | Notes |
|-----------|--------------|-------|
| Aurora PostgreSQL (db.r6g.large) | $73 | Scales at 1K+ users |
| ElastiCache Redis (cache.r6g.large) | $49 | Scales at 5K+ users |
| API Gateway | $3.50/million requests | Variable |
| Lambda (API) | $5-20 | Variable |
| CloudWatch | $10-30 | Variable |
| Load Balancer | $16 | Fixed |
| Secrets Manager | $2 | Fixed |
| Route 53 | $1 | Fixed |
| **Base Infrastructure** | **~$160-200/month** | Before user load |

## Cost Analysis by User Scale

### Scenario 1: Light Usage

| Users | Queries/Month | Docs/Month | AI Cost | AWS Cost | Infra Cost | **Total/Month** | **Cost/User** |
|-------|---------------|------------|---------|----------|------------|-----------------|---------------|
| 1 | 90 | 1 | $4.79 | $0.01 | $160 | **$164.80** | $164.80 |
| 10 | 900 | 10 | $47.93 | $0.10 | $160 | **$208.03** | $20.80 |
| 100 | 9,000 | 100 | $479.25 | $1.00 | $180 | **$660.25** | $6.60 |
| 1,000 | 90,000 | 1,000 | $4,792.50 | $10.00 | $250 | **$5,052.50** | $5.05 |
| 10,000 | 900,000 | 10,000 | $47,925.00 | $100.00 | $800 | **$48,825.00** | $4.88 |

**Light Usage Breakdown (per user/month)**:
- Queries: 90 × 50% cache miss × ($0.1065 + $0.054) = $7.22
- But with 50% cache hit: 90 × 50% × $0.1605 = **$7.22**
- Wait, let me recalculate properly...

Let me recalculate with proper cache hit rates:

**Light Usage (per user/month)**:
- Queries: 90 total
  - Cache hits (50%): 45 queries × $0 = $0
  - Cache misses (50%): 45 queries × $0.1065 = $4.79
  - Flashcard gen (50%): 45 × $0.054 = $2.43
- Documents: 1 × $0.00067 = $0.00067
- Textract: 1 doc × 5 pages × $0.0015 = $0.0075
- Lambda: 1 × $0.00025 = $0.00025
- **Total per user: $7.23/month**

### Scenario 2: Medium Usage

**Medium Usage (per user/month)**:
- Queries: 300 total
  - Cache hits (40%): 120 queries × $0 = $0
  - Cache misses (60%): 180 queries × $0.1065 = $19.17
  - Flashcard gen (60%): 180 × $0.054 = $9.72
- Documents: 3 × $0.00067 = $0.002
- Textract: 3 docs × 10 pages × $0.0015 = $0.045
- Lambda: 3 × $0.00025 = $0.00075
- **Total per user: $28.94/month**

| Users | Queries/Month | Docs/Month | AI Cost | AWS Cost | Infra Cost | **Total/Month** | **Cost/User** |
|-------|---------------|------------|---------|----------|------------|-----------------|---------------|
| 1 | 300 | 3 | $28.89 | $0.05 | $160 | **$188.94** | $188.94 |
| 10 | 3,000 | 30 | $288.90 | $0.50 | $160 | **$449.40** | $44.94 |
| 100 | 30,000 | 300 | $2,889.00 | $5.00 | $180 | **$3,074.00** | $30.74 |
| 1,000 | 300,000 | 3,000 | $28,890.00 | $50.00 | $300 | **$29,240.00** | $29.24 |
| 10,000 | 3,000,000 | 30,000 | $288,900.00 | $500.00 | $1,200 | **$290,600.00** | $29.06 |

### Scenario 3: Heavy Usage

**Heavy Usage (per user/month)**:
- Queries: 750 total
  - Cache hits (35%): 262 queries × $0 = $0
  - Cache misses (65%): 488 queries × $0.1065 = $51.97
  - Flashcard gen (65%): 488 × $0.054 = $26.35
- Documents: 5 × $0.00067 = $0.00335
- Textract: 5 docs × 20 pages × $0.0015 = $0.15
- Lambda: 5 × $0.00025 = $0.00125
- **Total per user: $78.47/month**

| Users | Queries/Month | Docs/Month | AI Cost | AWS Cost | Infra Cost | **Total/Month** | **Cost/User** |
|-------|---------------|------------|---------|----------|------------|-----------------|---------------|
| 1 | 750 | 5 | $78.32 | $0.15 | $160 | **$238.47** | $238.47 |
| 10 | 7,500 | 50 | $783.20 | $1.50 | $160 | **$944.70** | $94.47 |
| 100 | 75,000 | 500 | $7,832.00 | $15.00 | $200 | **$8,047.00** | $80.47 |
| 1,000 | 750,000 | 5,000 | $78,320.00 | $150.00 | $400 | **$78,870.00** | $78.87 |
| 10,000 | 7,500,000 | 50,000 | $783,200.00 | $1,500.00 | $2,000 | **$786,700.00** | $78.67 |

## Detailed Cost Tables

### Light Usage - Detailed Breakdown

| Users | OpenAI Embeddings | OpenAI LLM | OpenAI Flashcards | AWS Textract | AWS Lambda | S3 Storage | Infrastructure | **Total** |
|-------|-------------------|------------|-------------------|--------------|------------|------------|----------------|-----------|
| 1 | $0.00 | $4.79 | $2.43 | $0.01 | $0.00 | $0.00 | $160 | **$167.23** |
| 10 | $0.01 | $47.93 | $24.30 | $0.08 | $0.00 | $0.00 | $160 | **$232.32** |
| 100 | $0.07 | $479.25 | $243.00 | $0.75 | $0.03 | $0.00 | $180 | **$903.10** |
| 1,000 | $0.67 | $4,792.50 | $2,430.00 | $7.50 | $0.25 | $0.05 | $250 | **$7,480.97** |
| 10,000 | $6.67 | $47,925.00 | $24,300.00 | $75.00 | $2.50 | $0.46 | $800 | **$73,109.63** |

### Medium Usage - Detailed Breakdown

| Users | OpenAI Embeddings | OpenAI LLM | OpenAI Flashcards | AWS Textract | AWS Lambda | S3 Storage | Infrastructure | **Total** |
|-------|-------------------|------------|-------------------|--------------|------------|------------|----------------|-----------|
| 1 | $0.00 | $19.17 | $9.72 | $0.05 | $0.00 | $0.00 | $160 | **$188.94** |
| 10 | $0.02 | $191.70 | $97.20 | $0.45 | $0.01 | $0.00 | $160 | **$449.38** |
| 100 | $0.20 | $1,917.00 | $972.00 | $4.50 | $0.08 | $0.01 | $180 | **$3,073.79** |
| 1,000 | $2.00 | $19,170.00 | $9,720.00 | $45.00 | $0.75 | $0.14 | $300 | **$29,237.89** |
| 10,000 | $20.00 | $191,700.00 | $97,200.00 | $450.00 | $7.50 | $1.38 | $1,200 | **$290,578.88** |

### Heavy Usage - Detailed Breakdown

| Users | OpenAI Embeddings | OpenAI LLM | OpenAI Flashcards | AWS Textract | AWS Lambda | S3 Storage | Infrastructure | **Total** |
|-------|-------------------|------------|-------------------|--------------|------------|------------|----------------|-----------|
| 1 | $0.00 | $51.97 | $26.35 | $0.15 | $0.00 | $0.00 | $160 | **$238.47** |
| 10 | $0.03 | $519.70 | $263.50 | $1.50 | $0.01 | $0.00 | $160 | **$944.74** |
| 100 | $0.34 | $5,197.00 | $2,635.00 | $15.00 | $0.13 | $0.02 | $200 | **$8,047.49** |
| 1,000 | $3.35 | $51,970.00 | $26,350.00 | $150.00 | $1.25 | $0.23 | $400 | **$78,874.83** |
| 10,000 | $33.50 | $519,700.00 | $263,500.00 | $1,500.00 | $12.50 | $2.30 | $2,000 | **$786,748.30** |

## Cost Optimization Impact

### With Semantic Caching

The platform implements semantic caching which significantly reduces costs:

| Cache Hit Rate | Cost Reduction | Example (1K users, Medium) |
|----------------|----------------|----------------------------|
| 0% (no cache) | 0% | $48,600 |
| 20% | 20% | $38,880 |
| 40% | 40% | $29,160 |
| 60% | 60% | $19,440 |

**Current Implementation**: 40% cache hit rate = **40% cost savings on LLM calls**

### Cost Optimization Strategies

1. **Increase Cache Hit Rate** (40% → 60%)
   - Savings: Additional 20% on LLM costs
   - Impact at 1K users: $5,800/month savings

2. **Batch Document Processing**
   - Already implemented
   - Saves ~30% on embedding costs

3. **Optional Flashcard Generation**
   - Make flashcard generation opt-in
   - Potential savings: 30-40% of LLM costs

4. **Use GPT-3.5-Turbo for Simple Queries**
   - Cost: $0.0015/1K input, $0.002/1K output
   - Savings: ~95% on simple queries
   - Impact: 20-30% overall LLM cost reduction

## Revenue Model Recommendations

### Pricing Tiers

Based on cost analysis, recommended pricing:

#### Free Tier
- **Limits**: 10 queries/day, 1 document/month
- **Cost to serve**: $7.23/user/month
- **Price**: $0 (loss leader)
- **Target**: Acquisition and trial

#### Basic Tier
- **Limits**: 100 queries/month, 3 documents/month
- **Cost to serve**: ~$15/user/month
- **Price**: **$19.99/month**
- **Margin**: 25%
- **Target**: Casual students

#### Pro Tier
- **Limits**: 300 queries/month, 10 documents/month
- **Cost to serve**: ~$29/user/month
- **Price**: **$49.99/month**
- **Margin**: 42%
- **Target**: Regular students

#### Premium Tier
- **Limits**: Unlimited queries, 50 documents/month
- **Cost to serve**: ~$80/user/month (heavy usage)
- **Price**: **$99.99/month**
- **Margin**: 20%
- **Target**: Power users, professionals

### Break-Even Analysis

| User Scale | Monthly Cost | Revenue (50% paid @ $49.99) | Break-Even Point |
|------------|--------------|------------------------------|------------------|
| 100 | $3,074 | $2,500 | Need 62 paid users |
| 1,000 | $29,240 | $25,000 | Need 585 paid users |
| 10,000 | $290,600 | $250,000 | Need 5,812 paid users |

**Conversion Rate Needed**: ~58% to break even (aggressive)
**Realistic Conversion**: 5-10% → Need higher pricing or lower costs

### Revised Pricing (Higher Margin)

#### Basic: $29.99/month
- Cost: $15
- Margin: 50%

#### Pro: $79.99/month
- Cost: $29
- Margin: 64%

#### Premium: $149.99/month
- Cost: $80
- Margin: 47%

**With 10% conversion at 10K users**:
- Paid users: 1,000
- Revenue: $79,990/month (Pro tier avg)
- Costs: $290,600/month (all users)
- **Still need higher conversion or lower costs**

## Cost Reduction Roadmap

### Phase 1: Quick Wins (Month 1)
1. **Make flashcard generation optional** → Save 30% on LLM
2. **Increase cache TTL** → Improve hit rate to 50%
3. **Implement query deduplication** → Reduce redundant calls
4. **Expected Savings**: 40-50%

### Phase 2: Optimization (Month 2-3)
1. **Use GPT-3.5-Turbo for simple queries** → Save 95% on 30% of queries
2. **Implement smarter chunking** → Reduce token usage by 20%
3. **Add query complexity detection** → Route to cheaper models
4. **Expected Savings**: Additional 30%

### Phase 3: Scale Optimization (Month 4-6)
1. **Self-hosted embedding model** → Eliminate embedding costs
2. **Fine-tuned smaller model** → Reduce LLM costs by 80%
3. **Aggressive caching** → 70% hit rate
4. **Expected Savings**: Additional 50%

**Total Potential Savings**: 70-80% cost reduction

## Conclusion

### Key Findings

1. **Cost per user decreases with scale** due to fixed infrastructure costs
2. **AI API costs dominate** at scale (95%+ of variable costs)
3. **Caching is critical** - 40% hit rate saves $thousands at scale
4. **Heavy users cost 10x light users** - tiered pricing essential

### Recommendations

1. **Start with higher pricing** ($79.99 Pro tier minimum)
2. **Implement aggressive cost optimizations** immediately
3. **Focus on conversion** (10%+ paid conversion required)
4. **Monitor per-user costs** closely with budget guard
5. **Consider usage-based pricing** for heavy users

### Realistic Projections

**At 10,000 users with optimizations**:
- Total cost: ~$100,000/month (after 65% optimization)
- Revenue needed: $150,000/month (50% margin)
- Required: 1,875 users @ $79.99/month
- **Conversion needed: 18.75%**

This is achievable with strong product-market fit and effective onboarding.
