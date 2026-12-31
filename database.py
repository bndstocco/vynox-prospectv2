"""
Database layer for Vynox Leads (SQLite).
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator, Optional

if os.environ.get("VYNOX_BASE_DIR"):
    BASE_DIR = os.environ["VYNOX_BASE_DIR"]
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
RECEITA_DIR = os.path.join(DATA_DIR, "receita")
DB_PATH = os.path.join(DATA_DIR, "vynox.db")


def ensure_dirs() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(RECEITA_DIR, exist_ok=True)


def get_db_path() -> str:
    ensure_dirs()
    return DB_PATH


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    ensure_dirs()
    path = db_path or DB_PATH
    conn = sqlite3.connect(path, check_same_thread=False, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=60000;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA cache_size=-262144;")
    conn.execute("PRAGMA mmap_size=2147483648;")
    return conn


@contextmanager
def db_session(db_path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


SCHEMA_SQL = r"""
CREATE TABLE IF NOT EXISTS empresas (
    cnpj TEXT PRIMARY KEY,
    cnpj_basico TEXT,
    cnpj_ordem TEXT,
    cnpj_dv TEXT,
    razao_social TEXT,
    nome_fantasia TEXT,
    cnae_principal TEXT,
    cnae_principal_desc TEXT,
    cnaes_secundarios TEXT,
    natureza_juridica TEXT,
    natureza_juridica_desc TEXT,
    porte TEXT,
    capital_social REAL,
    data_abertura TEXT,
    situacao_cadastral TEXT,
    data_situacao_cadastral TEXT,
    motivo_situacao TEXT,
    data_baixa TEXT,
    tipo_logradouro TEXT,
    logradouro TEXT,
    numero TEXT,
    complemento TEXT,
    bairro TEXT,
    cep TEXT,
    municipio TEXT,
    municipio_nome TEXT,
    uf TEXT,
    ddd1 TEXT,
    telefone1 TEXT,
    ddd2 TEXT,
    telefone2 TEXT,
    email TEXT,
    situacao_especial TEXT,
    data_situacao_especial TEXT,
    simples_opcao TEXT,
    simples_data_opcao TEXT,
    simples_data_exclusao TEXT,
    mei_opcao TEXT,
    mei_data_opcao TEXT,
    mei_data_exclusao TEXT,
    telefone1_full TEXT,
    telefone2_full TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS cnaes (
    codigo TEXT PRIMARY KEY,
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS municipios (
    codigo TEXT PRIMARY KEY,
    nome TEXT
);

CREATE TABLE IF NOT EXISTS naturezas (
    codigo TEXT PRIMARY KEY,
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS motivos (
    codigo TEXT PRIMARY KEY,
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS paises (
    codigo TEXT PRIMARY KEY,
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS qualificacoes (
    codigo TEXT PRIMARY KEY,
    descricao TEXT
);

CREATE TABLE IF NOT EXISTS socios (
    row_key BLOB PRIMARY KEY,
    cnpj_basico TEXT NOT NULL,
    identificador_socio TEXT,
    nome_socio TEXT,
    cnpj_cpf_socio TEXT,
    qualificacao_socio TEXT,
    data_entrada_sociedade TEXT,
    codigo_pais TEXT,
    representante_legal TEXT,
    nome_representante TEXT,
    qualificacao_representante TEXT,
    faixa_etaria TEXT
);

CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cnpj TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL DEFAULT 'Novo',
    whatsapp_confirmado INTEGER NOT NULL DEFAULT 0,
    whatsapp_numero TEXT,
    telefone_extra TEXT,
    site_url TEXT,
    site_status TEXT NOT NULL DEFAULT 'Nao verificado',
    site_verificado_em TEXT,
    observacoes TEXT DEFAULT '',
    data_primeiro_contato TEXT,
    proximo_followup TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (cnpj) REFERENCES empresas(cnpj)
);

CREATE TABLE IF NOT EXISTS interacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_cnpj TEXT NOT NULL,
    tipo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (lead_cnpj) REFERENCES leads(cnpj) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS lead_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_cnpj TEXT NOT NULL,
    telefone TEXT NOT NULL,
    canal TEXT NOT NULL,
    conteudo TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pendente',
    created_at TEXT NOT NULL,
    sent_at TEXT,
    FOREIGN KEY (lead_cnpj) REFERENCES leads(cnpj) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS listas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lista_empresas (
    lista_id INTEGER NOT NULL,
    cnpj TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (lista_id, cnpj),
    FOREIGN KEY (lista_id) REFERENCES listas(id) ON DELETE CASCADE,
    FOREIGN KEY (cnpj) REFERENCES empresas(cnpj)
);

CREATE TABLE IF NOT EXISTS message_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    conteudo TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS importacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competencia TEXT,
    fonte_url TEXT,
    status TEXT,
    mensagem TEXT,
    total_empresas INTEGER DEFAULT 0,
    started_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS import_files (
    competencia TEXT NOT NULL,
    filename TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'em_andamento',
    rows_imported INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    error TEXT,
    PRIMARY KEY (competencia, filename)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE INDEX IF NOT EXISTS idx_empresas_cnae ON empresas(cnae_principal);
CREATE INDEX IF NOT EXISTS idx_empresas_uf ON empresas(uf);
CREATE INDEX IF NOT EXISTS idx_empresas_municipio ON empresas(municipio_nome);
CREATE INDEX IF NOT EXISTS idx_empresas_bairro ON empresas(bairro);
CREATE INDEX IF NOT EXISTS idx_empresas_cep ON empresas(cep);
CREATE INDEX IF NOT EXISTS idx_empresas_situacao ON empresas(situacao_cadastral);
CREATE INDEX IF NOT EXISTS idx_empresas_abertura ON empresas(data_abertura);
CREATE INDEX IF NOT EXISTS idx_empresas_situacao_data ON empresas(data_situacao_cadastral);
CREATE INDEX IF NOT EXISTS idx_empresas_baixa ON empresas(data_baixa);
CREATE INDEX IF NOT EXISTS idx_empresas_capital ON empresas(capital_social);
CREATE INDEX IF NOT EXISTS idx_empresas_porte ON empresas(porte);
CREATE INDEX IF NOT EXISTS idx_empresas_simples ON empresas(simples_opcao);
CREATE INDEX IF NOT EXISTS idx_empresas_mei ON empresas(mei_opcao);
CREATE INDEX IF NOT EXISTS idx_empresas_uf_mun ON empresas(uf, municipio_nome);
CREATE INDEX IF NOT EXISTS idx_empresas_cnae_uf ON empresas(cnae_principal, uf);
CREATE INDEX IF NOT EXISTS idx_empresas_nome_fantasia ON empresas(nome_fantasia);
CREATE INDEX IF NOT EXISTS idx_empresas_razao ON empresas(razao_social);
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_cnpj ON leads(cnpj);
CREATE INDEX IF NOT EXISTS idx_leads_first_contact ON leads(data_primeiro_contato);
CREATE INDEX IF NOT EXISTS idx_interacoes_lead ON interacoes(lead_cnpj);
CREATE INDEX IF NOT EXISTS idx_interacoes_created_at ON interacoes(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_lead_messages_cnpj_status ON lead_messages(lead_cnpj, status, id);
CREATE INDEX IF NOT EXISTS idx_lista_empresas_cnpj ON lista_empresas(cnpj);
"""

DEFAULT_TEMPLATE = """Olá! Tudo bem?

Sou Bernardo, da Vynox.

Gostaria de apresentar uma oportunidade para fortalecer a presença digital da sua empresa e atrair mais clientes.

Ajudamos empresas de {Nicho em poucas palavras} a transmitir mais credibilidade, ganhar visibilidade no Google e conquistar novos clientes com sites exclusivos.

Gostaria de preparar uma demonstração gratuita de como ficaria o site de vocês, sem compromisso.

O investimento é de R$ 500.

Conheça nosso trabalho: https://vynox.net.br/

Posso preparar uma prévia para vocês?"""


def init_db(db_path: Optional[str] = None, schema_version: str = "") -> None:
    with db_session(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=60000;")

        has_app_settings = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='app_settings'"
        ).fetchone()
        has_empresas = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='empresas'"
        ).fetchone()

        # Skip DDL when schema already initialized (avoids locks/overhead on 70GB DB).
        if schema_version and has_app_settings:
            row = conn.execute("SELECT value FROM app_settings WHERE key='schema_version'").fetchone()
            if row and (row["value"] or "") == str(schema_version):
                return

        # Core tables exist: avoid expensive executescript/writes on every boot (DB may be locked by import).
        if has_empresas and has_app_settings:
            try:
                conn.execute("PRAGMA busy_timeout=0;")
                conn.execute(
                    "INSERT OR IGNORE INTO app_settings(key,value) VALUES('schema_version',?)",
                    (str(schema_version or "v4"),),
                )
                conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
            except Exception:
                pass
            return

        conn.executescript(SCHEMA_SQL)
        from messages import DEFAULT_TEMPLATE, DEFAULT_TEMPLATE_NAME

        now = now_iso()
        row = conn.execute(
            "SELECT id, nome, conteudo, is_default FROM message_templates ORDER BY is_default DESC, id ASC LIMIT 1"
        ).fetchone()
        if row:
            template_id = row["id"]
            needs_update = (
                (row["nome"] or "") != DEFAULT_TEMPLATE_NAME
                or (row["conteudo"] or "") != DEFAULT_TEMPLATE
                or int(row["is_default"] or 0) != 1
            )
            if needs_update:
                conn.execute(
                    "UPDATE message_templates SET nome=?, conteudo=?, is_default=1, updated_at=? WHERE id=?",
                    (DEFAULT_TEMPLATE_NAME, DEFAULT_TEMPLATE, now, template_id),
                )
            conn.execute("DELETE FROM message_templates WHERE id<>?", (template_id,))
        else:
            conn.execute(
                "INSERT INTO message_templates (nome, conteudo, is_default, created_at, updated_at) VALUES (?, ?, 1, ?, ?)",
                (DEFAULT_TEMPLATE_NAME, DEFAULT_TEMPLATE, now, now),
            )
        # settings defaults
        defaults = {
            "receita_base_url": "https://arquivos.receitafederal.gov.br/public.php/dav/files/gn672Ad4CF8N6TK/Dados/Cadastros/CNPJ/",
            "receita_competencia": "",
            "receita_last_import": "",
            "receita_total_empresas": "",
        }
        for k, v in defaults.items():
            conn.execute("INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)", (k, v))
        if schema_version:
            conn.execute(
                "INSERT INTO app_settings(key,value) VALUES('schema_version',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(schema_version),),
            )
        try:
            conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
        except Exception:
            pass


def get_setting(key: str, default: str = "") -> str:
    with db_session() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row and row["value"] is not None else default


def set_setting(key: str, value: str) -> None:
    with db_session() as conn:
        conn.execute(
            "INSERT INTO app_settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        conn.commit()


def get_db_stats() -> dict:
    with db_session() as conn:
        stats = {}
        for table in ["empresas", "cnaes", "municipios", "naturezas", "motivos", "leads", "listas"]:
            try:
                stats[table] = conn.execute(f"SELECT COUNT(*) as c FROM {table}").fetchone()["c"]
            except Exception:
                stats[table] = 0
        stats["competencia"] = get_setting("receita_competencia", "")
        stats["last_import"] = get_setting("receita_last_import", "")
        return stats


def backup_db(dest_path: str) -> str:
    get_db_path()
    dest_path = os.path.abspath(dest_path)
    source_path = os.path.abspath(DB_PATH)
    if dest_path == source_path:
        raise ValueError("O destino do backup precisa ser diferente do banco em uso.")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    source = sqlite3.connect(source_path, timeout=60)
    try:
        target = sqlite3.connect(dest_path, timeout=60)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    return dest_path
