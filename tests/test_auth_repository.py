from tests.conftest import make_pdf
from services.runtime import services


def test_public_pages_and_sample_seed(client):
    assert client.get("/").status_code == 200
    assert client.get("/auth/login").status_code == 200
    assert client.get("/repository/").status_code == 200
    assert len(services.store["documents"].all()) >= 19


def test_registration_login_profile_and_logout(client):
    resp = client.post("/auth/register", data={
        "full_name": "Ada Lovelace", "email": "ada@test.edu",
        "password": "StrongPass#1", "confirm": "StrongPass#1",
        "institution": "Analytical Institute", "department": "Mathematics",
        "role": "student",
    })
    assert resp.status_code == 302
    assert client.get("/auth/profile").status_code == 200
    assert b"Ada Lovelace" in client.get("/auth/profile").data
    assert client.get("/auth/logout").status_code == 302
    assert client.post("/auth/login", data={"email": "ada@test.edu", "password": "StrongPass#1"}).status_code == 302


def test_password_reset_flow(app, client):
    from models.user import User
    from backend.auth.service import request_password_reset, reset_password

    with app.app_context():
        user = User.query.filter_by(email="ada@test.edu").first()
        token, link = request_password_reset(user.email)
        assert token and link
        reset_password(token, "ChangedPass#3")
    assert client.post("/auth/login", data={"email": "ada@test.edu", "password": "ChangedPass#3"}).status_code == 302


def test_upload_edit_version_delete(user_client):
    pdf = make_pdf("Autonomous Underwater Glider Routing Optimization\n"
                   "Authors: Elena Park\nAbstract: We evaluate energy-aware path planning for long-endurance "
                   "underwater gliders using adaptive current forecasts and constrained reinforcement learning.")
    resp = user_client.post("/repository/upload", data={"pdf": (__import__("io").BytesIO(pdf), "glider.pdf"),
                                                        "access": "public"},
                            content_type="multipart/form-data")
    assert resp.status_code == 302
    doc = next(d for d in services.store["documents"].all() if d.get("original_filename") == "glider.pdf")
    assert doc["title"]
    assert user_client.get(f"/repository/{doc['_id']}").status_code == 200
    assert user_client.post(f"/repository/{doc['_id']}/edit", data={
        "title": "Corrected Underwater Glider Study", "year": "2025",
        "authors": "Elena Park", "abstract": "Energy-aware routing for gliders.",
        "institution": "Ocean Institute", "subjects": "Robotics", "keywords": "gliders, routing",
        "doi": "", "orcid": "", "access": "public",
    }).status_code == 302
    assert user_client.post(f"/repository/{doc['_id']}/version",
                            data={"pdf": (__import__("io").BytesIO(pdf), "glider_v2.pdf")},
                            content_type="multipart/form-data").status_code == 302
    assert user_client.post(f"/repository/{doc['_id']}/delete").status_code == 302
