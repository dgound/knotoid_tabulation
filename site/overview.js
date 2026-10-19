(() => {
  'use strict';

  const manifestUrl = new URL('data/manifest.json', document.baseURI);
  const provenanceUrl = new URL('data/provenance.json', document.baseURI);
  const SPACES = ['planar', 'spherical'];
  const JOINT = '*';
  const GROUP_PREVIEW = 20;
  const STATUSES = [
    {key:'prime', label:'Prime', color:'var(--series-prime)'},
    {key:'composite', label:'Composite', color:'var(--series-composite)'},
  ];
  const KINDS = [
    {key:'proper', label:'Proper knotoid', color:'var(--series-proper)', test:r => r.knotType !== true},
    {key:'knot', label:'Knot type', color:'var(--series-knot)', test:r => r.knotType === true},
  ];
  const WRITHE_SERIES = [{key:'count', label:'Diagrams', color:'var(--series-prime)'}];

  const camelKey = id => id.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
  const els = Object.fromEntries(['overview','coverage-line','footer-coverage','notice','crossing-filter','reset-filters','scope-note','atlas-link','kpi-grid','chart-grid','invariant-mode','collision-stats','collision-body','collision-actions','datasets-body','provenance-body','tooltip'].map(id => [camelKey(id), document.getElementById(id)]));
  const state = {descriptors:[], datasets:[], records:{planar:[], spherical:[]}, provenance:null, space:'planar', crossing:'', invariant:JOINT, showAllGroups:false, tables:new Set(), loading:true};

  const fmt = n => Number(n || 0).toLocaleString();
  const pct = (part, whole) => whole ? `${(100 * part / whole).toFixed(part === whole ? 0 : 1)}%` : '0%';
  const titleCase = value => String(value || '').replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase());
  const plural = (n, word) => `${fmt(n)} ${word}${Number(n) === 1 ? '' : 's'}`;
  const crossingLabel = n => plural(n, 'crossing');
  const prettyId = id => String(id).replace(/_(\d+)$/, (_, digits) => digits.replace(/\d/g, d => '₀₁₂₃₄₅₆₇₈₉'[Number(d)]));
  const keySort = (a, b) => String(a.id).localeCompare(String(b.id), undefined, {numeric:true, sensitivity:'base'});
  const byCrossingThenId = (a, b) => Number(a.crossings) - Number(b.crossings) || keySort(a, b);
  const make = (tag, className, text) => { const el = document.createElement(tag); if (className) el.className = className; if (text !== undefined) el.textContent = text; return el; };
  const svgEl = (tag, attrs = {}) => { const el = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v); return el; };
  const setNotice = (message, error = false) => { els.notice.textContent = message || ''; els.notice.hidden = !message; els.notice.classList.toggle('error', error); };
  const descriptorsForSpace = space => state.descriptors.filter(d => d.space === space);
  const spaceRecords = () => state.records[state.space];
  const scopedRecords = () => state.crossing === '' ? spaceRecords() : spaceRecords().filter(r => Number(r.crossings) === Number(state.crossing));
  const crossingValues = records => [...new Set(records.map(r => Number(r.crossings)).filter(Number.isFinite))].sort((a, b) => a - b);
  const writhe = r => [...String(r.gauss?.signs || '')].reduce((sum, c) => sum + (c === '+' ? 1 : c === '-' ? -1 : 0), 0);
  const signed = n => n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0';
  const invariantValue = (record, key) => { const item = record.invariants?.[key]; const v = item && typeof item === 'object' ? item.value : item; return v === null || v === undefined || v === '' ? null : String(v); };
  const atlasHref = (space, id) => { const p = new URLSearchParams(); p.set('space', space); if (id) p.set('id', id); return `index.html#${p}`; };
  const labelClass = color => `label-${['black', 'red', 'blue'].includes(color) ? color : 'black'}`;

  function invariantKeys() {
    const keys = [];
    for (const descriptor of descriptorsForSpace(state.space)) for (const inv of descriptor.invariants || []) if (inv && typeof inv.key === 'string' && !keys.some(k => k.key === inv.key)) keys.push({key:inv.key, label:inv.label || titleCase(inv.key)});
    if (!keys.length) for (const r of spaceRecords()) for (const key of Object.keys(r.invariants || {})) if (!keys.some(k => k.key === key)) keys.push({key, label:titleCase(key)});
    return keys;
  }

  async function loadAll() {
    const response = await fetch(manifestUrl, {headers:{Accept:'application/json'}});
    if (!response.ok) throw new Error(`Manifest request failed (${response.status}).`);
    const data = await response.json();
    if (!data || data.schemaVersion !== 1 || !Array.isArray(data.datasets)) throw new Error('The catalogue manifest has an unsupported format.');
    state.descriptors = data.datasets.filter(d => d && typeof d.path === 'string' && SPACES.includes(d.space));
    if (!state.descriptors.length) throw new Error('No planar or spherical datasets are listed in the manifest.');
    const settled = await Promise.allSettled(state.descriptors.map(async descriptor => {
      const url = new URL(descriptor.path, manifestUrl);
      const res = await fetch(url, {headers:{Accept:'application/json'}});
      if (!res.ok) throw new Error(`request failed (${res.status})`);
      const payload = await res.json();
      if (!payload || payload.schemaVersion !== 1 || !Array.isArray(payload.records)) throw new Error('unsupported dataset format');
      return payload.records.filter(r => r && r.space === descriptor.space && typeof r.id === 'string');
    }));
    state.datasets = settled.map((result, i) => {
      const descriptor = state.descriptors[i];
      if (result.status === 'rejected') return {descriptor, records:[], error:result.reason?.message || 'could not be loaded'};
      return {descriptor, records:result.value, error:null};
    });
    for (const space of SPACES) state.records[space] = state.datasets.filter(d => d.descriptor.space === space).flatMap(d => d.records);
    const errors = state.datasets.filter(d => d.error).map(d => `${d.descriptor.title || d.descriptor.id}: ${d.error}.`);
    setNotice(errors.length ? `Some catalogue files could not be loaded: ${errors.join(' ')}` : '', errors.length > 0);
    try { const res = await fetch(provenanceUrl, {headers:{Accept:'application/json'}}); if (res.ok) state.provenance = await res.json(); } catch { state.provenance = null; }
    state.loading = false;
    readHash();
    els.overview.classList.remove('is-loading'); els.overview.setAttribute('aria-busy', 'false');
    render();
  }

  function readHash() {
    const params = new URLSearchParams(location.hash.slice(1));
    const space = params.get('space');
    state.space = space === 'spherical' && state.records.spherical.length ? 'spherical' : 'planar';
    const crossing = params.get('crossings');
    state.crossing = crossing !== null && crossingValues(spaceRecords()).includes(Number(crossing)) ? String(Number(crossing)) : '';
    const invariant = params.get('invariant');
    const keys = invariantKeys();
    state.invariant = invariant && keys.some(k => k.key === invariant) ? invariant : (keys.length > 1 ? JOINT : (keys[0]?.key || JOINT));
    state.showAllGroups = false;
  }
  function writeHash() {
    const params = new URLSearchParams(); params.set('space', state.space);
    if (state.crossing !== '') params.set('crossings', state.crossing);
    const keys = invariantKeys(); const defaultInvariant = keys.length > 1 ? JOINT : (keys[0]?.key || JOINT);
    if (state.invariant !== defaultInvariant) params.set('invariant', state.invariant);
    history.replaceState(history.state, '', `#${params}`);
  }

  function render() {
    if (state.loading) return;
    writeHash();
    updateSpaceButtons(); populateCrossingOptions(); updateCoverage();
    renderKpis(); renderCharts(); renderCollisions(); renderDatasets(); renderProvenance();
  }
  function updateSpaceButtons() {
    document.querySelectorAll('[data-space]').forEach(button => { const active = button.dataset.space === state.space; button.classList.toggle('is-active', active); button.setAttribute('aria-pressed', String(active)); button.disabled = !state.records[button.dataset.space].length; });
  }
  function populateCrossingOptions() {
    const select = els.crossingFilter; select.replaceChildren(new Option('All crossings', ''));
    for (const n of crossingValues(spaceRecords())) select.append(new Option(crossingLabel(n), String(n)));
    select.value = state.crossing;
  }
  function updateCoverage() {
    const all = spaceRecords(); const scoped = scopedRecords(); const max = Math.max(0, ...all.map(r => Number(r.crossings) || 0));
    const titles = descriptorsForSpace(state.space).map(d => d.title).filter(Boolean);
    els.coverageLine.textContent = all.length ? `${titleCase(state.space)} · ${plural(all.length, 'diagram')} · ${max} maximum crossings · ${titles.join(' · ') || plural(descriptorsForSpace(state.space).length, 'dataset')}` : `No ${state.space} records loaded`;
    els.footerCoverage.textContent = `${fmt(scoped.length)} in scope · ${fmt(all.length)} in ${state.space} catalogue`;
    els.scopeNote.textContent = state.crossing === '' ? `All ${fmt(all.length)} ${state.space} diagrams` : `${fmt(scoped.length)} of ${fmt(all.length)} ${state.space} diagrams · ${crossingLabel(state.crossing)}`;
    els.atlasLink.href = atlasHref(state.space);
  }

  function renderKpis() {
    const scoped = scopedRecords(); const total = scoped.length; const keys = invariantKeys();
    const count = fn => scoped.filter(fn).length;
    const missing = scoped.reduce((sum, r) => sum + keys.filter(k => invariantValue(r, k.key) === null).length, 0);
    const storedValues = total * keys.length;
    const range = crossingValues(scoped);
    const tiles = [
      {label:'Diagrams', value:total, sub:state.crossing === '' ? `${state.space} catalogue · ${range.length ? `${range[0]}–${range[range.length - 1]} crossings` : 'no records'}` : `with ${crossingLabel(state.crossing)} · of ${fmt(spaceRecords().length)}`, hero:true},
      ...STATUSES.map(s => ({label:s.label, value:count(r => r.status === s.key), sub:total ? `${pct(count(r => r.status === s.key), total)} of scope` : 'no records', mark:s.color})),
      {label:'Knot types', value:count(r => r.knotType === true), sub:'labelled red in the Atlas', dot:'red'},
      ...(state.space === 'planar' ? [{label:'Spherical representatives', value:count(r => r.sphericalRepresentative === true), sub:'labelled blue in the Atlas', dot:'blue'}] : []),
      {label:'Unavailable invariant values', value:missing, sub:`of ${fmt(storedValues)} stored values`},
    ];
    els.kpiGrid.replaceChildren(...tiles.map(tile => {
      const card = make('article', `stat-tile${tile.hero ? ' is-hero' : ''}`);
      const label = make('span', 'stat-label');
      if (tile.dot) label.append(make('i', `label-mark ${tile.dot}`));
      if (tile.mark) { const swatch = make('i', 'legend-swatch'); swatch.style.background = tile.mark; swatch.style.marginRight = '6px'; swatch.style.verticalAlign = 'middle'; label.append(swatch); }
      label.append(document.createTextNode(tile.label));
      card.append(label, make('span', 'stat-value', fmt(tile.value)), make('span', 'stat-sub', tile.sub));
      return card;
    }));
  }

  // Charts -------------------------------------------------------------------------
  const CHARTS = [
    {id:'status', title:'Diagrams by crossing number', sub:'Stacked by classification status. Click a column to scope the page to that crossing number.', series:STATUSES, perCrossing:true, data:() => groupByCrossing(spaceRecords(), STATUSES.map(s => ({key:s.key, test:r => r.status === s.key})))},
    {id:'kind', title:'Knot types by crossing number', sub:'Proper knotoids against knot-type entries. Click a column to scope the page.', series:KINDS, perCrossing:true, data:() => groupByCrossing(spaceRecords(), KINDS)},
    {id:'writhe', title:'Writhe of diagrams in scope', sub:'Sum of crossing signs per diagram. Follows the crossing filter above.', series:WRITHE_SERIES, perCrossing:false, data:() => groupByWrithe(scopedRecords())},
  ];
  function groupByCrossing(records, tests) {
    const categories = crossingValues(records).map(n => ({key:n, label:String(n)}));
    const counts = new Map(categories.map(c => [String(c.key), Object.fromEntries(tests.map(t => [t.key, 0]))]));
    for (const r of records) { const row = counts.get(String(Number(r.crossings))); if (!row) continue; for (const t of tests) if (t.test(r)) row[t.key]++; }
    return {categories, value:(cat, series) => counts.get(String(cat))?.[series] || 0, categoryTitle:n => crossingLabel(n)};
  }
  function groupByWrithe(records) {
    const values = records.map(writhe); if (!values.length) return {categories:[], value:() => 0, categoryTitle:() => ''};
    const min = Math.min(...values), max = Math.max(...values); const counts = new Map();
    for (const w of values) counts.set(w, (counts.get(w) || 0) + 1);
    const categories = []; for (let w = min; w <= max; w++) categories.push({key:w, label:signed(w)});
    return {categories, value:cat => counts.get(Number(cat)) || 0, categoryTitle:w => `Writhe ${signed(w)}`};
  }
  function renderCharts() {
    const cards = CHARTS.map(chart => {
      const card = make('article', 'chart-card'); card.id = `chart-${chart.id}`;
      const head = make('div', 'chart-head'); const text = make('div'); text.append(make('h2', '', chart.title), make('p', 'chart-sub', chart.sub));
      const toggle = make('button', 'button button-quiet chart-toggle', 'Table'); toggle.type = 'button'; toggle.setAttribute('aria-pressed', String(state.tables.has(chart.id)));
      toggle.addEventListener('click', () => { if (state.tables.has(chart.id)) state.tables.delete(chart.id); else state.tables.add(chart.id); toggle.setAttribute('aria-pressed', String(state.tables.has(chart.id))); drawChart(chart, body, legend); });
      head.append(text, toggle);
      const legend = make('div', 'legend-row'); const body = make('div', 'chart-body');
      card.append(head, legend, body);
      return {chart, card, body, legend};
    });
    // Attach first: drawColumns measures the body width, which is zero while detached.
    els.chartGrid.replaceChildren(...cards.map(c => c.card));
    for (const c of cards) drawChart(c.chart, c.body, c.legend);
  }
  function drawChart(chart, body, legend) {
    const data = chart.data();
    const present = chart.series.filter(s => data.categories.some(c => data.value(c.key, s.key) > 0));
    legend.replaceChildren(); legend.hidden = present.length < 2;
    for (const s of present) { const item = make('span'); const swatch = make('i', 'legend-swatch'); swatch.style.background = s.color; item.append(swatch, document.createTextNode(s.label)); legend.append(item); }
    body.replaceChildren();
    if (!data.categories.length) { body.append(make('p', 'empty-panel', 'No diagrams in scope.')); return; }
    if (state.tables.has(chart.id)) { body.append(chartTable(chart, data, present)); return; }
    drawColumns(body, {
      categories:data.categories, series:present, value:data.value, categoryTitle:data.categoryTitle,
      selected:chart.perCrossing && state.crossing !== '' ? Number(state.crossing) : null,
      onSelect:chart.perCrossing ? cat => { state.crossing = String(cat) === state.crossing ? '' : String(cat); state.showAllGroups = false; render(); } : null,
      ariaLabel:`${chart.title}. ${data.categories.map(c => `${data.categoryTitle(c.key)}: ${fmt(present.reduce((s, ser) => s + data.value(c.key, ser.key), 0))}`).join('; ')}.`,
    });
  }
  function chartTable(chart, data, present) {
    const table = make('table', 'chart-table'); const thead = make('thead'); const hr = make('tr');
    hr.append(make('th', '', chart.perCrossing ? 'Crossings' : 'Writhe'), ...present.map(s => make('th', '', s.label)));
    if (present.length > 1) hr.append(make('th', '', 'Total'));
    thead.append(hr); table.append(thead);
    const tbody = make('tbody'); const totals = Object.fromEntries(present.map(s => [s.key, 0])); let grand = 0;
    for (const c of data.categories) {
      const tr = make('tr'); tr.append(make('td', '', c.label)); let rowTotal = 0;
      for (const s of present) { const v = data.value(c.key, s.key); totals[s.key] += v; rowTotal += v; tr.append(make('td', '', fmt(v))); }
      if (present.length > 1) tr.append(make('td', '', fmt(rowTotal)));
      grand += rowTotal; tbody.append(tr);
    }
    table.append(tbody);
    const tfoot = make('tfoot'); const fr = make('tr'); fr.append(make('td', '', 'Total'), ...present.map(s => make('td', '', fmt(totals[s.key])))); if (present.length > 1) fr.append(make('td', '', fmt(grand))); tfoot.append(fr); table.append(tfoot);
    return table;
  }
  function niceScale(max) {
    if (!(max > 0)) return {max:1, ticks:[0, 1]};
    const raw = max / 4; const magnitude = 10 ** Math.floor(Math.log10(raw)); let step = magnitude * 10;
    for (const f of [1, 2, 2.5, 5, 10]) { if (max / (f * magnitude) <= 5) { step = f * magnitude; break; } }
    const top = Math.ceil(max / step) * step; const ticks = []; for (let t = 0; t <= top + 1e-9; t += step) ticks.push(Math.round(t * 100) / 100);
    return {max:top, ticks};
  }
  const compact = n => n >= 1000 ? `${(n / 1000).toFixed(n % 1000 === 0 ? 0 : 1)}K` : String(n);
  const roundedTop = (x, y, w, h, r) => `M${x} ${y + r}a${r} ${r} 0 0 1 ${r} ${-r}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${h - r}h${-w}z`;
  function drawColumns(host, opts) {
    const width = Math.max(280, host.clientWidth || host.parentElement?.clientWidth || 0); const height = 240;
    const m = {top:26, right:10, bottom:30, left:42}; const plotW = width - m.left - m.right; const plotH = height - m.top - m.bottom; const baseline = m.top + plotH;
    const totals = opts.categories.map(c => opts.series.reduce((s, ser) => s + (opts.value(c.key, ser.key) || 0), 0));
    const maxTotal = Math.max(0, ...totals); const scale = niceScale(maxTotal); const y = v => baseline - v / scale.max * plotH;
    const svg = svgEl('svg', {viewBox:`0 0 ${width} ${height}`, width, height, role:'img', 'aria-label':opts.ariaLabel, class:'chart-svg'});
    const label = (x, yy, textValue, cls, anchor) => { const t = svgEl('text', {x, y:yy, class:cls, 'text-anchor':anchor}); t.textContent = textValue; return t; };
    for (const t of scale.ticks) { svg.append(svgEl('line', {x1:m.left, x2:width - m.right, y1:y(t), y2:y(t), class:t === 0 ? 'axis-line' : 'grid-line'}), label(m.left - 8, y(t) + 3.5, compact(t), 'tick-label', 'end')); }
    const band = plotW / opts.categories.length; const barW = Math.min(24, Math.max(6, Math.round(band * 0.6))); const maxIndex = totals.indexOf(maxTotal);
    opts.categories.forEach((cat, i) => {
      const x0 = m.left + band * i; const x = x0 + (band - barW) / 2; const selected = opts.selected !== null && Number(opts.selected) === Number(cat.key);
      const g = svgEl('g', {class:`column${opts.selected !== null && !selected ? ' is-dim' : ''}${selected ? ' is-selected' : ''}`});
      if (selected) g.append(svgEl('rect', {x:x0 + 1, y:m.top - 6, width:band - 2, height:plotH + 6, rx:4, class:'select-band'}));
      let acc = 0; const present = opts.series.filter(s => (opts.value(cat.key, s.key) || 0) > 0);
      present.forEach((s, si) => {
        const v = opts.value(cat.key, s.key); const yTop = y(acc + v); const yBottom = si > 0 ? y(acc) - 2 : y(acc); acc += v;
        const h = Math.max(1, yBottom - yTop); const top = yBottom - h; const isTop = si === present.length - 1;
        const shape = isTop && h >= 5 ? svgEl('path', {d:roundedTop(x, top, barW, h, 4), class:'segment'}) : svgEl('rect', {x, y:top, width:barW, height:h, class:'segment'});
        shape.style.fill = s.color; g.append(shape);
      });
      if (totals[i] > 0 && (i === maxIndex || selected)) g.append(label(x + barW / 2, y(totals[i]) - 6, fmt(totals[i]), 'cap-label', 'middle'));
      g.append(label(x0 + band / 2, baseline + 16, cat.label, 'x-label', 'middle'));
      const rows = present.map(s => ({label:s.label, color:s.color, value:opts.value(cat.key, s.key)}));
      const title = opts.categoryTitle(cat.key); const total = totals[i];
      const summary = `${title}: ${rows.length > 1 ? rows.map(r => `${r.label} ${fmt(r.value)}`).join(', ') + `, total ${fmt(total)}` : plural(total, 'diagram')}`;
      const hit = svgEl('rect', {x:x0, y:m.top - 8, width:band, height:plotH + 8 + 22, class:'hit', tabindex:0, role:opts.onSelect ? 'button' : 'img', 'aria-label':opts.onSelect ? `${summary}. ${selected ? 'Clear crossing filter' : 'Scope the page to this crossing number'}.` : summary});
      if (opts.onSelect) hit.setAttribute('aria-pressed', String(selected));
      const show = event => showTooltip(event, title, rows, total);
      hit.addEventListener('pointerenter', show); hit.addEventListener('pointermove', show); hit.addEventListener('pointerleave', hideTooltip);
      hit.addEventListener('focus', show); hit.addEventListener('blur', hideTooltip);
      if (opts.onSelect) { hit.addEventListener('click', () => opts.onSelect(cat.key)); hit.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); opts.onSelect(cat.key); } }); }
      g.append(hit); svg.append(g);
    });
    host.append(svg);
  }
  function showTooltip(event, title, rows, total) {
    const tip = els.tooltip; tip.replaceChildren(make('b', '', title));
    for (const r of rows) { const row = make('div', 'tt-row'); const name = make('span'); const swatch = make('i', 'legend-swatch'); swatch.style.background = r.color; name.append(swatch, document.createTextNode(r.label)); row.append(name, make('span', '', fmt(r.value))); tip.append(row); }
    if (rows.length > 1) { const row = make('div', 'tt-row tt-total'); row.append(make('span', '', 'Total'), make('span', '', fmt(total))); tip.append(row); }
    tip.hidden = false;
    const rect = event.currentTarget.getBoundingClientRect();
    const px = event.clientX ?? (rect.left + rect.width / 2); const py = event.clientY ?? rect.top;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = `${Math.min(px + 14, window.innerWidth - w - 8)}px`; tip.style.top = `${py + 16 + h > window.innerHeight ? py - h - 10 : py + 16}px`;
  }
  function hideTooltip() { els.tooltip.hidden = true; }
  let resizeFrame = 0;
  new ResizeObserver(() => { if (state.loading) return; cancelAnimationFrame(resizeFrame); resizeFrame = requestAnimationFrame(renderCharts); }).observe(els.chartGrid);

  // Shared invariant values ----------------------------------------------------------
  function collisionGroups(records, keys, mode) {
    const used = mode === JOINT ? keys : keys.filter(k => k.key === mode);
    const groups = new Map(); let missing = 0;
    for (const r of records) {
      const values = used.map(k => invariantValue(r, k.key));
      if (!values.length || values.some(v => v === null)) { missing++; continue; }
      const key = JSON.stringify(values); if (!groups.has(key)) groups.set(key, {values, members:[]}); groups.get(key).members.push(r);
    }
    const minCrossing = g => Math.min(...g.members.map(m => Number(m.crossings)));
    const shared = [...groups.values()].filter(g => g.members.length > 1);
    for (const g of shared) g.members.sort(byCrossingThenId);
    shared.sort((a, b) => b.members.length - a.members.length || minCrossing(a) - minCrossing(b) || keySort(a.members[0], b.members[0]));
    return {used, missing, valued:records.length - missing, distinct:groups.size, shared, inShared:shared.reduce((s, g) => s + g.members.length, 0), largest:shared[0]?.members.length || 0, spanning:shared.filter(g => new Set(g.members.map(m => Number(m.crossings))).size > 1).length};
  }
  function renderCollisions() {
    const keys = invariantKeys(); const scoped = scopedRecords();
    const modes = keys.length > 1 ? [...keys, {key:JOINT, label:'All invariants jointly'}] : keys;
    if (!modes.some(mode => mode.key === state.invariant)) state.invariant = modes.length > 1 ? JOINT : (modes[0]?.key || JOINT);
    els.invariantMode.replaceChildren(...modes.map(mode => { const b = make('button', '', mode.label); b.type = 'button'; b.setAttribute('aria-pressed', String(mode.key === state.invariant)); b.addEventListener('click', () => { state.invariant = mode.key; state.showAllGroups = false; render(); }); return b; }));
    els.invariantMode.hidden = modes.length < 2;
    els.collisionBody.replaceChildren(); els.collisionActions.replaceChildren(); els.collisionStats.replaceChildren();
    if (!keys.length) { els.collisionBody.append(make('p', 'empty-panel', 'No invariant keys are declared for this space.')); return; }
    const result = collisionGroups(scoped, keys, state.invariant);
    const stat = (label, value) => { const wrap = make('div'); wrap.append(make('dt', '', label), make('dd', '', fmt(value))); return wrap; };
    els.collisionStats.append(stat('Diagrams with values', result.valued), stat('Distinct values', result.distinct), stat('Values shared by 2 or more', result.shared.length), stat('Diagrams in shared groups', result.inShared), stat('Largest group', result.largest), stat('Groups spanning crossing numbers', result.spanning), stat('Diagrams missing a value', result.missing));
    if (!result.shared.length) { const p = make('p', 'empty-panel'); p.append(make('b', '', 'No shared values.'), document.createTextNode(` Every ${state.space} diagram in scope with a stored value has a distinct ${state.invariant === JOINT ? 'combination of invariant values' : result.used[0].label.toLowerCase()}.`)); els.collisionBody.append(p); return; }
    const visible = state.showAllGroups ? result.shared : result.shared.slice(0, GROUP_PREVIEW);
    const scroll = make('div', 'table-scroll'); const table = make('table', 'data-table'); const thead = make('thead'); const hr = make('tr');
    hr.append(make('th', 'num', '#'), make('th', 'num', 'Diagrams'), make('th', '', 'Members'), make('th', '', state.invariant === JOINT ? 'Stored values' : result.used[0].label));
    thead.append(hr); table.append(thead);
    const tbody = make('tbody');
    visible.forEach((group, i) => {
      const tr = make('tr'); tr.append(make('td', 'num', String(i + 1)), make('td', 'num', String(group.members.length)));
      const members = make('td'); const list = make('div', 'member-list');
      for (const m of group.members) { const chip = make('a', `id-chip ${labelClass(m.labelColor)}`); chip.href = atlasHref(m.space, m.id); chip.title = `${m.id} · ${crossingLabel(m.crossings)} · ${titleCase(m.status)}`; const name=make('span','knotoid-name',prettyId(m.id));if(/^\d+_\d+$/.test(m.id)&&window.KnotoidMath)window.KnotoidMath.render(name,m.id,m.id.replace(/_(\d+)$/, '_{$1}'));chip.append(make('i', `label-mark ${['red', 'blue'].includes(m.labelColor) ? m.labelColor : ''}`),name); if (m.status !== 'prime') chip.append(make('small', '', titleCase(m.status))); list.append(chip); }
      members.append(list); tr.append(members);
      const valueCell = make('td', 'value-cell');
      group.values.forEach((v, vi) => { const line = make('div'); if (result.used.length > 1) line.append(make('span', 'value-key', `${result.used[vi].label}:`)); const math=make('span','',v.trim()); line.append(math); if(window.KnotoidMath)window.KnotoidMath.render(math,v); valueCell.append(line); });
      tr.append(valueCell); tbody.append(tr);
    });
    table.append(tbody); scroll.append(table); els.collisionBody.append(scroll);
    if (result.shared.length > GROUP_PREVIEW) { const more = make('button', 'button button-quiet', state.showAllGroups ? `Show first ${GROUP_PREVIEW} groups` : `Show all ${fmt(result.shared.length)} groups`); more.type = 'button'; more.addEventListener('click', () => { state.showAllGroups = !state.showAllGroups; renderCollisions(); }); els.collisionActions.append(more); }
    const download = make('button', 'button button-quiet', 'Download groups JSON'); download.type = 'button';
    download.addEventListener('click', () => downloadJson(`${state.space}-shared-${state.invariant === JOINT ? 'joint' : state.invariant}${state.crossing === '' ? '' : `-${state.crossing}-crossings`}.json`, {
      schemaVersion:1, space:state.space, crossings:state.crossing === '' ? null : Number(state.crossing), invariants:result.used.map(k => k.key),
      meaning:'Diagrams grouped by identical stored invariant strings. Candidate groupings only; equal invariants do not establish equivalence and change no classification status.',
      groups:result.shared.map(g => ({size:g.members.length, values:Object.fromEntries(result.used.map((k, i) => [k.key, g.values[i]])), members:g.members.map(m => ({id:m.id, crossings:m.crossings, status:m.status}))})),
    }));
    els.collisionActions.append(download);
  }
  function downloadJson(name, data) { const blob = new Blob([JSON.stringify(data, null, 2) + '\n'], {type:'application/json'}); const url = URL.createObjectURL(blob); const a = make('a'); a.href = url; a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000); }

  // Datasets and provenance ----------------------------------------------------------
  function renderDatasets() {
    const table = make('table', 'data-table'); const thead = make('thead'); const hr = make('tr');
    hr.append(make('th', '', 'Dataset'), make('th', '', 'Space'), make('th', 'num', 'Declared max'), make('th', 'num', 'Records'), make('th', '', 'Crossings loaded'), make('th', '', 'Invariants'), make('th', '', 'State'));
    thead.append(hr); table.append(thead); const tbody = make('tbody');
    for (const {descriptor, records, error} of state.datasets) {
      const tr = make('tr'); const name = make('td'); name.append(make('strong', '', descriptor.title || descriptor.id), make('br'), make('code', '', descriptor.path));
      const range = crossingValues(records);
      tr.append(name, make('td', '', titleCase(descriptor.space)), make('td', 'num', descriptor.coverage?.maxCrossings ?? '—'), make('td', 'num', fmt(records.length)), make('td', '', range.length ? `${range[0]}–${range[range.length - 1]}` : '—'), make('td', '', (descriptor.invariants || []).map(i => i.label || i.key).join(', ') || '—'), make('td', error ? 'state-error' : 'state-ok', error ? `Failed: ${error}` : 'Loaded'));
      tbody.append(tr);
    }
    table.append(tbody); els.datasetsBody.replaceChildren(table);
  }
  function renderProvenance() {
    const root = els.provenanceBody; root.replaceChildren();
    const p = state.provenance;
    if (!p || typeof p !== 'object') { root.append(make('p', 'empty-panel', 'No provenance file is available at data/provenance.json.')); return; }
    const grid = make('div', 'provenance-grid'); const left = make('div'); const right = make('div');
    const sources = Object.entries(p.sources || {});
    if (sources.length) {
      left.append(make('h3', '', `Sources · ${sources.length}`)); const scroll = make('div', 'table-scroll'); const table = make('table', 'data-table'); const thead = make('thead'); const hr = make('tr'); hr.append(make('th', '', 'Key'), make('th', '', 'File'), make('th', '', 'SHA-256')); thead.append(hr); table.append(thead); const tbody = make('tbody');
      for (const [key, src] of sources) { const tr = make('tr'); const hash = make('code', '', src?.sha256 ? `${src.sha256.slice(0, 16)}…` : '—'); if (src?.sha256) hash.title = src.sha256; tr.append(make('td', '', key), make('td', '', src?.file || '—'), make('td')); tr.lastChild.append(hash); tbody.append(tr); }
      table.append(tbody); scroll.append(table); left.append(scroll);
    }
    if (Array.isArray(p.methodNotes) && p.methodNotes.length) { right.append(make('h3', '', 'Method notes')); const ul = make('ul', 'note-list'); for (const note of p.methodNotes) ul.append(make('li', '', String(note))); right.append(ul); }
    const reconciliation = p.catalogueReconciliation;
    if (reconciliation && typeof reconciliation === 'object') {
      const h = make('h3', '', 'Catalogue reconciliation'); h.style.marginTop = '18px'; right.append(h); const dl = make('dl', 'kv-list');
      for (const [key, value] of Object.entries(reconciliation)) {
        const row = make('div'); row.append(make('dt', '', titleCase(key)));
        const text = typeof value === 'boolean' ? (value ? 'Yes' : 'No') : value && typeof value === 'object' ? Object.entries(value).map(([k, v]) => `${titleCase(k)} ${fmt(v)}`).join(' · ') : String(value);
        row.append(make('dd', '', text)); dl.append(row);
      }
      right.append(dl);
    }
    grid.append(left, right); root.append(grid);
  }

  // Events ---------------------------------------------------------------------------
  els.crossingFilter.addEventListener('change', () => { state.crossing = els.crossingFilter.value; state.showAllGroups = false; render(); });
  els.resetFilters.addEventListener('click', () => { state.crossing = ''; state.showAllGroups = false; const keys = invariantKeys(); state.invariant = keys.length > 1 ? JOINT : (keys[0]?.key || JOINT); render(); });
  document.querySelectorAll('[data-space]').forEach(button => button.addEventListener('click', () => { const space = button.dataset.space; if (space === state.space || button.disabled) return; state.space = space; state.crossing = ''; state.showAllGroups = false; const keys = invariantKeys(); state.invariant = keys.length > 1 ? JOINT : (keys[0]?.key || JOINT); render(); }));
  window.addEventListener('popstate', () => { if (state.loading) return; readHash(); render(); });
  window.addEventListener('scroll', hideTooltip, {passive:true});
  loadAll().catch(error => { state.loading = false; els.overview.classList.remove('is-loading'); els.overview.setAttribute('aria-busy', 'false'); els.coverageLine.textContent = 'Catalogue unavailable'; setNotice(`${error.message} Check that the site is being served with its data/manifest.json file.`, true); });
})();
