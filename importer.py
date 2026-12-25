"""
Importer for Receita Federal CNPJ open data.
Downloads, extracts and imports into SQLite in batches (no full RAM load).
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import sqlite3
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import requests

from database import DATA_DIR, get_connection, now_iso, set_setting, get_setting

BASE_URL = "https://arquivos.receitafederal.gov.br/public.php/dav/files/gn672Ad4CF8N6TK/Dados/Cadastros/CNPJ/"
RECEITA_BASE = BASE_URL
RECEITA_DIR = Path(DATA_DIR) / "receita"
IMPORT_BATCH_SIZE = 20_000
REFERENCE_BATCH_SIZE = 5_000
STAGING_LOOKUP_BATCH_SIZE = 500
COMPANY_INDEXES = {
    "idx_empresas_cnae": "cnae_principal",
    "idx_empresas_uf": "uf",
    "idx_empresas_municipio": "municipio_nome",
    "idx_empresas_bairro": "bairro",
    "idx_empresas_cep": "cep",
    "idx_empresas_situacao": "situacao_cadastral",
    "idx_empresas_abertura": "data_abertura",
    "idx_empresas_situacao_data": "data_situacao_cadastral",
    "idx_empresas_baixa": "data_baixa",
    "idx_empresas_capital": "capital_social",
    "idx_empresas_porte": "porte",
    "idx_empresas_simples": "simples_opcao",
    "idx_empresas_mei": "mei_opcao",
    "idx_empresas_uf_mun": "uf, municipio_nome",
    "idx_empresas_cnae_uf": "cnae_principal, uf",
    "idx_empresas_nome_fantasia": "nome_fantasia",
    "idx_empresas_razao": "razao_social",
    "idx_empresas_cnpj_basico": "cnpj_basico",
}


def ensure_receita_dir() -> Path:
    RECEITA_DIR.mkdir(parents=True, exist_ok=True)
    return RECEITA_DIR


def _webdav_hrefs(url: str, timeout: int = 30) -> list[str]:
    headers = {"User-Agent": "Mozilla/5.0", "Depth": "1"}
    resp = requests.request("PROPFIND", url, headers=headers, timeout=timeout, allow_redirects=True)
    resp.raise_for_status()
    return re.findall(r"<d:href>([^<]+)</d:href>", resp.text)


def _normalize_base_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/"


def list_competencias(base_url: str = BASE_URL, timeout: int = 30) -> list[str]:
    base_url = _normalize_base_url(base_url)
    # Try WebDAV PROPFIND first (Nextcloud public share)
    try:
        hrefs = _webdav_hrefs(base_url, timeout=timeout)
        comps = []
        for h in hrefs:
            m = re.search(r"/(\d{4}-\d{2})/?$", h)
            if m:
                comps.append(m.group(1))
        comps = sorted(set(comps))
        if comps:
            return comps
    except Exception:
        pass
    # Fallback: HTML directory listing
    resp = requests.get(base_url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    comps = sorted(set(re.findall(r'href="(\d{4}-\d{2})/?"', resp.text)))
    return comps


def list_files_for_competencia(competencia: str, base_url: str = BASE_URL, timeout: int = 30) -> list[str]:
    base_url = _normalize_base_url(base_url)
    url = base_url + competencia.strip("/") + "/"
    # Try WebDAV PROPFIND first
    try:
        hrefs = _webdav_hrefs(url, timeout=timeout)
        seen = set()
        out = []
        for h in hrefs:
            name = os.path.basename(h.rstrip("/"))
            if name.lower().endswith(".zip") and name not in seen:
                seen.add(name)
                out.append(name)
        if out:
            return sorted(out)
    except Exception:
        pass
    # Fallback: HTML
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    files = re.findall(r'href="([^"]+\.zip)"', resp.text, flags=re.IGNORECASE)
    seen = set()
    out = []
    for f in files:
        name = os.path.basename(f)
        if name.lower().endswith(".zip") and name not in seen:
            seen.add(name)
            out.append(name)
    return sorted(out)


def download_file(url: str, dest: Path, progress_cb: Optional[Callable[[int, int], None]] = None, chunk_size: int = 1024 * 1024) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        downloaded = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=chunk_size):
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)
    tmp.replace(dest)
    return dest


def _open_zip_first_file(zip_path: Path):
    zf = zipfile.ZipFile(zip_path, "r")
    names = zf.namelist()
    if not names:
        zf.close()
        raise ValueError(f"Zip vazio: {zip_path}")
    name = names[0]
    fh = zf.open(name, "r")
    text = io.TextIOWrapper(fh, encoding="latin1", errors="replace", newline="")
    return zf, text


def _iter_rows(zip_path: Path):
    zf, text = _open_zip_first_file(zip_path)
    try:
        reader = csv.reader(text, delimiter=";", quotechar='"')
        for row in reader:
            yield row
    finally:
        try:
            text.close()
        except Exception:
            pass
        zf.close()


def _clean(val: Optional[str]) -> str:
    if val is None:
        return ""
    v = str(val).strip()
    if v.upper() == "NULL":
        return ""
    return v


def _parse_date(val: str) -> str:
    v = _clean(val)
    if not v or v in {"0", "00000000"}:
        return ""
    if len(v) == 8 and v.isdigit():
        return f"{v[0:4]}-{v[4:6]}-{v[6:8]}"
    return v


def _parse_capital(val: str) -> float:
    v = _clean(val)
    if not v:
        return 0.0
    v = v.replace(".", "").replace(",", ".")
    try:
        return float(v)
    except Exception:
        return 0.0


def _digits(val: str) -> str:
    return re.sub(r"\D", "", val or "")


def _full_phone(ddd: str, phone: str) -> str:
    d = _digits(ddd)
    p = _digits(phone)
    if not p or p == "0":
        return ""
    if d:
        return f"{d}{p}"
    return p


def detect_kind(filename: str) -> str:
    name = os.path.basename(str(filename)).lower()
    if name.startswith("cnae"):
        return "Cnaes"
    if name.startswith("munic"):
        return "Municipios"
    if name.startswith("moti"):
        return "Motivos"
    if name.startswith("nature"):
        return "Naturezas"
    if name.startswith("empresa"):
        return "Empresas"
    if name.startswith("estabele"):
        return "Estabelecimentos"
    if name.startswith("socio"):
        return "Socios"
    if name.startswith("simples"):
        return "Simples"
    if name.startswith("pais"):
        return "Paises"
    if name.startswith("qualif"):
        return "Qualificacoes"
    return "Outro"


def plan_import_order(files: List[str]) -> List[str]:
    priority = {"Cnaes": 10, "Municipios": 20, "Naturezas": 30, "Motivos": 40, "Paises": 45, "Qualificacoes": 46, "Empresas": 50, "Estabelecimentos": 60, "Socios": 65, "Simples": 70, "Outro": 99}
    return sorted(files, key=lambda f: (priority.get(detect_kind(f), 99), os.path.basename(str(f)).lower()))


def _ensure_staging(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stg_empresas (
            cnpj_basico TEXT PRIMARY KEY,
            razao_social TEXT,
            natureza_juridica TEXT,
            capital_social REAL,
            porte TEXT
        )
        """
    )
    conn.execute("DROP INDEX IF EXISTS idx_stg_empresas_basico")
    conn.commit()


