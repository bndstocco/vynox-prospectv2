"""
Search/query layer for companies (Receita data).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from database import get_connection


def _digits_only(val: str | None) -> str:
    if not val:
        return ""
    return "".join(ch for ch in str(val) if ch.isdigit())


def _parse_capital_filter(value: Any) -> float:
    raw = str(value or "").strip().replace("R$", "").replace(" ", "")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif raw.count(".") == 1:
        whole, fraction = raw.split(".")
        if len(fraction) == 3 and whole.lstrip("+-").isdigit():
            raw = whole + fraction
    elif raw.count(".") > 1:
        raw = raw.replace(".", "")
    return float(raw)


def _cnae_codes_for_description(description: str) -> list[str]:
    """Resolve CNAE descriptions to codes so secondary activities can be searched."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT codigo FROM cnaes WHERE descricao LIKE ? ORDER BY codigo",
            (f"%{description}%",),
        ).fetchall()
        return [str(row["codigo"]) for row in rows if row["codigo"]]
    finally:
        conn.close()


def build_where(filters: dict) -> tuple[str, list[Any]]:
    where = []
    params: list[Any] = []

    selected_cnaes = list(dict.fromkeys(
        code for raw in (filters.get("cnae_codes") or [])
        if (code := _digits_only(raw))
    ))
    if selected_cnaes:
        matches = []
        for start in range(0, len(selected_cnaes), 300):
            code_batch = selected_cnaes[start : start + 300]
            placeholders = ",".join("?" for _ in code_batch)
            matches.append(f"e.cnae_principal IN ({placeholders})")
            params.extend(code_batch)
            if filters.get("cnae_secundario"):
                token_checks = [
                    "instr(',' || REPLACE(COALESCE(e.cnaes_secundarios,''),' ','') || ',', ',' || ? || ',') > 0"
                    for _ in code_batch
                ]
                matches.append("(" + " OR ".join(token_checks) + ")")
                params.extend(code_batch)
        where.append("(" + " OR ".join(matches) + ")")

    cnae_codigo = _digits_only(filters.get("cnae_codigo") or filters.get("cnae"))
    if cnae_codigo:
        if len(cnae_codigo) >= 7:
            cnae_match = ["e.cnae_principal = ?"]
            params.append(cnae_codigo)
        else:
            cnae_match = ["e.cnae_principal GLOB ?"]
            params.append(f"{cnae_codigo}*")
        if filters.get("cnae_secundario"):
            if len(cnae_codigo) >= 7:
                cnae_match.append(
                    "instr(',' || REPLACE(COALESCE(e.cnaes_secundarios,''),' ','') || ',', ',' || ? || ',') > 0"
                )
                params.append(cnae_codigo)
            else:
                cnae_match.append("REPLACE(COALESCE(e.cnaes_secundarios,''),' ','') GLOB ?")
                params.append(f"*{cnae_codigo}*")
        where.append("(" + " OR ".join(cnae_match) + ")")

    cnae_desc = (filters.get("cnae_descricao") or filters.get("cnae_desc") or "").strip()
    if cnae_desc:
        codes = _cnae_codes_for_description(cnae_desc)
        if codes:
            # Resolve the description against the small CNAE catalogue, then use
            # indexed codes against the 70m+ establishment table.
            matches = []
            for start in range(0, len(codes), 300):
                code_batch = codes[start : start + 300]
                placeholders = ",".join("?" for _ in code_batch)
                matches.append(f"e.cnae_principal IN ({placeholders})")
                params.extend(code_batch)
                if filters.get("cnae_secundario"):
                    token_checks = [
                        "instr(',' || REPLACE(COALESCE(e.cnaes_secundarios,''),' ','') || ',', ',' || ? || ',') > 0"
                        for _ in code_batch
                    ]
                    matches.append("(" + " OR ".join(token_checks) + ")")
                    params.extend(code_batch)
            where.append("(" + " OR ".join(matches) + ")")
        else:
            where.append("e.cnae_principal_desc LIKE ?")
            params.append(f"%{cnae_desc}%")

    uf = (filters.get("uf") or "").strip().upper()
    if uf and uf not in ("TODOS", "TODAS"):
        where.append("e.uf = ?")
        params.append(uf)

    municipio = (filters.get("municipio") or "").strip()
    if municipio and municipio.upper() not in ("TODOS", "TODAS"):
        where.append("e.municipio_nome = ?")
        params.append(municipio)

    bairro = (filters.get("bairro") or "").strip()
    if bairro:
        where.append("e.bairro LIKE ?")
        params.append(f"%{bairro}%")

    cep = _digits_only(filters.get("cep"))
    if cep:
        if len(cep) >= 8:
            where.append("e.cep = ?")
            params.append(cep)
        else:
            where.append("e.cep GLOB ?")
            params.append(f"{cep}*")

    data_abertura_ini = (filters.get("data_abertura_ini") or "").strip()
    data_abertura_fim = (filters.get("data_abertura_fim") or "").strip()
    if data_abertura_ini:
        where.append("e.data_abertura >= ?")
        params.append(data_abertura_ini)
    if data_abertura_fim:
        where.append("e.data_abertura <= ?")
        params.append(data_abertura_fim)

    data_situacao_ini = (filters.get("data_situacao_ini") or filters.get("data_situacao") or "").strip()
    data_situacao_fim = (filters.get("data_situacao_fim") or "").strip()
    if data_situacao_ini:
        where.append("e.data_situacao_cadastral >= ?")
        params.append(data_situacao_ini)
    if data_situacao_fim:
        where.append("e.data_situacao_cadastral <= ?")
        params.append(data_situacao_fim)

    data_baixa_ini = (filters.get("data_baixa_ini") or "").strip()
    data_baixa_fim = (filters.get("data_baixa_fim") or "").strip()
    if data_baixa_ini:
        where.append("e.data_baixa >= ?")
        params.append(data_baixa_ini)
    if data_baixa_fim:
        where.append("e.data_baixa <= ?")
        params.append(data_baixa_fim)

    capital_min = filters.get("capital_min")
    capital_max = filters.get("capital_max")
    if capital_min not in (None, ""):
        try:
            where.append("e.capital_social >= ?")
            params.append(_parse_capital_filter(capital_min))
        except Exception:
            pass
    if capital_max not in (None, ""):
        try:
            where.append("e.capital_social <= ?")
            params.append(_parse_capital_filter(capital_max))
        except Exception:
            pass

    situacoes = filters.get("situacoes") or []
    if situacoes:
        placeholders = ",".join(["?"] * len(situacoes))
        where.append(f"e.situacao_cadastral IN ({placeholders})")
        params.extend(situacoes)

    portes = filters.get("portes") or []
    if portes:
        placeholders = ",".join(["?"] * len(portes))
        where.append(f"e.porte IN ({placeholders})")
        params.extend(portes)

    somente_com_telefone = bool(filters.get("somente_com_telefone") or filters.get("somente_telefone"))
    if somente_com_telefone:
        where.append("((e.telefone1 IS NOT NULL AND TRIM(e.telefone1) != '') OR (e.telefone2 IS NOT NULL AND TRIM(e.telefone2) != ''))")

    somente_com_email = bool(filters.get("somente_com_email") or filters.get("somente_email"))
    if somente_com_email:
        where.append("(e.email IS NOT NULL AND TRIM(e.email) != '')")

    simples = (filters.get("simples") or "").strip().upper()
    if simples in ("SIM", "S"):
        where.append("e.simples_opcao = 'S'")
    elif simples in ("NAO", "NÃO", "N"):
        where.append("(e.simples_opcao IS NULL OR e.simples_opcao != 'S')")

    mei = (filters.get("mei") or "").strip().upper()
    if mei in ("SIM", "S"):
        where.append("e.mei_opcao = 'S'")
    elif mei in ("NAO", "NÃO", "N"):
        where.append("(e.mei_opcao IS NULL OR e.mei_opcao != 'S')")

    possui_site = (filters.get("possui_site") or filters.get("site_status") or "").strip()
    if possui_site.lower() in ("sim", "possui site"):
        where.append("l.site_status = 'Possui site'")
    elif possui_site.lower() in ("nao", "não", "nao possui site", "não possui site"):
        where.append("l.site_status = 'Nao possui site'")
    elif possui_site.lower() in ("nao verificado", "não verificado"):
        where.append("(l.site_status IS NULL OR l.site_status = '' OR l.site_status = 'Nao verificado')")

    whatsapp_confirmado = filters.get("whatsapp_confirmado")
    if whatsapp_confirmado is True or str(whatsapp_confirmado).upper() == "SIM":
        where.append("COALESCE(l.whatsapp_confirmado,0) = 1")
    elif str(whatsapp_confirmado).upper() == "NAO":
        where.append("COALESCE(l.whatsapp_confirmado,0) = 0")

    where_sql = "WHERE " + " AND ".join(where) if where else ""
    return where_sql, params


