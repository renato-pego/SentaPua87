# -*- coding: utf-8 -*-
"""Aplicação FastAPI do App PWA BQ87 — 40 Anos."""

import hmac
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .comments_store import (
    create_comment,
    export_comments_csv,
    list_comments,
    update_comment_status,
)

from .config import (
    COOKIE_NAME,
    DRIVE_LINKS,
    FRONTEND_DIR,
    TOKEN_TTL_SECONDS,
    create_session_token,
    get_turma_pin,
    now_br_iso,
    verify_session_token,
)
from .db import (
    compute_stats,
    get_all_members,
    get_all_milestones,
    get_all_stories,
    get_connection,
    get_or_create_secret,
    init_db,
    is_exterior,
    normalize_text,
    record_sync_actions,
)


class LoginRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=64)


class SyncAction(BaseModel):
    type: str = Field(..., min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncRequest(BaseModel):
    client_id: str = Field(default="web", min_length=1, max_length=128)
    last_sync: Optional[str] = None
    actions: list[SyncAction] = Field(default_factory=list)


class CommentCreateRequest(BaseModel):
    member_num: str = Field(..., min_length=1, max_length=32)
    author_name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="Correção de dados", max_length=80)
    message: str = Field(..., min_length=1, max_length=2000)

    @field_validator("member_num", "author_name", "message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campo obrigatório não pode ficar em branco.")
        return cleaned