def _drop_company_indexes(conn: sqlite3.Connection) -> None:
    for name in COMPANY_INDEXES:
        conn.execute(f"DROP INDEX IF EXISTS {name}")
    conn.commit()


def _ensure_company_indexes(
    conn: sqlite3.Connection,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> None:
    for name, columns in COMPANY_INDEXES.items():
        if progress_cb:
            progress_cb(f"Reconstruindo indice {name}...")
        conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON empresas({columns})")
    conn.commit()


def import_reference(conn: sqlite3.Connection, table: str, zip_path: Path, progress_cb: Optional[Callable[[int], None]] = None) -> int:
    cur = conn.cursor()
    # municipios usa coluna "nome"; demais tabelas de referencia usam "descricao"
    col = "nome" if table == "municipios" else "descricao"
    batch = []
    count = 0
    for row in _iter_rows(zip_path):
        if len(row) < 2:
            continue
        codigo = _clean(row[0])
        desc = _clean(row[1])
        if not codigo:
            continue
        batch.append((codigo, desc))
        if len(batch) >= REFERENCE_BATCH_SIZE:
            cur.executemany(f"INSERT OR REPLACE INTO {table} (codigo, {col}) VALUES (?, ?)", batch)
            conn.commit()
            count += len(batch)
            if progress_cb:
                progress_cb(count)
            batch = []
    if batch:
        cur.executemany(f"INSERT OR REPLACE INTO {table} (codigo, {col}) VALUES (?, ?)", batch)
        conn.commit()
        count += len(batch)
        if progress_cb:
            progress_cb(count)
    return count


def import_empresas(conn: sqlite3.Connection, zip_path: Path, progress_cb: Optional[Callable[[int], None]] = None) -> int:
    _ensure_staging(conn)
    cur = conn.cursor()
    batch = []
    count = 0
    for row in _iter_rows(zip_path):
        if len(row) < 6:
            continue
        cnpj_basico = _clean(row[0]).zfill(8)
        razao = _clean(row[1])
        natureza = _clean(row[2])
        capital = _parse_capital(row[4])
        porte = _clean(row[5])
        batch.append((cnpj_basico, razao, natureza, capital, porte))
        if len(batch) >= IMPORT_BATCH_SIZE:
            cur.executemany(
                """
                INSERT INTO stg_empresas (cnpj_basico, razao_social, natureza_juridica, capital_social, porte)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(cnpj_basico) DO UPDATE SET
                    razao_social=excluded.razao_social,
                    natureza_juridica=excluded.natureza_juridica,
                    capital_social=excluded.capital_social,
                    porte=excluded.porte
                """,
                batch,
            )
            conn.commit()
            count += len(batch)
            if progress_cb:
                progress_cb(count)
            batch = []
    if batch:
        cur.executemany(
            """
            INSERT INTO stg_empresas (cnpj_basico, razao_social, natureza_juridica, capital_social, porte)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cnpj_basico) DO UPDATE SET
                razao_social=excluded.razao_social,
                natureza_juridica=excluded.natureza_juridica,
                capital_social=excluded.capital_social,
                porte=excluded.porte
            """,
            batch,
        )
        conn.commit()
        count += len(batch)
        if progress_cb:
            progress_cb(count)
    return count


def import_simples(conn: sqlite3.Connection, zip_path: Path, progress_cb: Optional[Callable[[int], None]] = None) -> int:
    # Each Simples row updates a company by CNPJ básico. Without this index,
    # SQLite scans the entire (very large) companies table for every row.
    conn.execute("CREATE INDEX IF NOT EXISTS idx_empresas_cnpj_basico ON empresas(cnpj_basico)")
    conn.commit()
    cur = conn.cursor()
    batch = []
    count = 0
    sql = """
        UPDATE empresas SET
            simples_opcao = ?,
            simples_data_opcao = ?,
            simples_data_exclusao = ?,
            mei_opcao = ?,
            mei_data_opcao = ?,
            mei_data_exclusao = ?
        WHERE cnpj_basico = ?
    """
    for row in _iter_rows(zip_path):
        if len(row) < 7:
            continue
        cnpj_basico = _clean(row[0]).zfill(8)
        batch.append((_clean(row[1]), _parse_date(row[2]), _parse_date(row[3]), _clean(row[4]), _parse_date(row[5]), _parse_date(row[6]), cnpj_basico))
        if len(batch) >= IMPORT_BATCH_SIZE:
            cur.executemany(sql, batch)
            conn.commit()
            count += len(batch)
            if progress_cb:
                progress_cb(count)
            batch = []
    if batch:
        cur.executemany(sql, batch)
        conn.commit()
        count += len(batch)
        if progress_cb:
            progress_cb(count)
    return count


def import_socios(conn: sqlite3.Connection, zip_path: Path, progress_cb: Optional[Callable[[int], None]] = None) -> int:
    cur = conn.cursor()
    batch = []
    count = 0
    sql = """
        INSERT OR IGNORE INTO socios (
            row_key, cnpj_basico, identificador_socio, nome_socio, cnpj_cpf_socio,
            qualificacao_socio, data_entrada_sociedade, codigo_pais, representante_legal,
            nome_representante, qualificacao_representante, faixa_etaria
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
    """
    for row in _iter_rows(zip_path):
        if len(row) < 11:
            continue
        values = [
            _clean(row[0]).zfill(8),
            _clean(row[1]),
            _clean(row[2]),
            _clean(row[3]),
            _clean(row[4]),
            _parse_date(row[5]),
            _clean(row[6]),
            _clean(row[7]),
            _clean(row[8]),
            _clean(row[9]),
            _clean(row[10]),
        ]
        row_key = hashlib.blake2b("\x1f".join(values).encode("utf-8"), digest_size=16).digest()
        batch.append((row_key, *values))
        if len(batch) >= IMPORT_BATCH_SIZE:
            cur.executemany(sql, batch)
            conn.commit()
            count += len(batch)
            if progress_cb:
                progress_cb(count)
            batch = []
    if batch:
        cur.executemany(sql, batch)
        conn.commit()
        count += len(batch)
        if progress_cb:
            progress_cb(count)
    return count


def import_estabelecimentos(conn: sqlite3.Connection, zip_path: Path, progress_cb: Optional[Callable[[int], None]] = None) -> int:
    _ensure_staging(conn)
    cur = conn.cursor()
    cnaes = {r[0]: r[1] for r in cur.execute("SELECT codigo, descricao FROM cnaes").fetchall()}
    municipios = {r[0]: r[1] for r in cur.execute("SELECT codigo, nome FROM municipios").fetchall()}
    naturezas = {r[0]: r[1] for r in cur.execute("SELECT codigo, descricao FROM naturezas").fetchall()}
    motivos = {r[0]: r[1] for r in cur.execute("SELECT codigo, descricao FROM motivos").fetchall()}

    situacao_map = {"01": "Nula", "02": "Ativa", "03": "Suspensa", "04": "Inapta", "08": "Baixada"}
    porte_map = {"00": "Nao informado", "01": "Micro empresa", "03": "Empresa de pequeno porte", "05": "Demais"}

    raw_batch: List[List[str]] = []
    count = 0
    now = now_iso()
    sql = """
        INSERT INTO empresas (
            cnpj, cnpj_basico, cnpj_ordem, cnpj_dv,
            razao_social, nome_fantasia,
            cnae_principal, cnae_principal_desc, cnaes_secundarios,
            natureza_juridica, natureza_juridica_desc, porte, capital_social,
            data_abertura, situacao_cadastral, data_situacao_cadastral, motivo_situacao, data_baixa,
            tipo_logradouro, logradouro, numero, complemento, bairro, cep,
            municipio, municipio_nome, uf,
            ddd1, telefone1, ddd2, telefone2, email,
            situacao_especial, data_situacao_especial,
            telefone1_full, telefone2_full, updated_at
        ) VALUES (
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
        )
        ON CONFLICT(cnpj) DO UPDATE SET
            razao_social=CASE WHEN excluded.razao_social!='' THEN excluded.razao_social ELSE empresas.razao_social END,
            nome_fantasia=CASE WHEN excluded.nome_fantasia!='' THEN excluded.nome_fantasia ELSE empresas.nome_fantasia END,
            cnae_principal=excluded.cnae_principal,
            cnae_principal_desc=excluded.cnae_principal_desc,
            cnaes_secundarios=excluded.cnaes_secundarios,
            natureza_juridica=CASE WHEN excluded.natureza_juridica!='' THEN excluded.natureza_juridica ELSE empresas.natureza_juridica END,
            natureza_juridica_desc=CASE WHEN excluded.natureza_juridica_desc!='' THEN excluded.natureza_juridica_desc ELSE empresas.natureza_juridica_desc END,
            porte=CASE WHEN excluded.porte!='' THEN excluded.porte ELSE empresas.porte END,
            capital_social=CASE WHEN excluded.capital_social>0 THEN excluded.capital_social ELSE empresas.capital_social END,
            data_abertura=excluded.data_abertura,
            situacao_cadastral=excluded.situacao_cadastral,
            data_situacao_cadastral=excluded.data_situacao_cadastral,
            motivo_situacao=excluded.motivo_situacao,
            data_baixa=CASE WHEN excluded.data_baixa!='' THEN excluded.data_baixa ELSE empresas.data_baixa END,
            tipo_logradouro=excluded.tipo_logradouro,
            logradouro=excluded.logradouro,
            numero=excluded.numero,
            complemento=excluded.complemento,
            bairro=excluded.bairro,
            cep=excluded.cep,
            municipio=excluded.municipio,
            municipio_nome=excluded.municipio_nome,
            uf=excluded.uf,
            ddd1=excluded.ddd1, telefone1=excluded.telefone1, ddd2=excluded.ddd2, telefone2=excluded.telefone2,
            email=excluded.email,
            situacao_especial=excluded.situacao_especial,
            data_situacao_especial=excluded.data_situacao_especial,
            telefone1_full=excluded.telefone1_full,
            telefone2_full=excluded.telefone2_full,
            updated_at=excluded.updated_at
    """

    def flush_batch(rows: List[List[str]]) -> int:
        if not rows:
            return 0

        basic_ids = list(dict.fromkeys(_clean(row[0]).zfill(8) for row in rows))
        basic_data: Dict[str, Tuple] = {}
        for start in range(0, len(basic_ids), STAGING_LOOKUP_BATCH_SIZE):
            id_batch = basic_ids[start : start + STAGING_LOOKUP_BATCH_SIZE]
            placeholders = ",".join("?" for _ in id_batch)
            found = cur.execute(
                "SELECT cnpj_basico, razao_social, natureza_juridica, capital_social, porte "
                f"FROM stg_empresas WHERE cnpj_basico IN ({placeholders})",
                id_batch,
            ).fetchall()
            for item in found:
                basic_data[item[0]] = (item[1], item[2], item[3], item[4])

        batch = []
        for raw_row in rows:
            row = raw_row if len(raw_row) >= 30 else raw_row + [""] * (30 - len(raw_row))
            basico = _clean(row[0]).zfill(8)
            ordem = _clean(row[1]).zfill(4)
            dv = _clean(row[2]).zfill(2)
            cnpj = f"{basico}{ordem}{dv}"
            nome_fantasia = _clean(row[4])
            situacao = _clean(row[5])
            data_situacao = _parse_date(row[6])
            motivo = _clean(row[7])
            data_abertura = _parse_date(row[10])
            cnae_principal = _clean(row[11])
            cnaes_secundarios = _clean(row[12])
            tipo_logradouro = _clean(row[13])
            logradouro = _clean(row[14])
            numero = _clean(row[15])
            complemento = _clean(row[16])
            bairro = _clean(row[17])
            cep = _digits(_clean(row[18]))
            uf = _clean(row[19]).upper()
            municipio_cod = _clean(row[20])
            ddd1 = _digits(_clean(row[21]))
            tel1 = _digits(_clean(row[22]))
            ddd2 = _digits(_clean(row[23]))
            tel2 = _digits(_clean(row[24]))
            email = _clean(row[27]).lower()
            situacao_especial = _clean(row[28])
            data_situacao_especial = _parse_date(row[29])

            razao, natureza, capital, porte = basic_data.get(basico, ("", "", 0.0, ""))
            cnae_desc = cnaes.get(cnae_principal, "")
            nat_desc = naturezas.get(natureza, "")
            mun_nome = municipios.get(municipio_cod, "")
            motivo_desc = motivos.get(motivo, motivo)
            situacao_nome = situacao_map.get(situacao, situacao)
            porte_nome = porte_map.get(porte, porte)
            tel1_full = _full_phone(ddd1, tel1)
            tel2_full = _full_phone(ddd2, tel2)
            data_baixa = data_situacao if situacao_nome == "Baixada" else ""

            batch.append((
                cnpj, basico, ordem, dv,
                razao, nome_fantasia,
                cnae_principal, cnae_desc, cnaes_secundarios,
                natureza, nat_desc, porte_nome, capital,
                data_abertura, situacao_nome, data_situacao, motivo_desc, data_baixa,
                tipo_logradouro, logradouro, numero, complemento, bairro, cep,
                municipio_cod, mun_nome, uf,
                ddd1, tel1, ddd2, tel2, email,
                situacao_especial, data_situacao_especial,
                tel1_full, tel2_full, now,
            ))

        cur.executemany(sql, batch)
        conn.commit()
        return len(rows)

    for row in _iter_rows(zip_path):
        raw_batch.append(row)
        if len(raw_batch) >= IMPORT_BATCH_SIZE:
            count += flush_batch(raw_batch)
            raw_batch.clear()
            if progress_cb:
                progress_cb(count)
    if raw_batch:
        count += flush_batch(raw_batch)
        if progress_cb:
            progress_cb(count)
    return count


def import_file(zip_path: Path, conn: sqlite3.Connection, progress_cb: Optional[Callable[[int], None]] = None) -> Tuple[str, int]:
    kind = detect_kind(zip_path.name)
    if kind == "Cnaes":
        return kind, import_reference(conn, "cnaes", zip_path, progress_cb)
    if kind == "Municipios":
        return kind, import_reference(conn, "municipios", zip_path, progress_cb)
    if kind == "Motivos":
        return kind, import_reference(conn, "motivos", zip_path, progress_cb)
    if kind == "Paises":
        return kind, import_reference(conn, "paises", zip_path, progress_cb)
    if kind == "Qualificacoes":
        return kind, import_reference(conn, "qualificacoes", zip_path, progress_cb)
    if kind == "Naturezas":
        return kind, import_reference(conn, "naturezas", zip_path, progress_cb)
    if kind == "Empresas":
        return kind, import_empresas(conn, zip_path, progress_cb)
    if kind == "Estabelecimentos":
        return kind, import_estabelecimentos(conn, zip_path, progress_cb)
    if kind == "Socios":
        return kind, import_socios(conn, zip_path, progress_cb)
    if kind == "Simples":
        return kind, import_simples(conn, zip_path, progress_cb)
    return kind, 0


def ensure_import_log(conn: sqlite3.Connection, competencia: str, fonte_url: str) -> int:
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO importacoes (competencia, fonte_url, status, mensagem, total_empresas, started_at) VALUES (?, ?, ?, ?, 0, ?)",
        (competencia, fonte_url, "em_andamento", "Iniciando", now_iso()),
    )
    conn.commit()
    return int(cur.lastrowid)


