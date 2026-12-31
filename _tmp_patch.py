from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')

old_start = "    with tab_tabela:\n        f1, f2, f3, f4 = st.columns(4)"
old_end = "        rows_per_page = 25"
a = s.find(old_start)
b = s.find(old_end, a)
if a == -1 or b == -1:
    raise SystemExit('not found')
new = r"""    with tab_tabela:
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            status_options = ["Todos", "Selecionado", "Contatado", "Respondeu", "Interessado", "Negociação", "Cliente fechado", "Perdido", "Não contatar"]
            status_f = st.selectbox("Status", status_options, index=0, key="crm_status_filter")
        with f2:
            q = st.text_input("Buscar (nome/CNPJ)")
        with f3:
            uf = st.selectbox("UF", ["Todos"] + cached_ufs(), key="crm_uf")
        with f4:
            cnae = st.text_input("CNAE/segmento")
        f5, f6, f7 = st.columns(3)
        with f5:
            municipio = st.text_input("Cidade")
        with f6:
            site_status = st.selectbox("Site", ["Todos", "Nao verificado", "Possui site", "Nao possui site"], key="crm_site")
        with f7:
            somente_whatsapp = st.checkbox("Somente WhatsApp confirmado", key="crm_wa")

        filters = {"status": status_f, "q": q, "uf": uf, "municipio": municipio, "cnae": cnae, "site_status": site_status, "somente_whatsapp": somente_whatsapp, "contato": "Todos"}
        contact_counts = count_leads_by_contact()
        st.caption(f"No CRM: {contact_counts['total']} leads · {contact_counts['contatados']} já contatados · {contact_counts['nao_contatados']} não contatados")
        """
s = s[:a] + new + s[b:]
p.write_text(s, encoding='utf-8')
print('ok')
