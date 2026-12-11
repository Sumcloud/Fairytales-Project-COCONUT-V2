// Story table: a phased, guided brief builder with inspiration cards and a live story card.
(function () {
  const S = TT.strings;
  const phases = S.phases.map(p => p.id);
  let current = 0;
  let draftId = null;
  let chosenStyle = null;
  const form = $('#brief-form');

  // ---------- state <-> form
  function chars() {
    return $$('.char-row[data-char]').map(r => ({
      name: $('[name=c_name]', r).value.trim(), role: $('[name=c_role]', r).value.trim() || 'companion',
      description: $('[name=c_desc]', r).value.trim(),
    })).filter(c => c.name && c.description);
  }
  function brief() {
    const wrong = $('#nuance_wrong').value.trim(), right = $('#nuance_right').value.trim();
    return {
      language: 'en',
      child_age_range: $('#child_age_range').value.trim() || '5-7',
      lesson: $('#lesson').value.trim(),
      lesson_nuance: (wrong ? 'Wrong: ' + wrong : '') + (wrong && right ? ' ' : '') + (right ? 'Right: ' + right : ''),
      universe: $('#universe').value.trim(),
      tone: $('#tone').value.trim(),
      characters: chars(),
      art_style: $('#art_style').value.trim(),
      length: +$('#length').value,
      number_of_endings: +$('#number_of_endings').value,
      allow_sad_endings: $('#allow_sad_endings').checked,
      open_prompt_share: +$('#open_prompt_share').value / 100,
      max_free_text_length: +$('#max_free_text_length').value,
      forbidden_themes: $('#forbidden_themes').value.split(',').map(s => s.trim()).filter(Boolean),
      parent_notes: $('#parent_notes').value.trim(),
      chosen_style_preview: chosenStyle,
    };
  }
  function addChar(c = {}) {
    const row = el('div', { class: 'char-row', 'data-char': '1' },
      el('input', { type: 'text', name: 'c_name', value: c.name || '', placeholder: 'Pip', maxlength: 40 }),
      el('input', { type: 'text', name: 'c_role', value: c.role || '', placeholder: 'hero' }),
      el('input', { type: 'text', name: 'c_desc', value: c.description || '', placeholder: 'a small curious hedgehog with a red scarf' }),
      el('button', { type: 'button', class: 'btn ghost', title: 'Remove', onclick: () => { row.remove(); refresh(); } }, '×'));
    $('#char-list').append(row);
    row.addEventListener('input', refresh);
    return row;
  }
  function fill(b) {
    if (!b) return;
    $('#lesson').value = b.lesson || '';
    const m = /Wrong:\s*(.*?)\s*(Right:\s*(.*))?$/s.exec(b.lesson_nuance || '');
    if (m) { $('#nuance_wrong').value = m[1] || ''; $('#nuance_right').value = m[3] || ''; } else $('#nuance_wrong').value = b.lesson_nuance || '';
    $('#universe').value = b.universe || ''; $('#tone').value = b.tone || ''; $('#art_style').value = b.art_style || '';
    (b.characters || []).forEach(addChar);
    $('#length').value = b.length || 10; $('#number_of_endings').value = b.number_of_endings || 3;
    $('#open_prompt_share').value = Math.round((b.open_prompt_share ?? 0.3) * 100);
    $('#max_free_text_length').value = b.max_free_text_length || 60;
    $('#allow_sad_endings').checked = !!b.allow_sad_endings;
    $('#forbidden_themes').value = (b.forbidden_themes || []).join(', ');
    $('#parent_notes').value = b.parent_notes || ''; $('#child_age_range').value = b.child_age_range || '5-7';
    chosenStyle = b.chosen_style_preview || null;
  }

  // ---------- phases and the red-thread progress
  function show(i) {
    current = Math.max(0, Math.min(phases.length - 1, i));
    $$('.phase').forEach((p, k) => p.classList.toggle('active', k === current));
    $$('.knot').forEach((k, idx) => { k.classList.toggle('current', idx === current); k.classList.toggle('done', idx < current || filled(idx)); });
    $$('.seg').forEach(s => s.classList.toggle('done', +s.dataset.seg <= current));
    $('#prev').style.visibility = current === 0 ? 'hidden' : 'visible';
    $('#next').style.display = current === phases.length - 1 ? 'none' : '';
    if (phases[current] === 'summary') summary();
    if (phases[current] === 'shape') drawShape();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function filled(idx) {
    const b = brief();
    return [b.lesson && b.lesson_nuance, b.universe && b.tone && b.art_style, b.characters.length > 0, false, b.forbidden_themes.length > 0 || b.parent_notes, false][idx];
  }
  $$('.knot').forEach(k => k.addEventListener('click', () => show(+k.dataset.goto)));
  $('#prev').addEventListener('click', () => show(current - 1));
  $('#next').addEventListener('click', () => show(current + 1));

  // ---------- live story card
  function refresh() {
    const b = brief();
    const row = (label, value) => [el('dt', { text: label }), el('dd', { class: value ? '' : 'empty', text: value || '...' })];
    const card = $('#live-card');
    card.innerHTML = '';
    card.append(el('h3', { text: b.lesson ? '“' + b.lesson + '”' : S.phases[5].title }),
      el('dl', {},
        row(S.fields.universe, b.universe), row(S.fields.tone, b.tone), row(S.fields.art_style, (b.art_style || '') + (chosenStyle ? ' → ' + chosenStyle.split(':')[0] : '')),
        row(S.fields.characters, b.characters.map(c => c.name + ' (' + c.role + ')').join(', ')),
        row(S.phases[3].label, b.length + ' ' + S.fields.length.toLowerCase() + ', ' + b.number_of_endings + ' ' + S.fields.number_of_endings.toLowerCase()),
        row(S.fields.forbidden_themes.split('(')[0], b.forbidden_themes.join(', '))));
    $$('.knot').forEach((k, idx) => k.classList.toggle('done', idx < current || filled(idx)));
  }
  form.addEventListener('input', () => { refresh(); if (phases[current] === 'shape') drawShape(); });

  // ---------- inspiration cards
  $$('[data-inspire]').forEach(btn => btn.addEventListener('click', async () => {
    const phase = btn.dataset.inspire, target = btn.dataset.target;
    const status = $(`[data-status="${phase}"]`), box = $(`[data-cards="${phase}"]`);
    status.textContent = S.inspire_loading; btn.disabled = true;
    const b = brief();
    const partial = { lesson: b.lesson, lesson_nuance: b.lesson_nuance, universe: b.universe, tone: b.tone, art_style: b.art_style, child_age_range: b.child_age_range,
                      characters: b.characters.map(c => c.name + ' (' + c.role + '): ' + c.description).join('; ') };
    const r = await api('/api/brief/suggest', { draft_id: draftId, phase, brief: partial });
    btn.disabled = false; draftId = r.draft_id || draftId;
    status.textContent = r.error ? r.error : '';
    box.innerHTML = '';
    (r.cards || []).forEach((c, i) => box.append(el('button', { type: 'button', class: 'idea', style: { animationDelay: (i * 80) + 'ms' }, onclick: () => useCard(phase, target, c) },
      el('b', { text: c.title }), c.text)));
  }));
  function useCard(phase, target, c) {
    if (phase === 'nuance') {
      const m = /Wrong:\s*(.*?)\s*Right:\s*(.*)$/s.exec(c.text);
      if (m) { $('#nuance_wrong').value = m[1]; $('#nuance_right').value = m[2]; } else $('#nuance_wrong').value = c.text;
    } else if (phase === 'characters') {
      const m = /^(.*?)\s*\((.*?)\):\s*(.*)$/.exec(c.text);
      addChar(m ? { name: m[1], role: m[2], description: m[3] } : { name: c.title, description: c.text });
    } else if (phase === 'guardrails') {
      const cur = $('#forbidden_themes').value.split(',').map(s => s.trim()).filter(Boolean);
      if (!cur.includes(c.text)) cur.push(c.text);
      $('#forbidden_themes').value = cur.join(', ');
    } else {
      $('#' + target).value = c.text;
    }
    refresh();
  }

  // ---------- art style preview
  $('#preview-btn').addEventListener('click', async () => {
    const b = brief();
    if (!b.art_style) { $('#preview-status').textContent = S.fields.art_style + '?'; return; }
    const box = $('#style-previews');
    box.innerHTML = '';
    for (let i = 0; i < 3; i++) box.append(el('div', { class: 'style-option' }, el('div', { class: 'ph' })));
    $('#preview-status').textContent = S.preview_loading; $('#preview-btn').disabled = true;
    const r = await api('/api/brief/style-preview', { draft_id: draftId, art_style: b.art_style, universe: b.universe });
    $('#preview-btn').disabled = false; draftId = r.draft_id || draftId;
    box.innerHTML = '';
    $('#preview-status').textContent = r.error ? r.error : S.preview_pick;
    (r.options || []).forEach(o => {
      const opt = el('button', { type: 'button', class: 'style-option' },
        o.image ? el('img', { src: o.image, alt: o.label }) : el('div', { class: 'ph', style: { animation: 'none' } }),
        el('b', { text: o.label }), el('div', { class: 'small muted', text: o.interpretation }));
      opt.addEventListener('click', () => { $$('.style-option', box).forEach(x => x.classList.remove('selected')); opt.classList.add('selected'); chosenStyle = o.label + ': ' + o.interpretation; refresh(); });
      box.append(opt);
    });
  });

  // ---------- live story-shape diagram
  function drawShape() {
    const svg = $('#shape-preview');
    const n = +$('#length').value, e = +$('#number_of_endings').value, share = +$('#open_prompt_share').value;
    $('#length-val').textContent = n; $('#endings-val').textContent = e; $('#share-val').textContent = share + '% typed';
    $('#maxlen-val').textContent = $('#max_free_text_length').value;
    svg.innerHTML = '';
    const ns = 'http://www.w3.org/2000/svg';
    const mk = (t, a) => { const x = document.createElementNS(ns, t); for (const k in a) x.setAttribute(k, a[k]); return x; };
    const trunk = Math.max(1, n - e * 2);
    const pts = [];
    for (let i = 0; i < trunk; i++) pts.push([30 + i * (160 / Math.max(1, trunk)), 110, 'scene']);
    const fork = pts[pts.length - 1];
    const decisions = Math.max(1, Math.round(e - 1));
    for (let k = 0; k < e; k++) {
      const y = 25 + k * (170 / Math.max(1, e - 1 || 1));
      const mid = [250, (y + 110) / 2, 'scene'], end = [360, y, 'end'];
      svg.append(mk('path', { d: `M${fork[0]},${fork[1]} C${fork[0] + 50},${fork[1]} ${mid[0] - 50},${mid[1]} ${mid[0]},${mid[1]} S${end[0] - 40},${end[1]} ${end[0]},${end[1]}`, fill: 'none', stroke: '#d9534f', 'stroke-width': 2, opacity: .7 }));
      svg.append(mk('circle', { cx: mid[0], cy: mid[1], r: 6, fill: '#fff', stroke: '#c9bfe0', 'stroke-width': 2 }));
      svg.append(mk('circle', { cx: end[0], cy: end[1], r: 9, fill: ['#b9dfc8', '#fbe7a1', '#f7dfe2', '#dfeaf8', '#e9e1f5'][k % 5], stroke: '#fff', 'stroke-width': 2 }));
    }
    for (let i = 0; i < pts.length; i++) {
      if (i) svg.append(mk('line', { x1: pts[i - 1][0], y1: 110, x2: pts[i][0], y2: 110, stroke: '#d9534f', 'stroke-width': 2, opacity: .7 }));
    }
    pts.forEach((p, i) => {
      const typed = i === pts.length - 1 && share >= 50;
      svg.append(mk(typed ? 'rect' : 'circle', typed ? { x: p[0] - 7, y: p[1] - 7, width: 14, height: 14, rx: 3, fill: '#fbf1cf', stroke: '#8a6d12' } : { cx: p[0], cy: p[1], r: 6, fill: '#fff', stroke: '#c9bfe0', 'stroke-width': 2 }));
    });
    const lbl = mk('text', { x: 10, y: 212, 'font-size': 11, fill: '#787774' });
    lbl.textContent = `${n} scenes · ${e} endings · about ${Math.round(decisions * share / 100)} of ${decisions} decisions typed`;
    svg.append(lbl);
  }

  // ---------- summary and start
  function summary() {
    const b = brief();
    const c = $('#summary-card');
    c.innerHTML = '';
    c.append(el('h2', { text: b.lesson || '...' }),
      el('p', {}, el('b', { text: S.fields.lesson_nuance + ' ' }), b.lesson_nuance || '...'),
      el('p', {}, el('b', { text: S.fields.universe + ': ' }), b.universe || '...', ' · ', el('b', { text: S.fields.tone + ': ' }), b.tone || '...'),
      el('p', {}, el('b', { text: S.fields.art_style + ': ' }), b.art_style || '...', chosenStyle ? ' (' + chosenStyle + ')' : ''),
      el('p', {}, el('b', { text: S.fields.characters + ': ' }), b.characters.map(x => x.name + ', ' + x.description).join('; ') || 'the story writer will invent them'),
      el('p', { class: 'muted' }, `${b.length} scenes, ${b.number_of_endings} endings, ${Math.round(b.open_prompt_share * 100)}% typed answers` + (b.forbidden_themes.length ? ' · avoid: ' + b.forbidden_themes.join(', ') : '')));
    validate();
  }
  async function validate() {
    const r = await api('/api/brief/validate', { brief: brief() });
    const box = $('#brief-errors');
    box.innerHTML = '';
    if (!r.ok) box.append(el('div', { class: 'error-box' }, el('b', { text: S.fix_brief }), el('ul', {}, (r.errors || []).map(e => el('li', { text: e.replace(/^- /, '') })))));
    $('#start-story').disabled = !r.ok;
    return r.ok;
  }
  $('#start-story').addEventListener('click', async () => {
    if (!(await validate())) return;
    $('#start-story').disabled = true; $('#start-status').textContent = '...';
    const r = await api('/api/brief/create', { brief: brief(), draft_id: draftId, from_run: TT.fromRun });
    if (r.ok) location.href = r.url;
    else { $('#start-story').disabled = false; $('#start-status').textContent = (r.errors || [r.error]).join(' '); }
  });

  fill(TT.prefill);
  if (!$$('.char-row[data-char]').length) addChar();
  refresh();
  show(0);
})();