def _base_from() -> str:
    return "FROM empresas e LEFT JOIN leads l ON l.cnpj = e.cnpj"


COUNT_CAP = 50000


def count_empresas(filters: dict, max_count: int = COUNT_CAP) -> int:
    where_sql, params = build_where(filters)
    site_status = (filters.get("possui_site") or filters.get("site_status") or "").strip().upper()
    whatsapp_filter = filters.get("whatsapp_confirmado")
    needs_leads = (
        site_status not in ("", "TODOS", "TODAS")
        or whatsapp_filter is True
        or str(whatsapp_filter).upper() in ("SIM", "NAO", "NÃƒO")
    )
    from_sql = _base_from() if needs_leads else "FROM empresas e"
    conn = get_connection()
    try:
        # Bounded count avoids full scans on 70M+ rows for broad filters.
        sql = f"SELECT COUNT(*) as c FROM (SELECT 1 {from_sql} {where_sql} LIMIT ?)"
        row = conn.execute(sql, params + [int(max_count)]).fetchone()
    finally:
        conn.close()
    return int(row["c"] if row else 0)


def search_empresas(filters: dict, page: int = 1, page_size: int = 50, order_by: str = "data_abertura", order_dir: str = "DESC") -> list[dict]:
    page = max(1, int(page or 1))
    page_size = min(200, max(10, int(page_size or 50)))
    offset = (page - 1) * page_size

    allowed = {
        "data_abertura": "e.data_abertura",
        "razao_social": "e.razao_social",
        "nome_fantasia": "e.nome_fantasia",
        "municipio": "e.municipio_nome",
        "municipio_nome": "e.municipio_nome",
        "uf": "e.uf",
        "capital_social": "e.capital_social",
        "situacao": "e.situacao_cadastral",
        "situacao_cadastral": "e.situacao_cadastral",
    }
    order_col = allowed.get(order_by, "e.data_abertura")
    direction = "ASC" if str(order_dir).upper() == "ASC" else "DESC"

    where_sql, params = build_where(filters)
    sql = f"""
        SELECT e.*, l.status as lead_status, l.site_status, l.site_url, l.whatsapp_confirmado, l.whatsapp_numero
        {_base_from()}
        {where_sql}
        ORDER BY {order_col} {direction}, e.cnpj ASC
        LIMIT ? OFFSET ?
    """
    conn = get_connection()
    rows = conn.execute(sql, params + [page_size, offset]).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def export_empresas_csv(filters: dict, max_rows: int = 50000) -> str:
    where_sql, params = build_where(filters)
    sql = f"""
        SELECT e.cnpj, e.razao_social, e.nome_fantasia, e.cnae_principal, e.cnae_principal_desc,
               e.municipio_nome, e.uf, e.bairro, e.cep, e.telefone1_full, e.telefone2_full, e.email,
               e.data_abertura, e.capital_social, e.situacao_cadastral, e.porte, e.simples_opcao, e.mei_opcao,
               l.site_status, l.site_url, l.whatsapp_confirmado
        {_base_from()}
        {where_sql}
        ORDER BY e.data_abertura DESC
        LIMIT ?
    """
    from database import DATA_DIR
    import csv
    export_dir = Path(DATA_DIR) / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    out_path = export_dir / "empresas_export.csv"
    conn = get_connection()
    cur = conn.execute(sql, params + [max_rows])
    cols = [d[0] for d in cur.description]
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        while True:
            rows = cur.fetchmany(5000)
            if not rows:
                break
            for r in rows:
                writer.writerow(list(r))
    conn.close()
    return str(out_path)


