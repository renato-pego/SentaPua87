# -*- coding: utf-8 -*-
"""Configurações globais, blindagem de fuso UTC-3 e utilitários de token HMAC."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ_BR = timezone(timedelta(hours=-3))

APP_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = APP_DIR / "frontend"
SCHEMA_PATH = APP_DIR / "database" / "schema.sql"
DATABASE_PATH = Path(os.getenv("BQ87_DB_PATH", str(APP_DIR / "database" / "bq87.db")))

TURMA_PIN = os.getenv("BQ87_PIN", "1987")
COOKIE_NAME = "bq87_session"
TOKEN_TTL_SECONDS = 30 * 24 * 3600

DRIVE_LINKS = {
    "video_30_anos": "https://drive.google.com/file/d/1tPeBz09LqRVqyzZKTYaK0N8zVB0cG94q/view",
    "pasta_drive": "https://drive.google.com/drive/folders/1wfEkVYicYGUfGpf0ElQ8oK3-jiBk31Xj",
    "esquadrilha_1993_pdf": "https://drive.google.com/file/d/1zRrBXCIXY9uza56mNhW_eeZPH3ycfprE/view",
    "revista_original_folder": "https://drive.google.com/drive/folders/1djI5K0B_DIb9AJWrmDQk4yQtE3Zv-nXv",
    "almanaque_msd_2018_pdf": "https://drive.google.com/file/d/13EBw7KwCVxgs-qpu_NCIamdxSSGdGjLW/view",
    "opusculo_incaer_epcar_pdf": "https://drive.google.com/file/d/11CNAcAZGVtLHkkvAYjEXb1Knh-fsZ4N7/view",
    "revista_aeronautica_302_pdf": "https://drive.google.com/file/d/1W3U77AlWL8Wvvov6i0hga0nL9rDqyvpF/view",
    "dossie_editorial_doc": "https://docs.google.com/document/d/17tn0tt-KoYdz0K7ns6QJ5KM3ca-xgIlhTQLoQKUrDgs/view",
    "sumario_esquadrilha_1993_doc": "https://docs.google.com/document/d/1iZnIpZrowMhvJ1msUibI-oUQso3fad-t6hqH5EzVpPM/view",
}


def get_database_path() -> Path:
    """Retorna o caminho atual do SQLite permitindo sobrescrita via BQ87_DB_PATH."""
    env_path = os.getenv("BQ87_DB_PATH")
    return Path(env_path) if env_path else DATABASE_PATH


def get_turma_pin() -> str:
    """Retorna o PIN configurado para acesso da turma."""
    return os.getenv("BQ87_PIN", TURMA_PIN)


def now_br() -> datetime:
    """Retorna datetime ciente do fuso horário de Brasília (UTC-3)."""
    return datetime.now(timezone.utc).astimezone(TZ_BR)


def now_br_iso() -> str:
    """Retorna timestamp ISO 8601 no fuso horário de Brasília (UTC-3)."""
    return now_br().replace(microsecond=0).isoformat()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token(secret: str, ttl_seconds: int = TOKEN_TTL_SECONDS) -> str:
    """Gera token assinado com HMAC-SHA256 válido por ttl_seconds."""
    payload = {
        "sub": "bq87",
        "iat": int(time.time()),
        "exp": int(time.time()) + ttl_seconds,
        "jti": secrets.token_hex(8),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_session_token(token: str, secret: str) -> bool:
    """Valida assinatura HMAC-SHA256 e expiração do token."""
    if not token or "." not in token or not secret:
        return False
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(
            secret.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return False
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        exp = int(payload.get("exp", 0))
        return int(time.time()) <= exp
    except Exception:
        return False
