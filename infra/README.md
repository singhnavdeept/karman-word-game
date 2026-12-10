# Kármán Infrastructure (OpenTofu / AWS)

Provisions the modular-monolith infrastructure on AWS:
- VPC with public (ALB/ECS) and private (RDS + ElastiCache) subnets
- RDS PostgreSQL 16 (supports `pgvector` extension via Alembic `0001_initial`)
- ElastiCache Redis 7 (live answer counts, rate limits, validation verdict cache)
- ECR repositories + ECS cluster + Application Load Balancer

## Usage
```bash
cd infra
tofu init
tofu plan -var="db_password=replace-with-strong-password"
tofu apply -var="db_password=replace-with-strong-password"
```
