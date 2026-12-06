import io

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from documerge.api import main
from documerge.api.main import app
from documerge.settings import settings


def make_pdf():
    b = io.BytesIO()
    w = PdfWriter()
    w.add_blank_page(width=100, height=100)
    w.write(b)
    return b.getvalue()


def test_lifecycle():
    client = TestClient(app)
    response = client.post(
        "/api/jobs", files=[("files", ("sample.pdf", make_pdf(), "application/pdf"))]
    )
    assert response.status_code == 200, response.text
    job_id = response.json()["job_id"]
    assert response.json()["created_at"]
    assert TestClient(app).get("/api/jobs").json()[0]["job_id"] == job_id
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "COMPLETED"
    assert client.get(f"/api/jobs/{job_id}/download").status_code == 200
    assert client.delete(f"/api/jobs/{job_id}").json()["deleted"] is True


def test_drive_link_import(monkeypatch):
    monkeypatch.setattr(
        main,
        "download_public_drive_file",
        lambda url, api_key, max_bytes: ("shared.pdf", make_pdf()),
    )
    client = TestClient(app)
    response = client.post(
        "/api/jobs",
        data={"drive_links": "https://drive.google.com/file/d/abcdefghijk/view"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["files"] == ["shared.pdf"]


def test_drive_link_requires_api_key(monkeypatch):
    monkeypatch.setattr(settings, "google_api_key", "")
    response = TestClient(app).post(
        "/api/jobs",
        data={"drive_links": "https://drive.google.com/file/d/abcdefghijk/view"},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "DRIVE_UNAVAILABLE"


def test_google_login_and_job_ownership(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "session_secret", "s" * 48)
    monkeypatch.setattr(
        main.id_token,
        "verify_oauth2_token",
        lambda credential, request, audience: {
            "iss": "https://accounts.google.com",
            "sub": "google-user-1",
            "email": "user@example.com",
            "email_verified": True,
            "name": "DocuMerge User",
            "nonce": credential,
        },
    )
    client = TestClient(app)
    nonce = client.get("/api/auth/config").json()["nonce"]
    response = client.post("/api/auth/google", json={"credential": nonce})
    assert response.status_code == 200, response.text
    assert response.json()["user"]["email"] == "user@example.com"

    created = client.post(
        "/api/jobs",
        files=[("files", ("sample.pdf", make_pdf(), "application/pdf"))],
    )
    assert created.status_code == 200, created.text
    job_id = created.json()["job_id"]
    assert client.get(f"/api/jobs/{job_id}").status_code == 200
    assert [item["job_id"] for item in client.get("/api/jobs").json()] == [job_id]
    assert TestClient(app).get(f"/api/jobs/{job_id}").status_code == 401
    assert client.delete(f"/api/jobs/{job_id}").status_code == 200


def test_job_id_path_validation():
    response = TestClient(app).get("/api/jobs/not-a-job-id")
    assert response.status_code == 422
    parameter = app.openapi()["paths"]["/api/jobs/{job_id}"]["get"]["parameters"][0]
    assert parameter["description"] == "Unique ID returned when the job was created"


def test_production_requires_configured_authentication(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "session_secret", "")

    client = TestClient(app)
    created = client.post(
        "/api/jobs",
        files=[("files", ("sample.pdf", make_pdf(), "application/pdf"))],
    )
    listed = client.get("/api/jobs")

    assert created.status_code == 503
    assert created.json()["detail"]["code"] == "AUTH_NOT_CONFIGURED"
    assert listed.status_code == 503
