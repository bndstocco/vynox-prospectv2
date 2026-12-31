from pathlib import Path
html = r"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    :root {
      --bg: #0f1117;
      --panel: #151923;
      --panel2: #1a2030;
      --line: #2a3142;
      --text: #eef2f7;
      --muted: #9aa6b7;
      --accent: #7c5cfc;
      --ok: #2fb67a;
      --warn: #f0b45c;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: transparent;
      color: var(--text);
      font: 14px/1.4 Inter, system-ui, -apple-system, Segoe UI, sans-serif;
    }
    .wrap { padding: 4px 2px 10px; }
    .toolbar {
      display: flex; gap: 12px; align-items: center; justify-content: space-between;
      margin-bottom: 14px; flex-wrap: wrap;
    }
    .title { font-size: 18px; font-weight: 700; letter-spacing: .2px; }
    .sub { color: var(--muted); font-size: 12px; margin-top: 2px; }
    .stats { display: flex; gap: 8px; flex-wrap: wrap; }
    .pill {
      background: #141a27; border: 1px solid var(--line); color: #dce5f2;
      padding: 6px 10px; border-radius: 999px; font-size: 12px;
    }
    .board {
      display: grid;
      grid-template-columns: repeat(4, minmax(260px, 1fr));
      gap: 14px;
      align-items: stretch;
    }
    @media (max-width: 1200px) { .board { grid-template-columns: repeat(2, minmax(260px, 1fr)); } }
    @media (max-width: 760px) { .board { grid-template-columns: 1fr; } }
    .col {
      background: linear-gradient(180deg, #171c28 0%, #131824 100%);
      border: 1px solid var(--line);
      border-radius: 16px;
      min-height: 420px;
      display: flex; flex-direction: column;
      overflow: hidden;
      box-shadow: 0 8px 24px rgba(0,0,0,.18);
    }
    .col.drag-over { outline: 2px solid rgba(124,92,252,.55); outline-offset: -2px; background: #171f31; }
    .col-head {
      padding: 14px 14px 12px;
      border-bottom: 1px solid var(--line);
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      position: sticky; top: 0; background: rgba(23,28,40,.96); backdrop-filter: blur(4px);
    }
    .col-name { display:flex; align-items:center; gap:10px; font-weight: 700; font-size: 14px; }
    .dot { width:10px; height:10px; border-radius:999px; flex: 0 0 auto; }
    .count {
      min-width: 28px; padding: 3px 8px; border-radius: 999px; text-align:center;
      background: #0f1420; border:1px solid #30384a; color:#dbe4f3; font-size: 12px; font-weight: 700;
    }
    .col-body { padding: 12px; display: flex; flex-direction: column; gap: 10px; min-height: 120px; }
    .empty {
      border: 1px dashed #334055; color: #8090a8; border-radius: 12px; padding: 18px 12px;
      text-align: center; font-size: 12px; background: rgba(255,255,255,.01);
    }
    .card {
      background: linear-gradient(180deg, #1d2433 0%, #182032 100%);
      border: 1px solid #313a4f;
      border-radius: 14px;
      padding: 12px;
      cursor: grab;
      transition: transform .12s ease, border-color .12s ease, box-shadow .12s ease;
    }
    .card:hover { transform: translateY(-1px); border-color: #4a5875; box-shadow: 0 8px 20px rgba(0,0,0,.22); }
    .card.dragging { opacity: .45; cursor: grabbing; }
    .card-top { display:flex; align-items:flex-start; justify-content:space-between; gap:10px; margin-bottom: 8px; }
    .name { font-weight: 700; font-size: 13px; color: #f3f6fb; line-height: 1.35; word-break: break-word; }
    .badge {
      font-size: 10px; font-weight: 700; padding: 4px 8px; border-radius: 999px;
      border: 1px solid transparent; white-space: nowrap;
    }
    .meta { color: var(--muted); font-size: 11px; line-height: 1.45; margin-bottom: 8px; }
    .meta strong { color:#cfd8e6; font-weight:600; }
    .foot { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-top: 10px; }
    .cnpj { color:#9fb0c9; font-size: 10px; letter-spacing: .2px; word-break: break-all; }
    .open-btn {
      border: 1px solid #3a4560; background: #111827; color: #e8eef8; font-size: 11px; font-weight: 600;
      padding: 6px 9px; border-radius: 9px; cursor: pointer;
    }
    .open-btn:hover { border-color: #7c5cfc; color: #fff; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="toolbar">
      <div>
        <div class="title">Pipeline de Leads</div>
        <div class="sub">Arraste os cards para mudar o status. Clique em "Abrir" para ver o detalhe.</div>
      </div>
      <div class="stats" id="stats"></div>
    </div>
    <div class="board" id="board"></div>
  </div>
  <script>
    const DATA = __DATA__;
    const board = document.getElementById('board');
    const stats = document.getElementById('stats');

    function post(payload) {
      window.parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setComponentValue', value: payload }, '*');
    }
    function setHeight() {
      const h = document.body.scrollHeight + 20;
      window.parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:setFrameHeight', height: h }, '*');
    }

    function badgeStyle(status) {
      const map = {
        'Selecionado': ['#2a2745','#cfc7ff','#6f63d8'],
        'Contatado': ['#1f3b34','#c9f3df','#2f8f67'],
        'Respondeu': ['#3e341f','#ffe7b8','#b8892f'],
        'Interessado': ['#43283f','#ffd3ea','#b85c93'],
        'Negociação': ['#43301f','#ffd9b8','#c7772f'],
        'Cliente fechado': ['#1f3a2f','#c8f2dc','#2a9a67'],
        'Perdido': ['#44272a','#ffd0d4','#c45b67'],
        'Não contatar': ['#2f343d','#d8dde6','#7b8698']
      };
      const c = map[status] || ['#2a2f3a','#dce3ef','#5e6b82'];
      return `background:${c[0]};color:${c[1]};border-color:${c[2]}44;`;
    }

    function renderStats() {
      const total = DATA.columns.reduce((a,c)=>a+c.cards.length,0);
      const contacted = DATA.columns.filter(c => ['Contatado','Respondeu','Interessado','Negociação','Cliente fechado'].includes(c.id)).reduce((a,c)=>a+c.cards.length,0);
      stats.innerHTML = `<span class="pill">${total} leads no kanban</span><span class="pill">${contacted} já contatados/avançados</span>`;
    }

    function render() {
      board.innerHTML = '';
      DATA.columns.forEach(col => {
        const colEl = document.createElement('div');
        colEl.className = 'col';
        colEl.dataset.col = col.id;
        colEl.innerHTML = `
          <div class="col-head">
            <div class="col-name"><span class="dot" style="background:${col.color}"></span><span>${col.title}</span></div>
            <div class="count">${col.cards.length}</div>
          </div>
          <div class="col-body"></div>
        `;
        const body = colEl.querySelector('.col-body');
        if (!col.cards.length) {
          const empty = document.createElement('div');
          empty.className = 'empty';
          empty.textContent = 'Nenhum lead aqui';
          body.appendChild(empty);
        }
        col.cards.forEach(card => {
          const el = document.createElement('div');
          el.className = 'card';
          el.draggable = true;
          el.dataset.id = card.id;
          el.dataset.status = col.id;
          el.innerHTML = `
            <div class="card-top">
              <div class="name">${escapeHtml(card.title || '')}</div>
              <span class="badge" style="${badgeStyle(col.id)}">${escapeHtml(col.id)}</span>
            </div>
            <div class="meta"><strong>${escapeHtml(card.city || '-')}</strong>${card.segment ? ' · ' + escapeHtml(card.segment) : ''}</div>
            <div class="foot">
              <div class="cnpj">${escapeHtml(card.cnpj_fmt || card.id || '')}</div>
              <button class="open-btn" data-open="${escapeHtml(card.id)}">Abrir</button>
            </div>
          `;
          el.addEventListener('dragstart', e => {
            e.dataTransfer.setData('text/plain', card.id);
            el.classList.add('dragging');
          });
          el.addEventListener('dragend', () => el.classList.remove('dragging'));
          el.querySelector('[data-open]').addEventListener('click', (e) => {
            e.stopPropagation();
            post({ type: 'open', cnpj: card.id });
          });
          body.appendChild(el);
        });

        colEl.addEventListener('dragover', e => { e.preventDefault(); colEl.classList.add('drag-over'); });
        colEl.addEventListener('dragleave', () => colEl.classList.remove('drag-over'));
        colEl.addEventListener('drop', e => {
          e.preventDefault();
          colEl.classList.remove('drag-over');
          const cardId = e.dataTransfer.getData('text/plain');
          if (!cardId) return;
          const fromCol = DATA.columns.find(c => c.cards.some(x => x.id === cardId));
          const toCol = DATA.columns.find(c => c.id === col.id);
          if (!fromCol || !toCol || fromCol.id === toCol.id) return;
          const idx = fromCol.cards.findIndex(x => x.id === cardId);
          const [card] = fromCol.cards.splice(idx, 1);
          toCol.cards.push(card);
          renderStats();
          render();
          post({ type: 'move', cnpj: cardId, from: fromCol.id, to: toCol.id, board: DATA });
          setHeight();
        });

        board.appendChild(colEl);
      });
      setHeight();
    }

    function escapeHtml(s) {
      return String(s).replace(/[&<>\"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[m]));
    }

    window.addEventListener('load', () => {
      window.parent.postMessage({ isStreamlitMessage: true, type: 'streamlit:componentReady', apiVersion: 1 }, '*');
      renderStats();
      render();
      setHeight();
      setTimeout(setHeight, 100);
      setTimeout(setHeight, 400);
    });
    window.addEventListener('resize', setHeight);
  </script>
</body>
</html>"""
Path('components/kanban/index.html').write_text(html, encoding='utf-8')
print('ok')
