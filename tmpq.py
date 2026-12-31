import sqlite3
c=sqlite3.connect('data/vynox.db', timeout=30)
cur=c.cursor()
print('cnae total:', cur.execute("SELECT COUNT(*) FROM empresas WHERE cnae_principal='2512800'").fetchone())
print('cnae sc:', cur.execute("SELECT COUNT(*) FROM empresas WHERE cnae_principal='2512800' AND uf='SC'").fetchone())
print('sample:', cur.execute("SELECT cnae_principal, uf, data_abertura, porte, simples_opcao, mei_opcao, capital_social, situacao_cadastral FROM empresas WHERE cnae_principal='2512800' LIMIT 5").fetchall())
print('distinct cnae sample:', cur.execute("SELECT DISTINCT cnae_principal FROM empresas LIMIT 5").fetchall())
