// Shared helpers and the settings overlay.
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k === 'text') n.textContent = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else if (k === 'style' && typeof v === 'object') Object.assign(n.style, v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) n.append(c.nodeType ? c : document.createTextNode(String(c)));
  return n;
}
async function api(url, body, method) {
  const opts = { method: method || (body === undefined ? 'GET' : 'POST'), headers: {} };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  const r = await fetch(url, opts);
  let data = {};
  try { data = await r.json(); } catch (e) { data = { error: 'Unexpected response' }; }
  if (!r.ok && !data.error && !data.errors) data.error = 'Request failed (' + r.status + ')';
  return data;
}
function toast(msg, ms = 2600) {
  const t = el('div', { class: 'toast', text: msg });
  document.body.append(t);
  setTimeout(() => t.remove(), ms);
}

// ---------------- settings overlay
(function settings() {
  const overlay = $('#settings-overlay');
  if (!overlay) return;
  const form = $('#settings-form');
  let data = null;
  const help = {
    economy: 'Cheapest. Small text model and low-quality images. Rough estimate: $0.15 to $0.30 per story.',
    medium: 'Stronger planner, medium-quality images. Rough estimate: $1.00 to $1.50 per story.',
    premium: 'Strongest planner and cohesion check, high-quality images. Rough estimate: $3.50 to $5.00 per story.',
    custom: 'Edit the model names and image quality yourself.'
  };
  function renderModels(tier) {
    const box = $('#tier-models');
    box.innerHTML = '';
    const m = data.tiers[tier] || {};
    const ro = tier !== 'custom';
    for (const key of ['planner', 'cohesion', 'brief', 'interpret', 'image', 'image_quality']) {
      box.append(el('div', { style: { marginTop: '6px' } },
        el('span', { class: 'small muted', text: key.replace('_', ' ') }),
        el('input', { type: 'text', name: 'model__' + key, value: m[key] || '', readonly: ro })));
    }
    $('#tier-help').textContent = help[tier] || '';
  }
  async function load() {
    data = await api('/api/settings');
    form.active_tier.value = data.active_tier;
    renderModels(data.active_tier);
    for (const k of ['max_images_per_story', 'max_image_calls_per_story', 'max_text_calls_per_story']) form[k].value = data.caps[k];
    form.max_cost_per_story_usd.value = data.caps.max_cost_per_story_usd ?? '';
    form.child_facing_replies.checked = !!data.child_facing_replies;
    form.confidence_threshold.value = data.confidence_threshold;
    form.sdk_path.value = data.sdk_path || '';
    form.provider.value = data.provider;
  }
  $$('input[name=active_tier]', form).forEach(r => r.addEventListener('change', () => renderModels(r.value)));
  $('#open-settings').addEventListener('click', async () => { await load(); overlay.classList.add('open'); });
  overlay.addEventListener('click', e => { if (e.target === overlay || e.target.hasAttribute('data-close')) overlay.classList.remove('open'); });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const tier = form.active_tier.value;
    const body = {
      active_tier: tier,
      caps: { max_images_per_story: form.max_images_per_story.value, max_image_calls_per_story: form.max_image_calls_per_story.value,
              max_text_calls_per_story: form.max_text_calls_per_story.value, max_cost_per_story_usd: form.max_cost_per_story_usd.value },
      child_facing_replies: form.child_facing_replies.checked,
      confidence_threshold: form.confidence_threshold.value,
      sdk_path: form.sdk_path.value,
      provider: form.provider.value,
    };
    if (tier === 'custom') {
      body.custom = {};
      $$('input[name^=model__]', form).forEach(i => body.custom[i.name.slice(7)] = i.value);
    }
    const r = await api('/api/settings', body);
    $('#settings-saved').textContent = r.ok ? 'Saved' : (r.error || 'Could not save');
    if (r.ok) { $('#tier-pill').textContent = tier + (form.provider.value === 'mock' ? ' · mock' : ''); setTimeout(() => overlay.classList.remove('open'), 500); }
  });
})();
