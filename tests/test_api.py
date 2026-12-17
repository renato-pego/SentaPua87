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

from backend.comments_store import clear_cache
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
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    clear_cache()
    with TestClient(app) as tc:
        yield tc
    clear_cache()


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
    assert client.get("/assets/portraits_1989/87_001_alencar_1989.jpg").status_code == 401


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
    assert len(data["members"]) == 239
    assert len(data["milestones"]) >= 10
    assert len(data["stories"]) >= 6
    assert data["stats"]["falecido"] == 13
    assert data["stats"]["identificados"] == 239
    assert data["stats"]["pendentes"] == 0
    assert data["stats"]["estrangeiro"] == 4
    assert data["stats"]["com_foto_1989"] >= 115

    by_num = {m["num"]: m for m in data["members"]}
    assert "90/138" not in by_num
    assert by_num["87/161"]["nome"] == "Gilberto Fernandes dos Santos"
    assert by_num["87/026"]["status"] == "civil"
    assert "in memoriam" not in by_num["87/026"]["posto_atual"].lower()
    assert by_num["87/004"]["apelido"] == "Lalão"
    assert by_num["87/001"]["apelido"] == "Rato"
    assert by_num["87/005"]["nome"] == "Alexandre dos Anjos"
    assert by_num["87/055"]["nome"] == "Ricardo Augusto Tavares Santos"
    assert by_num["87/055"]["foto_url"] == ""
    assert by_num["87/055"]["foto_1989_url"].startswith("/assets/portraits_1989/")
    assert by_num["87/055"]["linkedin"] == ""
    assert by_num["87/150"]["status"] == "falecido"
    assert by_num["87/036"]["apelido"] == "bananinha"
    assert by_num["87/041"]["apelido"] == "Ameba"
    assert by_num["87/098"]["nome"] == "Dirceu Macedo Vianna"
    assert by_num["87/098"]["foto_url"] == ""
    assert "policial" not in by_num["87/098"]["posto_atual"].lower()
    assert by_num["87/147"]["nome"] == "Luciano Tavessia"
    assert by_num["90/147"]["nome"] == "Glauco Fernando Vieira Rossetto"
    assert by_num["90/157"]["nome"] == "Valdenir de Almeida Valentim"
    assert by_num["87/046"]["nome"] == "Adriano Guedes de Souza"
    assert by_num["90/187"]["status"] == "falecido"
    for nacao_num in ("90/186", "90/188", "90/189", "90/190"):
        assert by_num[nacao_num]["status"] == "estrangeiro"
        assert by_num[nacao_num]["nome"]

    # Verifica gravação do evento na tabela sync_events
    with get_connection() as conn:
        rows = conn.execute("SELECT client_id, action_type, created_at FROM sync_events").fetchall()
        assert len(rows) == 1
        assert rows[0]["client_id"] == "pytest-bearer"
        assert "-03:00" in rows[0]["created_at"]

    # 2) Via cookie gravado no TestClient + acesso a retratos protegidos (atual e 1989)
    sync_cookie = client.post("/api/sync", json={"client_id": "pytest-cookie", "actions": []})
    assert sync_cookie.status_code == 200
    portrait_resp = client.get("/assets/portraits/87_001_alencar.jpg")
    assert portrait_resp.status_code == 200
    assert portrait_resp.headers["content-type"].startswith("image/jpeg")

    portrait_1989_resp = client.get("/assets/portraits_1989/87_001_alencar_1989.jpg")
    assert portrait_1989_resp.status_code == 200
    assert portrait_1989_resp.headers["content-type"].startswith("image/jpeg")


