# -*- coding: utf-8 -*-
"""Armazenamento de comentários da turma via GitHub Issues API com fallback SQLite."""

import csv
import io
import json
import os
import re
import sqlite3
import time
from typing import Any

import httpx

from .config import now_br_iso

COMMENT_LABEL = "bq87-comentario"
JSON_MARKER_RE = re.compile(r"<!--\s*BQ87_COMMENT_JSON\s*(\{.*?\})\s*-->", re.DOTALL)
CACHE_TTL_SECONDS = 10.0

_cache: dict[str, Any] = {
    "repo": "",
    "expires_at": 0.0,
    "comments": [],
}


def get_github_config() -> tuple[str, str]:
    """Retorna (token, repo) configurados no ambiente."""
    token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPO", "renato-pego/SentaPua87").strip()
    return token, repo


def is_github_enabled() -> bool:
    """Indica se a persistência permanente em GitHub Issues está ativa."""
    token, repo = get_github_config()
    return bool(token and repo)


def clear_cache() -> None:
    """Limpa o cache em memória de comentários do GitHub."""
    _cache["repo"] = ""
    _cache["expires_at"] = 0.0
    _cache["comments"] = []


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "BQ87-40-Anos-App/1.0",
    }


def _row_to_comment(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    r = dict(row)
    return {
        "id": int(r["id"]),
        "member_num": str(r.get("member_num") or ""),
        "member_guerra": str(r.get("member_guerra") or ""),
        "author_name": str(r.get("author_name") or ""),
        "category": str(r.get("category") or "Correção de dados"),
        "message": str(r.get("message") or ""),
        "status": str(r.get("status") or "pendente"),
        "created_at": str(r.get("created_at") or ""),
        "updated_at": str(r.get("updated_at") or ""),
        "github_issue_number": r.get("github_issue_number"),
        "github_issue_url": str(r.get("github_issue_url") or ""),
    }


def _issue_to_comment(issue: dict[str, Any]) -> dict[str, Any]:
    body = str(issue.get("body") or "")
    meta: dict[str, Any] = {}
    match = JSON_MARKER_RE.search(body)
    if match:
        try:
            meta = json.loads(match.group(1))
        except json.JSONDecodeError:
            meta = {}

    title = str(issue.get("title") or "")
    member_num = str(meta.get("member_num") or "")
    member_guerra = str(meta.get("member_guerra") or "")
    if not member_num:
        t_match = re.match(r"^\[([^\s•\]]+)\s*•\s*([^\]]+)\]", title)
        if t_match:
            member_num = t_match.group(1).strip()
            member_guerra = t_match.group(2).strip()

    state = str(issue.get("state") or "open").lower()
    status = "aplicado" if state == "closed" else "pendente"
    number = int(issue["number"])

    return {
        "id": number,
        "member_num": member_num,
        "member_guerra": member_guerra,
        "author_name": str(meta.get("author_name") or (issue.get("user") or {}).get("login") or "Colega BQ87"),
        "category": str(meta.get("category") or "Correção de dados"),
        "message": str(meta.get("message") or body).strip(),
        "status": status,
        "created_at": str(meta.get("created_at") or issue.get("created_at") or ""),
        "updated_at": str(issue.get("updated_at") or meta.get("created_at") or ""),
        "github_issue_number": number,
        "github_issue_url": str(issue.get("html_url") or ""),
    }


def _build_issue_body(payload: dict[str, Any]) -> str:
    meta_json = json.dumps(payload, ensure_ascii=False)
    return (
        f"### Comentário na Ficha BQ87\n\n"
        f"- **Integrante:** `{payload['member_num']}` — {payload['member_guerra']}\n"
        f"- **Autor:** {payload['author_name']}\n"
        f"- **Categoria:** {payload['category']}\n"
        f"- **Data (BRT):** {payload['created_at']}\n\n"
        f"**Mensagem:**\n\n{payload['message']}\n\n"
        f"<!-- BQ87_COMMENT_JSON {meta_json} -->"
    )


def _list_sqlite_comments(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, member_num, member_guerra, author_name, category, message,
               status, created_at, updated_at, github_issue_number, github_issue_url
        FROM member_comments
        ORDER BY id DESC
        """
    ).fetchall()
    return [_row_to_comment(r) for r in rows]


def list_comments(conn: sqlite3.Connection) -> tuple[str, list[dict[str, Any]]]:
    """Retorna (storage, comentarios) do GitHub Issues ou fallback SQLite."""
    if not is_github_enabled():
        return "sqlite", _list_sqlite_comments(conn)

    token, repo = get_github_config()
    now_mono = time.monotonic()
    if _cache["repo"] == repo and now_mono < _cache["expires_at"]:
        return "github", list(_cache["comments"])

    url = f"https://api.github.com/repos/{repo}/issues"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                url,
                headers=_github_headers(token),
                params={"state": "all", "labels": COMMENT_LABEL, "per_page": 100},
            )
            resp.raise_for_status()
            issues = resp.json()
    except Exception:
        # Fallback gracioso para SQLite local se o GitHub falhar temporariamente na leitura
        return "sqlite", _list_sqlite_comments(conn)

    comments = [
        _issue_to_comment(item)
        for item in issues
        if isinstance(item, dict) and "pull_request" not in item
    ]
    comments.sort(key=lambda c: c["id"], reverse=True)

    _cache["repo"] = repo
    _cache["expires_at"] = now_mono + CACHE_TTL_SECONDS
    _cache["comments"] = list(comments)
    return "github", comments


def create_comment(
    conn: sqlite3.Connection,
    member_num: str,
    member_guerra: str,
    author_name: str,
    category: str,
    message: str,
) -> tuple[str, dict[str, Any]]:
    """Cria novo comentário no GitHub Issues (quando configurado) e/ou no SQLite local."""
    now_iso = now_br_iso()
    clean_author = author_name.strip()
    clean_category = (category or "Correção de dados").strip() or "Correção de dados"
    clean_message = message.strip()

    if is_github_enabled():
        token, repo = get_github_config()
        meta_payload = {
            "member_num": member_num,
            "member_guerra": member_guerra,
            "author_name": clean_author,
            "category": clean_category,
            "message": clean_message,
            "created_at": now_iso,
        }
        title = f"[{member_num} • {member_guerra}] {clean_category} — {clean_author}"[:240]
        body = _build_issue_body(meta_payload)
        url = f"https://api.github.com/repos/{repo}/issues"

        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                url,
                headers=_github_headers(token),
                json={"title": title, "body": body, "labels": [COMMENT_LABEL]},
            )
            resp.raise_for_status()
            issue = resp.json()

        comment = _issue_to_comment(issue)
        conn.execute(
            """
            INSERT INTO member_comments (
                member_num, member_guerra, author_name, category, message,
                status, created_at, updated_at, github_issue_number, github_issue_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                comment["member_num"],
                comment["member_guerra"],
                comment["author_name"],
                comment["category"],
                comment["message"],
                comment["status"],
                comment["created_at"],
                comment["updated_at"],
                comment["github_issue_number"],
                comment["github_issue_url"],
            ),
        )
        clear_cache()
        return "github", comment

    cur = conn.execute(
        """
        INSERT INTO member_comments (
            member_num, member_guerra, author_name, category, message,
            status, created_at, updated_at, github_issue_number, github_issue_url
        ) VALUES (?, ?, ?, ?, ?, 'pendente', ?, ?, NULL, '')
        """,
        (member_num, member_guerra, clean_author, clean_category, clean_message, now_iso, now_iso),
    )
    row = conn.execute(
        """
        SELECT id, member_num, member_guerra, author_name, category, message,
               status, created_at, updated_at, github_issue_number, github_issue_url
        FROM member_comments
        WHERE id = ?
        """,
        (cur.lastrowid,),
    ).fetchone()
    return "sqlite", _row_to_comment(row)


def update_comment_status(
    conn: sqlite3.Connection,
    comment_id: int,
    new_status: str,
) -> tuple[str, dict[str, Any]]:
    """Alterna o status de um comentário entre 'pendente' e 'aplicado'."""
    if new_status not in ("pendente", "aplicado"):
        raise ValueError("Status inválido. Use 'pendente' ou 'aplicado'.")

    now_iso = now_br_iso()

    if is_github_enabled():
        token, repo = get_github_config()
        url = f"https://api.github.com/repos/{repo}/issues/{comment_id}"
        target_state = "closed" if new_status == "aplicado" else "open"

        with httpx.Client(timeout=15.0) as client:
            resp = client.patch(
                url,
                headers=_github_headers(token),
                json={"state": target_state},
            )
            if resp.status_code == 404:
                raise LookupError(f"Comentário #{comment_id} não encontrado no GitHub.")
            resp.raise_for_status()
            issue = resp.json()

        comment = _issue_to_comment(issue)
        conn.execute(
            """
            UPDATE member_comments
            SET status = ?, updated_at = ?
            WHERE github_issue_number = ?
            """,
            (new_status, now_iso, comment_id),
        )
        clear_cache()
        return "github", comment

    cur = conn.execute(
        """
        UPDATE member_comments
        SET status = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_status, now_iso, comment_id),
    )
    if cur.rowcount == 0:
        raise LookupError(f"Comentário #{comment_id} não encontrado.")

    row = conn.execute(
        """
        SELECT id, member_num, member_guerra, author_name, category, message,
               status, created_at, updated_at, github_issue_number, github_issue_url
        FROM member_comments
        WHERE id = ?
        """,
        (comment_id,),
    ).fetchone()
    return "sqlite", _row_to_comment(row)


def export_comments_csv(comments: list[dict[str, Any]]) -> str:
    """Exporta lista de comentários em formato CSV estruturado."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Data_BRT",
            "Numero",
            "Nome_Guerra",
            "Autor",
            "Categoria",
            "Status",
            "Comentario",
            "Link_GitHub",
        ]
    )
    for c in comments:
        writer.writerow(
            [
                c.get("id", ""),
                c.get("created_at", ""),
                c.get("member_num", ""),
                c.get("member_guerra", ""),
                c.get("author_name", ""),
                c.get("category", ""),
                c.get("status", ""),
                c.get("message", ""),
                c.get("github_issue_url", ""),
            ]
        )
    return buf.getvalue()