class CommentStatusRequest(BaseModel):
    status: Literal["pendente", "aplicado"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inicializa banco SQLite e garante segredo de sessão na subida."""
    init_db()
    with get_connection() as conn:
        get_or_create_secret(conn)
    yield


app = FastAPI(title="BQ87 — 40 Anos API", version="1.0.0", lifespan=lifespan)


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def _is_request_authenticated(request: Request) -> bool:
    token = _extract_token(request)
    if not token:
        return False
    with get_connection() as conn:
        secret = get_or_create_secret(conn)
    return verify_session_token(token, secret)


def require_auth(request: Request) -> None:
    """Dependência de proteção por PIN da turma via Bearer token ou cookie."""
    if not _is_request_authenticated(request):
        raise HTTPException(status_code=401, detail="Acesso restrito à Turma BQ87. Informe o PIN.")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Healthcheck público para Render e monitoramento."""
    return {
        "status": "ok",
        "app": "BQ87-40-Anos",
        "time_br": now_br_iso(),
    }


@app.post("/api/auth/login")
def auth_login(body: LoginRequest, response: Response) -> dict[str, Any]:
    """Valida o PIN da turma, retorna token Bearer e grava cookie HttpOnly."""
    expected_pin = get_turma_pin()
    if not hmac.compare_digest(body.pin.strip(), expected_pin):
        raise HTTPException(status_code=401, detail="PIN incorreto. Tente novamente.")

    with get_connection() as conn:
        secret = get_or_create_secret(conn)

    token = create_session_token(secret)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=TOKEN_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {
        "ok": True,
        "token": token,
        "server_time_br": now_br_iso(),
    }


@app.post("/api/auth/logout")
def auth_logout(response: Response) -> dict[str, bool]:
    """Encerra a sessão removendo o cookie."""
    response.delete_cookie(key=COOKIE_NAME, path="/")
    return {"ok": True}


@app.get("/api/auth/session")
def auth_session(request: Request) -> dict[str, Any]:
    """Verifica se o cliente possui sessão ativa válida."""
    return {
        "authenticated": _is_request_authenticated(request),
        "server_time_br": now_br_iso(),
    }


@app.post("/api/sync", dependencies=[Depends(require_auth)])
def sync_data(body: SyncRequest) -> dict[str, Any]:
    """Recebe deltas offline em lote e devolve snapshot atualizado da turma."""
    with get_connection() as conn:
        members = get_all_members(conn)
        member_by_num = {m["num"]: m for m in members}

        raw_actions = [action.model_dump() for action in body.actions]
        for action in body.actions:
            if action.type == "add_comment":
                p = action.payload or {}
                m_num = str(p.get("member_num") or "").strip()
                author = str(p.get("author_name") or "").strip()
                cat = str(p.get("category") or "Correção de dados").strip()
                msg = str(p.get("message") or "").strip()
                if m_num in member_by_num and author and msg:
                    create_comment(
                        conn,
                        member_num=m_num,
                        member_guerra=member_by_num[m_num]["guerra"],
                        author_name=author[:120],
                        category=cat[:80] or "Correção de dados",
                        message=msg[:2000],
                    )

        applied = record_sync_actions(conn, body.client_id, raw_actions)
        milestones = get_all_milestones(conn)
        stories = get_all_stories(conn)
        comments_storage, comments = list_comments(conn)

    stats = compute_stats(members)
    return {
        "server_time_br": now_br_iso(),
        "applied_actions": applied,
        "stats": stats,
        "members": members,
        "milestones": milestones,
        "stories": stories,
        "comments": comments,
        "comments_storage": comments_storage,
        "drive_links": DRIVE_LINKS,
    }


@app.get("/api/comments", dependencies=[Depends(require_auth)])
def get_comments(
    member_num: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    """Lista comentários da turma com filtros por integrante, status, categoria ou texto."""
    with get_connection() as conn:
        storage, comments = list_comments(conn)

    m_norm = normalize_text(member_num)
    st_norm = normalize_text(status)
    cat_norm = normalize_text(category)
    q_norm = normalize_text(q)

    filtered: list[dict[str, Any]] = []
    for c in comments:
        if m_norm and normalize_text(c.get("member_num")) != m_norm:
            continue
        if st_norm and st_norm != "all" and normalize_text(c.get("status")) != st_norm:
            continue
        if cat_norm and cat_norm != "all" and normalize_text(c.get("category")) != cat_norm:
            continue
        if q_norm:
            hay = normalize_text(
                " ".join(
                    str(c.get(k) or "")
                    for k in ("member_num", "member_guerra", "author_name", "category", "message")
                )
            )
            if q_norm not in hay:
                continue
        filtered.append(c)

    return {
        "count": len(filtered),
        "storage": storage,
        "comments": filtered,
        "server_time_br": now_br_iso(),
    }


@app.post("/api/comments", status_code=201, dependencies=[Depends(require_auth)])
def post_comment(body: CommentCreateRequest) -> dict[str, Any]:
    """Registra um novo comentário em um card de integrante."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT num, guerra FROM members WHERE num = ?",
            (body.member_num,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Integrante não encontrado.")
        storage, comment = create_comment(
            conn,
            member_num=row["num"],
            member_guerra=row["guerra"],
            author_name=body.author_name,
            category=body.category,
            message=body.message,
        )

    return {
        "ok": True,
        "storage": storage,
        "comment": comment,
        "server_time_br": now_br_iso(),
    }


@app.patch("/api/comments/{comment_id}", dependencies=[Depends(require_auth)])
def patch_comment_status(comment_id: int, body: CommentStatusRequest) -> dict[str, Any]:
    """Atualiza o status do comentário para 'pendente' ou 'aplicado'."""
    with get_connection() as conn:
        try:
            storage, comment = update_comment_status(conn, comment_id, body.status)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "ok": True,
        "storage": storage,
        "comment": comment,
        "server_time_br": now_br_iso(),
    }


@app.get("/api/comments/export.csv", dependencies=[Depends(require_auth)])
def download_comments_csv() -> Response:
    """Exporta todos os comentários em CSV (UTF-8 BOM para abrir direto no Excel)."""
    with get_connection() as conn:
        _, comments = list_comments(conn)
    csv_text = export_comments_csv(comments)
    return Response(
        content="\ufeff" + csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bq87_comentarios_turma.csv"'},
    )


@app.get("/api/members", dependencies=[Depends(require_auth)])
def list_members(
    q: Optional[str] = Query(default=None),
    origem: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    has_apelido: Optional[bool] = Query(default=None),
    has_foto: Optional[bool] = Query(default=None),
    local: Optional[str] = Query(default=None),
) -> dict[str, Any]:
    """Consulta integrantes com filtros combináveis e busca sem acentos."""
    with get_connection() as conn:
        members = get_all_members(conn)

    q_norm = normalize_text(q)
    origem_norm = normalize_text(origem)
    status_norm = normalize_text(status)
    local_norm = normalize_text(local)

    filtered: list[dict[str, Any]] = []
    for m in members:
        if origem_norm and origem_norm != "all" and normalize_text(m.get("origem")) != origem_norm:
            continue

        if status_norm and status_norm != "all":
            m_status = normalize_text(m.get("status"))
            if status_norm == "exterior":
                if not is_exterior(m):
                    continue
            elif status_norm == "militar":
                if "falecido" in m_status or "militar" not in m_status:
                    continue
            elif status_norm == "estrangeiro":
                if "falecido" in m_status or "estrangeiro" not in m_status:
                    continue
            elif status_norm == "civil":
                if "falecido" in m_status or "militar" in m_status or "estrangeiro" in m_status:
                    continue
            elif status_norm == "falecido":
                if "falecido" not in m_status:
                    continue
            elif status_norm not in m_status:
                continue

        if has_apelido is True and not (m.get("apelido") or "").strip():
            continue
        if has_apelido is False and (m.get("apelido") or "").strip():
            continue

        has_any_photo = bool((m.get("foto_url") or "").strip() or (m.get("foto_1989_url") or "").strip())
        if has_foto is True and not has_any_photo:
            continue
        if has_foto is False and has_any_photo:
            continue

        if local_norm:
            loc_haystack = normalize_text(
                f"{m.get('local', '')} {m.get('localidade', '')} {m.get('cidade_origem_1989', '')}"
            )
            if local_norm not in loc_haystack:
                continue

        if q_norm:
            haystack = normalize_text(
                " ".join(
                    str(m.get(field) or "")
                    for field in (
                        "num",
                        "guerra",
                        "apelido",
                        "nome",
                        "posto_atual",
                        "posto",
                        "local",
                        "localidade",
                        "cidade_origem_1989",
                        "destaque",
                        "resumo_profissional",
                    )
                )
            )
            if q_norm not in haystack:
                continue

        filtered.append(m)

    return {
        "count": len(filtered),
        "members": filtered,
        "server_time_br": now_br_iso(),
    }


@app.get("/api/stats", dependencies=[Depends(require_auth)])
def get_stats() -> dict[str, Any]:
    """Retorna os indicadores estatísticos consolidados da turma."""
    with get_connection() as conn:
        members = get_all_members(conn)
    stats = compute_stats(members)
    stats["server_time_br"] = now_br_iso()
    return stats


def _serve_portrait_from_dir(subdir: str, filename: str) -> FileResponse:
    """Serve retrato otimizado do diretório especificado com verificação contra path traversal."""
    portraits_dir = (FRONTEND_DIR / "assets" / subdir).resolve()
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")
    target = (portraits_dir / safe_name).resolve()
    if not str(target).startswith(str(portraits_dir)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Retrato não encontrado.")
    return FileResponse(
        path=str(target),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@app.get("/assets/portraits/{filename}", dependencies=[Depends(require_auth)])
def get_portrait(filename: str) -> FileResponse:
    """Serve retratos atuais otimizados somente para sessões autenticadas."""
    return _serve_portrait_from_dir("portraits", filename)


@app.get("/assets/portraits_1989/{filename}", dependencies=[Depends(require_auth)])
def get_portrait_1989(filename: str) -> FileResponse:
    """Serve retratos históricos de 1989 otimizados somente para sessões autenticadas."""
    return _serve_portrait_from_dir("portraits_1989", filename)


# Arquivos estáticos públicos do shell PWA
app.mount(
    "/assets/icons",
    StaticFiles(directory=str(FRONTEND_DIR / "assets" / "icons"), check_dir=False),
    name="assets_icons",
)
app.mount(
    "/assets/media",
    StaticFiles(directory=str(FRONTEND_DIR / "assets" / "media"), check_dir=False),
    name="assets_media",
)


def _serve_frontend_file(rel_path: str, media_type: str, no_cache: bool = False) -> FileResponse:
    target = FRONTEND_DIR / rel_path
    if not target.is_file():
        return JSONResponse({"detail": f"Arquivo {rel_path} não encontrado."}, status_code=404)  # type: ignore[return-value]
    headers = {"Cache-Control": "no-cache"} if no_cache else {}
    return FileResponse(path=str(target), media_type=media_type, headers=headers)


@app.get("/")
def serve_index() -> FileResponse:
    return _serve_frontend_file("index.html", "text/html; charset=utf-8", no_cache=True)


@app.get("/styles.css")
def serve_styles() -> FileResponse:
    return _serve_frontend_file("styles.css", "text/css; charset=utf-8", no_cache=True)


@app.get("/app.js")
def serve_app_js() -> FileResponse:
    return _serve_frontend_file("app.js", "application/javascript; charset=utf-8", no_cache=True)


@app.get("/manifest.json")
def serve_manifest() -> FileResponse:
    return _serve_frontend_file("manifest.json", "application/manifest+json; charset=utf-8", no_cache=True)


@app.get("/sw.js")
def serve_sw() -> FileResponse:
    return _serve_frontend_file("sw.js", "application/javascript; charset=utf-8", no_cache=True)
