// Pinboard: scenes as pinned cards, connected by a red thread that traces the story tree.
const Pinboard = (function () {
  const COL_W = 250, ROW_H = 250, CARD_W = 190;
  function tilt(id) { let h = 0; for (const c of id) h = (h * 31 + c.charCodeAt(0)) | 0; return ((h % 5) - 2) * 0.6; }
  function positions(layout) {
    const pos = {};
    const maxRows = Math.max(1, ...Object.values(layout.positions).map(p => p.rows));
    for (const [id, p] of Object.entries(layout.positions)) {
      const offset = (maxRows - p.rows) * ROW_H / 2;
      pos[id] = { x: 20 + p.col * COL_W, y: 20 + offset + p.row * ROW_H };
    }
    return { pos, width: 40 + (layout.columns) * COL_W, height: 40 + maxRows * ROW_H };
  }
  function render(board, opts) {
    const { plan, layout, assets = {}, strings, order = [], animate = true } = opts;
    board.innerHTML = '';
    const { pos, width, height } = positions(layout);
    board.style.width = width + 'px'; board.style.height = height + 'px';
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'threads'); svg.setAttribute('width', width); svg.setAttribute('height', height);
    board.append(svg);
    const idx = Object.fromEntries(order.map((id, i) => [id, i]));
    const cards = {};
    for (const n of plan.nodes) {
      const p = pos[n.id]; if (!p) continue;
      const a = assets[n.id];
      const endingCls = n.ending ? ' ending-' + n.ending.tag.replace('lesson_', '') : '';
      const card = el('div', { class: 'pin-card ' + n.type + endingCls, 'data-node': n.id, tabindex: 0,
        style: { left: p.x + 'px', top: p.y + 'px', '--tilt': tilt(n.id) + 'deg', animationDelay: animate ? ((idx[n.id] ?? 0) * 110) + 'ms' : '0ms' } });
      if (n.image_action) {
        card.append(a && a.url ? el('img', { class: 'thumb', src: a.url + '?v=' + encodeURIComponent(a.file), alt: '' }) : el('div', { class: 'thumb loading' }));
      }
      card.append(el('div', { class: 't', text: n.title }),
        el('div', { class: 'meta' }, el('span', { class: 'badge ' + ({ choice: 'sky', open_prompt: 'butter', ending: 'mint', narration: '' }[n.type] || ''), text: strings.board.type[n.type] }),
          n.ending ? el('span', { class: 'small muted', text: strings.board.tag[n.ending.tag] }) : null),
        el('div', { class: 'changed-note' }), el('div', { class: 'fb-mark', text: '✎' }));
      card.addEventListener('click', () => opts.onSelect && opts.onSelect(n.id));
      card.addEventListener('keydown', e => { if (e.key === 'Enter') opts.onSelect && opts.onSelect(n.id); });
      board.append(card);
      cards[n.id] = card;
    }
    const paths = [];
    for (const e of layout.edges) {
      const a = pos[e.from], b = pos[e.to]; if (!a || !b) continue;
      const x1 = a.x + CARD_W, y1 = a.y + 40, x2 = b.x, y2 = b.y + 40;
      const dx = Math.max(40, (x2 - x1) / 2);
      const path = document.createElementNS(ns, 'path');
      path.setAttribute('d', `M${x1},${y1} C${x1 + dx},${y1 + 18} ${x2 - dx},${y2 + 18} ${x2},${y2}`);
      path.style.animationDelay = animate ? (((idx[e.to] ?? 0) * 110) + 150) + 'ms' : '0ms';
      if (!animate) path.style.strokeDashoffset = 0;
      path.dataset.from = e.from; path.dataset.to = e.to;
      if (e.label) { const t = document.createElementNS(ns, 'title'); t.textContent = e.label; path.append(t); }
      svg.append(path);
      paths.push(path);
    }
    return { cards, paths };
  }
  function updateImages(cards, plan, assets) {
    for (const n of plan.nodes) {
      const card = cards[n.id], a = assets[n.id];
      if (!card || !n.image_action || !a || !a.url) continue;
      const cur = card.querySelector('.thumb');
      const src = a.url + '?v=' + encodeURIComponent(a.file);
      if (cur && cur.tagName === 'IMG' && cur.getAttribute('src') === src) continue;
      const img = el('img', { class: 'thumb', src, alt: '' });
      img.style.animation = 'fadein .5s ease';
      if (cur) cur.replaceWith(img); else card.prepend(img);
    }
  }
  function walk(board, visited, edges) {
    const v = new Set(visited);
    const walked = new Set(edges.map(([a, b]) => a + '>' + b));
    board.querySelectorAll('.pin-card').forEach(c => c.classList.add(v.has(c.dataset.node) ? 'visited' : 'unvisited'));
    board.querySelectorAll('svg path').forEach(p => p.classList.add(walked.has(p.dataset.from + '>' + p.dataset.to) ? 'walked' : 'dim'));
  }
  return { render, updateImages, walk };
})();
