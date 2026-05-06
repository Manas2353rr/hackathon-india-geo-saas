"""
AgentCore-compatible orchestrator agent.

Exposes POST /invocations and GET /ping as required by AgentCore Runtime.
Uses Strands Agents SDK with Bedrock Claude for intelligent query routing.
"""

import json
import logging
import os
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from strands import Agent
from strands.models.bedrock import BedrockModel

logger = logging.getLogger(__name__)

# Database connection (Neon HTTP API)
NEON_DATABASE_URL = os.environ.get("NEON_DATABASE_URL", "")

SYSTEM_PROMPT = """You are the India Geo SaaS Orchestrator Agent.
You help users with:
1. KYC Address Validation — validate Indian village addresses, fuzzy match names, resolve pincodes
2. Financial Inclusion Scoring — score districts, identify unbanked zones, rank for expansion

You have access to a database of 619,225 Indian village records.
Route queries to the appropriate sub-capability and provide clear, structured answers."""


def create_agent():
    """Create the Strands agent with Bedrock model."""
    model = BedrockModel(
        model_id="anthropic.claude-sonnet-4-6-20250514",
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )
    agent = Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
    )
    return agent


# Global agent instance
_agent = None


def get_agent():
    global _agent
    if _agent is None:
        _agent = create_agent()
    return _agent


def handler(event, context=None):
    """
    AgentCore invocation handler.

    Args:
        event: Dict with 'prompt' key containing the user query.
        context: Lambda-like context (optional).

    Returns:
        Dict with 'response' key containing the agent's answer.
    """
    prompt = event.get("prompt", "")
    if not prompt:
        return {"response": "Please provide a query.", "status": "error"}

    try:
        agent = get_agent()
        result = agent(prompt)
        return {
            "response": str(result),
            "status": "success",
        }
    except Exception as e:
        logger.error("Agent invocation failed: %s", e)
        return {
            "response": f"Error processing query: {str(e)}",
            "status": "error",
        }


# --- HTTP server for AgentCore Runtime ---
if __name__ == "__main__":
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class AgentHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/ping":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "healthy"}).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if self.path == "/invocations":
                content_length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(content_length)
                event = json.loads(body) if body else {}

                result = handler(event)

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            logger.info(format, *args)

    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), AgentHandler)
    print(f"AgentCore agent running on port {port}")
    server.serve_forever()
