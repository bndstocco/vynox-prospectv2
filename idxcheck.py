import sqlite3
c=sqlite3.connect("data/vynox.db", timeout=30)
cur=c.cursor()
for name in ['idx_empresas_cnae','idx_empresas_cnae_uf','idx_empresas_uf_mun','idx_empresas_cnpj_basico']:
    row=cur.execute("SELECT sql FROM sqlite_master WHERE name=?",(name,)).fetchone()
    print(name, "->", row[0] if row else None)
