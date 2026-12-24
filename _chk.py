import sqlite3, os
db='data/vynox.db'
print('exists', os.path.exists(db), os.path.getsize(db) if os.path.exists(db) else 0)
conn=sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=10)
cur=conn.cursor()
for t in ['empresas','stg_empresas','cnaes','municipios','naturezas','motivos','leads','listas','importacoes']:
    try:
        c=cur.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]
        print(t,c)
    except Exception as e:
        print(t,'ERR',e)
conn.close()
