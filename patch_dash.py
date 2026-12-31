p='app.py'
s=open(p,encoding='utf-8').read()
old = "    c[3].metric(\"Nao contatar\", f\"{lead_stats.get('nao_contatar', 0):,}\".replace(\",\", \".\"))\n\n    st.markdown(\"---\")\n"
new = ("    c[3].metric(\"Nao contatar\", f\"{lead_stats.get('nao_contatar', 0):,}\".replace(\",\", \".\"))\n\n"
       "    st.subheader(\"Contatos realizados\")\n"
       "    conn = get_connection()\n"
       "    today = conn.execute(\"SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado' AND date(created_at)=date('now','localtime')\").fetchone()[0]\n"
       "    week = conn.execute(\"SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado' AND date(created_at)>=date('now','localtime','-6 days')\").fetchone()[0]\n"
       "    month = conn.execute(\"SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado' AND strftime('%Y-%m', created_at)=strftime('%Y-%m','now','localtime')\").fetchone()[0]\n"
       "    total = conn.execute(\"SELECT COUNT(*) FROM interacoes WHERE tipo='whatsapp_enviado'\").fetchone()[0]\n"
       "    conn.close()\n"
       "    c = st.columns(4)\n"
       "    c[0].metric(\"Hoje\", f\"{today:,}\".replace(\",\", \".\"))\n"
       "    c[1].metric(\"Semana\", f\"{week:,}\".replace(\",\", \".\"))\n"
       "    c[2].metric(\"Mes\", f\"{month:,}\".replace(\",\", \".\"))\n"
       "    c[3].metric(\"Total\", f\"{total:,}\".replace(\",\", \".\"))\n\n"
       "    st.markdown(\"---\")\n")
assert old in s, "old not found"
s=s.replace(old,new,1)
open(p,'w',encoding='utf-8').write(s)
print('done')
