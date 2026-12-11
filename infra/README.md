# Kármán Infrastructure (OpenTofu / AWS ECS Fargate)

Provisions the modular-monolith infrastructure on AWS:
- **Networking**: VPC with 2 public subnets (ALB + Fargate tasks — avoids NAT Gateway cost for v1) and 2 private subnets (RDS + ElastiCache)
- **Data**: RDS PostgreSQL 16 (`pgvector` enabled via Alembic `0001_initial`) and ElastiCache Redis 7
- **Compute & Routing**: ECR repositories (with lifecycle pruning), ECS Fargate cluster & services (`karman-backend` 2 GB RAM for MiniLM, `karman-worker` ARQ cron, `karman-frontend` Nginx), and ALB path-based routing (`/api/*`, `/health`, `/docs` -> backend; `/*` -> frontend)
- **Optional HTTPS**: Set `acm_certificate_arn` to enable port `443` on the ALB

## Initial Provisioning
```bash
cd infra
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with real secrets
tofu init
tofu plan
tofu apply
```

## Push Initial Images & Deploy
After `tofu apply` creates the ECR repositories and ECS services, configure GitHub Actions (`Settings -> Secrets and variables -> Actions`):
- **Secret**: `AWS_ROLE_ARN` (IAM role with GitHub OIDC trust policy + ECR push + ECS deploy permissions)
- **Variables**: `AWS_DEPLOY_ENABLED = "true"`, `AWS_REGION = "us-east-1"` (optional)

Then push to `main` or manually trigger **Deploy to AWS ECS** (`.github/workflows/deploy.yml`). Or push manually:
```bash
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com
docker build -t <BACKEND_ECR_URL>:latest ./backend
docker build -t <FRONTEND_ECR_URL>:latest ./frontend
docker push <BACKEND_ECR_URL>:latest
docker push <FRONTEND_ECR_URL>:latest
aws ecs update-service --cluster karman-cluster --service karman-backend --force-new-deployment
aws ecs update-service --cluster karman-cluster --service karman-worker --force-new-deployment
aws ecs update-service --cluster karman-cluster --service karman-frontend --force-new-deployment
```
