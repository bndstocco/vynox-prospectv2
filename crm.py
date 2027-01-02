import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from database import db_session, get_connection, now_iso

LEAD_STATUSES = [
    "Selecionado",
    "Contatado",
    "Diagnóstico",
    "Interessado",
    "Call",
    "Fechado",
    "Não contatar",
]

# Status que representam avanço/contato já realizado (filtros/contadores).
CONTACTED_LEAD_STATUSES = (
    "Contatado",
    "Diagnóstico",
    "Interessado",
    "Call",
    "Fechado",
    "Não contatar",
    # legados (dados antigos)
    "Respondeu",
    "Negociação",
    "Cliente fechado",
    "Perdido",
)

# Mapeamento de status legados -> modelo atual.
LEGACY_STATUS_MAP = {
    "Novo": "Selecionado",
    "Respondeu": "Interessado",
    "Negociação": "Call",
    "Negociacao": "Call",
    "Cliente fechado": "Fechado",
    "Perdido": "Não contatar",
}


def _normalize_cnpj(cnpj: str) -> str:
    digits = "".join(ch for ch in str(cnpj or "") if ch.isdigit())
    return digits.zfill(14)[-14:] if digits else ""


def add_lead_from_empresa(cnpj: str, status: str = "Selecionado") -> Tuple[bool, str]:
    c = _normalize_cnpj(cnpj)
    if not c:
        return False, "CNPJ inválido."
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT cnpj FROM empresas WHERE cnpj = ?", (c,))
    if not cur.fetchone():
        conn.close()
        return False, "CNPJ não encontrado na base."
    cur.execute("SELECT cnpj FROM leads WHERE cnpj = ?", (c,))
    if cur.fetchone():
        conn.close()
        return False, "Empresa já está no CRM."
    now = now_iso()
    cur.execute(
        "INSERT INTO leads (cnpj, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (c, status, now, now),
    )
    cur.execute(
        "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, ?, ?, ?)",
        (c, "sistema", f"Lead adicionado ao CRM com status '{status}'.", now),
    )
    conn.commit()
    conn.close()
    return True, "Lead adicionado ao CRM."


def add_leads_bulk(cnpjs: List[str], status: str = "Selecionado") -> Dict[str, int]:
    added = 0
    skipped = 0
    missing = 0
    conn = get_connection()
    cur = conn.cursor()
    now = now_iso()
    for raw in cnpjs:
        c = _normalize_cnpj(raw)
        if not c:
            continue
        cur.execute("SELECT 1 FROM empresas WHERE cnpj=?", (c,))
        if not cur.fetchone():
            missing += 1
            continue
        cur.execute("SELECT 1 FROM leads WHERE cnpj=?", (c,))
        if cur.fetchone():
            skipped += 1
            continue
        cur.execute(
            "INSERT INTO leads (cnpj, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (c, status, now, now),
        )
        cur.execute(
            "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, ?, ?, ?)",
            (c, "sistema", f"Lead adicionado ao CRM com status '{status}'.", now),
        )
        added += 1
    conn.commit()
    conn.close()
    return {"added": added, "skipped": skipped, "missing": missing}


