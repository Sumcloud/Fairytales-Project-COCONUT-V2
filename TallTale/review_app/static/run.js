// Story page: pinboard that grows while the story is written, then review, revision, approval, build, play.
(function () {
  const S = TT.strings, B = S.board;
  let data = null, rendered = null, renderedVersion = 0, selected = null, mode = 'board', timer = null, fbBuilt = false;
  const CHIPS_NODE = ['love_it', 'too_scary', 'too_long', 'simpler_words'];
  const CHIPS_IMAGE = ['love_it', 'change_image'];
  const busy = s => ['created', 'planning', 'generating_images', 'revising'].includes(s);

  async function poll() {
    data = await api(`/api/runs/${TT.runId}/state`);
    const st = data.state;
    $('#status-badge').textContent = S.status[st.status] || st.status;
    progressFeed(st);
    if (data.plan) {
      if (renderedVersion !== st.current_version) { renderPlan(); renderedVersion = st.current_version; }
      else Pinboard.updateImages(rendered.cards, data.plan, data.assets || {});
      decorate();
    }
    bottomBar();
    if (selected && data.plan) showNode(selected, true);
    clearTimeout(timer);
    if (busy(st.status)) timer = setTimeout(poll, 1500);
  }

  function progressFeed(st) {
    const feed = $('#progress-feed'), list = $('#progress-list');
    if (!busy(st.status)) { feed.style.display = 'none'; return; }
    feed.style.display = '';
    list.innerHTML = '';
    const items = (st.progress || []).filter(p => p.step !== 'image').slice(-6);
    const images = (st.progress || []).filter(p => p.step === 'image').length;
    items.forEach(p => list.append(el('li', { text: (B.steps[p.step] || p.step) + (p.attempt ? ' (' + p.attempt + ')' : '') })));
    if (st.status === 'generating_images') list.append(el('li', { text: B.steps.image + ' · ' + images }));
    if (!items.length) list.append(el('li', { text: B.steps.planning }));
    const last = list.lastElementChild; if (last) last.classList.add('last');
  }

  function renderPlan() {
    const p = data.plan;
    $('#story-title').textContent = p.title;
    $('#story-logline').textContent = p.logline;
    const cast = $('#cast'); cast.innerHTML = '';
    p.characters.forEach((c, i) => cast.append(el('span', { class: 'badge ' + ['lilac', 'mint', 'peach', 'sky', 'rose'][i % 5], style: { animationDelay: (i * 150) + 'ms' }, title: c.visual_description, text: c.name + ' · ' + c.role })));
    cast.append(el('span', { class: 'badge', text: '“' + p.lesson + '”' }));
    rendered = Pinboard.render($('#board'), { plan: p, layout: data.layout, assets: data.assets || {}, strings: S, order: data.order, onSelect: showNode, animate: true });
    $('#mode-toggle').style.display = '';
    fbBuilt = false;
    buildFeedbackForm();
    renderBook();
  }

  function decorate() {
    const ch = data.changes;
    const fbOpen = data.state.status === 'review' && data.review_rounds_left > 0;
    for (const [id, card] of Object.entries(rendered.cards)) {
      card.classList.toggle('selected', id === selected);
      const c = ch && ch.nodes.find(x => x.node_id === id && x.status !== 'removed');
      card.classList.toggle('changed', !!c && ['revised', 'approved'].includes(data.state.status));
      card.querySelector('.changed-note').textContent = c ? (c.reasons[0] || '') : '';
      card.classList.toggle('has-feedback', fbOpen && hasFeedback(id));
    }
  }
  function hasFeedback(id) {
    const f = $('#fb-form');
    const t = f.querySelector(`[name="node__${id}__text"]`), it = f.querySelector(`[name="image__${id}__text"]`);
    return (t && t.value.trim()) || (it && it.value.trim()) || f.querySelector(`[name^="node__${id}__chips"]:checked, [name^="image__${id}__chips"]:checked, [name="image__${id}__regenerate"]:checked`);
  }

  // one form holds every feedback field; the side panel shows the selected node's section
  function buildFeedbackForm() {
    if (fbBuilt) return;
    const f = $('#fb-form'); f.innerHTML = '';
    const chipBox = (name, keys) => el('div', { class: 'chips' }, keys.map(k => el('label', {}, el('input', { type: 'checkbox', name, value: k }), el('span', { text: B.chips[k] }))));
    for (const n of data.plan.nodes) {
      const sec = el('div', { class: 'fb-section', 'data-fb': n.id },
        el('h4', { text: B.node_feedback }), chipBox(`node__${n.id}__chips`, CHIPS_NODE),
        el('textarea', { name: `node__${n.id}__text`, placeholder: '...' }));
      if (n.image_action) sec.append(el('h4', { text: B.image_feedback, style: { marginTop: '12px' } }), chipBox(`image__${n.id}__chips`, CHIPS_IMAGE),
        el('textarea', { name: `image__${n.id}__text`, placeholder: '...' }),
        el('label', { style: { display: 'flex', gap: '8px', alignItems: 'center', marginTop: '6px' } }, el('input', { type: 'checkbox', name: `image__${n.id}__regenerate`, value: '1' }), B.regenerate));
      f.append(sec);
    }
    f.addEventListener('input', decorate);
    f.addEventListener('change', decorate);
    fbBuilt = true;
  }

  function showNode(id, keepScroll) {
    selected = id;
    const n = data.plan.nodes.find(x => x.id === id);
    if (!n) return;
    $('#layout').classList.remove('no-panel');
    const names = Object.fromEntries(data.plan.characters.map(c => [c.id, c.name]));
    const nodesById = Object.fromEntries(data.plan.nodes.map(x => [x.id, x]));
    const a = (data.assets || {})[id];
    const box = $('#side-content'); box.innerHTML = '';
    box.append(el('span', { class: 'badge', text: B.type[n.type] }), el('h2', { class: 'story-font', style: { marginTop: '8px' }, text: n.title }));
    if (n.image_action) box.append(a && a.url ? el('img', { class: 'node-img', src: a.url + '?v=' + encodeURIComponent(a.file), alt: n.image_action }) : el('div', { class: 'node-img thumb loading', style: { aspectRatio: '1' } }),
      el('div', { class: 'small muted', text: n.image_action }));
    box.append(el('div', { class: 'lines' }, n.lines.map(l => el('p', {}, names[l.speaker] ? el('span', { class: 'speaker', text: names[l.speaker] + ': ' }) : null, l.text))));
    const go = id2 => el('a', { href: '#', onclick: e => { e.preventDefault(); showNode(id2); }, text: (nodesById[id2] || {}).title || id2 });
    if (n.type === 'narration' && n.next) box.append(el('p', { class: 'small muted' }, '→ ', go(n.next)));
    if (n.type === 'choice') n.options.forEach(o => box.append(el('div', { class: 'branch' }, el('b', { text: o.label }), '→ ', go(o.target))));
    if (n.open_prompt) {
      box.append(el('p', {}, el('b', { text: n.open_prompt.question })));
      n.open_prompt.branches.forEach(b => box.append(el('div', { class: 'branch' }, el('b', { text: b.button_label + (b.id === n.open_prompt.fallback_branch_id ? ' (fallback)' : '') }), el('div', { class: 'small muted', text: b.description }), '→ ', go(b.target))));
    }
    if (n.ending) box.append(el('div', { class: 'note-box' }, el('b', { text: B.tag[n.ending.tag] + ': ' + n.ending.title }), el('div', { text: n.ending.explanation_for_parent }), el('div', { class: 'small', text: n.ending.invitation })));
    const ch = data.changes && data.changes.nodes.find(x => x.node_id === id);
    if (ch && ['revised', 'approved'].includes(data.state.status)) {
      box.append(el('h3', { style: { marginTop: '16px' }, text: B.what_changed }), el('ul', {}, ch.reasons.map(r => el('li', { text: r }))));
      if (ch.before) {
        const nice = arr => arr.map(s => { const i = s.indexOf(': '); const sp = s.slice(0, i); return (names[sp] ? names[sp] + ': ' : '') + s.slice(i + 2); }).join(' ');
        box.append(el('div', { class: 'small muted', text: B.before }), el('div', { class: 'diff before', text: nice(ch.before.text) }),
          el('div', { class: 'small muted', text: B.after }), el('div', { class: 'diff after', text: nice(ch.after.text) }));
        if (ch.before.image_action !== ch.after.image_action) box.append(el('div', { class: 'diff before', text: ch.before.image_action || '' }), el('div', { class: 'diff after', text: ch.after.image_action || '' }));
      }
    }
    $$('.fb-section').forEach(s => s.classList.toggle('active', s.dataset.fb === id && data.state.status === 'review' && data.review_rounds_left > 0));
    decorate();
    if (!keepScroll) $('#side').scrollTop = 0;
  }
  $('#close-side').addEventListener('click', () => { selected = null; $('#layout').classList.add('no-panel'); decorate(); });

  function renderBook() {
    const book = $('#book'); book.innerHTML = '';
    const names = Object.fromEntries(data.plan.characters.map(c => [c.id, c.name]));
    const byId = Object.fromEntries(data.plan.nodes.map(x => [x.id, x]));
    const link = id => el('a', { class: 'btn', href: '#page-' + id, text: byId[id].title });
    for (const id of data.order) {
      const n = byId[id], a = (data.assets || {})[id];
      const card = el('div', { class: 'page-card', id: 'page-' + id }, el('span', { class: 'badge', text: B.type[n.type] }), el('h3', { class: 'story-font', style: { marginTop: '8px' }, text: n.title }));
      if (a && a.url) card.append(el('img', { src: a.url + '?v=' + encodeURIComponent(a.file), alt: '' }));
      n.lines.forEach(l => card.append(el('p', {}, names[l.speaker] ? el('b', { text: names[l.speaker] + ': ' }) : null, l.text)));
      const g = el('div', { class: 'goto' });
      if (n.next) g.append(link(n.next));
      n.options.forEach(o => g.append(el('span', { class: 'small muted', text: o.label + ':' }), link(o.target)));
      if (n.open_prompt) { card.append(el('p', {}, el('b', { text: n.open_prompt.question }))); n.open_prompt.branches.forEach(b => g.append(el('span', { class: 'small muted', text: b.button_label + ':' }), link(b.target))); }
      if (n.ending) card.append(el('p', { class: 'muted', text: B.tag[n.ending.tag] + ' · ' + n.ending.invitation }));
      card.append(g);
      book.append(card);
    }
  }
  $$('#mode-toggle [data-mode]').forEach(b => b.addEventListener('click', () => {
    mode = b.dataset.mode;
    $('#board').style.display = mode === 'board' ? '' : 'none';
    $('#book').style.display = mode === 'book' ? '' : 'none';
  }));

  function bottomBar() {
    const bar = $('#bottom-bar'); bar.innerHTML = '';
    const st = data.state;
    const show = v => bar.style.display = v ? '' : 'none';
    if (st.status === 'review') {
      if (data.review_rounds_left > 0) {
        const general = el('textarea', { name: 'general', form: 'fb-form', placeholder: B.general });
        const send = el('button', { class: 'btn primary big', type: 'button', text: B.submit, onclick: submitFeedback });
        const approveNow = el('button', { class: 'btn', type: 'button', text: B.approve, onclick: approve });
        bar.append(el('div', { class: 'grow' }, general, el('div', { class: 'small muted', text: B.submit_note })), approveNow, send);
      } else bar.append(el('div', { class: 'grow muted', text: B.no_feedback_left }), el('button', { class: 'btn primary', text: B.approve, onclick: approve }));
      show(true);
    } else if (st.status === 'revised') {
      const n = data.changes ? data.changes.changed_count : 0;
      bar.append(el('div', { class: 'grow' }, el('b', { text: B.steps.revision_ready }), el('div', { class: 'small muted', text: `${n} × ${B.what_changed.toLowerCase()}` + (data.changes && data.changes.contradictions_found && data.changes.contradictions_found.length ? ' · consistency fixes: ' + data.changes.contradictions_found.length : '') })),
        el('button', { class: 'btn danger', text: B.reject, onclick: reject }), el('button', { class: 'btn primary big', text: B.approve, onclick: approve }));
      show(true);
    } else if (st.status === 'rejected' || st.status === 'failed') {
      bar.append(el('div', { class: 'grow' }, st.error ? el('div', { class: 'error-box', text: st.error }) : el('span', { class: 'muted', text: S.status[st.status] })),
        el('a', { class: 'btn primary big', href: `/new?from_run=${TT.runId}`, text: B.new_from_brief }));
      show(true);
    } else if (st.status === 'approved') {
      const plays = el('div', { class: 'grow' });
      if (data.plays.length) plays.append(el('span', { class: 'muted small', text: B.plays + ': ' }), data.plays.map(p => el('a', { class: 'btn ghost', href: `/runs/${TT.runId}/plays/${p}`, text: B.evaluate + ' ' + p.slice(-9) })));
      if (data.build && data.build.lint) plays.append(el('div', { class: 'small muted', text: 'Ren’Py lint: ' + (data.build.lint.ok === true ? 'passed' : data.build.lint.ok === false ? 'problems found' : data.build.lint.output) }));
      if (st.warning) plays.append(el('div', { class: 'small muted', text: st.warning }));
      bar.append(plays, el('button', { class: 'btn', text: B.build, onclick: build }), el('button', { class: 'btn primary big', text: B.play, disabled: !data.built, onclick: play }));
      show(true);
    } else show(false);
  }

  async function submitFeedback() {
    const fd = new FormData($('#fb-form'));
    const r = await api(`/api/runs/${TT.runId}/feedback`, fd);
    if (!r.ok) return toast(r.error || 'Could not send');
    toast(B.steps.revising);
    poll();
  }
  async function approve() { const r = await api(`/api/runs/${TT.runId}/approve`, {}); if (!r.ok) toast(r.error); poll(); }
  async function reject() { const r = await api(`/api/runs/${TT.runId}/reject`, {}); if (!r.ok) toast(r.error); poll(); }
  async function build() {
    toast('Building...');
    const r = await api(`/api/runs/${TT.runId}/build`, {});
    toast(r.ok ? 'Built' + (r.warnings && r.warnings.length ? ': ' + r.warnings[0] : '') : r.error, 5000);
    poll();
  }
  async function play() {
    const r = await api(`/api/runs/${TT.runId}/play`, {});
    toast(r.ok ? 'The game is starting in a new window' : r.error, 5000);
    setTimeout(poll, 2000);
  }
  poll();
})();
