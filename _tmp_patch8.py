from pathlib import Path
p = Path('app.py')
s = p.read_text(encoding='utf-8')
s = s.replace("""        st.caption(f"No CRM: {contact_counts['total']} leads · {contact_counts['contatados']} já contatados · {contact_counts['nao_contatados']} não contatados")
                rows_per_page = 25""",
"""        st.caption(f"No CRM: {contact_counts['total']} leads · {contact_counts['contatados']} já contatados · {contact_counts['nao_contatados']} não contatados")
        rows_per_page = 25""")
# fallback for mojibake
s = s.replace("        st.caption(f\"No CRM: {contact_counts['total']} leads Â· {contact_counts['contatados']} jÃ¡ contatados Â· {contact_counts['nao_contatados']} nÃ£o contatados\")\n                rows_per_page = 25",
"        st.caption(f\"No CRM: {contact_counts['total']} leads · {contact_counts['contatados']} já contatados · {contact_counts['nao_contatados']} não contatados\")\n        rows_per_page = 25")
p.write_text(s, encoding='utf-8')
print('ok')
