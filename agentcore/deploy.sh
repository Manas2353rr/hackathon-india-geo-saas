#!/bin/bash
# AgentCore Deployment Script for India Geo SaaS Platform
# Usage: ./agentcore/deploy.sh [environment]
# Environments: dev, staging, production

set -e

ENVIRONMENT=${1:-production}
REGION="us-east-1"
APP_NAME="india-geo-saas-platform"

echo "=========================================="
echo "India Geo SaaS Platform - AgentCore Deploy"
echo "=========================================="
echo "Environment: $ENVIRONMENT"
echo "Region: $REGION"
echo "App: $APP_NAME"
echo ""

# Step 1: Validate configuration
echo "[1/6] Validating configuration..."
if [ ! -f "agentcore/agent_config.yaml" ]; then
    echo "ERROR: agent_config.yaml not found"
    exit 1
fi

if [ -z "$NEON_DATABASE_URL" ]; then
    echo "ERROR: NEON_DATABASE_URL environment variable not set"
    exit 1
fi

if [ -z "$AWS_ACCESS_KEY_ID" ]; then
    echo "ERROR: AWS credentials not configured"
    exit 1
fi

echo "  ✓ Configuration valid"

# Step 2: Install dependencies
echo "[2/6] Installing dependencies..."
pip install -r requirements.txt --quiet
echo "  ✓ Dependencies installed"

# Step 3: Run tests (skip in dev)
if [ "$ENVIRONMENT" != "dev" ]; then
    echo "[3/6] Running tests..."
    python -m pytest tests/ -q --tb=short
    echo "  ✓ Tests passed"
else
    echo "[3/6] Skipping tests (dev environment)"
fi

# Step 4: Build Docker image
echo "[4/6] Building Docker image..."
docker build -t ${APP_NAME}:latest -f docker/Dockerfile.backend .
echo "  ✓ Docker image built"

# Step 5: Push to ECR (if production/staging)
if [ "$ENVIRONMENT" != "dev" ]; then
    echo "[5/6] Pushing to ECR..."
    AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
    ECR_REPO="${AWS_ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/${APP_NAME}"
    
    aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin $ECR_REPO
    docker tag ${APP_NAME}:latest ${ECR_REPO}:latest
    docker tag ${APP_NAME}:latest ${ECR_REPO}:${ENVIRONMENT}
    docker push ${ECR_REPO}:latest
    docker push ${ECR_REPO}:${ENVIRONMENT}
    echo "  ✓ Image pushed to ECR"
else
    echo "[5/6] Skipping ECR push (dev environment)"
fi

# Step 6: Deploy to AgentCore
echo "[6/6] Deploying to AgentCore..."
agentcore deploy \
    --config agentcore/agent_config.yaml \
    --environment $ENVIRONMENT \
    --region $REGION

echo ""
echo "=========================================="
echo "✓ Deployment complete!"
echo "=========================================="
echo ""
echo "Endpoints:"
echo "  API:    https://${APP_NAME}.${REGION}.agentcore.aws/api/v1/"
echo "  Health: https://${APP_NAME}.${REGION}.agentcore.aws/health"
echo "  Docs:   https://${APP_NAME}.${REGION}.agentcore.aws/docs"
echo ""
echo "MCP Servers:"
echo "  PostgreSQL MCP: Connected to NeonDB (us-east-2)"
echo "  Tools: queryVillages, fuzzySearchVillage, getVillageByPincode,"
echo "         getDistrictMetrics, aggregateByState"
echo ""
echo "Agents:"
echo "  Orchestrator: Claude Opus 4.7 (anthropic.claude-opus-4-7)"
echo "  KYC Agent:    Claude Sonnet 4.6 (anthropic.claude-sonnet-4-6)"
echo "  Financial:    Claude Sonnet 4.6 (anthropic.claude-sonnet-4-6)"
