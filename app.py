import os
import sys
import json
import shutil
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database import init_db, get_connection, get_setting, set_setting, backup_db, DB_PATH, now_iso, DATA_DIR
from importer import (
    RECEITA_BASE,
    list_competencias,
    list_files_for_competencia,
    run_import,
    get_import_history,
    plan_import_order,
    detect_kind,
    reset_import_competencia,
    RECEITA_DIR,
)
from search import (
    search_empresas,
    count_empresas,
    build_where,
    export_empresas_csv,
    get_distinct_ufs,
    get_municipios,
    get_cnaes,
    COUNT_CAP,
)
from crm import (
    LEAD_STATUSES,
    migrate_legacy_statuses,
    normalize_lead_status,
    add_lead_from_empresa,
    add_leads_bulk,
    get_lead,
    list_leads,
    create_lead_message,
    get_pending_lead_messages,
    mark_lead_message_sent,
    mark_lead_message_number_invalid,
    is_lead_phone_marked_invalid,
    cancel_lead_message,
    get_lead_messages,
    update_lead,
    update_lead_status,
    delete_lead,
    add_interacao,
    get_interacoes,
    get_lead_stats,
    count_leads_by_contact,
    create_list,
    rename_list,
    delete_list,
    get_lists,
    add_to_list,
    remove_from_list,
    get_list_items,
)
from messages import DEFAULT_TEMPLATE, render_message, get_default_template, save_template
from whatsapp import normalize_phone_full, normalize_phone_br, get_lead_phone, record_contact, open_whatsapp
from utils import format_cnpj, format_phone, format_currency_br, format_date_br



st.set_page_config(page_title="Vynox Leads", page_icon="🎯", layout="wide", initial_sidebar_state="expanded")

st.markdown(
    """
<style>
    .block-container {padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1450px;}
    [data-testid="stMetric"] {background:#1A1D27; border:1px solid #2A2F3A; padding:14px 16px; border-radius:12px;}
    [data-testid="stMetricLabel"] {font-size:0.82rem; color:#A0A6B5;}
    [data-testid="stMetricValue"] {font-size:1.55rem; color:#F3F4F6;}
    .vynox-card {background:#1A1D27; border:1px solid #2A2F3A; padding:14px 16px; border-radius:12px; margin-bottom:10px;}
    .small-muted {color:#9AA1AF; font-size:0.82rem;}
    .kanban-col {background:#151821; border:1px solid #2A2F3A; border-radius:12px; padding:10px; min-height:80px;}
    .kanban-card {background:#1E2230; border:1px solid #323848; border-radius:10px; padding:10px; margin-bottom:8px;}
    .kanban-title {font-weight:600; font-size:0.9rem; color:#F3F4F6;}
    .kanban-sub {font-size:0.75rem; color:#9AA1AF;}
</style>
""",
    unsafe_allow_html=True,
)


