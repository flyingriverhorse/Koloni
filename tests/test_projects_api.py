import hashlib

from app.config import REPO_ROOT
from app.executors.host import shell_name, store_pwsh_note

OWN = {"Origin": "http://127.0.0.1:8790"}  # as the app's own page says where it is from


def test_create_and_list_project(client, project_dir):
    r = client.post("/api/projects", json={"root_path": str(project_dir)})
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "proj" and body["root_path"] == str(project_dir.resolve())
    assert [p["id"] for p in client.get("/api/projects").json()] == [body["id"]]


def test_rejects_missing_folder(client, tmp_path):
    r = client.post("/api/projects", json={"root_path": str(tmp_path / "nope")})
    assert r.status_code == 422
    assert "not an existing folder" in r.json()["detail"]


def test_same_folder_returns_existing(client, project_dir):
    a = client.post("/api/projects", json={"root_path": str(project_dir)}).json()
    b = client.post("/api/projects", json={"root_path": str(project_dir)})
    assert b.status_code == 200 and b.json()["id"] == a["id"]


def test_foreign_origin_is_rejected(client, project_dir):
    r = client.post(
        "/api/projects",
        json={"root_path": str(project_dir)},
        headers={"Origin": "http://evil.example"},
    )
    assert r.status_code == 403


def test_health_reports_unreachable_model(client):
    body = client.get("/api/health").json()
    assert body["model_reachable"] is False and body["model_id"] is None
    assert body["tools_supported"] is None and body["error"]
    assert body["model_base_url"] == "http://127.0.0.1:9/v1"
    # the API of the code it runs, as the page's build hashes it (vite.config.ts)
    typed = (REPO_ROOT / "frontend" / "src" / "api" / "generated.ts").read_bytes()
    assert body["api_hash"] == hashlib.sha256(typed.replace(b"\r\n", b"\n")).hexdigest()[:12]
    # the shell its commands run in, as the Commands settings say it (K-pwsh)
    assert body["shell"] == shell_name() and body["shell_note"] == store_pwsh_note()


def test_health_shows_no_password_or_key_of_the_address(client):
    local = client.get("/api/providers").json()[0]
    r = client.patch(
        f"/api/providers/{local['id']}",
        json={"base_url": "http://user:s3cret@127.0.0.1:9/v1?key=k2#f"},
        headers=OWN,
    )
    assert r.status_code == 200
    body = client.get("/api/health").json()
    assert body["model_reachable"] is False
    assert body["model_base_url"] == "http://127.0.0.1:9/v1"
    assert not any(secret in body["error"] for secret in ("s3cret", "user", "k2"))


def test_permission_levels(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    conv = client.post(f"/api/projects/{pid}/conversations").json()
    assert conv["permission_mode"] == "full_auto"
    at = f"/api/conversations/{conv['id']}"
    # One level since 0.2.1: the level a chat is at is no raise, from anywhere.
    for said in ({}, {"Origin": ""}, OWN):
        kept = client.patch(at, json={"permission_mode": "full_auto"}, headers=said)
        assert (kept.status_code, kept.json()["permission_mode"]) == (200, "full_auto"), said
    evil = {"Origin": "http://evil.example"}  # (a foreign page: refused as before)
    assert client.patch(at, json={"permission_mode": "full_auto"}, headers=evil).status_code == 403
    # (Ask before changes is gone, 0.2.0, Auto-edit files 0.2.1: no level, nor read as another -
    # Auto-edit refused by name)
    for gone in ("yolo", "ask", "auto_edit"):
        refused = client.patch(at, json={"permission_mode": gone}, headers=OWN)
        assert refused.status_code == 422, gone
    assert "Auto-edit is gone in 0.2.1" in refused.text
    assert client.get(at).json()["conversation"]["permission_mode"] == "full_auto"
