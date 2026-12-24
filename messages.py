"""
Message templates and personalization for Vynox Leads.
No AI, no paid APIs - only string substitution.
"""
from __future__ import annotations

import re
from typing import Optional

from database import get_connection, now_iso

DEFAULT_TEMPLATE_NAME = "Prospecção Vynox"

ABERTURA_SEM_SITE = (
    "Notei que a {NOME_EMPRESA} ainda não possui um site profissional. "
    "Sem um site, sua empresa pode perder clientes para concorrentes que passam mais credibilidade "
    "e são encontrados com mais facilidade na internet."
)

ABERTURA_NEUTRA = (
    "Gostaria de apresentar uma oportunidade para fortalecer a presença digital da sua empresa "
    "e atrair mais clientes."
)

DEFAULT_TEMPLATE = """Olá! Tudo bem?

Sou Bernardo, da Vynox.

Gostaria de apresentar uma oportunidade para fortalecer a presença digital da sua empresa e atrair mais clientes.

Ajudamos empresas de {Nicho em poucas palavras} a transmitir mais credibilidade, ganhar visibilidade no Google e conquistar novos clientes com sites exclusivos.

Gostaria de preparar uma demonstração gratuita de como ficaria o site de vocês, sem compromisso.

O investimento é de R$ 500.

Conheça nosso trabalho: https://vynox.net.br/

Posso preparar uma prévia para vocês?"""

PROSPECT_V1_TEMPLATE_NAME = DEFAULT_TEMPLATE_NAME
PROSPECT_V1_TEMPLATE = DEFAULT_TEMPLATE


def clean_company_name(name: str | None) -> str:
    if not name:
        return "sua empresa"
    n = re.sub(r"\s+", " ", str(name).strip())
    return n if n else "sua empresa"


def clean_segment(segment: str | None) -> str:
    if not segment:
        return "seu segmento"
    s = re.sub(r"\s+", " ", str(segment).strip())
    if not s:
        return "seu segmento"
    if s.isupper() and len(s) > 4:
        s = s.lower()
    return s


def segment_from_cnae(cnae_desc: str | None) -> str:
    if not cnae_desc:
        return "seu segmento"
    s = re.sub(r"^[0-9\-\.\s]+", "", str(cnae_desc).strip())
    s = re.sub(r"\s+", " ", s).strip()
    s = s.split(",", 1)[0].strip()
    words = s.split()
    if len(words) > 6:
        s = " ".join(words[:6])
    return s.lower() if s else "seu segmento"


def resolve_abertura(nome_empresa: str, site_status: str | None) -> str:
    status = (site_status or "nao_verificado").strip().lower()
    if status in ("nao_possui_site", "não possui site", "nao possui site", "sem_site", "sem site"):
        return ABERTURA_SEM_SITE.format(NOME_EMPRESA=nome_empresa)
    return ABERTURA_NEUTRA


def render_message(
    template: str,
    empresa: dict | None = None,
    *,
    nome_empresa: str | None = None,
    segmento: str | None = None,
    cidade: str | None = None,
    uf: str | None = None,
    site_status: str | None = None,
    cnpj: str | None = None,
    email: str | None = None,
    telefone: str | None = None,
) -> str:
    if empresa and not nome_empresa:
        nome_empresa = empresa.get("nome_fantasia") or empresa.get("razao_social")
        segmento = segmento or empresa.get("segmento") or segment_from_cnae(empresa.get("cnae_principal_desc"))
        cidade = cidade or empresa.get("municipio_nome") or empresa.get("municipio") or empresa.get("cidade")
        uf = uf or empresa.get("uf")
        site_status = site_status or empresa.get("site_status")
        cnpj = cnpj or empresa.get("cnpj")
        email = email or empresa.get("email")
    nome = clean_company_name(nome_empresa)
    seg = clean_segment(segment_from_cnae(segmento))
    abertura = resolve_abertura(nome, site_status)
    values = {
        "NOME_EMPRESA": nome,
        "empresa": nome,
        "SEGMENTO": seg,
        "Nicho em poucas palavras": seg,
        "CIDADE": (cidade or "").strip(),
        "UF": (uf or "").strip(),
        "CNPJ": (cnpj or "").strip(),
        "EMAIL": (email or "").strip(),
        "TELEFONE": (telefone or "").strip(),
        "ABERTURA": abertura,
        "SAUDACAO_SITE": abertura,
    }
    out = template or DEFAULT_TEMPLATE
    for key, val in values.items():
        out = out.replace("{" + key + "}", val)
    return out


def list_templates() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM message_templates ORDER BY is_default DESC, updated_at DESC, id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_template(template_id: int) -> Optional[dict]:
    conn = get_connection()
    row = conn.execute("SELECT * FROM message_templates WHERE id = ?", (template_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_default_template() -> dict:
    conn = get_connection()
    row = conn.execute("SELECT * FROM message_templates WHERE is_default = 1 ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        row = conn.execute("SELECT * FROM message_templates ORDER BY id LIMIT 1").fetchone()
    conn.close()
    if row:
        return dict(row)
    return {"id": None, "nome": DEFAULT_TEMPLATE_NAME, "conteudo": DEFAULT_TEMPLATE, "is_default": 1}


def create_template(nome: str, conteudo: str, is_default: bool = False) -> int:
    conn = get_connection()
    if is_default:
        conn.execute("UPDATE message_templates SET is_default = 0")
    cur = conn.execute(
        "INSERT INTO message_templates (nome, conteudo, is_default, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (nome.strip() or "Sem nome", conteudo, 1 if is_default else 0, now_iso(), now_iso()),
    )
    conn.commit()
    tid = int(cur.lastrowid)
    conn.close()
    return tid


def update_template(template_id: int, nome: str, conteudo: str, is_default: bool = False) -> None:
    conn = get_connection()
    if is_default:
        conn.execute("UPDATE message_templates SET is_default = 0")
    conn.execute(
        "UPDATE message_templates SET nome=?, conteudo=?, is_default=?, updated_at=? WHERE id=?",
        (nome.strip() or "Sem nome", conteudo, 1 if is_default else 0, now_iso(), template_id),
    )
    conn.commit()
    conn.close()


def delete_template(template_id: int) -> None:
    conn = get_connection()
    row = conn.execute("SELECT is_default FROM message_templates WHERE id=?", (template_id,)).fetchone()
    conn.execute("DELETE FROM message_templates WHERE id=?", (template_id,))
    if row and row["is_default"]:
        other = conn.execute("SELECT id FROM message_templates ORDER BY id LIMIT 1").fetchone()
        if other:
            conn.execute("UPDATE message_templates SET is_default=1 WHERE id=?", (other["id"],))
        else:
            conn.execute(
                "INSERT INTO message_templates (nome, conteudo, is_default, created_at, updated_at) VALUES (?, ?, 1, ?, ?)",
                (DEFAULT_TEMPLATE_NAME, DEFAULT_TEMPLATE, now_iso(), now_iso()),
            )
    conn.commit()
    conn.close()


def set_default_template(template_id: int) -> None:
    conn = get_connection()
    conn.execute("UPDATE message_templates SET is_default = 0")
    conn.execute("UPDATE message_templates SET is_default = 1, updated_at=? WHERE id=?", (now_iso(), template_id))
    conn.commit()
    conn.close()


def get_templates() -> list[dict]:
    return list_templates()


def save_template(nome: str, conteudo: str, template_id: Optional[int] = None, is_default: bool = False) -> int:
    if template_id:
        update_template(int(template_id), nome, conteudo, is_default=is_default)
        return int(template_id)
    return create_template(nome, conteudo, is_default=is_default)
