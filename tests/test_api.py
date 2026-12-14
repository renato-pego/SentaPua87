# -*- coding: utf-8 -*-
"""Testes de integração da API e PWA do App BQ87 — 40 Anos."""

import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from backend.config import COOKIE_NAME, DATABASE_PATH
from backend.db import get_connection
from backend.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Usa uma cópia isolada do banco populado bq87.db para cada execução de teste."""
    test_db = tmp_path / "bq87_test.db"
    assert DATABASE_PATH.is_file(), f"Banco não encontrado em {DATABASE_PATH}. Execute build_assets_and_seed.py."
    shutil.copy2(DATABASE_PATH, test_db)
    monkeypatch.setenv("BQ87_DB_PATH", str(test_db))
    monkeypatch.setenv("BQ87_PIN", "1987")
    with TestClient(app) as tc:
        yield tc


def test_health_returns_utc_minus_3(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["app"] == "BQ87-40-Anos"
    assert "-03:00" in data["time_br"]


def test_pwa_public_shell_files(client: TestClient) -> None:
    for path in ("/", "/styles.css", "/app.js", "/manifest.json", "/sw.js"):
        resp = client.get(path)
        assert resp.status_code == 200, f"Falha ao acessar {path}"


def test_protected_routes_require_auth(client: TestClient) -> None:
    assert client.post("/api/sync", json={"client_id": "test", "actions": []}).status_code == 401
    assert client.get("/api/members").status_code == 401
    assert client.get("/api/stats").status_code == 401
    assert client.get("/assets/portraits/87_001_alencar.jpg").status_code == 401


def test_login_invalid_and_valid_pin(client: TestClient) -> None:
    bad = client.post("/api/auth/login", json={"pin": "0000"})
    assert bad.status_code == 401

    ok = client.post("/api/auth/login", json={"pin": "1987"})
    assert ok.status_code == 200
    payload = ok.json()
    assert payload["ok"] is True
    assert payload["token"]
    assert "-03:00" in payload["server_time_br"]
    assert COOKIE_NAME in ok.cookies


def test_sync_with_bearer_and_cookie_and_records_delta(client: TestClient) -> None:
    login = client.post("/api/auth/login", json={"pin": "1987"})
    token = login.json()["token"]

    # 1) Via Bearer explícito (sem depender do cookie)
    sync_bearer = client.post(
        "/api/sync",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "client_id": "pytest-bearer",
            "actions": [{"type": "toggle_favorite", "payload": {"num": "87/004", "favorite": True}}],
        },
    )
    assert sync_bearer.status_code == 200
    data = sync_bearer.json()
    assert data["applied_actions"] == 1
    assert "-03:00" in data["server_time_br"]
    assert len(data["members"]) == 240
    assert len(data["milestones"]) >= 8
    assert len(data["stories"]) >= 6
    assert data["stats"]["falecido"] == 13
    assert data["stats"]["identificados"] >= 236

    by_num = {m["num"]: m for m in data["members"]}
    assert by_num["87/026"]["status"] == "civil"
    assert "in memoriam" not in by_num["87/026"]["posto_atual"].lower()
    assert by_num["87/004"]["apelido"] == "Lalão"
    assert by_num["87/001"]["apelido"] == "Rato"
    assert by_num["87/005"]["nome"] == "Alexandre dos Anjos"
    assert by_num["87/055"]["nome"] == "Ricardo Augusto Tavares Santos"
    assert by_num["87/055"]["foto_url"] == ""
    assert by_num["87/055"]["linkedin"] == ""
    assert by_num["87/150"]["status"] == "falecido"
    assert by_num["87/036"]["apelido"] == "bananinha"
    assert by_num["87/041"]["apelido"] == "Ameba"
    assert by_num["87/098"]["nome"] == "Dirceu Macedo Vianna"
    assert by_num["87/098"]["foto_url"] == ""
    assert "policial" not in by_num["87/098"]["posto_atual"].lower()
    assert by_num["87/147"]["nome"] == "Luciano Tavessia"
    assert by_num["90/187"]["status"] == "falecido"

    # Verifica gravação do evento na tabela sync_events
    with get_connection() as conn:
        rows = conn.execute("SELECT client_id, action_type, created_at FROM sync_events").fetchall()
        assert len(rows) == 1
        assert rows[0]["client_id"] == "pytest-bearer"
        assert "-03:00" in rows[0]["created_at"]

    # 2) Via cookie gravado no TestClient + acesso a retrato protegido
    sync_cookie = client.post("/api/sync", json={"client_id": "pytest-cookie", "actions": []})
    assert sync_cookie.status_code == 200
    portrait_resp = client.get("/assets/portraits/87_001_alencar.jpg")
    assert portrait_resp.status_code == 200
    assert portrait_resp.headers["content-type"].startswith("image/jpeg")


def test_members_search_by_apelido(client: TestClient) -> None:
    token = client.post("/api/auth/login", json={"pin": "1987"}).json()["token"]
    resp = client.get("/api/members?q=Lala", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    nums = [m["num"] for m in data["members"]]
    assert "87/004" in nums
