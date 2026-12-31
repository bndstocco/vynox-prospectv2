from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')
start = '        if not leads:\n            st.info("Nenhum lead encontrado.")\n        else:\n            pending_cnpjs = {item["lead_cnpj"] for item in pending_messages}\n            st.subheader("Contato r'
end = '\n\n    with tab_kanban:'
a = s.find(start); b = s.find(end, a)
if a == -1 or b == -1:
    raise SystemExit('not found')
new = r"""        if not leads:
            st.info("Nenhum lead encontrado.")
        else:
            pending_cnpjs = {item["lead_cnpj"] for item in pending_messages}
            st.subheader("Contato rápido")
            st.caption("Abra o WhatsApp e atualize o status do lead no próprio card.")
            for lead in leads:
                cnpj = lead["cnpj"]
                name = empresa_display_name(lead)
                phone = _lead_whatsapp_phone(lead)
                has_pending = cnpj in pending_cnpjs
                number_invalid = is_lead_phone_marked_invalid(cnpj, phone)
                can_open = bool(phone) and lead.get("status") != "Não contatar" and not has_pending and not number_invalid
                empresa_ctx = dict(lead)
                empresa_ctx["segmento"] = lead.get("cnae_principal_desc") or "seu segmento"
                personalized_message = render_message(quick_template_text, empresa_ctx, telefone=phone)
                current_status = lead.get("status") if lead.get("status") in LEAD_STATUSES else "Selecionado"
                status_options = [s for s in LEAD_STATUSES if s != "Novo"]
                status_idx = status_options.index(current_status) if current_status in status_options else 0
                location = " / ".join(x for x in (lead.get("municipio_nome"), lead.get("uf")) if x) or "-"
                segment = (lead.get("cnae_principal_desc") or "Segmento não informado")
                with st.container(border=True):
                    st.markdown(f"<div style='font-size:1.05rem;font-weight:700;color:#f3f5f8;margin-bottom:2px;'>{name}</div>", unsafe_allow_html=True)
                    st.markdown(f"<div style='color:#9aa6b5;font-size:0.82rem;margin-bottom:10px;'>{format_cnpj(cnpj)} · {segment} · {location}</div>", unsafe_allow_html=True)
                    info_col, action_col = st.columns([2.4, 2.6], vertical_alignment="top")
                    with info_col:
                        st.markdown(f"<div style='color:#d7dde7;font-size:0.9rem;margin-top:2px;'><strong>WhatsApp:</strong> {phone or 'telefone não cadastrado'}</div>", unsafe_allow_html=True)
                        st.markdown(f"<div style='margin-top:8px;'><span style='display:inline-block;background:#1f2635;border:1px solid #364055;color:#dce5f2;padding:5px 10px;border-radius:999px;font-size:12px;font-weight:700;'>{current_status}</span></div>", unsafe_allow_html=True)
                        if has_pending:
                            st.info("Mensagem aberta; aguardando confirmação de envio acima.")
                        elif number_invalid:
                            st.warning("Número marcado como inexistente no WhatsApp.")
                    with action_col:
                        b1, b2 = st.columns(2)
                        with b1:
                            if st.button("WhatsApp Desktop", key=f"crm_row_desktop_{cnpj}", disabled=not can_open, use_container_width=True):
                                _open_whatsapp_for_lead(lead, phone, personalized_message, mode="desktop")
                        with b2:
                            if st.button("WhatsApp Web", key=f"crm_row_web_{cnpj}", disabled=not can_open, use_container_width=True):
                                _open_whatsapp_for_lead(lead, phone, personalized_message, mode="web")
                        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
                        s1, s2 = st.columns([2.4, 1], vertical_alignment="bottom")
                        with s1:
                            novo_status = st.selectbox("Status do lead", status_options, index=status_idx, key=f"crm_row_status_{cnpj}")
                        with s2:
                            if st.button("Salvar", key=f"crm_row_save_status_{cnpj}", use_container_width=True):
                                update_lead_status(cnpj, novo_status)
                                clear_caches()
                                st.rerun()"""
p.write_text(s[:a] + new + s[b:], encoding='utf-8')
print('ok')