def get_distinct_ufs() -> list[str]:
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT uf FROM empresas WHERE uf IS NOT NULL AND TRIM(uf) != '' ORDER BY uf").fetchall()
    conn.close()
    ufs = [r["uf"] for r in rows]
    if not ufs:
        return ["AC","AL","AM","AP","BA","CE","DF","ES","GO","MA","MG","MS","MT","PA","PB","PE","PI","PR","RJ","RN","RO","RR","RS","SC","SE","SP","TO"]
    return ufs


def distinct_ufs() -> list[str]:
    return get_distinct_ufs()


def get_municipios(uf: str = "") -> list[str]:
    uf = (uf or "").strip().upper()
    conn = get_connection()
    try:
        if uf and uf not in ("TODOS", "TODAS"):
            # Covering index idx_empresas_uf_mun makes this index-only.
            rows = conn.execute(
                "SELECT DISTINCT municipio_nome FROM empresas WHERE uf = ? AND municipio_nome IS NOT NULL AND TRIM(municipio_nome) != '' ORDER BY municipio_nome LIMIT 5000",
                (uf,),
            ).fetchall()
            return [r["municipio_nome"] for r in rows]
        # Avoid DISTINCT over 70M+ rows; use reference table.
        rows = conn.execute(
            "SELECT nome FROM municipios WHERE nome IS NOT NULL AND TRIM(nome) != '' ORDER BY nome LIMIT 6000"
        ).fetchall()
        if rows:
            return [r["nome"] for r in rows]
        rows = conn.execute(
            "SELECT DISTINCT municipio_nome FROM empresas WHERE municipio_nome IS NOT NULL AND TRIM(municipio_nome) != '' ORDER BY municipio_nome LIMIT 5000"
        ).fetchall()
        return [r["municipio_nome"] for r in rows]
    finally:
        conn.close()


