content = """Olá! Tudo bem?

Sou Bernardo, da Vynox.

Gostaria de apresentar nosso projeto de Presença Digital Completa para empresas de {Nicho em poucas palavras}.

Nosso objetivo é aumentar sua visibilidade no Google, transmitir mais credibilidade e transformar pesquisas na internet em novos clientes e pedidos de orçamento pelo WhatsApp.

O projeto inclui:

🌐 Site profissional exclusivo e otimizado para o Google
📍 Cadastro e otimização no Google Maps
📱 Instagram profissional com identidade visual e 18 artes personalizadas
💬 WhatsApp Business configurado e integrado ao site
📊 Análise de desempenho e suporte após a entrega  

Tudo isso por R$ 750,00 em pagamento único.

Antes de qualquer contratação, gostaria de preparar uma demonstração gratuita e personalizada de como ficaria o site de vocês, sem compromisso.

Conheça nosso trabalho: https://vynox.net.br/

Posso preparar uma prévia gratuita para vocês?"""
from database import get_connection, now_iso
conn = get_connection()
conn.execute("INSERT INTO message_templates (nome, conteudo, is_default, created_at, updated_at) VALUES (?,?,?,?,?)",
 ("Prospecção Vynox V2", content, 0, now_iso(), now_iso()))
conn.commit()
conn.close()
print("ok")
