---
inclusion: auto
---

# India Geo SaaS Platform - Project Steering

## Architecture

Multi-agent Open Banking API Intelligence Platform:
- **Orchestrator Agent** (Claude Opus 4.7) → routes queries
- **KYC Agent** (Claude Sonnet 4.6) → address validation + fuzzy matching
- **Financial Agent** (Claude Sonnet 4.6) → inclusion scoring + expansion ranking

## Stack

- **Agent Framework**: AWS Strands Agents SDK (`strands-agents`)
- **LLM**: Amazon Bedrock (us-east-1)
- **Database**: NeonDB PostgreSQL (us-east-2) — 619,253 village records
- **MCP**: PostgreSQL MCP server for agent ↔ DB communication
- **API**: FastAPI with 6 endpoints
- **Deployment**: Amazon Bedrock AgentCore
- **Observability**: LangFuse

## Key Files

- `src/main.py` — FastAPI app entry point + agent initialization
- `src/agents/kyc_agent.py` — KYC Address Validation Agent
- `src/agents/financial_agent.py` — Financial Inclusion Scoring Agent
- `src/agents/orchestrator_agent.py` — Orchestrator Agent (Opus 4.7)
- `src/mcp/postgres_server.py` — PostgreSQL MCP server (5 tools)
- `src/database/repository.py` — VillageRepository (query layer)
- `src/database/models.py` — SQLAlchemy ORM (VillageRecord)
- `agentcore/agent_config.yaml` — AgentCore deployment config
- `mcp.json` — MCP server configuration
- `docker/Dockerfile.backend` — Production Docker image

## Database Schema (NeonDB)

Table: `villages` (619,253 rows)
Columns: state_code, state_name, district_code, district_name, subdistrict_code, subdistrict_name, village_code, area_name, pincode (nullable), latitude (nullable), longitude (nullable)

## MCP Tools Available

1. `queryVillages` — Filter villages by state/district/pincode/area_name
2. `fuzzySearchVillage` — Trigram fuzzy matching on area_name
3. `getVillageByPincode` — Lookup by 6-digit pincode
4. `getDistrictMetrics` — Village count, subdistrict count per district
5. `aggregateByState` — State-level aggregation with district list

## Deployment

```bash
# Local development
uvicorn src.main:app --reload --port 8000

# Docker
docker-compose -f docker/docker-compose.yml up

# AgentCore (production)
./agentcore/deploy.sh production
```

## API Endpoints

- POST `/api/v1/validate/address` — KYC address validation
- POST `/api/v1/score/district` — Financial inclusion scoring
- POST `/api/v1/enrich/village` — Full village profile
- POST `/api/v1/resolve/pincode` — Pincode → geo hierarchy
- POST `/api/v1/query` — Natural language query (orchestrator)
- GET `/health` — Health check
