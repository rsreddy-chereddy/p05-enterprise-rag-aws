# P05 · Build and Deploy an Enterprise RAG (AWS)

Multi-tenant RAG API: API key → tenant, uploads to KMS-encrypted S3, chunks in Qdrant tagged by
tenant (every search is filtered by tenant), follow-up question rewriting with chat history,
TTL answer cache, guardrails, latency header. Docker → ECR → AWS App Runner, deployed by GitHub
Actions with OIDC (no long-lived AWS keys).

```bash
pip install -e libs/aicommon[openai] && pip install -r requirements.txt
cp .env.example .env
uvicorn app.api:app --port 8080
curl -X POST localhost:8080/documents -H 'X-API-Key: dev-key-123' -F file=@handbook.pdf
curl -X POST localhost:8080/ask -H 'X-API-Key: dev-key-123' -H 'Content-Type: application/json' \
  -d '{"question":"How many leave days do we get?","history":[]}'
PYTHONPATH=. pytest -q tests
docker build -f Dockerfile -t p05 . && docker run -p 8080:8080 --env-file .env p05
GITHUB_REPO=you/genai-e2e-projects bash deploy/bootstrap_aws.sh      # one time
# add repo variables AWS_ROLE_ARN, AWS_REGION, AWS_ACCOUNT_ID, S3_BUCKET, QDRANT_URL; push to main
bash deploy/cleanup_aws.sh
```

---
Part of a set of 13 GenAI end-to-end projects, written from Krish Naik Academy course outlines.
`libs/aicommon/` is the shared library (settings, LLM factory with `LLM_PROVIDER` = openai, vertex,
databricks or litellm, guardrails, hash-chained audit log, chunking, Qdrant helpers).

Run the offline tests (fake LLMs, in-memory stores): `make install && make test`
