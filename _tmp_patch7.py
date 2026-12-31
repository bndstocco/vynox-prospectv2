from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')

old = """        if not leads:
            st.info("Nenhum lead encontrado.")
        else:
            pending_cnpjs = {item["lead_cnpj"] for item in pending_messages}
            st.subheader("Contato rÃ¡pido")
            for lead in leads:
                cnpj = lead["cnpj"]
                name = empresa_display_name(lead)
                phone = _lead_whatsapp_phone(lead)
                has_pending = cnpj in pending_cnpjs
                number_invalid = is_lead_phone_marked_invalid(cnpj, phone)
                can_open = bool(phone) and lead.get("status") != "N\\u00e3o contatar" and not has_pending and not number_invalid
                empresa_ctx = dict(lead)
                empresa_ctx["segmento"] = lead.get("cnae_principal_desc") or "seu segmento"
                personalized_message = render_message(quick_template_text, empresa_ctx, telefone=phone)
                with st.container(border=True):
                    lead_info, desktop_col, web_col = st.columns([5, 1.5, 1.5])
                    with lead_info:
                        st.markdown(f"**{name}**")
                        details = [format_cnpj(cnpj), lead.get("status") or "Novo"]
                        if lead.get("cnae_principal_desc"):
                            details.append(lead["cnae_principal_desc"])
                        if lead.get("municipio_nome") or lead.get("uf"):
                            details.append(" / ".join(x for x in (lead.get("municipio_nome"), lead.get("uf")) if x))
                        st.caption(" Â· ".join(details))
                        st.caption(f"WhatsApp: {phone or 'telefone nÃ£o cadastrado'}")
                        if has_pending:
                            st.info("Mensagem aberta; aguardando confirma\\u00e7\\u00e3o de envio acima.")
                        elif number_invalid:
                            st.warning("N\\u00famero marcado como inexistente no WhatsApp.")
                    with desktop_col:
                        if st.button("WhatsApp Desktop", key=f"crm_row_desktop_{cnpj}", disabled=not can_open, width="stretch"):
                            _open_whatsapp_for_lead(lead, phone, personalized_message, mode="desktop")
                    with web_col:
                        if st.button("WhatsApp Web", key=f"crm_row_web_{cnpj}", disabled=not can_open, width="stretch"):
                            _open_whatsapp_for_lead(lead, phone, personalized_message, mode="web")

                    sc1, sc2 = st.columns([3, 1])
                    with sc1:
                        current_status = lead.get("status") if lead.get("status") in LEAD_STATUSES else "Selecionado"
                        novo_status = st.selectbox("Status do lead", [s for s in LEAD_STATUSES if s != "Novo"], index=max(0, ([s for s in LEAD_STATUSES if s != "Novo"].index(current_status) if current_status in [s for s in LEAD_STATUSES if s != "Novo"] else 0)), key=f"crm_row_status_{cnpj}", label_visibility="collapsed")
                    with sc2:
                        if st.button("Salvar status", key=f"crm_row_save_status_{cnpj}", width="stretch"):
                            update_lead_status(cnpj, novo_status)
                            clear_caches()
                            st.rerun()"""
if old not in s:
    print('NOT FOUND')
    raise SystemExit(1)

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
                can_open = bool(phone) and lead.get("status") != "N\u00e3o contatar" and not has_pending and not number_invalid
                empresa_ctx = dict(lead)
                empresa_ctx["segmento"] = lead.get("cnae_principal_desc") or "seu segmento"
                personalized_message = render_message(quick_template_text, empresa_ctx, telefone=phone)
                current_status = lead.get("status") if lead.get("status") in LEAD_STATUSES else "Selecionado"
                status_options = [s for s in LEAD_STATUSES if s != "Novo"]
                status_idx = status_options.index(current_status) if current_status in status_options else 0
                location = " / ".join(x for x in (lead.get("municipio_nome"), lead.get("uf")) if x) or "-"
                segment = (lead.get("cnae_principal_desc") or "Segmento não informado")
                with st.container(border=True):
                    top_a, top_b = st.columns([5, 1.2], vertical_alignment="center")
                    with top_a:
                        st.markdown(f"### {name}")
                        st.caption(f"{format_cnpj(cnpj)} · {segment} · {location}")
                    with top_b:
                        st.markdown(
                            f"<div style='text-align:right;'><span style='display:inline-block;background:#1f2635;border:1px solid #364055;color:#dce5f2;padding:6px 10px;border-radius:999px;font-size:12px;font-weight:700;'>{current_status}</span></div>",
                            unsafe_allow_html=True,
                        )

                    info_col, action_col = st.columns([3.2, 2.2], vertical_alignment="top")
                    with info_col:
                        st.markdown(f"**WhatsApp:** {phone or 'telefone não cadastrado'}")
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
                        s1, s2 = st.columns([2.2, 1])
                        with s1:
                            novo_status = st.selectbox("Status do lead", status_options, index=status_idx, key=f"crm_row_status_{cnpj}", label_visibility="collapsed")
                        with s2:
                            if st.button("Salvar", key=f"crm_row_save_status_{cnpj}", use_container_width=True):
                                update_lead_status(cnpj, novo_status)
                                clear_caches()
                                st.rerun()"""
p.write_text(s.replace(old, new), encoding='utf-8')
print('ok')
