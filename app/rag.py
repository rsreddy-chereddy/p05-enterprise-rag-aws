"""Multi-tenant enterprise RAG core: ingest (S3 + Qdrant), conversational query rewrite, tenant-filtered
retrieval, cited answers, answer cache."""
from __future__ import annotations

import hashlib
import io

from cachetools import TTLCache
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import models as qm

REWRITE = """Given the chat history and a follow-up question, rewrite the follow-up as a standalone question.
History:
{history}
Follow-up: {question}
Standalone question:"""

ANSWER = """You are an enterprise knowledge assistant. Use only the context. Cite [doc_name].
If the context does not contain the answer, say so.
Context:
{context}
Question: {question}"""


def extract_text(filename: str, data: bytes) -> str:
    if filename.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
    return data.decode("utf-8", errors="ignore")


class EnterpriseRAG:
    def __init__(self, llm, store, s3=None, bucket: str | None = None):
        self.llm, self.store, self.s3, self.bucket = llm, store, s3, bucket
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        self.cache: TTLCache = TTLCache(maxsize=512, ttl=900)

    def ingest(self, tenant: str, filename: str, data: bytes) -> int:
        if self.s3 and self.bucket:
            self.s3.put_object(Bucket=self.bucket, Key=f"{tenant}/{filename}", Body=data,
                               ServerSideEncryption="aws:kms")
        chunks = self.splitter.split_text(extract_text(filename, data))
        docs = [Document(page_content=c, metadata={"tenant": tenant, "doc_name": filename, "chunk": i})
                for i, c in enumerate(chunks)]
        ids = [hashlib.md5(f"{tenant}/{filename}/{i}".encode()).hexdigest() for i in range(len(docs))]
        self.store.add_documents(docs, ids=[f"{i[:8]}-{i[8:12]}-{i[12:16]}-{i[16:20]}-{i[20:]}" for i in ids])
        self.cache.clear()
        return len(docs)

    def _tenant_filter(self, tenant: str):
        return qm.Filter(must=[qm.FieldCondition(key="metadata.tenant", match=qm.MatchValue(value=tenant))])

    def ask(self, tenant: str, question: str, history: list[dict] | None = None, k: int = 5) -> dict:
        standalone = question
        if history:
            h = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
            standalone = self.llm.invoke(REWRITE.format(history=h, question=question)).content.strip()
        key = (tenant, standalone.lower())
        if key in self.cache:
            return {**self.cache[key], "cached": True}
        docs = self.store.similarity_search(standalone, k=k, filter=self._tenant_filter(tenant))
        if not docs:
            return {"answer": "No documents found for your organisation on this topic.", "sources": [],
                    "standalone_question": standalone, "cached": False}
        ctx = "\n\n".join(f"[{d.metadata['doc_name']}] {d.page_content}" for d in docs)
        answer = self.llm.invoke(ANSWER.format(context=ctx, question=standalone)).content
        result = {"answer": answer, "sources": sorted({d.metadata["doc_name"] for d in docs}),
                  "standalone_question": standalone}
        self.cache[key] = result
        return {**result, "cached": False}
