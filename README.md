# BQ87 — 40 Anos | App PWA da Turma EPCAR 1987 / AFA Pégasus 90

Aplicativo Web Progressivo (**PWA Offline-First**) para compartilhar com os integrantes da turma por link único no WhatsApp ou instalar diretamente no celular (Android / iOS) e desktop.

---

## Estrutura (`Padrão B`)

```text
app/
├── frontend/               # PWA (HTML5, CSS3 Dark Theme, Vanilla JS, manifest.json, sw.js)
│   └── assets/             # Ícones PWA, fotos históricas otimizadas e retratos protegidos
├── backend/                # API FastAPI com blindagem de fuso Brasília (UTC-3) e autenticação PIN
│   ├── config.py
│   ├── db.py
│   └── main.py
├── database/               # DDL schema.sql e banco SQLite bq87.db
├── scripts/                # build_assets_and_seed.py (otimização Pillow + seed do SQLite)
├── tests/                  # Suíte de testes pytest (test_api.py)
├── render.yaml             # Blueprint pronto para deploy no Render
└── requirements.txt
```

---

## Principais Endpoints

| Método | Rota | Descrição | Acesso |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Healthcheck da aplicação com hora de Brasília (`UTC-3`) | Público |
| `POST` | `/api/auth/login` | Valida o PIN da turma, retorna Bearer token e grava cookie `bq87_session` | Público |
| `POST` | `/api/auth/logout` | Encerra sessão limpando o cookie | Público |
| `GET` | `/api/auth/session` | Verifica se o navegador já está autenticado | Público |
| `POST` | `/api/sync` | Recebe deltas offline (`offlineSyncQueue`) e devolve snapshot completo | PIN |
| `GET` | `/api/members` | Busca integrantes com filtros (`q`, `origem`, `status`, `has_apelido`, `has_foto`, `local`) | PIN |
| `GET` | `/api/stats` | Estatísticas consolidadas da turma | PIN |
| `GET` | `/assets/portraits/{arquivo}` | Retratos dos integrantes | PIN |

---

## Como Executar Localmente (Windows / PowerShell)

1. **Atualizar banco/mídias (quando alterar `03_preenchidos/integrantes_enriquecidos.json`):**
   ```powershell
   python app/scripts/build_assets_and_seed.py
   ```

2. **Subir o servidor local:**
   ```powershell
   app\.venv\Scripts\uvicorn backend.main:app --app-dir app --host 0.0.0.0 --port 8000
   ```

3. Acesse `http://localhost:8000` e informe o PIN padrão **`1987`**.

---

## Como Alterar o PIN e Publicar no Render (Grátis / Compartilhável)

1. **Suba a pasta `app/` para um repositório no GitHub** (o arquivo `.gitignore` já exclui `.venv/`).
2. No painel do **Render** (`render.com`), crie um **Web Service** (ou use **New + -> Blueprint** apontando para `app/render.yaml`):
   - **Root Directory:** `app`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
3. Nas variáveis de ambiente (**Environment Variables**), defina:
   - `BQ87_PIN`: o código secreto da turma (ex.: `1987` ou outro combinado no grupo)
   - `BQ87_SECRET`: chave aleatória longa para assinatura dos tokens de sessão
4. Após o deploy, basta enviar o link `https://seu-app.onrender.com` e o PIN no WhatsApp da turma.