def test_members_search_by_apelido(client: TestClient) -> None:
    token = client.post("/api/auth/login", json={"pin": "1987"}).json()["token"]
    resp = client.get("/api/members?q=Lala", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    nums = [m["num"] for m in data["members"]]
    assert "87/004" in nums


def test_comments_auth_crud_csv_and_offline_sync(client: TestClient) -> None:
    # Sem autenticação -> 401
    assert (
        client.post(
            "/api/comments",
            json={"member_num": "87/004", "author_name": "Teste", "message": "Sem auth"},
        ).status_code
        == 401
    )
    assert client.get("/api/comments").status_code == 401
    assert client.get("/api/comments/export.csv").status_code == 401

    token = client.post("/api/auth/login", json={"pin": "1987"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Criar comentário autenticado -> 201
    created = client.post(
        "/api/comments",
        headers=headers,
        json={
            "member_num": "87/004",
            "author_name": "Alencar (87/001)",
            "category": "Novo apelido",
            "message": "Confirmado apelido Lalão desde 1987.",
        },
    )
    assert created.status_code == 201
    c_data = created.json()
    assert c_data["ok"] is True
    assert c_data["storage"] == "sqlite"
    comment = c_data["comment"]
    assert "-03:00" in comment["created_at"]
    assert comment["status"] == "pendente"
    comment_id = comment["id"]

    # Listar e filtrar
    listed = client.get("/api/comments?member_num=87/004", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["count"] == 1

    # Alternar status pendente -> aplicado -> pendente
    patch1 = client.patch(f"/api/comments/{comment_id}", headers=headers, json={"status": "aplicado"})
    assert patch1.status_code == 200
    assert patch1.json()["comment"]["status"] == "aplicado"

    patch2 = client.patch(f"/api/comments/{comment_id}", headers=headers, json={"status": "pendente"})
    assert patch2.status_code == 200
    assert patch2.json()["comment"]["status"] == "pendente"

    # Enviar comentário via fila offline (/api/sync)
    sync_resp = client.post(
        "/api/sync",
        headers=headers,
        json={
            "client_id": "offline-mobile",
            "actions": [
                {
                    "type": "add_comment",
                    "payload": {
                        "member_num": "87/055",
                        "author_name": "Renato",
                        "category": "Correção de dados",
                        "message": "Atualizar cidade atual do Ricardo.",
                    },
                }
            ],
        },
    )
    assert sync_resp.status_code == 200
    sync_json = sync_resp.json()
    assert sync_json["comments_storage"] == "sqlite"
    assert len(sync_json["comments"]) == 2

    # Exportar CSV
    csv_resp = client.get("/api/comments/export.csv", headers=headers)
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    assert "Confirmado apelido Lalão desde 1987." in csv_resp.text
    assert "Atualizar cidade atual do Ricardo." in csv_resp.text


def test_comments_github_issues_mode_mocked(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test_token")
    monkeypatch.setenv("GITHUB_REPO", "renato-pego/SentaPua87")
    clear_cache()

    fake_issues: list[dict] = []

    class FakeResponse:
        def __init__(self, status_code: int, payload: object) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> object:
            return self._payload

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

    class FakeHttpxClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self) -> "FakeHttpxClient":
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, headers: dict, params: dict) -> FakeResponse:
            assert "/repos/renato-pego/SentaPua87/issues" in url
            assert headers["Authorization"] == "Bearer ghp_test_token"
            return FakeResponse(200, list(fake_issues))

        def post(self, url: str, headers: dict, json: dict) -> FakeResponse:
            issue = {
                "number": len(fake_issues) + 101,
                "title": json["title"],
                "body": json["body"],
                "state": "open",
                "html_url": f"https://github.com/renato-pego/SentaPua87/issues/{len(fake_issues) + 101}",
                "updated_at": "2026-12-15T15:30:00Z",
            }
            fake_issues.append(issue)
            return FakeResponse(201, issue)

        def patch(self, url: str, headers: dict, json: dict) -> FakeResponse:
            num = int(url.rsplit("/", 1)[-1])
            for issue in fake_issues:
                if issue["number"] == num:
                    issue["state"] = json["state"]
                    return FakeResponse(200, issue)
            return FakeResponse(404, {"message": "Not Found"})

    monkeypatch.setattr("backend.comments_store.httpx.Client", FakeHttpxClient)

    token = client.post("/api/auth/login", json={"pin": "1987"}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/comments",
        headers=headers,
        json={
            "member_num": "87/001",
            "author_name": "Renato",
            "category": "História / Lembrança",
            "message": "Foto excelente na formatura!",
        },
    )
    assert created.status_code == 201
    c_payload = created.json()
    assert c_payload["storage"] == "github"
    assert c_payload["comment"]["id"] == 101
    assert c_payload["comment"]["github_issue_url"].endswith("/issues/101")

    listed = client.get("/api/comments", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["storage"] == "github"
    assert listed.json()["comments"][0]["message"] == "Foto excelente na formatura!"

    closed = client.patch("/api/comments/101", headers=headers, json={"status": "aplicado"})
    assert closed.status_code == 200
    assert closed.json()["comment"]["status"] == "aplicado"
    assert fake_issues[0]["state"] == "closed"
