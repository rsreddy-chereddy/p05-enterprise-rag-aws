from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import FakeListChatModel

from aicommon.vectorstore import get_qdrant_store
from app.rag import EnterpriseRAG


def _rag(responses):
    store = get_qdrant_store(DeterministicFakeEmbedding(size=32), "t")
    return EnterpriseRAG(FakeListChatModel(responses=responses), store)


def test_tenant_isolation():
    r = _rag(["Leave is 24 days [hr.md]"])
    r.ingest("acme", "hr.md", b"Annual leave is 24 days for Acme employees.")
    r.ingest("globex", "secret.md", b"Globex merger code name is Falcon.")
    res = r.ask("acme", "merger code name")
    assert res["sources"] == ["hr.md"]


def test_followup_rewrite_and_cache():
    r = _rag(["How many leave days at Acme?", "24 days [hr.md]"])
    r.ingest("acme", "hr.md", b"Annual leave is 24 days for Acme employees.")
    hist = [{"role": "user", "content": "Tell me about leave"}, {"role": "assistant", "content": "Sure"}]
    first = r.ask("acme", "how many days?", hist)
    assert first["standalone_question"] == "How many leave days at Acme?" and not first["cached"]
    again = r.ask("acme", "How many leave days at Acme?")
    assert again["cached"]


def test_no_docs_for_tenant():
    r = _rag(["unused"])
    assert r.ask("nobody", "anything")["sources"] == []
