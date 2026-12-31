from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')
old = """                    sc1, sc2 = st.columns([3, 1])
                    with sc1:
                        current_status = lead.get(\"status\") if lead.get(\"status\") in LEAD_STATUSES else \"Novo\"
                        novo_status = st.selectbox(\"Status\", LEAD_STATUSES, index=LEAD_STATUSES.index(current_status), key=f\"crm_row_status_{cnpj}\")
                    with sc2:
                        if st.button(\"Salvar status\", key=f\"crm_row_save_status_{cnpj}\", width=\"stretch\"):
                            update_lead_status(cnpj, novo_status)
                            clear_caches()
                            st.success(\"Status atualizado.\")
                            st.rerun()"""
new = """                    sc1, sc2 = st.columns([3, 1])
                    with sc1:
                        current_status = lead.get("status") if lead.get("status") in LEAD_STATUSES else "Selecionado"
                        novo_status = st.selectbox("Status do lead", [s for s in LEAD_STATUSES if s != "Novo"], index=max(0, ([s for s in LEAD_STATUSES if s != "Novo"].index(current_status) if current_status in [s for s in LEAD_STATUSES if s != "Novo"] else 0)), key=f"crm_row_status_{cnpj}", label_visibility="collapsed")
                    with sc2:
                        if st.button("Salvar status", key=f"crm_row_save_status_{cnpj}", width="stretch"):
                            update_lead_status(cnpj, novo_status)
                            clear_caches()
                            st.rerun()"""
if old not in s:
    print('NOT FOUND'); raise SystemExit(1)
p.write_text(s.replace(old, new), encoding='utf-8')
print('ok')