def get_lead(cnpj: str) -> Optional[Dict]:
    c = _normalize_cnpj(cnpj)
    conn = get_connection()
    row = conn.execute(
        """
        SELECT l.*, e.razao_social, e.nome_fantasia, e.cnae_principal, e.cnae_principal_desc,
               e.municipio_nome, e.uf, e.bairro, e.cep, e.logradouro, e.numero, e.complemento,
               e.ddd1, e.telefone1, e.ddd2, e.telefone2, e.telefone1_full, e.telefone2_full,
               e.email, e.data_abertura, e.capital_social, e.situacao_cadastral, e.porte
        FROM leads l
        JOIN empresas e ON e.cnpj = l.cnpj
        WHERE l.cnpj = ?
        """,
        (c,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def list_leads(filters: Optional[Dict[str, Any]] = None, limit: int = 500, offset: int = 0) -> List[Dict]:
    filters = filters or {}
    where = []
    params: List[Any] = []

    status = filters.get("status")
    if status and status != "Todos":
        where.append("l.status = ?")
        params.append(status)

    q = (filters.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        where.append("(e.razao_social LIKE ? OR e.nome_fantasia LIKE ? OR e.cnpj LIKE ?)")
        params.extend([like, like, like])

    uf = (filters.get("uf") or "").strip()
    if uf and uf != "Todos":
        where.append("e.uf = ?")
        params.append(uf)

    municipio = (filters.get("municipio") or "").strip()
    if municipio:
        where.append("e.municipio_nome LIKE ?")
        params.append(f"%{municipio}%")

    cnae = (filters.get("cnae") or "").strip()
    if cnae:
        like = f"%{cnae}%"
        where.append("(e.cnae_principal LIKE ? OR e.cnae_principal_desc LIKE ?)")
        params.extend([like, like])

    if filters.get("somente_whatsapp"):
        where.append("l.whatsapp_confirmado = 1")

    contato = (filters.get("contato") or "Todos").strip().lower()
    contato_normalizado = unicodedata.normalize("NFKD", contato).encode("ascii", "ignore").decode("ascii")
    if contato_normalizado == "nao contatados":
        placeholders = ",".join("?" for _ in CONTACTED_LEAD_STATUSES)
        where.append(
            "(COALESCE(NULLIF(TRIM(l.data_primeiro_contato),''),'') = '' "
            f"AND l.status NOT IN ({placeholders}))"
        )
        params.extend(CONTACTED_LEAD_STATUSES)
    elif contato_normalizado == "ja contatados":
        placeholders = ",".join("?" for _ in CONTACTED_LEAD_STATUSES)
        where.append(
            "(COALESCE(NULLIF(TRIM(l.data_primeiro_contato),''),'') != '' "
            f"OR l.status IN ({placeholders}))"
        )
        params.extend(CONTACTED_LEAD_STATUSES)

    site_status = filters.get("site_status")
    if site_status and site_status not in ("Todos", ""):
        where.append("l.site_status = ?")
        params.append(site_status)

    where_sql = " WHERE " + " AND ".join(where) if where else ""
    sql = f"""
        SELECT l.*, e.razao_social, e.nome_fantasia, e.cnae_principal, e.cnae_principal_desc,
               e.municipio_nome, e.uf, e.ddd1, e.telefone1, e.ddd2, e.telefone2,
               e.telefone1_full, e.telefone2_full, e.email, e.capital_social,
               e.data_abertura, e.situacao_cadastral
        FROM leads l
        JOIN empresas e ON e.cnpj = l.cnpj
        {where_sql}
        ORDER BY l.updated_at DESC, l.id DESC
        LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])
    conn = get_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_lead_message(cnpj: str, canal: str, telefone: str, conteudo: str) -> int:
    c = _normalize_cnpj(cnpj)
    if not c or not telefone or not conteudo.strip():
        raise ValueError("Lead, telefone e mensagem são obrigatórios.")
    with db_session() as conn:
        pending = conn.execute(
            "SELECT id FROM lead_messages WHERE lead_cnpj=? AND status='Pendente' ORDER BY id DESC LIMIT 1",
            (c,),
        ).fetchone()
        if pending:
            return int(pending["id"])
        cur = conn.execute(
            "INSERT INTO lead_messages (lead_cnpj, telefone, canal, conteudo, status, created_at) VALUES (?,?,?,?, 'Pendente', ?)",
            (c, telefone, canal, conteudo, now_iso()),
        )
        return int(cur.lastrowid)


def get_pending_lead_messages(limit: int = 200) -> List[Dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT m.*, e.nome_fantasia, e.razao_social
            FROM lead_messages m
            JOIN empresas e ON e.cnpj=m.lead_cnpj
            WHERE m.status='Pendente'
            ORDER BY m.created_at DESC, m.id DESC
            LIMIT ?
            """,
            (max(1, min(1000, int(limit))),),
        ).fetchall()
        return [dict(row) for row in rows]


def mark_lead_message_sent(message_id: int) -> bool:
    with db_session() as conn:
        row = conn.execute(
            "SELECT lead_cnpj, telefone, canal, conteudo FROM lead_messages WHERE id=? AND status='Pendente'",
            (int(message_id),),
        ).fetchone()
        if not row:
            return False
        now = now_iso()
        conn.execute(
            "UPDATE lead_messages SET status='Enviada', sent_at=? WHERE id=? AND status='Pendente'",
            (now, int(message_id)),
        )
        conn.execute(
            """
            UPDATE leads SET
                whatsapp_numero=?,
                whatsapp_confirmado=1,
                data_primeiro_contato=COALESCE(NULLIF(data_primeiro_contato,''), ?),
                status=CASE WHEN status IN ('Novo','Selecionado') THEN 'Contatado' ELSE status END,
                updated_at=?
            WHERE cnpj=?
            """,
            (row["telefone"], now, now, row["lead_cnpj"]),
        )
        conn.execute(
            "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, 'whatsapp_enviado', ?, ?)",
            (row["lead_cnpj"], f"Enviada via {row['canal']} para {row['telefone']}:\n\n{row['conteudo']}", now),
        )
        return True


def _phone_digits(phone: str) -> str:
    return "".join(ch for ch in str(phone or "") if ch.isdigit())


def mark_lead_message_number_invalid(message_id: int) -> bool:
    with db_session() as conn:
        row = conn.execute(
            "SELECT lead_cnpj, telefone, canal FROM lead_messages WHERE id=? AND status='Pendente'",
            (int(message_id),),
        ).fetchone()
        if not row:
            return False

        now = now_iso()
        conn.execute(
            "UPDATE lead_messages SET status='Número inexistente' WHERE id=? AND status='Pendente'",
            (int(message_id),),
        )
        lead = conn.execute(
            "SELECT whatsapp_numero, telefone_extra, status FROM leads WHERE cnpj=?",
            (row["lead_cnpj"],),
        ).fetchone()
        invalid_digits = _phone_digits(row["telefone"])
        updates = ["status='Não contatar'", "updated_at=?"]
        params = [now]
        if lead and invalid_digits:
            if _phone_digits(lead["whatsapp_numero"]) == invalid_digits:
                updates.extend(["whatsapp_numero=NULL", "whatsapp_confirmado=0"])
            if _phone_digits(lead["telefone_extra"]) == invalid_digits:
                updates.append("telefone_extra=NULL")
        params.append(row["lead_cnpj"])
        conn.execute(f"UPDATE leads SET {', '.join(updates)} WHERE cnpj=?", params)
        conn.execute(
            "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, 'whatsapp_numero_inexistente', ?, ?)",
            (row["lead_cnpj"], f"Número {row['telefone']} marcado como inexistente no WhatsApp; lead movido para Não contatar; mensagem não enviada ({row['canal']}).", now),
        )
        conn.execute(
            "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, 'status', ?, ?)",
            (row["lead_cnpj"], "Status alterado para Não contatar (número inexistente no WhatsApp).", now),
        )
        return True


def is_lead_phone_marked_invalid(cnpj: str, telefone: str) -> bool:
    c = _normalize_cnpj(cnpj)
    phone_digits = _phone_digits(telefone)
    if not c or not phone_digits:
        return False
    with db_session() as conn:
        rows = conn.execute(
            "SELECT telefone FROM lead_messages WHERE lead_cnpj=? AND status='Número inexistente' ORDER BY id DESC LIMIT 100",
            (c,),
        ).fetchall()
        return any(_phone_digits(row["telefone"]) == phone_digits for row in rows)


def cancel_lead_message(message_id: int) -> bool:
    with db_session() as conn:
        row = conn.execute(
            "SELECT lead_cnpj FROM lead_messages WHERE id=? AND status='Pendente'",
            (int(message_id),),
        ).fetchone()
        if not row:
            return False
        conn.execute("UPDATE lead_messages SET status='Cancelada' WHERE id=?", (int(message_id),))
        conn.execute(
            "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, 'whatsapp_cancelado', ?, ?)",
            (row["lead_cnpj"], "Envio de WhatsApp cancelado antes da confirmação.", now_iso()),
        )
        return True


def get_lead_messages(cnpj: str, limit: int = 100) -> List[Dict[str, Any]]:
    c = _normalize_cnpj(cnpj)
    if not c:
        return []
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM lead_messages WHERE lead_cnpj=? ORDER BY id DESC LIMIT ?",
            (c, max(1, min(500, int(limit)))),
        ).fetchall()
        return [dict(row) for row in rows]


def update_lead(cnpj: str, **fields) -> None:
    c = _normalize_cnpj(cnpj)
    if not c or not fields:
        return
    allowed = {
        "status", "whatsapp_confirmado", "whatsapp_numero", "telefone_extra",
        "site_url", "site_status", "site_verificado_em", "observacoes",
        "data_primeiro_contato", "proximo_followup",
    }
    sets = []
    params: List[Any] = []
    for k, v in fields.items():
        if k in allowed:
            sets.append(f"{k}=?")
            params.append(v)
    if not sets:
        return
    sets.append("updated_at=?")
    params.append(now_iso())
    params.append(c)
    conn = get_connection()
    conn.execute(f"UPDATE leads SET {', '.join(sets)} WHERE cnpj=?", params)
    conn.commit()
    conn.close()


def update_lead_status(cnpj: str, status: str, note: str = "") -> None:
    c = _normalize_cnpj(cnpj)
    conn = get_connection()
    now = now_iso()
    conn.execute("UPDATE leads SET status=?, updated_at=? WHERE cnpj=?", (status, now, c))
    desc = f"Status alterado para '{status}'."
    if note:
        desc += f" {note}"
    conn.execute(
        "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, ?, ?, ?)",
        (c, "status", desc, now),
    )
    conn.commit()
    conn.close()


def delete_lead(cnpj: str) -> None:
    c = _normalize_cnpj(cnpj)
    conn = get_connection()
    conn.execute("DELETE FROM interacoes WHERE lead_cnpj=?", (c,))
    conn.execute("DELETE FROM lista_empresas WHERE cnpj=?", (c,))
    conn.execute("DELETE FROM leads WHERE cnpj=?", (c,))
    conn.commit()
    conn.close()


def add_interacao(cnpj: str, tipo: str, descricao: str) -> None:
    c = _normalize_cnpj(cnpj)
    conn = get_connection()
    now = now_iso()
    conn.execute(
        "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, ?, ?, ?)",
        (c, tipo, descricao, now),
    )
    conn.execute("UPDATE leads SET updated_at=? WHERE cnpj=?", (now, c))
    conn.commit()
    conn.close()


def get_interacoes(cnpj: str, limit: int = 100) -> List[Dict]:
    c = _normalize_cnpj(cnpj)
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM interacoes WHERE lead_cnpj=? ORDER BY created_at DESC, id DESC LIMIT ?",
        (c, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_leads_by_status() -> Dict[str, int]:
    conn = get_connection()
    rows = conn.execute("SELECT status, COUNT(*) as c FROM leads GROUP BY status").fetchall()
    conn.close()
    out = {s: 0 for s in LEAD_STATUSES}
    for r in rows:
        out[r["status"]] = r["c"]
    return out


def migrate_legacy_statuses() -> Dict[str, int]:
    """Migra status antigos para o novo modelo. Seguro para rodar várias vezes."""
    conn = get_connection()
    cur = conn.cursor()
    changed: Dict[str, int] = {}
    now = now_iso()
    for old, new_status in LEGACY_STATUS_MAP.items():
        cur.execute("SELECT COUNT(*) as c FROM leads WHERE status=?", (old,))
        count = int(cur.fetchone()["c"] or 0)
        if count <= 0:
            continue
        cur.execute("UPDATE leads SET status=?, updated_at=? WHERE status=?", (new_status, now, old))
        cur.execute(
            "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) "
            "SELECT cnpj, 'status', ?, ? FROM leads WHERE status=? AND updated_at=?",
            (f"Status migrado automaticamente de '{old}' para '{new_status}'.", now, new_status, now),
        )
        changed[old] = count
    conn.commit()
    conn.close()
    return changed


def normalize_lead_status(status: Optional[str]) -> str:
    s = (status or "").strip()
    if not s:
        return "Selecionado"
    if s in LEAD_STATUSES:
        return s
    return LEGACY_STATUS_MAP.get(s, "Selecionado")


def get_lead_stats() -> Dict[str, Any]:
    by = count_leads_by_status()
    # normaliza contagem para o modelo atual (inclui legados remanescentes)
    normalized = {s: 0 for s in LEAD_STATUSES}
    for raw_status, count in by.items():
        normalized[normalize_lead_status(raw_status)] = normalized.get(normalize_lead_status(raw_status), 0) + int(count or 0)
    total = sum(normalized.values())
    return {
        "total_leads": total,
        "status_counts": normalized,
        "selecionados": normalized.get("Selecionado", 0),
        "contatados": normalized.get("Contatado", 0),
        "diagnostico": normalized.get("Diagnóstico", 0),
        "interessados": normalized.get("Interessado", 0),
        "call": normalized.get("Call", 0),
        "fechados": normalized.get("Fechado", 0),
        "nao_contatar": normalized.get("Não contatar", 0),
    }


def count_leads_by_contact() -> Dict[str, int]:
    placeholders = ",".join("?" for _ in CONTACTED_LEAD_STATUSES)
    condition = (
        "COALESCE(NULLIF(TRIM(data_primeiro_contato),''),'') != '' "
        f"OR status IN ({placeholders})"
    )
    with db_session() as conn:
        total = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        contacted = conn.execute(
            f"SELECT COUNT(*) FROM leads WHERE {condition}",
            list(CONTACTED_LEAD_STATUSES),
        ).fetchone()[0]
    return {
        "total": int(total),
        "contatados": int(contacted),
        "nao_contatados": int(total) - int(contacted),
    }


def create_list(nome: str) -> Tuple[bool, str]:
    nome = (nome or "").strip()
    if not nome:
        return False, "Nome da lista é obrigatório."
    conn = get_connection()
    try:
        conn.execute("INSERT INTO listas (nome, created_at) VALUES (?, ?)", (nome, now_iso()))
        conn.commit()
        return True, "Lista criada."
    except Exception as e:
        if "UNIQUE" in str(e).upper():
            return False, "Já existe uma lista com esse nome."
        return False, str(e)
    finally:
        conn.close()


def rename_list(lista_id: int, novo_nome: str) -> Tuple[bool, str]:
    novo_nome = (novo_nome or "").strip()
    if not novo_nome:
        return False, "Nome inválido."
    conn = get_connection()
    try:
        conn.execute("UPDATE listas SET nome=? WHERE id=?", (novo_nome, lista_id))
        conn.commit()
        return True, "Lista renomeada."
    except Exception as e:
        if "UNIQUE" in str(e).upper():
            return False, "Já existe uma lista com esse nome."
        return False, str(e)
    finally:
        conn.close()


def delete_list(lista_id: int) -> None:
    conn = get_connection()
    conn.execute("DELETE FROM lista_empresas WHERE lista_id=?", (lista_id,))
    conn.execute("DELETE FROM listas WHERE id=?", (lista_id,))
    conn.commit()
    conn.close()


def get_lists() -> List[Dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT l.id, l.nome, l.created_at, COUNT(le.cnpj) as total
        FROM listas l
        LEFT JOIN lista_empresas le ON le.lista_id = l.id
        GROUP BY l.id, l.nome, l.created_at
        ORDER BY l.created_at DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_to_list(lista_id: int, cnpjs: List[str]) -> Dict[str, int]:
    conn = get_connection()
    now = now_iso()
    added = 0
    skipped = 0
    for raw in cnpjs:
        c = _normalize_cnpj(raw)
        if not c:
            continue
        conn.execute(
            "INSERT OR IGNORE INTO lista_empresas (lista_id, cnpj, added_at) VALUES (?, ?, ?)",
            (lista_id, c, now),
        )
        if conn.execute("SELECT changes() as c").fetchone()["c"] > 0:
            added += 1
        else:
            skipped += 1
    conn.commit()
    conn.close()
    return {"added": added, "skipped": skipped}


def remove_from_list(lista_id: int, cnpj: str) -> None:
    c = _normalize_cnpj(cnpj)
    conn = get_connection()
    conn.execute("DELETE FROM lista_empresas WHERE lista_id=? AND cnpj=?", (lista_id, c))
    conn.commit()
    conn.close()


def get_list_items(lista_id: int, limit: int = 1000, offset: int = 0) -> List[Dict]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT e.cnpj, e.razao_social, e.nome_fantasia, e.cnae_principal_desc,
               e.municipio_nome, e.uf, e.telefone1_full, e.email, e.situacao_cadastral,
               le.added_at, l.status as lead_status, l.site_status
        FROM lista_empresas le
        JOIN empresas e ON e.cnpj = le.cnpj
        LEFT JOIN leads l ON l.cnpj = e.cnpj
        WHERE le.lista_id = ?
        ORDER BY le.added_at DESC
        LIMIT ? OFFSET ?
        """,
        (lista_id, limit, offset),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
