from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')

old_start = "    with tab_kanban:\n        all_leads = list_leads({}, limit=2000)"
old_end = "\n    with tab_detalhe:"
a = s.find(old_start)
b = s.find(old_end, a)
if a == -1 or b == -1:
    raise SystemExit('not found')

new = r"""    with tab_kanban:
        all_leads = list_leads({}, limit=2000)
        st.caption("Arraste mentalmente não: use o seletor de status no card para mover. Tudo visível, sem scroll lateral.")
        status_options = [s for s in LEAD_STATUSES if s != "Novo"]
        groups = [
            ("Selecionado", "#6f63d8"),
            ("Contatado", "#2f8f67"),
            ("Respondeu", "#b8892f"),
            ("Interessado", "#b85c93"),
            ("Negociação", "#c7772f"),
            ("Cliente fechado", "#2a9a67"),
            ("Perdido", "#c45b67"),
            ("Não contatar", "#7b8698"),
        ]
        for row in [groups[:4], groups[4:]]:
            cols = st.columns(4)
            for col, (status, color) in zip(cols, row):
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
"""
s = s[:a] + new + s[b:]
p.write_text(s, encoding='utf-8')
print('ok')