def get_cnaes(termo: str = "", limit: int = 100) -> list[dict]:
    conn = get_connection()
    termo = (termo or "").strip()
    if not termo:
        rows = conn.execute("SELECT codigo, descricao FROM cnaes ORDER BY codigo LIMIT ?", (limit,)).fetchall()
    else:
        like = f"%{termo}%"
        rows = conn.execute(
            "SELECT codigo, descricao FROM cnaes WHERE codigo LIKE ? OR descricao LIKE ? ORDER BY codigo LIMIT ?",
            (like, like, limit),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_empresa(cnpj: str) -> Optional[dict]:
    digits = _digits_only(cnpj)
    conn = get_connection()
    row = conn.execute(
        """
        SELECT e.*, l.status as lead_status, l.site_status, l.site_url, l.whatsapp_confirmado, l.whatsapp_numero,
               l.observacoes, l.telefone_extra, l.data_primeiro_contato, l.proximo_followup
        FROM empresas e
        LEFT JOIN leads l ON l.cnpj = e.cnpj
        WHERE e.cnpj = ? OR REPLACE(REPLACE(REPLACE(e.cnpj,'.',''),'/',''),'-','') = ?
        """,
        (cnpj, digits),
    ).fetchone()
    conn.close()
    return dict(row) if row else None
