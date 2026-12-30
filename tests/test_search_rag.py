from backend.rag import service as rag
from backend.semantic_search import service as search
from services.runtime import services


def test_semantic_and_hybrid_search(client):
    resp = client.get("/search/?q=crop+disease&mode=hybrid")
    assert resp.status_code == 200
    result = search.search("explainable crop disease classification", mode="semantic", top_k=3)
    assert result["results"]
    assert any("crop" in (r["title"] + " " + r["snippet"]).lower()
               for r in result["results"])
    assert search.suggestions("crop") is not None


def test_rag_grounded_answer_and_abstention(app, client):
    with app.app_context():
        result = rag.answer_question("What accuracy improvement is reported in the crop disease paper?")
        assert result["sources"]
        assert result["answer"]
        assert result["mode"]
        abstain = rag.answer_question("What is the current stock price of Apple Inc.?")
        assert "not present in the provided documents" in abstain["answer"].lower()
    assert client.get("/assistant/").status_code == 200


def test_summary_and_graph_and_analytics(app, client, user_client):
    with app.app_context():
        doc = services.store["documents"].all()[0]
        summary = rag.summarize_documents([doc["_id"]])
        assert summary["answer"] and summary["sources"]
    graph = client.get("/graph/data")
    assert graph.status_code == 200
    assert graph.get_json()["nodes"]
    assert user_client.get("/analytics/").status_code == 200
    keys = user_client.get("/analytics/data").get_json()
    assert {"overview", "by_year", "by_subject", "keywords", "authors"} <= set(keys)
