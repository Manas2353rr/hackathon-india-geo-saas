# India Geo SaaS Platform

Multi-agent Open Banking API Intelligence System for India

## Overview

The India Geo SaaS Platform is an Open Banking API Intelligence system designed to enable financial institutions to validate rural addresses for KYC compliance and assess financial inclusion metrics across India's districts and villages.

## Architecture

- **Backend**: FastAPI with Python 3.11+
- **Database**: NeonDB PostgreSQL (6+ lakh village records)
- **AI Agents**: Amazon Bedrock (Claude Opus 4.7, Claude Sonnet 4.6)
- **Agent Framework**: AWS Strands Agents SDK with AgentCore
- **Observability**: LangFuse for agent trace logging
- **Caching**: Redis

## Project Structure

```
.
├── src/                    # Source code
│   ├── agents/            # Bedrock agent implementations
│   ├── api/               # FastAPI endpoints
│   ├── models/            # Pydantic data models
│   ├── database/          # SQLAlchemy ORM and repositories
│   ├── mcp/               # MCP server implementations
│   └── utils/             # Utility functions
├── tests/                 # Test suite
│   ├── unit/             # Unit tests
│   ├── integration/      # Integration tests
│   └── property/         # Property-based tests
├── config/               # Configuration files
├── docker/               # Docker configurations
├── .env.example          # Environment variable template
├── pyproject.toml        # Poetry dependencies
└── requirements.txt      # Pip dependencies
```

## Setup

### Prerequisites

- Python 3.11 or higher
- PostgreSQL 15+ (NeonDB)
- Redis (optional, for caching)
- AWS Account with Bedrock access

### Installation

#### Using Poetry (Recommended)

```bash
# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -

# Install dependencies
poetry install

# Activate virtual environment
poetry shell
```

#### Using pip

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Configuration

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```

2. Update `.env` with your credentials:
   - NeonDB connection string
   - AWS Bedrock credentials
   - LangFuse API keys
   - Redis URL (if using caching)

### Running the Application

```bash
# Development mode
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Production mode
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4
```

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific test types
pytest tests/unit/
pytest tests/integration/
pytest tests/property/
```

## API Documentation

Once the server is running, access:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Key Features

- **KYC Address Validation**: Fuzzy matching for Indian village names with confidence scoring
- **Financial Inclusion Scoring**: District-level metrics for bank expansion planning
- **Multi-Agent Orchestration**: Natural language query routing to specialized agents
- **RBI Compliance**: Zone classification and priority sector lending tags
- **Observability**: Complete agent trace logging with LangFuse

## Development

### Code Quality

```bash
# Format code
black src/ tests/

# Lint code
ruff check src/ tests/

# Type checking
mypy src/
```

### Adding Dependencies

```bash
# Using Poetry
poetry add package-name

# Using pip
pip install package-name
echo "package-name>=version" >> requirements.txt
```

## License

[Your License Here]

## Contact

[Your Contact Information]
