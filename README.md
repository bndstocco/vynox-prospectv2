# Vynox Leads

Sistema local de prospecção e CRM da Vynox, usando dados abertos do CNPJ (Receita Federal).

## Requisitos

- Windows
- Python 3.10+

## Instalação e execução

```bash
pip install -r requirements.txt
python -m streamlit run app.py
```

### Executar com duplo clique

O `Vynox Leads.exe`, na mesma pasta do projeto (a que contém `app.py` e `data\`), abre o sistema no navegador em `http://192.168.100.2:8501` (ou `http://localhost:8501` na própria máquina) sem precisar rodar comandos. Mantenha o exe junto de `data\` e `.streamlit\`, porque ele usa o banco local `data\vynox.db`. Não é necessário ter Python instalado para usar o exe.

- Cada abertura extrai os arquivos temporários e pode demorar alguns segundos.
- Se o Windows mostrar o aviso do SmartScreen, escolha "Mais informações" e "Executar assim que possível".
- Se o navegador não abrir, acesse `http://192.168.100.2:8501`.
- Se já houver uma instância em execução, um novo lance apenas abre o navegador nela.
- Para regerar o exe após alterar o código: `.\build\build_exe.ps1`.

## Importação da Receita Federal

1. Abra **Importação da Receita** e escolha a competência.
2. Liste os arquivos e mantenha os conjuntos que deseja importar selecionados.
3. Clique em **Iniciar importação**.

A carga completa inclui CNAEs, municípios, naturezas jurídicas, motivos, países, qualificações, empresas, estabelecimentos, sócios e Simples Nacional. Os CSVs são lidos em streaming e gravados em lotes de até 20 mil linhas; os índices de pesquisa são reconstruídos ao fim da carga para reduzir o custo de milhões de inserções. A importação pode levar horas e exige espaço livre para os ZIPs e para o banco SQLite. Os dados do CRM são preservados.

Uma interrupção normal ou erro tenta reconstruir os índices antes de encerrar. Arquivos ZIP locais válidos são reutilizados em novas tentativas.

## Pesquisa e CRM

Os nichos CNAE são carregados do catálogo local e começam sem seleção; escolha um ou mais para restringir a pesquisa por atividade. A pesquisa usa os códigos do CNAE para aproveitar os índices da base grande. No CRM, o filtro **Contato** separa leads ainda não contatados dos já contatados. A navegação lateral usa botões para abrir cada área.

No CRM, cada lead tem status editável (incluindo Interessado/demo, Negociação e Cliente fechado). O Kanban permite arrastar os cards entre colunas para mudar o status.

## WhatsApp

Na aba **Leads** do CRM, cada cartão mostra o nome da empresa e oferece **WhatsApp Desktop** e **WhatsApp Web**, com a mensagem personalizada pelo modelo escolhido. Depois de enviar manualmente no WhatsApp, confirme o envio no CRM; o texto completo fica salvo em **Mensagens enviadas** no detalhe do lead. O modelo **Abordagem Prospect V1** é o padrão dos botões rápidos.

## Backup

Use **Configurações → Criar backup** para gerar uma cópia consistente do SQLite, incluindo alterações ainda presentes no WAL.

## Observações

- Telefones da Receita não garantem que o número use WhatsApp; a confirmação continua manual.
- A ausência de site na Receita não significa que a empresa não tenha site; use **Não verificado** até conferir.
- Respeite pedidos de não contato e as regras do WhatsApp. O sistema não faz disparo automático ou em massa.
