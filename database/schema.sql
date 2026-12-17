CREATE TABLE IF NOT EXISTS members (
    num TEXT PRIMARY KEY,
    guerra TEXT NOT NULL,
    apelido TEXT DEFAULT '',
    nome TEXT DEFAULT '',
    origem TEXT DEFAULT 'BQ',
    status TEXT DEFAULT 'civil',
    posto_original TEXT DEFAULT '',
    posto_atual TEXT DEFAULT '',
    posto TEXT DEFAULT '',
    local TEXT DEFAULT '',
    localidade TEXT DEFAULT '',
    destaque TEXT DEFAULT '',
    resumo_profissional TEXT DEFAULT '',
    linkedin TEXT DEFAULT '',
    foto_url TEXT DEFAULT '',
    foto_1989_url TEXT DEFAULT '',
    cidade_origem_1989 TEXT DEFAULT '',
    data_falecimento TEXT DEFAULT '',
    local_falecimento TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS milestones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ano TEXT NOT NULL,
    badge TEXT NOT NULL,
    titulo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    foto_url TEXT DEFAULT '',
    ordem INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    badge TEXT NOT NULL,
    autor TEXT NOT NULL,
    periodo TEXT NOT NULL,
    conteudo TEXT NOT NULL,
    citacao TEXT DEFAULT '',
    tag TEXT DEFAULT '',
    ordem INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    action_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS member_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_num TEXT NOT NULL,
    member_guerra TEXT NOT NULL,
    author_name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Correção de dados',
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    github_issue_number INTEGER,
    github_issue_url TEXT DEFAULT ''
);