def update_import_log(conn: sqlite3.Connection, log_id: int, **fields) -> None:
    if not fields:
        return
    sets = ", ".join([f"{k}=?" for k in fields.keys()])
    vals = list(fields.values()) + [log_id]
    conn.execute(f"UPDATE importacoes SET {sets} WHERE id=?", vals)
    conn.commit()


def _ensure_import_file_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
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
        ) WITHOUT ROWID
        """
    )
    conn.commit()


def run_import(
    competencia: str,
    files: List[str],
    base_url: str = BASE_URL,
    download: bool = True,
    progress_cb: Optional[Callable[[str], None]] = None,
    progress_count_cb: Optional[Callable[[int], None]] = None,
    should_stop: Optional[Callable[[], bool]] = None,
) -> Dict:
    competencia = (competencia or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}", competencia):
        raise ValueError("Competencia invalida. Use o formato YYYY-MM.")
    if not files:
        raise ValueError("Selecione pelo menos um arquivo da Receita Federal.")
    for fname in files:
        if Path(fname).name != fname or not fname.lower().endswith(".zip"):
            raise ValueError(f"Nome de arquivo invalido: {fname}")

    ensure_receita_dir()
    set_setting("receita_total_empresas", "")
    conn = get_connection()
    _ensure_import_file_table(conn)
    fonte = base_url.rstrip("/") + "/" + competencia.strip("/") + "/"
    log_id = ensure_import_log(conn, competencia, fonte)
    total_rows = 0
    results = []
    indexes_dropped = False
    existing_company_indexes = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='empresas'"
        ).fetchall()
    }
    indexes_need_rebuild = bool(set(COMPANY_INDEXES) - existing_company_indexes)
    try:
        ordered = plan_import_order(files)
        for fname in ordered:
            if should_stop and should_stop():
                update_import_log(conn, log_id, status="cancelado", mensagem="Cancelado pelo usuário", finished_at=now_iso(), total_empresas=total_rows)
                return {"status": "cancelado", "total_rows": total_rows, "results": results}
            url = fonte + fname
            dest = RECEITA_DIR / competencia / fname
            if download:
                if dest.is_file() and dest.stat().st_size > 0 and zipfile.is_zipfile(dest):
                    if progress_cb:
                        progress_cb(f"Reutilizando arquivo local validado: {fname}")
                else:
                    if progress_cb:
                        progress_cb(f"Baixando {fname}...")
                    download_file(url, dest)
            elif not dest.exists():
                raise FileNotFoundError(f"Arquivo local nao encontrado: {dest}")

            file_size = dest.stat().st_size
            previous = conn.execute(
                "SELECT file_size, status, rows_imported FROM import_files WHERE competencia=? AND filename=?",
                (competencia, fname),
            ).fetchone()
            if previous and previous["status"] == "concluido" and int(previous["file_size"]) == file_size:
                if progress_cb:
                    progress_cb(f"Arquivo ja importado nesta competencia; pulando: {fname}")
                skipped_result = {
                    "file": fname,
                    "kind": detect_kind(fname),
                    "skipped": True,
                }
                if int(previous["rows_imported"]):
                    skipped_result["rows"] = int(previous["rows_imported"])
                results.append(skipped_result)
                continue

            if detect_kind(fname) == "Estabelecimentos" and not indexes_dropped:
                if progress_cb:
                    progress_cb("Preparando indices para carga em massa...")
                _drop_company_indexes(conn)
                indexes_dropped = True
                indexes_need_rebuild = True

            conn.execute(
                """
                INSERT INTO import_files
                    (competencia, filename, file_size, status, rows_imported, started_at, finished_at, error)
                VALUES (?, ?, ?, 'em_andamento', 0, ?, NULL, NULL)
                ON CONFLICT(competencia, filename) DO UPDATE SET
                    file_size=excluded.file_size,
                    status='em_andamento',
                    rows_imported=0,
                    started_at=excluded.started_at,
                    finished_at=NULL,
                    error=NULL
                """,
                (competencia, fname, file_size, now_iso()),
            )
            conn.commit()
            if progress_cb:
                progress_cb(f"Importando {fname}...")
            try:
                kind, count = import_file(dest, conn, progress_cb=progress_count_cb)
            except Exception as e:
                conn.execute(
                    "UPDATE import_files SET status='erro', error=?, finished_at=? WHERE competencia=? AND filename=?",
                    (str(e), now_iso(), competencia, fname),
                )
                conn.commit()
                raise
            conn.execute(
                "UPDATE import_files SET status='concluido', rows_imported=?, finished_at=? WHERE competencia=? AND filename=?",
                (count, now_iso(), competencia, fname),
            )
            conn.commit()
            total_rows += count
            results.append({"file": fname, "kind": kind, "rows": count})
            update_import_log(conn, log_id, mensagem=f"Importado {fname} ({count} registros)", total_empresas=total_rows)
            if progress_cb:
                progress_cb(f"Arquivo concluido: {fname}")

        if indexes_need_rebuild:
            _ensure_company_indexes(conn, progress_cb=progress_cb)
            indexes_dropped = False
            indexes_need_rebuild = False
        set_setting("receita_competencia", competencia)
        set_setting("receita_last_import", now_iso())
        try:
            total_emp = conn.execute("SELECT COUNT(*) as c FROM empresas").fetchone()["c"]
        except Exception:
            total_emp = 0
        set_setting("receita_total_empresas", str(total_emp))
        update_import_log(conn, log_id, status="concluido", mensagem="Importação concluída", finished_at=now_iso(), total_empresas=total_emp)
        if progress_cb:
            progress_cb("Importação concluída.")
        return {"status": "concluido", "total_rows": total_rows, "results": results, "total_empresas": total_emp}
    except Exception as e:
        update_import_log(conn, log_id, status="erro", mensagem=str(e), finished_at=now_iso(), total_empresas=total_rows)
        if progress_cb:
            progress_cb(f"Erro: {e}")
        raise
    finally:
        try:
            if indexes_dropped or indexes_need_rebuild:
                _ensure_company_indexes(conn, progress_cb=progress_cb)
        finally:
            conn.close()


def get_import_history(limit: int = 20) -> List[Dict]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM importacoes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def reset_import_competencia(competencia: str) -> Dict[str, int]:
    """Remove tracking da importação da competência para permitir reimportação completa."""
    competencia = (competencia or "").strip()
    if not competencia:
        raise ValueError("Competência inválida.")
    conn = get_connection()
    try:
        _ensure_import_file_table(conn)
        cur = conn.cursor()
        cur.execute("DELETE FROM import_files WHERE competencia=?", (competencia,))
        files_deleted = cur.rowcount
        cur.execute("DELETE FROM importacoes WHERE competencia=?", (competencia,))
        imports_deleted = cur.rowcount
        cur.execute("DROP TABLE IF EXISTS stg_empresas")
        conn.commit()
        return {"files_deleted": int(files_deleted), "imports_deleted": int(imports_deleted)}
    finally:
        conn.close()


def get_db_stats() -> Dict:
    conn = get_connection()
    cur = conn.cursor()
    stats = {}
    for table in ["empresas", "cnaes", "municipios", "naturezas", "motivos", "leads", "listas"]:
        try:
            stats[table] = cur.execute(f"SELECT COUNT(*) as c FROM {table}").fetchone()["c"]
        except Exception:
            stats[table] = 0
    conn.close()
    stats["competencia"] = get_setting("receita_competencia", "")
    stats["last_import"] = get_setting("receita_last_import", "")
    return stats
