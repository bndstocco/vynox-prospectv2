from database import get_connection
conn=get_connection()
conn.execute("UPDATE message_templates SET conteudo=REPLACE(conteudo,'{nicho em poucas palavras}','{Nicho em poucas palavras}')")
conn.commit()
print("rows", conn.total_changes)
conn.close()
