import json

from backend.library import service as library
from backend.interoperability import service as interop
from services.runtime import services


def test_workflow_approval_and_report(app, user_client):
    resp = user_client.post("/agents/", data={"topic": "Federated learning for rare disease diagnosis"})
    assert resp.status_code == 302
    with app.app_context():
        wf = services.store["workflows"].find({}, sort=[("created_at", -1)])[0]
    assert wf["status"] == "awaiting_approval"
    assert user_client.get(f"/agents/{wf['_id']}").status_code == 200
    assert user_client.post(f"/agents/{wf['_id']}", data={"approve": "true"}).status_code == 200
    assert user_client.get(f"/agents/{wf['_id']}/report").status_code == 200


def test_interop_oai_and_import(user_client):
    assert b"<Identify>" in user_client.get("/interoperability/oai?verb=Identify").data
    rec_resp = user_client.get("/interoperability/oai?verb=ListRecords&metadataPrefix=oai_dc")
    assert b"<record>" in rec_resp.data
    payload = json.dumps([{
        "title": "Pytest Imported Metadata Study on Archival Standards",
        "authors": ["Test Scholar"], "year": 2024,
        "abstract": "A test record for metadata interoperability.",
        "subjects": ["Information Systems"], "keywords": ["metadata"],
    }])
    first = user_client.post("/interoperability/", data={"action": "import_json", "payload": payload})
    assert b"1 imported" in first.data
    second = user_client.post("/interoperability/", data={"action": "import_json", "payload": payload})
    assert b"1 duplicates" in second.data
    assert user_client.get("/interoperability/export/json").status_code == 200
    assert user_client.get("/interoperability/export/csv").status_code == 200


def test_library_bookmarks_and_bibliography(app, user_client):
    from models.user import User
    with app.app_context():
        doc = services.store["documents"].all()[0]
        uid = User.query.filter_by(email="researcher@test.edu").first().id
    assert user_client.post("/library/add", data={"doc_id": doc["_id"], "note": "Review", "tags": "ai"}).status_code == 302
    assert user_client.post("/library/collections", data={"name": "Reading List"}).status_code == 302
    with app.app_context():
        col = library.list_collections(uid)[0]
    assert user_client.post("/library/add", data={"doc_id": doc["_id"], "collection_id": col["_id"]}).status_code == 302
    with app.app_context():
        bib = library.bibliography(uid)
    assert bib and bib[0]["citation"]
    assert user_client.get("/library/export/bib").status_code == 200
    assert user_client.get("/library/export/json").status_code == 200
    assert user_client.get("/library/export/csv").status_code == 200


def test_rest_api_token_and_endpoints(client, user_client):
    assert client.get("/api/v1/status").status_code == 200
    assert client.get("/api/v1/library").status_code == 401
    token = client.post("/api/v1/token", json={"email": "researcher@test.edu",
                                              "password": "Researcher#2026"}).get_json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/v1/search", json={"query": "crop disease"}, headers=headers).status_code == 200
    assert client.post("/api/v1/ask", json={"question": "What is studied in the crop disease paper?"},
                       headers=headers).status_code == 200
    assert client.get("/api/v1/documents").get_json()["total"] >= 19
    assert client.get("/api/v1/graph").status_code == 200
    assert client.get("/api/v1/analytics", headers=headers).status_code == 200
    assert client.get("/api/v1/library", headers=headers).status_code == 200
    assert client.get("/api/v1/oai?verb=Identify").status_code == 200
    assert client.get("/api/v1/library", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_admin_console_and_role_controls(client, admin_client):
    assert admin_client.get("/admin/").status_code == 200
    assert b"Backend status" in admin_client.get("/admin/").data
    assert client.get("/admin/").status_code == 302