def init_state():
    defaults = {
        "page": "Dashboard",
        "search_page": 1,
        "search_page_size": 50,
        "last_filters": None,
        "selected_cnpjs": set(),
        "crm_selected_cnpj": "",
        "active_list_id": None,
        "receita_competencias": [],
        "receita_files": [],
        "tpl_edit_id": None,
        "tpl_edit_nome": "",
        "tpl_edit_conteudo": DEFAULT_TEMPLATE,
        "tpl_edit_default": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


@st.cache_data(ttl=300, show_spinner=False)
def cached_ufs():
    return get_distinct_ufs()


@st.cache_resource(show_spinner=False)
def initialize_database_once(schema_version: str = "v3"):
    init_db(schema_version=schema_version)
    try:
        migrate_legacy_statuses()
    except Exception:
        # Não bloqueia a UI se a migração falhar (ex.: DB bloqueado por import).
        pass


@st.cache_data(ttl=3600, show_spinner=False)
def cached_municipios(uf: str):
    return get_municipios(uf)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_cnaes():
    return get_cnaes(limit=5000)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_sidebar_summary():
    conn = get_connection()
    try:
        latest = conn.execute(
            "SELECT competencia, status, started_at, finished_at, total_empresas FROM importacoes ORDER BY id DESC LIMIT 1"
        ).fetchone()
        completed = conn.execute(
            "SELECT competencia, total_empresas, finished_at, started_at FROM importacoes WHERE status='concluido' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        setting = conn.execute(
            "SELECT value FROM app_settings WHERE key='receita_competencia'"
        ).fetchone()
        last_import = conn.execute(
            "SELECT value FROM app_settings WHERE key='receita_last_import'"
        ).fetchone()
        stored_count = conn.execute(
            "SELECT value FROM app_settings WHERE key='receita_total_empresas'"
        ).fetchone()

        company_count = None
        if stored_count and stored_count["value"] not in (None, ""):
            try:
                company_count = int(stored_count["value"])
            except Exception:
                company_count = None
        if company_count is None and completed and completed["total_empresas"] is not None:
            company_count = int(completed["total_empresas"])
        if company_count is None:
            sidecar = Path(DATA_DIR) / "empresa_count.txt"
            if sidecar.exists():
                try:
                    company_count = int(sidecar.read_text(encoding="utf-8").strip())
                except Exception:
                    company_count = None
        # No COUNT(*) here: keep sidebar fast on 70M+ rows.

        competencia = (
            (setting["value"] if setting and setting["value"] else "")
            or (completed["competencia"] if completed and completed["competencia"] else "")
            or (latest["competencia"] if latest and latest["competencia"] else "")
        )
        last = (
            (last_import["value"] if last_import and last_import["value"] else "")
            or (completed["finished_at"] or completed["started_at"] if completed else "")
            or (latest["finished_at"] or latest["started_at"] if latest else "")
        )
        return {
            "competencia": competencia,
            "empresas": company_count,
            "last_import": last,
            "import_status": (latest["status"] if latest else ""),
        }
    finally:
        conn.close()


@st.cache_data(ttl=3600, show_spinner="Contando empresas (uma vez)...")
def cached_empresa_count():
    """Count companies once; cached/persisted so it doesn't run on every load."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM app_settings WHERE key='receita_total_empresas'").fetchone()
        if row and row["value"] not in (None, ""):
            try:
                return int(row["value"])
            except Exception:
                pass
        sidecar = Path(DATA_DIR) / "empresa_count.txt"
        if sidecar.exists():
            try:
                return int(sidecar.read_text(encoding='utf-8').strip())
            except Exception:
                pass
        count = int(conn.execute("SELECT COUNT(*) FROM empresas").fetchone()[0])
        try:
            sidecar.write_text(str(count), encoding='utf-8')
        except Exception:
            pass
        try:
            conn.execute(
                "INSERT INTO app_settings(key,value) VALUES('receita_total_empresas',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(count),),
            )
            conn.commit()
        except Exception:
            pass  # DB may be locked by an import; sidecar/cache still avoids recount
        return count
    finally:
        conn.close()


@st.cache_data(ttl=180, show_spinner=False)
def cached_search(filters: dict, page: int, page_size: int, order_by: str, order_dir: str):
    return search_empresas(filters, page=page, page_size=page_size, order_by=order_by, order_dir=order_dir)


@st.cache_data(ttl=180, show_spinner=False)
def cached_search_count(filters: dict) -> int:
    return count_empresas(filters)


@st.cache_data(ttl=120, show_spinner=False)
def cached_lead_stats():
    return get_lead_stats()


def clear_caches(include_base: bool = False):
    cached_lead_stats.clear()
    cached_search.clear()
    cached_search_count.clear()
    if include_base:
        cached_ufs.clear()
        cached_municipios.clear()
        cached_cnaes.clear()
        cached_sidebar_summary.clear()


def empresa_display_name(row: dict) -> str:
    return (row.get("nome_fantasia") or "").strip() or (row.get("razao_social") or "").strip() or (row.get("cnpj") or "")


def page_dashboard():
    st.title("Dashboard")
    st.caption("Visão geral da prospecção.")

    stats = cached_sidebar_summary()
    lead_stats = cached_lead_stats()
    by = lead_stats.get("status_counts", {})

    pipeline = [
        ("Selecionado", by.get("Selecionado", 0), "#6f63d8"),
        ("Contatado", by.get("Contatado", 0), "#2f8f67"),
        ("Diagnóstico", by.get("Diagnóstico", 0), "#2f8f9f"),
        ("Interessado", by.get("Interessado", 0), "#b85c93"),
        ("Call", by.get("Call", 0), "#c7772f"),
        ("Fechado", by.get("Fechado", 0), "#2a9a67"),
    ]

    st.markdown("#### Pipeline")
    cols = st.columns(6)
    for col, (label, value, color) in zip(cols, pipeline):
        with col:
            st.markdown(
                "<div style='background:#1A1D27;border:1px solid #2A2F3A;border-radius:14px;padding:18px 18px 16px 18px;'>"
                "<div style='display:flex;align-items:center;gap:8px;margin-bottom:10px;'>"
                f"<span style='width:9px;height:9px;border-radius:999px;background:{color};display:inline-block;flex:0 0 9px;'></span>"
                f"<span style='color:#A0A6B5;font-size:0.82rem;font-weight:600;'>{label}</span>"
                "</div>"
                f"<div style='color:#F3F4F6;font-size:2rem;font-weight:800;line-height:1;'>{value:,}".replace(",", ".") + "</div>"
                "</div>",
                unsafe_allow_html=True,
            )

    st.markdown("#### Contatos realizados")
    conn = get_connection()
    today = conn.execute("SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado' AND date(created_at)=date('now','localtime')").fetchone()[0]
    week = conn.execute("SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado' AND date(created_at)>=date('now','localtime','-6 days')").fetchone()[0]
    month = conn.execute("SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado' AND strftime('%Y-%m', created_at)=strftime('%Y-%m','now','localtime')").fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado'").fetchone()[0]
    conn.close()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Hoje", f"{today:,}".replace(",", "."))
    k2.metric("Semana", f"{week:,}".replace(",", "."))
    k3.metric("Mês", f"{month:,}".replace(",", "."))
    k4.metric("Total", f"{total:,}".replace(",", "."))

    st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
    left, right = st.columns([1.7, 1], vertical_alignment="top")
    with left:
        st.markdown("#### Funil")
        data = pd.DataFrame(
            {"Status": [p[0] for p in pipeline], "Leads": [p[1] for p in pipeline]}
        ).set_index("Status")
        st.bar_chart(data, height=280)

    with right:
        st.markdown("#### Base Receita Federal")
        comp = stats.get("competencia") or "Não importada"
        last = stats.get("last_import") or "-"
        company_count = stats.get("empresas")
        if company_count is None:
            company_count = cached_empresa_count()
        empresas_label = f"{company_count:,}".replace(",", ".") if company_count is not None else "—"
        st.markdown(
            "<div style='background:#1A1D27;border:1px solid #2A2F3A;border-radius:14px;padding:20px 20px 16px 20px;'>"
            "<div style='margin-bottom:16px;'>"
            "<div class='small-muted'>Competência</div>"
            f"<div style='color:#F3F4F6;font-size:1.1rem;font-weight:700;margin-top:4px;'>{comp}</div>"
            "</div>"
            "<div style='margin-bottom:16px;'>"
            "<div class='small-muted'>Última importação</div>"
            f"<div style='color:#E7EAF0;font-size:0.95rem;font-weight:600;margin-top:4px;'>{last}</div>"
            "</div>"
            "<div style='margin-bottom:16px;'>"
            "<div class='small-muted'>Empresas na base</div>"
            f"<div style='color:#E7EAF0;font-size:0.95rem;font-weight:600;margin-top:4px;'>{empresas_label}</div>"
            "</div>"
            "<div>"
            "<div class='small-muted'>Banco local</div>"
            f"<div style='color:#AEB7C6;font-size:0.78rem;margin-top:4px;word-break:break-all;line-height:1.45;'>{DB_PATH}</div>"
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )


def _search_cnpjs(filters: dict, limit: int = COUNT_CAP) -> list[str]:
    where_sql, params = build_where(filters)
    sql = f"SELECT e.cnpj FROM empresas e LEFT JOIN leads l ON l.cnpj = e.cnpj {where_sql} LIMIT ?"
    conn = get_connection()
    try:
        rows = conn.execute(sql, params + [int(limit)]).fetchall()
    finally:
        conn.close()
    return [r["cnpj"] for r in rows]


def page_pesquisar():
    st.title("Pesquisar Empresas")
    st.caption("Pesquise na base da Receita Federal com filtros combinados.")

    cnae_catalog = cached_cnaes()
    cnae_options = {
        f"{item['codigo']} — {item['descricao']}": item["codigo"]
        for item in cnae_catalog
    }
    selected_niche_labels = st.multiselect(
        "Nichos CNAE cadastrados",
        options=list(cnae_options),
        default=[],
        key="search_cnae_niches_userchoice_v3",
        placeholder="Digite um código ou descrição para localizar um nicho",
    )
    st.caption("Escolha um ou mais CNAEs para incluir na pesquisa. Sem seleção, o CNAE não restringe os resultados.")

    niche_active = bool(selected_niche_labels)
    if niche_active:
        st.caption("Busca pelo CNAE principal do nicho para agilizar. Para incluir CNAEs secundários, limpe os nichos e use o filtro CNAE (codigo).")

    selected_codes = [cnae_options[label] for label in selected_niche_labels]
    synced_code = st.session_state.get("search_cnae_code_synced", "")
    current_code = st.session_state.get("search_cnae_code", "")
    if len(selected_codes) == 1:
        code = selected_codes[0]
        if current_code in ("", synced_code, code):
            st.session_state["search_cnae_code"] = code
            st.session_state["search_cnae_code_synced"] = code

        label = selected_niche_labels[0]
        description = label.split("—", 1)[1].strip() if "—" in label else label
        synced_desc = st.session_state.get("search_cnae_desc_synced", "")
        current_desc = st.session_state.get("search_cnae_desc", "")
        if current_desc in ("", synced_desc, description):
            st.session_state["search_cnae_desc"] = description
            st.session_state["search_cnae_desc_synced"] = description

    with st.expander("Filtros de pesquisa", expanded=True):
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            cnae = st.text_input("CNAE (codigo)", placeholder="Ex: 2512800", key="search_cnae_code")
            cnae_desc = st.text_input("Descricao do CNAE", placeholder="Ex: esquadrias de metal", key="search_cnae_desc")
            if niche_active:
                cnae_sec = False
            else:
                cnae_sec = st.checkbox("Incluir CNAEs secundarios", value=True)
        with f2:
            ufs = ["Todos"] + cached_ufs()
            uf = st.selectbox("Estado (UF)", ufs)
            municipios = ["Todos"] + cached_municipios(uf)
            municipio = st.selectbox("Municipio", municipios)
            bairro = st.text_input("Bairro")
            cep = st.text_input("CEP")
        with f3:
            situacoes = st.multiselect("Situacao cadastral", ["Ativa", "Baixada", "Suspensa", "Inapta", "Nula"], default=["Ativa"])
            portes = st.multiselect("Porte", ["Micro empresa", "Empresa de pequeno porte", "Demais", "Nao informado"])
            simples = st.selectbox("Simples Nacional", ["Todos", "Sim", "Nao"])
            mei = st.selectbox("MEI", ["Todos", "Sim", "Nao"])
        with f4:
            capital_min = st.text_input("Capital social minimo (R$)", placeholder="0")
            capital_max = st.text_input("Capital social maximo (R$)", placeholder="100000")
            somente_telefone = st.checkbox("Somente com telefone")
            somente_email = st.checkbox("Somente com e-mail")
            whatsapp_confirmado = st.checkbox("Somente WhatsApp confirmado")

        d1, d2, d3, d4 = st.columns(4)
        with d1:
            data_abertura_ini = st.date_input("Abertura (de)", value=None)
        with d2:
            data_abertura_fim = st.date_input("Abertura (ate)", value=None)
        with d3:
            data_situacao_ini = st.date_input("Situacao cadastral (de)", value=None)
        with d4:
            data_situacao_fim = st.date_input("Situacao cadastral (ate)", value=None)

        d5, d6, d7, d8 = st.columns(4)
        with d5:
            data_baixa_ini = st.date_input("Baixa (de)", value=None)
        with d6:
            data_baixa_fim = st.date_input("Baixa (ate)", value=None)
        with d7:
            site_status = st.selectbox("Site", ["Todos", "Possui site", "Nao possui site", "Nao verificado"])
        with d8:
            ordem = st.selectbox("Ordenar por", ["razao_social", "nome_fantasia", "municipio_nome", "data_abertura", "capital_social", "situacao_cadastral"])
            ordem_dir = st.selectbox("Direcao", ["asc", "desc"])

        page_size = st.selectbox("Resultados por pagina", [25, 50, 100, 200], index=1)
        b1, b2, _ = st.columns([1, 1, 2])
        with b1:
            buscar = st.button("Buscar empresas", type="primary", width="stretch")
        with b2:
            limpar = st.button("Limpar selecao", width="stretch")

    if limpar:
        st.session_state["selected_cnpjs"] = set()
        st.session_state["last_filters"] = None
        st.rerun()

    filters = {
        "cnae": cnae.replace(".", "").replace("-", "").replace("/", "") if cnae else "",
        "cnae_desc": cnae_desc,
        "cnae_codes": (
            []
            if len(selected_niche_labels) == len(cnae_options)
            else [cnae_options[label] for label in selected_niche_labels]
        ),
        "cnae_secundario": cnae_sec,
        "uf": uf,
        "municipio": municipio,
        "bairro": bairro,
        "cep": cep,
        "situacoes": situacoes,
        "portes": portes,
        "simples": simples,
        "mei": mei,
        "capital_min": capital_min,
        "capital_max": capital_max,
        "somente_telefone": somente_telefone,
        "somente_email": somente_email,
        "whatsapp_confirmado": whatsapp_confirmado,
        "data_abertura_ini": data_abertura_ini.isoformat() if data_abertura_ini else None,
        "data_abertura_fim": data_abertura_fim.isoformat() if data_abertura_fim else None,
        "data_situacao_ini": data_situacao_ini.isoformat() if data_situacao_ini else None,
        "data_situacao_fim": data_situacao_fim.isoformat() if data_situacao_fim else None,
        "data_baixa_ini": data_baixa_ini.isoformat() if data_baixa_ini else None,
        "data_baixa_fim": data_baixa_fim.isoformat() if data_baixa_fim else None,
        "site_status": site_status,
    }

    if buscar:
        st.session_state["last_filters"] = filters
        st.session_state["search_page"] = 1
        st.session_state["search_page_size"] = page_size
        st.session_state["search_order"] = ordem
        st.session_state["search_order_dir"] = ordem_dir
        st.session_state["selected_cnpjs"] = set()
        st.session_state["search_select_version"] = st.session_state.get("search_select_version", 0) + 1
        st.rerun()

    if not st.session_state.get("last_filters"):
        st.info("Use os filtros e clique em 'Buscar empresas'.")
        return

    filters = st.session_state["last_filters"]
    page = st.session_state.get("search_page", 1)
    page_size = st.session_state.get("search_page_size", 50)
    ordem = st.session_state.get("search_order", "razao_social")
    ordem_dir = st.session_state.get("search_order_dir", "asc")

    with st.spinner("Buscando empresas..."):
        rows = cached_search(filters, page=page, page_size=page_size, order_by=ordem, order_dir=ordem_dir)
        if page == 1 and len(rows) < page_size:
            total = len(rows)
        else:
            total = cached_search_count(filters)
    max_page = max(1, (total + page_size - 1) // page_size)
    if page > max_page:
        page = max_page
        st.session_state["search_page"] = page
        with st.spinner("Buscando empresas..."):
            rows = cached_search(filters, page=page, page_size=page_size, order_by=ordem, order_dir=ordem_dir)

    if total >= COUNT_CAP:
        st.markdown(f"**{total:,}+** empresas encontradas (contagem limitada para performance).".replace(",", "."))
    else:
        st.markdown(f"**{total:,}** empresas encontradas.".replace(",", "."))

    if total > 0:
        if total >= COUNT_CAP:
            label = f"Selecionar até {COUNT_CAP:,} empresas (contagem limitada)".replace(",", ".")
        else:
            label = f"Selecionar todas as {total:,} empresas encontradas".replace(",", ".")
        if st.button(label, type="primary", width="stretch"):
            all_cnpjs = _search_cnpjs(filters, limit=COUNT_CAP)
            st.session_state["selected_cnpjs"] = set(all_cnpjs)
            st.session_state["search_select_version"] = st.session_state.get("search_select_version", 0) + 1
            st.rerun()

    p1, p2, p3, _ = st.columns([1, 1, 1, 3])
    with p1:
        if st.button("◀ Anterior", disabled=page <= 1):
            st.session_state["search_page"] = max(1, page - 1)
            st.rerun()
    with p2:
        st.write(f"Pagina {page} de {max_page}")
    with p3:
        if st.button("Proxima ▶", disabled=page >= max_page):
            st.session_state["search_page"] = min(max_page, page + 1)
            st.rerun()

    if not rows:
        st.warning("Nenhuma empresa encontrada com os filtros informados.")
        return

    df = pd.DataFrame(rows)
    if "search_select_version" not in st.session_state:
        st.session_state["search_select_version"] = 0
    select_version = st.session_state["search_select_version"]
    selected_set = set(st.session_state.get("selected_cnpjs", set()))
    df["Selecionar"] = df["cnpj"].isin(selected_set)
    df["Nome fantasia"] = df["nome_fantasia"].fillna("").replace("", pd.NA).fillna(df["razao_social"])
    df["CNPJ"] = df["cnpj"].apply(format_cnpj)
    df["Telefone"] = df.apply(lambda r: format_phone(r.get("ddd1", ""), r.get("telefone1", "")) or format_phone(r.get("ddd2", ""), r.get("telefone2", "")), axis=1)
    df["Abertura"] = df["data_abertura"].apply(format_date_br)
    df["Capital social"] = df["capital_social"].apply(format_currency_br)
    df["Situação"] = df["situacao_cadastral"]
    df["Site"] = df.get("site_url", "").fillna("") if "site_url" in df.columns else ""
    df["Lead"] = df.get("lead_status", "").fillna("") if "lead_status" in df.columns else ""

    show_cols = ["Selecionar", "Nome fantasia", "razao_social", "CNPJ", "cnae_principal_desc", "municipio_nome", "uf", "Telefone", "email", "Abertura", "Capital social", "Situação", "Site", "Lead"]
    show_cols = [c for c in show_cols if c in df.columns]
    rename_map = {"razao_social": "Razao social", "cnae_principal_desc": "CNAE", "municipio_nome": "Cidade", "uf": "UF", "email": "E-mail"}
    editor_df = df[show_cols].rename(columns=rename_map)

    edited = st.data_editor(
        editor_df,
        width="stretch",
        hide_index=True,
        height=520,
        column_config={
            "Selecionar": st.column_config.CheckboxColumn("Sel."),
            "CNPJ": st.column_config.TextColumn("CNPJ", width="medium"),
            "Razao social": st.column_config.TextColumn("Razao social", width="large"),
            "Nome fantasia": st.column_config.TextColumn("Nome fantasia", width="medium"),
            "CNAE": st.column_config.TextColumn("CNAE", width="medium"),
            "E-mail": st.column_config.TextColumn("E-mail", width="medium"),
        },
        disabled=[c for c in editor_df.columns if c != "Selecionar"],
        key=f"search_editor_{page}_{page_size}_{select_version}",
    )

    for i, row in edited.iterrows():
        cnpj_raw = df.iloc[i]["cnpj"]
        if bool(row.get("Selecionar")):
            selected_set.add(cnpj_raw)
        else:
            selected_set.discard(cnpj_raw)
    st.session_state["selected_cnpjs"] = selected_set
    st.write(f"Selecionadas nesta sessao: **{len(selected_set)}**")

    a1, a2, a3, a4 = st.columns([1, 1, 1, 2])
    with a1:
        if st.button("Selecionar pagina inteira"):
            for c in df["cnpj"].tolist():
                selected_set.add(c)
            st.session_state["selected_cnpjs"] = selected_set
            st.session_state["search_select_version"] = select_version + 1
            st.rerun()
    with a2:
        if st.button("Adicionar selecionadas ao CRM", type="primary", disabled=len(selected_set) == 0):
            res = add_leads_bulk(list(selected_set), status="Selecionado")
            clear_caches()
            st.success(f"Adicionadas: {res['added']} | Ja existiam: {res['skipped']} | Nao encontradas: {res['missing']}")
        if st.button("Abrir CRM", disabled=not selected_set, width="stretch"):
            st.session_state["page"] = "CRM"
            st.rerun()
    with a3:
        if st.button("Exportar resultado (CSV)"):
            try:
                out = export_empresas_csv(filters, max_rows=50000)
                if out and os.path.exists(out):
                    with open(out, "rb") as f:
                        st.download_button("Baixar CSV exportado", data=f.read(), file_name="empresas_export.csv", mime="text/csv", key="dl_export_csv")
                    st.success(f"Arquivo gerado: {out}")
                else:
                    st.warning("Nenhum dado para exportar.")
            except Exception as e:
                st.error(f"Erro ao exportar: {e}")
    with a4:
        listas = get_lists()
        if listas:
            list_options = {f"{l['nome']} ({l['total']})": l["id"] for l in listas}
            sel_list_label = st.selectbox("Adicionar selecionadas a lista", ["-"] + list(list_options.keys()), key="add_to_list_sel")
            if st.button("Adicionar a lista") and sel_list_label != "-":
                if not selected_set:
                    st.warning("Selecione empresas antes.")
                else:
                    lid = list_options[sel_list_label]
                    res = add_to_list(lid, list(selected_set))
                    st.success(f"Adicionadas a lista: {res['added']} | Ja existiam: {res['skipped']}")
        else:
            st.caption("Crie uma lista em 'Minhas listas' para agrupar empresas.")


def _lead_whatsapp_phone(lead: dict) -> str:
    for field in ("whatsapp_numero", "telefone_extra", "telefone1_full", "telefone2_full"):
        number = normalize_phone_full(lead.get(field) or "")
        if number:
            return number
    for ddd_field, phone_field in (("ddd1", "telefone1"), ("ddd2", "telefone2")):
        number = normalize_phone_br(lead.get(ddd_field) or "", lead.get(phone_field) or "")
        if number:
            return number
    return ""


def _open_whatsapp_for_lead(lead: dict, phone: str, message: str, mode: str) -> None:
    if not phone:
        st.warning("Este lead ainda não tem um telefone válido com DDD.")
        return
    if lead.get("status") == "Não contatar":
        st.warning("Este lead está marcado como Não contatar.")
        return
    if any(item["status"] == "Pendente" for item in get_lead_messages(lead["cnpj"], limit=50)):
        st.info("Este lead já tem uma mensagem aguardando confirmação de envio.")
        return
    if is_lead_phone_marked_invalid(lead["cnpj"], phone):
        st.warning("Este n\u00famero foi marcado como inexistente no WhatsApp. Atualize o telefone para tentar outro.")
        return
    if not open_whatsapp(phone, message, mode=mode):
        st.error("Não foi possível abrir o WhatsApp neste computador.")
        return
    channel = "WhatsApp Desktop" if mode == "desktop" else "WhatsApp Web"
    try:
        create_lead_message(lead["cnpj"], channel, phone, message)
    except Exception as exc:
        st.error(f"O WhatsApp abriu, mas não consegui registrar a mensagem pendente no CRM: {exc}")
        return
    st.rerun()


def _render_lead_actions(lead: dict, key_prefix: str = ""):
    cnpj = lead["cnpj"]
    segmento = (lead.get("cnae_principal_desc") or "seu segmento").strip()
    site_status = lead.get("site_status") or "Nao verificado"

    tpl = get_default_template()
    template_text = tpl["conteudo"]
    empresa_ctx = dict(lead)
    empresa_ctx["segmento"] = segmento
    msg_default = render_message(template_text, empresa_ctx)
    message_key = f"{key_prefix}msg_{cnpj}"
    template_state_key = f"{key_prefix}msg_template_{cnpj}"
    template_signature = (tpl.get("id"), tpl.get("updated_at"), template_text)
    if st.session_state.get(template_state_key) != template_signature:
        st.session_state[message_key] = msg_default
        st.session_state[template_state_key] = template_signature

    msg = st.text_area("Mensagem personalizada", height=220, key=message_key)

    p1, p2 = st.columns([1.2, 1], vertical_alignment="bottom")
    with p1:
        phone = _lead_whatsapp_phone(lead) or get_lead_phone(lead)
        phone_input = st.text_input("Telefone/WhatsApp (com DDD)", value=phone, key=f"{key_prefix}phone_{cnpj}")
    with p2:
        st.caption("Template ativo")
        st.markdown(
            f"<div style='padding:10px 12px;border:1px solid #2A2F3A;border-radius:10px;background:#151821;color:#D7DDE7;font-size:0.85rem;font-weight:600;min-height:40px;display:flex;align-items:center;'>{tpl.get('nome') or 'Padrão'}</div>",
            unsafe_allow_html=True,
        )

    phone_norm = normalize_phone_full(phone_input)
    lead_messages = get_lead_messages(cnpj, limit=100)
    pending_for_lead = [item for item in lead_messages if item["status"] == "Pendente"]
    number_invalid = any(
        item["status"] == "N\u00famero inexistente"
        and normalize_phone_full(item.get("telefone") or "") == phone_norm
        for item in lead_messages
    )
    can_open_whatsapp = bool(phone_norm) and lead.get("status") != "Não contatar" and not pending_for_lead and not number_invalid

    c1, c2, c3, c4 = st.columns(4, vertical_alignment="bottom")
    with c1:
        safe_msg = json.dumps(msg).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        copy_html = (
            "<html><head><style>html,body{margin:0;padding:0;background:transparent;overflow:hidden;}</style></head>"
            "<body>"
            "<button id='copy_message' style=\"display:block;width:100%;height:40px;margin:0;padding:0 1rem;"
            "border-radius:8px;border:1px solid #5B4BC4;background:#6F63D8;color:white;font-weight:600;"
            "cursor:pointer;font-size:0.875rem;line-height:40px;font-family:Source Sans Pro,sans-serif;box-sizing:border-box;\">"
            "Copiar mensagem</button><script>"
            f"const message = {safe_msg};"
            "const button = document.getElementById('copy_message');"
            "button.addEventListener('click',()=>{navigator.clipboard.writeText(message);"
            "button.innerText='Copiado!';setTimeout(()=>button.innerText='Copiar mensagem',1500);});"
            "</script></body></html>"
        )
        st.iframe(copy_html, height=44)
    with c2:
        if st.button("WhatsApp Desktop", disabled=not can_open_whatsapp, width="stretch", key=f"{key_prefix}wa_desktop_{cnpj}"):
            _open_whatsapp_for_lead(lead, phone_norm, msg, mode="desktop")
    with c3:
        if st.button("WhatsApp Web", disabled=not can_open_whatsapp, width="stretch", key=f"{key_prefix}wa_web_{cnpj}"):
            _open_whatsapp_for_lead(lead, phone_norm, msg, mode="web")
    with c4:
        if st.button("Registrar contato", key=f"{key_prefix}contacted_{cnpj}", width="stretch", disabled=lead.get("status") == "Não contatar"):
            if not phone_norm:
                st.error("Informe o telefone usado no contato.")
            else:
                record_contact(cnpj, "whatsapp", f"Contato manual via WhatsApp para {phone_norm}.", novo_status="Contatado")
                clear_caches()
                st.success("Lead marcado como contatado.")
                st.rerun()

    if pending_for_lead:
        st.info("Há uma mensagem aberta aguardando confirmação de envio no início do CRM.")
    elif number_invalid:
        st.warning("Este número foi marcado como inexistente no WhatsApp. Informe outro telefone para continuar.")
    elif not phone_norm:
        st.warning("Informe um telefone válido para gerar o link do WhatsApp.")
    else:
        st.caption("Depois de enviar no WhatsApp, confirme o envio no início do CRM para salvar no histórico.")


def page_crm():
    st.title("CRM")
    st.caption("Leads prontos para contato, histórico de mensagens e acompanhamento da prospecção.")
    sent_notice = st.session_state.pop("crm_just_sent_notice", "")
    if sent_notice:
        st.success(f"Mensagem registrada no histórico de {sent_notice}.")

    invalid_notice = st.session_state.pop("crm_just_invalid_notice", "")
    if invalid_notice:
        st.info(invalid_notice)

    template = get_default_template()
    quick_template_text = template["conteudo"]
    st.caption(f"Mensagem dos botoes de WhatsApp: {template['nome']}")

    pending_messages = get_pending_lead_messages()
    if pending_messages:
        st.subheader("Confirme as mensagens enviadas")
        st.caption("Depois de enviar no WhatsApp, confirme aqui para salvar o texto no hist\u00f3rico do lead.")
        for pending in pending_messages:
            with st.container(border=True):
                name = (pending.get("nome_fantasia") or "").strip() or pending.get("razao_social") or pending["lead_cnpj"]
                p1, p2, p3, p4 = st.columns([4, 1.1, 1.8, 0.9])
                with p1:
                    st.markdown(f"**{name}** \u00b7 {pending['canal']} \u00b7 {pending['telefone']}")
                    st.caption(pending["conteudo"][:180] + ("\u2026" if len(pending["conteudo"]) > 180 else ""))
                with p2:
                    if st.button("Confirmar envio", key=f"confirm_lead_message_{pending['id']}", width="stretch"):
                        if mark_lead_message_sent(pending["id"]):
                            st.session_state["crm_just_sent_notice"] = name
                            st.session_state["crm_contact"] = "J\u00e1 contatados"
                            st.session_state["crm_table_page"] = 0
                        clear_caches()
                        st.rerun()
                with p3:
                    if st.button("Número inexistente no WhatsApp", key=f"invalid_lead_message_{pending['id']}", width="stretch"):
                        if mark_lead_message_number_invalid(pending["id"]):
                            st.session_state["crm_just_invalid_notice"] = (
                                f"Número {pending['telefone']} marcado como inexistente. Lead movido para Não contatar e removido do contato rápido."
                            )
                            st.session_state["crm_contact"] = "Não contatados"
                            st.session_state["crm_table_page"] = 0
                        clear_caches()
                        st.rerun()
                with p4:
                    if st.button("Cancelar", key=f"cancel_lead_message_{pending['id']}", width="stretch"):
                        cancel_lead_message(pending["id"])
                        st.rerun()

    tab_tabela, tab_kanban, tab_detalhe = st.tabs(["Leads", "Kanban", "Detalhe do lead"])

    with tab_tabela:
        f1, f2, f3, f4 = st.columns([1.1, 1.5, 0.7, 1.1])
        with f1:
            status_options = ["Todos"] + LEAD_STATUSES
            status_f = st.selectbox("Status", status_options, index=0, key="crm_status_filter")
        with f2:
            q = st.text_input("Buscar (nome/CNPJ)")
        with f3:
            uf = st.selectbox("UF", ["Todos"] + cached_ufs(), key="crm_uf")
        with f4:
            municipio = st.text_input("Cidade")
        f5, f6, f7, _ = st.columns([1.5, 1.0, 1.0, 1.0])
        with f5:
            cnae = st.text_input("CNAE/segmento")
        with f6:
            site_status = st.selectbox("Site", ["Todos", "Nao verificado", "Possui site", "Nao possui site"], key="crm_site")
        with f7:
            somente_whatsapp = st.checkbox("Só WhatsApp confirmado", key="crm_wa")

        filters = {"status": status_f, "q": q, "uf": uf, "municipio": municipio, "cnae": cnae, "site_status": site_status, "somente_whatsapp": somente_whatsapp, "contato": "Todos"}
        contact_counts = count_leads_by_contact()
        st.caption(f"No CRM: {contact_counts['total']} leads · {contact_counts['contatados']} já contatados · {contact_counts['nao_contatados']} não contatados")
        rows_per_page = 25
        filter_signature = tuple((key, str(value)) for key, value in filters.items())
        if st.session_state.get("crm_table_filter_signature") != filter_signature:
            st.session_state["crm_table_filter_signature"] = filter_signature
            st.session_state["crm_table_page"] = 0
        table_page = int(st.session_state.get("crm_table_page", 0))
        lead_window = list_leads(filters, limit=rows_per_page + 1, offset=table_page * rows_per_page)
        has_next_page = len(lead_window) > rows_per_page
        leads = lead_window[:rows_per_page]
        page_prev, page_label, page_next = st.columns([1, 2, 1])
        with page_prev:
            if st.button("← Anterior", disabled=table_page <= 0, key="crm_leads_prev", width="stretch"):
                st.session_state["crm_table_page"] = max(0, table_page - 1)
                st.rerun()
        with page_label:
            st.caption(f"Página {table_page + 1} · {len(leads)} lead(s) nesta página")
        with page_next:
            if st.button("Próxima →", disabled=not has_next_page, key="crm_leads_next", width="stretch"):
                st.session_state["crm_table_page"] = table_page + 1
                st.rerun()
        if not leads:
            st.info("Nenhum lead encontrado.")
        else:
            pending_cnpjs = {item["lead_cnpj"] for item in pending_messages}
            st.subheader("Contato rápido")
            st.caption("Abra o WhatsApp e atualize o status sem sair do card.")
            for lead in leads:
                if (lead.get("status") or "") == "Não contatar":
                    continue
                cnpj = lead["cnpj"]
                name = empresa_display_name(lead)
                phone = _lead_whatsapp_phone(lead)
                has_pending = cnpj in pending_cnpjs
                number_invalid = is_lead_phone_marked_invalid(cnpj, phone)
                can_open = bool(phone) and lead.get("status") != "Não contatar" and not has_pending and not number_invalid
                empresa_ctx = dict(lead)
                empresa_ctx["segmento"] = lead.get("cnae_principal_desc") or "seu segmento"
                personalized_message = render_message(quick_template_text, empresa_ctx, telefone=phone)
                current_status = normalize_lead_status(lead.get("status"))
                status_options = LEAD_STATUSES
                status_idx = status_options.index(current_status) if current_status in status_options else 0
                location = " / ".join(x for x in (lead.get("municipio_nome"), lead.get("uf")) if x) or "-"
                segment = (lead.get("cnae_principal_desc") or "Segmento não informado")
                with st.container(border=True):
                    head_left, head_right = st.columns([2.8, 1.6], vertical_alignment="top")
                    with head_left:
                        st.markdown(
                            f"<div style='font-size:1.02rem;font-weight:700;color:#f3f5f8;line-height:1.25;'>{name}</div>"
                            f"<div style='color:#9aa6b5;font-size:0.8rem;margin-top:3px;'>{format_cnpj(cnpj)} · {segment} · {location}</div>"
                            f"<div style='margin-top:12px;margin-bottom:2px;color:#c8d2df;font-size:0.86rem;'><span style='color:#8f9aaa;'>WhatsApp:</span> <strong style='color:#eef3f8;'>{phone or 'não cadastrado'}</strong></div>",
                            unsafe_allow_html=True,
                        )
                    with head_right:
                        status_badge = (
                            "<span style='display:inline-block;background:#1f2635;border:1px solid #364055;"
                            "color:#dce5f2;padding:5px 10px;border-radius:999px;font-size:12px;font-weight:700;"
                            f"white-space:nowrap;'>{current_status}</span>"
                        )
                        note_badge = ""
                        if number_invalid:
                            note_badge = (
                                "<span style='display:inline-block;margin-top:6px;background:#3a2a18;border:1px solid #7a4b1f;"
                                "color:#ffcc80;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:600;'>"
                                "Número inexistente no WhatsApp</span>"
                            )
                        elif has_pending:
                            note_badge = (
                                "<span style='display:inline-block;margin-top:6px;background:#1a2f3a;border:1px solid #2f5f7a;"
                                "color:#9fd7ff;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:600;'>"
                                "Aguardando confirmação</span>"
                            )
                        st.markdown(
                            f"<div style='text-align:right;display:flex;flex-direction:column;align-items:flex-end;gap:2px;'>{status_badge}{note_badge}</div>",
                            unsafe_allow_html=True,
                        )

                    a1, a2, a3, a4 = st.columns([1.1, 1.1, 1.9, 0.8], vertical_alignment="bottom")
                    with a1:
                        if st.button("Desktop", key=f"crm_row_desktop_{cnpj}", disabled=not can_open, use_container_width=True, help="Abrir no WhatsApp Desktop"):
                            _open_whatsapp_for_lead(lead, phone, personalized_message, mode="desktop")
                    with a2:
                        if st.button("Web", key=f"crm_row_web_{cnpj}", disabled=not can_open, use_container_width=True, help="Abrir no WhatsApp Web"):
                            _open_whatsapp_for_lead(lead, phone, personalized_message, mode="web")
                    with a3:
                        novo_status = st.selectbox(
                            "Status",
                            status_options,
                            index=status_idx,
                            key=f"crm_row_status_{cnpj}",
                            label_visibility="collapsed",
                        )
                    with a4:
                        if st.button("Salvar", key=f"crm_row_save_status_{cnpj}", use_container_width=True):
                            update_lead_status(cnpj, novo_status)
                            clear_caches()
                            st.rerun()

    with tab_kanban:
        all_leads = list_leads({}, limit=2000)
        st.caption("Use o seletor no card para mover o lead entre etapas.")
        status_options = LEAD_STATUSES
        groups = [
            ("Selecionado", "#6f63d8"),
            ("Contatado", "#2f8f67"),
            ("Diagnóstico", "#2f8f9f"),
            ("Interessado", "#b85c93"),
            ("Call", "#c7772f"),
            ("Fechado", "#2a9a67"),
        ]
        cols = st.columns(6)
        for col, (status, color) in zip(cols, groups):
                with col:
                    items = [l for l in all_leads if (l.get("status") if l.get("status") in LEAD_STATUSES else "Selecionado") == status]
                    st.markdown(
                        f"<div style='background:#151a24;border:1px solid #2a3242;border-radius:14px;padding:12px 12px 8px 12px;margin-bottom:8px;'>"
                        f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;'>"
                        f"<div style='font-weight:700;color:#eef2f7;font-size:14px;'><span style='display:inline-block;width:9px;height:9px;border-radius:999px;background:{color};margin-right:8px;'></span>{status}</div>"
                        f"<div style='background:#0f1420;border:1px solid #344055;color:#dbe4f3;border-radius:999px;padding:2px 8px;font-size:12px;font-weight:700;'>{len(items)}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    if not items:
                        st.markdown("<div style='color:#8b96a8;font-size:12px;padding:14px 8px;border:1px dashed #344055;border-radius:10px;text-align:center;margin-bottom:8px;'>Nenhum lead</div>", unsafe_allow_html=True)
                    for l in items[:40]:
                        nome = empresa_display_name(l)
                        cidade = (l.get("municipio_nome") or "-")
                        ufv = (l.get("uf") or "")
                        loc = f"{cidade}/{ufv}" if ufv else cidade
                        cnpj = l["cnpj"]
                        st.markdown(
                            "<div style='background:#1b2230;border:1px solid #313a4d;border-radius:12px;padding:10px 10px 8px 10px;margin-bottom:8px;'>"
                            f"<div style='font-weight:700;color:#f3f6fb;font-size:13px;line-height:1.35;margin-bottom:6px;'>{nome}</div>"
                            f"<div style='color:#9aa8bc;font-size:11px;margin-bottom:4px;'>{loc}</div>"
                            f"<div style='color:#8ea0b8;font-size:10px;margin-bottom:8px;'>{format_cnpj(cnpj)}</div>"
                            "</div>",
                            unsafe_allow_html=True,
                        )
                        b1, b2 = st.columns([1, 1])
                        with b1:
                            if st.button("Abrir", key=f"kb_open_{status}_{cnpj}", use_container_width=True):
                                st.session_state["crm_selected_cnpj"] = cnpj
                                st.rerun()
                        with b2:
                            move_to = st.selectbox("Mover", status_options, index=status_options.index(status) if status in status_options else 0, key=f"kb_move_{status}_{cnpj}", label_visibility="collapsed")
                        if move_to != status:
                            if st.button("Mover", key=f"kb_movebtn_{status}_{cnpj}", use_container_width=True):
                                update_lead_status(cnpj, move_to, "Movido no kanban.")
                                clear_caches()
                                st.rerun()
                    if len(items) > 40:
                        st.caption(f"+ {len(items)-40} outros")
                    st.markdown("</div>", unsafe_allow_html=True)

    with tab_detalhe:
        all_leads = list_leads({}, limit=2000)
        options = {f"{empresa_display_name(r)} - {format_cnpj(r['cnpj'])}": r["cnpj"] for r in all_leads}
        default_cnpj = st.session_state.get("crm_selected_cnpj", "")
        labels = ["-"] + list(options.keys())
        default_index = 0
        if default_cnpj:
            for i, lab in enumerate(labels):
                if lab != "-" and options.get(lab) == default_cnpj:
                    default_index = i
                    break
        sel = st.selectbox("Selecionar lead", labels, index=default_index, key="crm_detail_select")
        if sel != "-":
            st.session_state["crm_selected_cnpj"] = options[sel]
        cnpj = st.session_state.get("crm_selected_cnpj", "")
        if not cnpj:
            st.info("Selecione um lead na tabela/kanban ou no seletor acima.")
            return
        lead = get_lead(cnpj)
        if not lead:
            st.error("Lead nao encontrado.")
            return

        status = lead.get("status") or "Sem status"
        location = " / ".join(x for x in (lead.get("municipio_nome"), lead.get("uf")) if x) or "-"
        cnae = f"{lead.get('cnae_principal') or '-'} - {lead.get('cnae_principal_desc') or '-'}"
        phone1 = format_phone(lead.get("ddd1", ""), lead.get("telefone1", "")) or "-"
        phone2 = format_phone(lead.get("ddd2", ""), lead.get("telefone2", "")) or "-"
        wa_confirmado = "Sim" if lead.get("whatsapp_confirmado") else "Não"
        site_status = lead.get("site_status") or "Nao verificado"

        st.markdown(
            "<div style='background:#1A1D27;border:1px solid #2A2F3A;border-radius:16px;padding:20px 20px 16px 20px;margin:4px 0 14px 0;'>"
            "<div style='display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;'>"
            "<div style='min-width:260px;flex:1;'>"
            f"<div style='font-size:1.45rem;font-weight:800;color:#F3F4F6;line-height:1.2;'>{empresa_display_name(lead)}</div>"
            f"<div style='color:#A0A6B5;font-size:0.86rem;margin-top:6px;'>{lead.get('razao_social') or '-'} · {format_cnpj(lead.get('cnpj'))}</div>"
            f"<div style='color:#C7CEDA;font-size:0.86rem;margin-top:10px;line-height:1.55;'>{cnae}<br>{location}</div>"
            "</div>"
            "<div style='text-align:right;'>"
            f"<span style='display:inline-block;background:#1f2635;border:1px solid #364055;color:#dce5f2;padding:6px 12px;border-radius:999px;font-size:12px;font-weight:700;white-space:nowrap;'>{status}</span>"
            "</div>"
            "</div>"
            "<div style='display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:12px;margin-top:18px;'>"
            f"<div><div class='small-muted'>Abertura</div><div style='color:#EEF2F7;font-weight:600;margin-top:4px;'>{format_date_br(lead.get('data_abertura'))}</div></div>"
            f"<div><div class='small-muted'>Capital</div><div style='color:#EEF2F7;font-weight:600;margin-top:4px;'>{format_currency_br(lead.get('capital_social'))}</div></div>"
            f"<div><div class='small-muted'>Situação</div><div style='color:#EEF2F7;font-weight:600;margin-top:4px;'>{lead.get('situacao_cadastral') or '-'}</div></div>"
            f"<div><div class='small-muted'>WhatsApp confirmado</div><div style='color:#EEF2F7;font-weight:600;margin-top:4px;'>{wa_confirmado}</div></div>"
            "</div>"
            "<div style='display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:12px;margin-top:14px;padding-top:14px;border-top:1px solid #2A2F3A;'>"
            f"<div><div class='small-muted'>Telefone 1</div><div style='color:#DDE3EE;margin-top:4px;font-size:0.9rem;'>{phone1}</div></div>"
            f"<div><div class='small-muted'>Telefone 2</div><div style='color:#DDE3EE;margin-top:4px;font-size:0.9rem;'>{phone2}</div></div>"
            f"<div><div class='small-muted'>E-mail</div><div style='color:#DDE3EE;margin-top:4px;font-size:0.9rem;word-break:break-word;'>{lead.get('email') or '-'}</div></div>"
            f"<div><div class='small-muted'>Site</div><div style='color:#DDE3EE;margin-top:4px;font-size:0.9rem;word-break:break-word;'>{site_status}{('<br>' + lead.get('site_url')) if lead.get('site_url') else ''}</div></div>"
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )

        with st.expander("Legenda de status", expanded=False):
            st.caption("Selecionado = lead escolhido para prospecção · Diagnóstico = contato/diagnóstico em andamento · Interessado = demonstrou interesse · Call = reunião/call agendada ou em negociação ativa · Fechado = cliente fechado · Não contatar = opt-out/não abordar.")

        col_left, col_right = st.columns([1.45, 1], vertical_alignment="top")
        with col_left:
            with st.container(border=True):
                st.markdown("#### Mensagem e contato")
                _render_lead_actions(lead, key_prefix="detail_")
        with col_right:
            with st.container(border=True):
                st.markdown("#### Dados do lead")
                with st.form(f"lead_edit_{cnpj}"):
                    telefone_extra = st.text_input("Telefone adicional", value=lead.get("telefone_extra") or "")
                    proximo_followup = st.text_input("Próximo follow-up (data/nota)", value=lead.get("proximo_followup") or "")
                    observacoes = st.text_area("Observações", value=lead.get("observacoes") or "", height=140)
                    submitted = st.form_submit_button("Salvar dados do lead", use_container_width=True)
                    if submitted:
                        update_lead(cnpj, telefone_extra=telefone_extra.strip(), proximo_followup=proximo_followup.strip(), observacoes=observacoes)
                        add_interacao(cnpj, "nota", "Dados do lead atualizados (telefone extra/follow-up/observações).")
                        clear_caches()
                        st.success("Dados salvos.")
                        st.rerun()

            with st.container(border=True):
                st.markdown("#### Registrar interação")
                with st.form(f"interacao_{cnpj}"):
                    tipo = st.selectbox("Tipo", ["nota", "ligacao", "whatsapp", "email", "reuniao", "retorno", "outro"])
                    desc = st.text_area("Descrição", height=100, placeholder="Resumo objetivo do contato...")
                    reg = st.form_submit_button("Registrar interação", use_container_width=True)
                    if reg:
                        if not desc.strip():
                            st.error("Descreva a interação.")
                        else:
                            add_interacao(cnpj, tipo, desc.strip())
                            clear_caches()
                            st.success("Interação registrada.")
                            st.rerun()

            with st.container(border=True):
                st.markdown("#### Histórico")
                interacoes = get_interacoes(cnpj, limit=100)
                if not interacoes:
                    st.caption("Sem interações ainda.")
                else:
                    for it in interacoes[:8]:
                        st.markdown(
                            "<div style='padding:10px 0;border-bottom:1px solid #2A2F3A;'>"
                            f"<div class='small-muted'>{it['created_at']} · {it['tipo']}</div>"
                            f"<div style='font-size:0.9rem;color:#E4E8EF;margin-top:4px;line-height:1.45;'>{it['descricao']}</div>"
                            "</div>",
                            unsafe_allow_html=True,
                        )
                    if len(interacoes) > 8:
                        st.caption(f"+{len(interacoes) - 8} interação(ões) anteriores")
                message_history = get_lead_messages(cnpj, limit=100)
                sent_messages = [item for item in message_history if item["status"] == "Enviada"]
                invalid_numbers = [item for item in message_history if item["status"] == "N\u00famero inexistente"]
                with st.expander(
                    f"Histórico WhatsApp ({len(sent_messages)} enviadas; {len(invalid_numbers)} nº inexistentes)",
                    expanded=False,
                ):
                    if not sent_messages and not invalid_numbers:
                        st.caption("As mensagens e números registrados aparecerão aqui.")
                    for item in invalid_numbers:
                        st.warning(f"{item['created_at']} · {item['telefone']} marcado como inexistente; mensagem não enviada.")
                    for item in sent_messages:
                        st.caption(f"{item['sent_at'] or item['created_at']} · {item['canal']} · {item['telefone']}")
                        st.text_area(
                            "Texto enviado",
                            value=item["conteudo"],
                            height=130,
                            disabled=True,
                            key=f"sent_lead_message_{item['id']}",
                        )

            with st.container(border=True):
                st.markdown("#### Zona de risco")
                st.caption("Ação permanente para este lead no CRM.")
                if st.button("Excluir lead do CRM", key=f"delete_{cnpj}", use_container_width=True):
                    delete_lead(cnpj)
                    clear_caches()
                    st.session_state["crm_selected_cnpj"] = ""
                    st.success("Lead removido do CRM.")
                    st.rerun()


def page_listas():
    st.title("Minhas Listas")
    st.caption("Organize empresas em listas de prospeccao.")
    col1, col2 = st.columns([1, 2])
    with col1:
        st.subheader("Criar lista")
        with st.form("new_list_form"):
            nome = st.text_input("Nome da lista")
            ok = st.form_submit_button("Criar lista")
            if ok:
                success, msg = create_list(nome)
                (st.success if success else st.error)(msg)
                if success:
                    st.rerun()
        st.subheader("Listas existentes")
        listas = get_lists()
        if not listas:
            st.info("Nenhuma lista criada.")
        else:
            for l in listas:
                if st.button(f"{l['nome']} ({l['total']})", key=f"list_btn_{l['id']}", width="stretch"):
                    st.session_state["active_list_id"] = l["id"]

    with col2:
        listas = get_lists()
        if not listas:
            return
        ids = [l["id"] for l in listas]
        active = st.session_state.get("active_list_id") or ids[0]
        if active not in ids:
            active = ids[0]
        st.session_state["active_list_id"] = active
        current = next((l for l in listas if l["id"] == active), None)
        if not current:
            return
        st.subheader(f"Lista: {current['nome']}")
        st.caption(f"{current['total']} empresas")
        r1, r2, r3 = st.columns([2, 1, 1])
        with r1:
            novo_nome = st.text_input("Renomear lista", value=current["nome"], key=f"rename_{active}")
        with r2:
            if st.button("Salvar nome", key=f"save_rename_{active}"):
                ok, msg = rename_list(active, novo_nome)
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()
        with r3:
            if st.button("Excluir lista", key=f"del_list_{active}"):
                delete_list(active)
                st.session_state["active_list_id"] = None
                st.success("Lista excluida.")
                st.rerun()

        items = get_list_items(active, limit=2000)
        if not items:
            st.info("Lista vazia. Adicione empresas pela pagina de Pesquisa.")
        else:
            df = pd.DataFrame(items)
            df["CNPJ_fmt"] = df["cnpj"].apply(format_cnpj)
            df["Empresa"] = df.apply(lambda r: (r.get("nome_fantasia") or "").strip() or r.get("razao_social") or "", axis=1)
            show = df[["Empresa", "razao_social", "CNPJ_fmt", "cnae_principal_desc", "municipio_nome", "uf", "telefone1_full", "email", "situacao_cadastral", "lead_status", "site_status"]].rename(
                columns={"razao_social": "Razao social", "CNPJ_fmt": "CNPJ", "cnae_principal_desc": "CNAE", "municipio_nome": "Cidade", "uf": "UF", "telefone1_full": "Telefone", "email": "E-mail", "situacao_cadastral": "Situacao", "lead_status": "Status CRM", "site_status": "Site"}
            )
            st.dataframe(show, width="stretch", hide_index=True, height=420)
            opt = {f"{r['Empresa']} - {format_cnpj(r['cnpj'])}": r["cnpj"] for r in items}
            sel = st.selectbox("Selecionar empresa da lista", ["-"] + list(opt.keys()), key=f"list_item_sel_{active}")
            b1, b2, b3, b4 = st.columns(4)
            with b1:
                if st.button("Adicionar ao CRM", key=f"list_addcrm_{active}") and sel != "-":
                    ok, msg = add_lead_from_empresa(opt[sel], status="Selecionado")
                    clear_caches()
                    (st.success if ok else st.warning)(msg)
            with b2:
                if st.button("Abrir no CRM", key=f"list_opencrm_{active}") and sel != "-":
                    add_lead_from_empresa(opt[sel], status="Selecionado")
                    st.session_state["crm_selected_cnpj"] = opt[sel]
                    st.session_state["page"] = "CRM"
                    st.rerun()
            with b3:
                if st.button("Remover da lista", key=f"list_remove_{active}") and sel != "-":
                    remove_from_list(active, opt[sel])
                    st.success("Removido da lista.")
                    st.rerun()
            with b4:
                csv = show.to_csv(index=False).encode("utf-8-sig")
                st.download_button("Exportar CSV", data=csv, file_name=f"lista_{active}.csv", mime="text/csv", key=f"list_csv_{active}")


def page_importacao():
    st.title("Importacao da Receita Federal")
    st.caption("Baixe e importe os dados abertos de CNPJ. A importacao nao apaga dados do CRM.")

    stats = cached_sidebar_summary()
    c1, c2, c3 = st.columns(3)
    company_count = stats.get("empresas")
    if company_count is None:
        company_count = cached_empresa_count()
    c1.metric("Empresas na base", f"{company_count:,}".replace(",", ".") if company_count is not None else "—")
    c2.metric("Competencia atual", stats.get("competencia") or "Nao importada")
    c3.metric("Ultima importacao", (stats.get("last_import") or "-")[:19])

    st.markdown("---")
    saved_url = get_setting("receita_base_url", RECEITA_BASE)
    old_default = "https://arquivos.receitafederal.gov.br/dados/cnpj/dados_abertos_cnpj/"
    if not saved_url or saved_url.rstrip("/") == old_default.rstrip("/"):
        saved_url = RECEITA_BASE
    base_url = st.text_input("URL base da Receita Federal", value=saved_url)

    colA, colB = st.columns([1, 1])
    with colA:
        if st.button("Carregar competencias", type="primary"):
            try:
                comps = list_competencias(base_url=base_url)
                st.session_state["receita_competencias"] = comps
                st.success(f"{len(comps)} competencias encontradas.")
            except Exception as e:
                st.error(f"Erro ao listar competencias: {e}")
    with colB:
        st.caption("Selecione a competência no filtro (sem digitação).")

    comps = st.session_state.get("receita_competencias", [])
    saved_comp = (get_setting("receita_competencia") or "").strip()
    options = list(dict.fromkeys([c for c in comps if c] + ([saved_comp] if saved_comp else [])))
    if not options:
        st.warning("Carregue as competências para selecionar.")
        selected_comp = ""
    else:
        default_idx = (len(options) - 1) if options else 0
        if saved_comp and saved_comp in options:
            # prefer latest available but keep saved visible; default to latest
            default_idx = len(options) - 1
        selected_comp = st.selectbox(
            "Competência (filtro)",
            options=options,
            index=default_idx,
            help="Escolha a competência da Receita Federal. Não é necessário digitar.",
        )

    if selected_comp:
        colL, colR, colD = st.columns([1, 1, 1])
        with colL:
            if st.button("Listar arquivos da competencia"):
                try:
                    files_found = list_files_for_competencia(selected_comp, base_url=base_url)
                    st.session_state["receita_files"] = files_found
                    st.success(f"{len(files_found)} arquivos encontrados.")
                except Exception as e:
                    st.error(f"Erro ao listar arquivos: {e}")
        with colR:
            st.caption("Carga completa: importe CNAEs, Municipios, Naturezas, Motivos, Paises, Qualificacoes, Empresas, Estabelecimentos, Socios e Simples.")
        with colD:
            confirm_reset = st.checkbox("Confirmar exclusão", key="confirm_reset_import")
            if st.button("Excluir importação atual", disabled=not confirm_reset):
                try:
                    result = reset_import_competencia(selected_comp)
                    clear_caches(include_base=True)
                    st.session_state["receita_files"] = []
                    st.success(
                        f"Importação da competência {selected_comp} removida do histórico "
                        f"({result['imports_deleted']} registro(s), {result['files_deleted']} arquivo(s) marcados). "
                        "Agora você pode iniciar uma nova importação completa."
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao excluir importação: {e}")

    files = st.session_state.get("receita_files", [])
    selected_files = []
    if files:
        ordered = plan_import_order(files)
        labels = {f: f"{f}  [{detect_kind(f)}]" for f in ordered}
        selection_key = "receita_import_files_v3"
        all_labels = [labels[f] for f in ordered]
        if st.button("Selecionar todos os arquivos", key="receita_import_select_all"):
            st.session_state[selection_key] = all_labels
        selected_labels = st.multiselect(
            "Arquivos para baixar/importar",
            options=all_labels,
            default=all_labels,
            key=selection_key,
        )
        inv = {v: k for k, v in labels.items()}
        selected_files = [inv[x] for x in selected_labels if x in inv]

    st.markdown("### Executar importacao")
    st.warning("A importacao completa pode levar muito tempo e ocupar bastante disco. Os arquivos sao processados em lotes (sem carregar tudo na RAM).")
    st.caption("A importacao pode ser retomada: arquivos concluidos na mesma competencia serao pulados; um arquivo interrompido sera reprocessado.")

    cdl, cim = st.columns(2)
    with cdl:
        download_first = st.checkbox("Baixar arquivos antes de importar", value=True)
    with cim:
        only_local = st.checkbox("Usar apenas arquivos ja baixados localmente", value=False)
        if only_local:
            download_first = False

    local_files = []
    if selected_comp:
        local_dir = Path(DATA_DIR) / "receita" / selected_comp
        if local_dir.exists():
            local_files = sorted([p.name for p in local_dir.glob("*.zip")])
            if local_files:
                st.caption(f"Arquivos locais em {local_dir}: {len(local_files)}")

    missing_local = []
    if only_local:
        local_file_set = set(local_files)
        missing_local = [name for name in selected_files if name not in local_file_set]
        selected_files = [name for name in selected_files if name in local_file_set]
        if missing_local:
            st.warning(
                f"Modo local: {len(missing_local)} arquivo(s) ainda n\u00e3o foram baixados. "
                "Baixe os arquivos que faltam para executar uma carga completa."
            )
        elif not selected_files:
            st.warning("Nenhum dos arquivos selecionados est\u00e1 baixado para esta compet\u00eancia.")

    full_selection = bool(files) and set(selected_files) == set(files)
    database_path = Path(DB_PATH)
    current_db_bytes = database_path.stat().st_size if database_path.exists() else 0
    current_company_count = int(stats.get("empresas") or 0)
    bytes_per_company = max(1024, current_db_bytes / current_company_count) if current_company_count else 1300
    estimated_final_db_bytes = max(current_db_bytes, int(bytes_per_company * 70_000_000))
    estimated_growth_bytes = max(0, estimated_final_db_bytes - current_db_bytes)
    download_and_index_reserve = 20 * 1024 ** 3
    required_free_bytes = int(estimated_growth_bytes * 1.25 + download_and_index_reserve)
    free_bytes = shutil.disk_usage(DATA_DIR).free
    enough_disk_space = free_bytes >= required_free_bytes
    fmt_gb = lambda value: f"{value / (1024 ** 3):.1f} GB"

    if full_selection:
        st.caption(
            f"Carga completa: {len(selected_files)} arquivos. Espa\u00e7o livre: {fmt_gb(free_bytes)}; "
            f"banco final estimado para 70 milh\u00f5es: {fmt_gb(estimated_final_db_bytes)}; "
            f"reserva livre recomendada: {fmt_gb(required_free_bytes)}."
        )
        if not enough_disk_space:
            st.error("Espa\u00e7o livre insuficiente para a proje\u00e7\u00e3o da carga completa. Libere espa\u00e7o antes de iniciar.")
    elif files:
        st.warning(
            f"Sele\u00e7\u00e3o parcial: {len(selected_files)} de {len(files)} arquivos. "
            "Mantenha todos selecionados para importar a base completa."
        )

    start_disabled = (
        not selected_comp
        or not selected_files
        or bool(missing_local)
        or (full_selection and not enough_disk_space)
    )
    if st.button("Iniciar importacao", type="primary", disabled=start_disabled):
        progress = st.progress(0)
        status_box = st.empty()
        detail_box = st.empty()
        progress_state = {"files_finished": 0}
        files_total = max(1, len(selected_files))

        def progress_cb(msg):
            message = str(msg)
            status_box.info(message)
            if message.startswith("Arquivo concluido:") or message.startswith("Arquivo ja importado nesta competencia; pulando:"):
                progress_state["files_finished"] += 1
                progress.progress(min(99, int(100 * progress_state["files_finished"] / files_total)))

        def progress_count_cb(n):
            detail_box.caption(f"Registros processados no arquivo atual: {int(n):,}".replace(",", "."))

        try:
            status_box.info("Iniciando importacao...")
            result = run_import(
                competencia=selected_comp,
                files=selected_files,
                base_url=base_url,
                download=download_first,
                progress_cb=progress_cb,
                progress_count_cb=progress_count_cb,
                should_stop=None,
            )
            progress.progress(100)
            clear_caches(include_base=True)
            st.success(f"Importacao concluida. Status: {result.get('status')}. Empresas na base: {result.get('total_empresas', 0):,}".replace(",", "."))
            st.json(result)
        except Exception as e:
            clear_caches(include_base=True)
            st.error(f"Erro na importacao: {e}")

    st.markdown("---")
    st.subheader("Historico de importacoes")
    hist = get_import_history(limit=20)
    if hist:
        for item in hist:
            if item.get("status") == "em_andamento":
                st.warning(
                    f"A importacao #{item.get('id')} de {item.get('competencia')} ainda consta como em andamento "
                    f"desde {item.get('started_at') or 'data desconhecida'}. Ultimo registro: {item.get('mensagem') or '-'}"
                )
        hdf = pd.DataFrame(hist)
        cols = [c for c in ["id", "competencia", "status", "mensagem", "total_empresas", "started_at", "finished_at", "fonte_url"] if c in hdf.columns]
        st.dataframe(hdf[cols], width="stretch", hide_index=True)
    else:
        st.info("Nenhuma importacao registrada.")


def page_templates():
    st.title("Template de Mensagem")
    st.caption("Modelo único usado nos botões de WhatsApp do CRM.")
    template = get_default_template()
    conteudo = st.text_area(
        "Mensagem",
        value=template["conteudo"],
        height=360,
        key="single_outreach_template_content",
    )
    if st.button("Salvar mensagem", type="primary"):
        save_template(
            template.get("nome") or "Prospecção Vynox",
            conteudo.strip(),
            template_id=template.get("id"),
            is_default=True,
        )
        st.success("Mensagem salva.")
        st.rerun()

    st.markdown("### Prévia")
    sample = {
        "nome_fantasia": "Serralheria Lumertz",
        "razao_social": "Serralheria Lumertz LTDA",
        "cnae_principal_desc": "Serralheria",
        "municipio_nome": "Caxias do Sul",
        "uf": "RS",
    }
    st.code(render_message(conteudo, sample))


def page_config():
    st.title("Configuracoes")
    st.caption("Configuracoes locais do Vynox Leads.")
    st.subheader("Banco de dados")
    st.code(str(DB_PATH))
    b1, b2 = st.columns(2)
    with b1:
        if st.button("Criar backup do banco agora"):
            try:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                dest = Path(DATA_DIR) / f"backup_vynox_{ts}.db"
                backup_db(str(dest))
                with open(dest, "rb") as f:
                    st.download_button("Baixar backup", data=f.read(), file_name=dest.name, mime="application/octet-stream", key="dl_backup")
                st.success(f"Backup criado: {dest}")
            except Exception as e:
                st.error(f"Erro ao criar backup: {e}")
    with b2:
        if st.button("Limpar caches da interface"):
            clear_caches(include_base=True)
            st.success("Caches limpos.")

    st.markdown("---")
    st.subheader("Receita Federal")
    saved_url = get_setting("receita_base_url", RECEITA_BASE)
    old_default = "https://arquivos.receitafederal.gov.br/dados/cnpj/dados_abertos_cnpj/"
    if not saved_url or saved_url.rstrip("/") == old_default.rstrip("/"):
        saved_url = RECEITA_BASE
    base_url = st.text_input("URL base", value=saved_url, key="cfg_base_url")
    if st.button("Salvar configuracoes"):
        set_setting("receita_base_url", base_url.strip() or RECEITA_BASE)
        st.success("Configuracoes salvas.")

    st.markdown("---")
    st.subheader("LGPD e boas praticas")
    st.info("Use os dados apenas para prospeccao B2B legitima. Respeite solicitacoes de nao contato, mantenha o registro de opt-out ('Nao contatar') e evite mensagens em massa. O sistema nao faz disparo automatico; o envio e manual.")

    st.markdown("---")
    st.subheader("Estatisticas tecnicas")
    summary = cached_sidebar_summary()
    st.json({
        "empresas_importadas": summary.get("empresas"),
        "competencia": summary.get("competencia"),
        "ultima_importacao": summary.get("last_import"),
        "import_status": summary.get("import_status"),
        "crm": cached_lead_stats(),
    })


def main():
    initialize_database_once(schema_version="v4")
    init_state()
    with st.sidebar:
        st.markdown("## Vynox Leads")
        st.caption("Prospeccao B2B local")
        pages = ["Dashboard", "CRM", "Pesquisar empresas", "Minhas listas", "Modelos de mensagens", "Importacao da Receita", "Configuracoes"]
        current = st.session_state.get("page", "Dashboard")
        st.markdown("### Navegação")
        for page_index, page_name in enumerate(pages):
            if st.button(
                page_name,
                key=f"nav_page_{page_index}",
                type="primary" if current == page_name else "secondary",
                width="stretch",
            ) and page_name != current:
                st.session_state["page"] = page_name
                st.rerun()
        last_page = st.session_state.get("_vynox_last_page")
        page = st.session_state.get("page", "Dashboard")
        if page == "Pesquisar empresas" and last_page != page:
            st.session_state["selected_cnpjs"] = set()
            st.session_state["last_filters"] = None
            st.session_state["search_page"] = 1
            st.session_state.pop("search_cnae_niches_userchoice_v3", None)
        st.session_state["_vynox_last_page"] = page
        st.session_state["page"] = page
        st.markdown("---")
        sidebar_summary = cached_sidebar_summary()
        company_count = sidebar_summary.get("empresas")
        company_label = f"{company_count:,}".replace(",", ".") if company_count is not None else "—"
        st.caption(f"Empresas: {company_label}")
        st.caption(f"Competência: {sidebar_summary.get('competencia') or '-'}")

    page = st.session_state.get("page", "Dashboard")
    if page == "Dashboard":
        page_dashboard()
    elif page == "Pesquisar empresas":
        page_pesquisar()
    elif page == "Minhas listas":
        page_listas()
    elif page == "CRM":
        page_crm()
    elif page == "Modelos de mensagens":
        page_templates()
    elif page == "Importacao da Receita":
        page_importacao()
    elif page == "Configuracoes":
        page_config()


if __name__ == "__main__":
    main()
