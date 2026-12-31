import sqlite3
c=sqlite3.connect('data/vynox.db', timeout=30)
cur=c.cursor()
print(cur.execute("SELECT codigo, descricao FROM cnaes WHERE codigo='2512800'").fetchall())
