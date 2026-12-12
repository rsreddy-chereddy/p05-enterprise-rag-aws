"""FastAPI: /documents (upload) and /ask, API-key auth mapped to a tenant."""
from __future__ import annotations

import os
import time
from functools import lru_cache

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from aicommon import Guardrails, get_chat_model, get_embeddings, get_settings
from aicommon.vectorstore import get_qdrant_store

from .rag import EnterpriseRAG

app = FastAPI(title="Enterprise RAG")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
rails = Guardrails()
ALLOWED = {".pdf", ".txt", ".md"}


def tenant_for(key: str | None = Depends(api_key_header)) -> str:
    keys = dict(p.split(":", 1) for p in os.getenv("API_KEYS", "").split(",") if ":" in p)
    if not key or key not in keys:
        raise HTTPException(401, "invalid API key")
    return keys[key]


@lru_cache
def rag() -> EnterpriseRAG:
    s = get_settings()
    store = get_qdrant_store(get_embeddings(), s.qdrant_collection, url=s.qdrant_url, api_key=s.qdrant_api_key)
    s3 = None
    if os.getenv("S3_BUCKET"):
        import boto3
        s3 = boto3.client("s3", region_name=os.getenv("AWS_REGION"))
    return EnterpriseRAG(get_chat_model(), store, s3, os.getenv("S3_BUCKET"))


@app.middleware("http")
async def timing(request: Request, call_next):
    t = time.perf_counter()
    resp = await call_next(request)
    resp.headers["X-Latency-ms"] = f"{(time.perf_counter() - t) * 1000:.0f}"
    return resp


class Msg(BaseModel):
    role: str
    content: str


class AskBody(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    history: list[Msg] = []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/documents")
async def upload(file: UploadFile = File(...), tenant: str = Depends(tenant_for)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(415, f"only {sorted(ALLOWED)}")
    data = await file.read()
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "max 20 MB")
    return {"chunks": rag().ingest(tenant, os.path.basename(file.filename), data)}


@app.post("/ask")
def ask(body: AskBody, tenant: str = Depends(tenant_for)):
    g = rails.check_input(body.question)
    if not g.allowed:
        raise HTTPException(400, f"blocked: {g.violations}")
    res = rag().ask(tenant, g.text, [m.model_dump() for m in body.history])
    res["answer"] = rails.check_output(res["answer"]).text
    return res
