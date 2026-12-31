import sqlite3
c=sqlite3.connect('data/vynox.db', timeout=30)
cur=c.cursor()
q = """SELECT COUNT(*) FROM empresas e WHERE cnae_principal='2512800' AND uf='SC'
AND situacao_cadastral='Ativa'
AND (porte IN ('Micro empresa','Empresa de pequeno porte'))
AND simples_opcao='S'
AND (mei_opcao IS NULL OR mei_opcao != 'S')
AND capital_social <= 100000
AND data_abertura >= '2026-01-01' AND data_abertura <= '2026-12-30'"""
print('filtered:', cur.execute(q).fetchone())
print('sc active 2026:', cur.execute("SELECT COUNT(*) FROM empresas WHERE cnae_principal='2512800' AND uf='SC' AND data_abertura >= '2026-01-01'").fetchone())
print('max data_abertura:', cur.execute("SELECT MAX(data_abertura) FROM empresas WHERE cnae_principal='2512800' AND uf='SC'").fetchone())
