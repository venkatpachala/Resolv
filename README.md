**Live landing page:** https://resolv-landing-xi.vercel.app

# Resolv — AI Customer Support

Resolv is a multi-agent customer-support system for direct-to-consumer (D2C) workflows. It combines policy retrieval, task planning, tool execution, verification, and human escalation to support controlled customer-service actions.

This repository is Preetam Naik's working copy of the Resolv project. Upstream attribution and licensing remain with the original project author.

## Features

- LangGraph-based agent orchestration
- FastAPI service and API documentation
- Policy-grounded responses using retrieval-augmented generation (RAG)
- Workflow planning, tool execution, and verification
- Human approval and escalation for sensitive actions
- Guardrails for prompt injection, PII, and unsupported claims
- Evaluation, structured logging, and observability integrations
- Mock tool mode for local development

## Architecture

```text
Client
  -> FastAPI gateway
  -> input checks and intent routing
  -> policy retrieval / planner
  -> tool execution
  -> verification and approval
  -> response quality checks
  -> response or human escalation
```

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Docker and Docker Compose (for the local infrastructure stack)
- An LLM provider: local Ollama or a configured API provider

## Setup

```bash
git clone https://github.com/pritamexe2k4-cmyk/Resolv.git
cd Resolv
uv sync
```

Create a local `.env` file using the repository's environment example, if present. Configure provider and optional integration credentials as needed. Do not commit secrets.

Start the local infrastructure:

```bash
docker compose up -d
```

Run the API in mock mode:

```bash
TOOLS_MODE=mock uv run uvicorn gateway.main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

## Tests and evaluation

Run tests:

```bash
uv run pytest
```

Run the release gate:

```bash
uv run python -m evaluation.release_gate
```

The release gate checks authorization and workflow scenarios. Optional HTTP and retrieval evaluations require their corresponding services or configuration; consult the evaluation module documentation for details.

## Configuration and safety

Mock mode is intended for local development and avoids live commerce actions. Live mode requires valid integration credentials and should be enabled only in a controlled environment. Sensitive actions must follow the project's verification and approval policies.

## License and attribution

Check the repository's LICENSE and upstream project history before redistributing or modifying third-party components. Preserve the original author's attribution and license terms.
