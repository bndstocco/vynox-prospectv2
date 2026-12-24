import re
import webbrowser
from typing import Optional
from urllib.parse import quote

from database import get_connection, now_iso


def normalize_phone_br(ddd: str, numero: str, country: str = "55") -> str:
    d = re.sub(r"\D", "", ddd or "")
    n = re.sub(r"\D", "", numero or "")
    if not n:
        return ""
    # remove leading country if user included
    if n.startswith("55") and len(n) > 11:
        n = n[2:]
    if d and not n.startswith(d) and len(n) <= 9:
        full = f"{country}{d}{n}"
    elif d and n.startswith(d):
        full = f"{country}{n}"
    elif len(n) >= 10:
        full = f"{country}{n}"
    else:
        return ""
    return re.sub(r"\D", "", full)


def normalize_phone_full(phone: str, default_country: str = "55") -> str:
    p = re.sub(r"\D", "", phone or "")
    if not p:
        return ""
    if p.startswith("0"):
        p = p.lstrip("0")
    if p.startswith(default_country) and len(p) in (12, 13):
        return p
    if len(p) in (10, 11):  # DDD + number
        return default_country + p
    return ""


def format_phone_display(ddd: str, numero: str) -> str:
    d = re.sub(r"\D", "", ddd or "")
    n = re.sub(r"\D", "", numero or "")
    if not n:
        return ""
    if len(n) == 9:
        n_fmt = f"{n[:5]}-{n[5:]}"
    elif len(n) == 8:
        n_fmt = f"{n[:4]}-{n[4:]}"
    else:
        n_fmt = n
    if d:
        return f"({d}) {n_fmt}"
    return n_fmt


def build_whatsapp_link(phone_full: str, message: str) -> str:
    p = normalize_phone_full(phone_full)
    if not p:
        return ""
    text = quote(message or "", safe="")
    return f"https://wa.me/{p}?text={text}"


def build_whatsapp_desktop_link(phone: str, message: str) -> str:
    p = normalize_phone_full(phone)
    if not p:
        return ""
    text = quote(message or "", safe="")
    return f"whatsapp://send?phone={p}&text={text}"


def build_whatsapp_web_link(phone: str, message: str) -> str:
    p = normalize_phone_full(phone)
    if not p:
        return ""
    text = quote(message or "", safe="")
    return f"https://web.whatsapp.com/send?phone={p}&text={text}"


def open_whatsapp(phone: str, message: str, mode: str = "web") -> bool:
    url = build_whatsapp_desktop_link(phone, message) if mode == "desktop" else build_whatsapp_web_link(phone, message)
    return bool(url and webbrowser.open(url, new=1, autoraise=True))


def get_lead_phone(lead: dict) -> str:
    """Return best phone for WhatsApp link: confirmed whatsapp_numero, then extra, then empresa phones."""
    for key in ("whatsapp_numero", "telefone_extra"):
        v = (lead.get(key) or "").strip()
        if v:
            normalized = normalize_phone_full(v)
            if normalized:
                return normalized
    # fall back to empresa phones
    conn = get_connection()
    row = conn.execute(
        "SELECT telefone1_full, telefone2_full, ddd1, telefone1, ddd2, telefone2 FROM empresas WHERE cnpj=?",
        (lead.get("cnpj"),),
    ).fetchone()
    conn.close()
    if row:
        for k in ("telefone1_full", "telefone2_full"):
            v = (row[k] or "").strip()
            if v:
                return normalize_phone_full(v)
        # try build from parts
        t1 = normalize_phone_br(row["ddd1"] or "", row["telefone1"] or "")
        if t1:
            return t1
        t2 = normalize_phone_br(row["ddd2"] or "", row["telefone2"] or "")
        if t2:
            return t2
    return ""


def mark_whatsapp(lead_cnpj: str, numero: str, confirmado: bool = True, origem: str = "manual") -> None:
    conn = get_connection()
    now = now_iso()
    numero_norm = normalize_phone_full(numero) if numero else ""
    if confirmado and not numero_norm:
        conn.close()
        raise ValueError("Informe um telefone valido com DDD para confirmar o WhatsApp.")
    conn.execute(
        """
        UPDATE leads SET whatsapp_numero=?, whatsapp_confirmado=?, updated_at=?
        WHERE cnpj=?
        """,
        (numero_norm, 1 if confirmado else 0, now, lead_cnpj),
    )
    # log interaction
    desc = f"WhatsApp {'confirmado' if confirmado else 'atualizado'}: {numero_norm or '(vazio)'} (origem: {origem})"
    conn.execute(
        "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, ?, ?, ?)",
        (lead_cnpj, "whatsapp", desc, now),
    )
    conn.commit()
    conn.close()


def record_contact(lead_cnpj: str, canal: str, descricao: str, novo_status: Optional[str] = None) -> None:
    conn = get_connection()
    now = now_iso()
    conn.execute(
        "INSERT INTO interacoes (lead_cnpj, tipo, descricao, created_at) VALUES (?, ?, ?, ?)",
        (lead_cnpj, canal, descricao, now),
    )
    # set first contact if missing
    conn.execute(
        "UPDATE leads SET data_primeiro_contato = COALESCE(NULLIF(data_primeiro_contato,''), ?), updated_at=? WHERE cnpj=?",
        (now, now, lead_cnpj),
    )
    if novo_status:
        conn.execute("UPDATE leads SET status=?, updated_at=? WHERE cnpj=?", (novo_status, now, lead_cnpj))
    conn.commit()
    conn.close()
