# P05 · Build and Deploy an Enterprise RAG (AWS)

> A multi-tenant enterprise RAG API on AWS App Runner, with tenant-isolated retrieval, KMS-encrypted storage and keyless CI/CD through GitHub OIDC.

![Python](https://img.shields.io/badge/python-3.11-blue)
![Tests](https://img.shields.io/badge/tests-offline%20%E2%9C%93-brightgreen)
![Status](https://img.shields.io/badge/status-portfolio%20project-informational)

## Overview

Several customer organisations share one RAG service, so every tenant's documents must stay separate. Each API key maps to a tenant, uploads go to KMS-encrypted S3, and every Qdrant search is filtered by tenant. The API rewrites follow-up questions using chat history, caches answers with a TTL and applies guardrails. It ships as a container to ECR and App Runner from GitHub Actions using OIDC, so there are no long-lived AWS keys.

## Architecture

```mermaid
flowchart LR
    C["Client + API key"] --> T["Tenant resolver"] --> UP["Upload"] --> S3[("S3<br/>KMS-encrypted")]
    UP --> CH["Chunk + embed"] --> QD[("Qdrant<br/>tagged by tenant")]
    T --> ASK["Ask"] --> RW["Rewrite follow-up<br/>with history"] --> CA{"TTL cache"}
    CA -- miss --> RET["Tenant-filtered search"] --> LLM["LLM + guardrails"] --> C
    QD --> RET
    GH["GitHub Actions OIDC"] -.-> ECR["ECR"] -.-> AR["App Runner"]
```

## Highlights

- Tenant isolation: API key → tenant, with every vector search filtered by tenant
- Documents stored in KMS-encrypted S3; secrets in AWS Secrets Manager
- Follow-up question rewriting with chat history, TTL answer cache and latency header
- Docker → ECR → App Runner deployment by GitHub Actions with OIDC (no static AWS keys)
- One-time bootstrap and full cleanup scripts for the AWS resources

## Tech stack

| Area | Tools |
|---|---|
| Retrieval | Qdrant, LangChain |
| LLMs | OpenAI |
| Serving | FastAPI |
| AWS | App Runner, ECR, S3 + KMS, Secrets Manager, IAM |
| CI/CD | GitHub Actions with OIDC |

## Repository layout

| Path | Purpose |
|---|---|
| `app/rag.py` | Tenant-aware ingestion, retrieval, rewriting and cache |
| `app/api.py` | FastAPI service with API-key auth |
| `deploy/` | AWS bootstrap and cleanup scripts |
| `.github/workflows/deploy.yml` | Test, build, push to ECR and deploy to App Runner |
| `libs/aicommon/` | Shared library (see below) |
| `tests/` | Offline tests |

## Quick start

Requires Python 3.11+. Copy `.env.example` to `.env` and fill in the provider keys you use.

```bash
pip install -e libs/aicommon[openai] && pip install -r requirements.txt
cp .env.example .env
uvicorn app.api:app --port 8080
curl -X POST localhost:8080/documents -H 'X-API-Key: dev-key-123' -F file=@handbook.pdf
curl -X POST localhost:8080/ask -H 'X-API-Key: dev-key-123' -H 'Content-Type: application/json' \
  -d '{"question":"How many leave days do we get?","history":[]}'
PYTHONPATH=. pytest -q tests
docker build -f Dockerfile -t p05 . && docker run -p 8080:8080 --env-file .env p05
GITHUB_REPO=rsreddy-chereddy/p05-enterprise-rag-aws bash deploy/bootstrap_aws.sh      # one time
# add repo variables AWS_ROLE_ARN, AWS_REGION, AWS_ACCOUNT_ID, S3_BUCKET, QDRANT_URL; push to main
bash deploy/cleanup_aws.sh
```

## Tests

The test suite runs fully offline with fake LLMs and in-memory stores, so no API keys or cloud resources are needed.

```bash
make install && make test
```

## Shared library

`libs/aicommon/` is a small shared package used across the series: typed settings, an LLM factory (`LLM_PROVIDER` = `openai`, `vertex`, `databricks` or `litellm`), guardrails, a hash-chained audit log, chunking helpers and Qdrant utilities.

## About

Part of a 13-project series of end-to-end GenAI systems built by [@rsreddy-chereddy](https://github.com/rsreddy-chereddy), following Krish Naik Academy course outlines. All sample data is synthetic.
