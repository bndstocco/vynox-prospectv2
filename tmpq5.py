import sqlite3
c=sqlite3.connect('data/vynox.db', timeout=30)
cur=c.cursor()
print('first_contact:', cur.execute("SELECT data_primeiro_contato FROM leads WHERE data_primeiro_contato IS NOT NULL AND TRIM(data_primeiro_contato)!='' LIMIT 5").fetchall())
print('wa_sent:', cur.execute("SELECT created_at FROM interacoes WHERE tipo='whatsapp_enviado' LIMIT 5").fetchall())
