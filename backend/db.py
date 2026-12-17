# -*- coding: utf-8 -*-
"""Camada de acesso ao banco SQLite, estatísticas dinâmicas e registro de sync."""

import json
import os
import secrets
import sqlite3
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import SCHEMA_PATH, get_database_path, now_br_iso

EXTERIOR_MARKERS = (
    "londres",
    "washington",
    "pretoria",
    "milao",
    "munique",
    "barcelona",
    "pequim",
    "franca",
    "canada",
    "eua",
    "estados unidos",
    "alemanha",
    "espanha",
    "italia",
    "reino unido",
    "china",
    "vale do loire",
    "roma",
    "lisboa",
    "moscou",
    "bolivia",
    "exterior",
    "internacional",
)


def normalize_text(value: str | None) -> str:
    """Normaliza texto para busca e comparação sem acentos e em minúsculas."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFD", str(value))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower().strip()


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Abre conexão SQLite com WAL e row_factory configurados."""
    target = db_path or get_database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    """Inicializa as tabelas do banco a partir de database/schema.sql e garante colunas novas."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(db_path) as conn:
        conn.executescript(schema_sql)
        existing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(members)").fetchall()
        }
        for col in ("foto_1989_url", "cidade_origem_1989", "data_falecimento", "local_falecimento"):
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE members ADD COLUMN {col} TEXT DEFAULT ''")


def get_or_create_secret(conn: sqlite3.Connection) -> str:
    """Obtém segredo HMAC da variável BQ87_SECRET ou da tabela app_meta."""
    env_secret = os.getenv("BQ87_SECRET", "").strip()
    if env_secret:
        return env_secret

    row = conn.execute("SELECT value FROM app_meta WHERE key = 'session_secret'").fetchone()
    if row and row["value"]:
        return str(row["value"])

    generated = secrets.token_hex(32)
    conn.execute(
        "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('session_secret', ?)",
        (generated,),
    )
    return generated


def get_all_members(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Retorna todos os integrantes ordenados pelo número de turma."""
    rows = conn.execute(
        """
        SELECT num, guerra, apelido, nome, origem, status, posto_original,
               posto_atual, posto, local, localidade, destaque,
               resumo_profissional, linkedin, foto_url, foto_1989_url,
               cidade_origem_1989, data_falecimento, local_falecimento, updated_at
        FROM members
        ORDER BY num ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_all_milestones(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Retorna os marcos da linha do tempo ordenados cronologicamente."""
    rows = conn.execute(
        """
        SELECT id, ano, badge, titulo, descricao, foto_url, ordem
        FROM milestones
        ORDER BY ordem ASC, id ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_all_stories(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Retorna as crônicas e depoimentos ordenados."""
    rows = conn.execute(
        """
        SELECT id, titulo, badge, autor, periodo, conteudo, citacao, tag, ordem
        FROM stories
        ORDER BY ordem ASC, id ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def is_exterior(member: dict[str, Any]) -> bool:
    """Identifica se o integrante possui atuação ou localidade internacional."""
    combined = normalize_text(
        f"{member.get('local', '')} {member.get('localidade', '')} {member.get('cidade_origem_1989', '')}"
    )
    return any(marker in combined for marker in EXTERIOR_MARKERS)


def compute_stats(members: list[dict[str, Any]]) -> dict[str, int]:
    """Calcula estatísticas consolidadas diretamente a partir dos integrantes."""
    total = len(members)
    bq = sum(1 for m in members if (m.get("origem") or "").upper() == "BQ")
    pqd = sum(1 for m in members if (m.get("origem") or "").upper() == "PQD")
    falecido = sum(1 for m in members if "falecido" in normalize_text(m.get("status")))
    estrangeiro = sum(
        1
        for m in members
        if "falecido" not in normalize_text(m.get("status"))
        and "estrangeiro" in normalize_text(m.get("status"))
    )
    militar = sum(
        1
        for m in members
        if "falecido" not in normalize_text(m.get("status"))
        and "militar" in normalize_text(m.get("status"))
    )
    civil = sum(
        1
        for m in members
        if "falecido" not in normalize_text(m.get("status"))
        and "militar" not in normalize_text(m.get("status"))
        and "estrangeiro" not in normalize_text(m.get("status"))
    )
    exterior = sum(1 for m in members if is_exterior(m))
    com_foto = sum(1 for m in members if (m.get("foto_url") or "").strip())
    com_foto_1989 = sum(1 for m in members if (m.get("foto_1989_url") or "").strip())
    com_foto_qualquer = sum(
        1
        for m in members
        if (m.get("foto_url") or "").strip() or (m.get("foto_1989_url") or "").strip()
    )
    com_apelido = sum(1 for m in members if (m.get("apelido") or "").strip())
    identificados = sum(1 for m in members if (m.get("nome") or "").strip())
    pendentes = total - identificados

    return {
        "total": total,
        "bq": bq,
        "pqd": pqd,
        "militar": militar,
        "civil": civil,
        "estrangeiro": estrangeiro,
        "falecido": falecido,
        "exterior": exterior,
        "com_foto": com_foto,
        "com_foto_1989": com_foto_1989,
        "com_foto_qualquer": com_foto_qualquer,
        "com_apelido": com_apelido,
        "identificados": identificados,
        "pendentes": pendentes,
    }


def record_sync_actions(
    conn: sqlite3.Connection,
    client_id: str,
    actions: list[dict[str, Any]],
) -> int:
    """Persiste deltas enviados na rota /api/sync com horário de Brasília (UTC-3)."""
    if not actions:
        return 0
    created_at = now_br_iso()
    applied = 0
    for action in actions:
        action_type = str(action.get("type") or action.get("action_type") or "unknown")
        payload_json = json.dumps(action.get("payload", {}), ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO sync_events (client_id, action_type, payload_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (client_id, action_type, payload_json, created_at),
        )
        applied += 1
    return applied
