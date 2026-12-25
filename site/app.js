(() => {
  'use strict';

  const PAGE_SIZE = 48;
  const manifestUrl = new URL('data/manifest.json', document.baseURI);
  const camelKey = id => id.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
  const els = Object.fromEntries(['search','crossing-filter','status-filter','sort-filter','reset-filters','export-filtered','result-count','coverage-line','footer-coverage','card-grid','empty-state','pagination','previous-page','next-page','page-label','notice','record-dialog','dialog-content'].map(id => [camelKey(id), document.getElementById(id)]));
  const state = { manifest:null, records:[], descriptors:[], space:'planar', requestedSpace:'planar', search:'', crossing:'', status:'', sort:'cross-asc', page:1, selected:null, returnFocus:null, loading:true };
  let latestLoad = 0;
  let ignoreNextDialogCloseHash = false;

  const titleCase = value => String(value || '').replaceAll('_',' ').replace(/\b\w/g, c => c.toUpperCase());
  const safeText = value => value === null || value === undefined || value === '' ? 'Not available' : String(value);
  const crossingLabel = value => `${safeText(value)} ${Number(value) === 1 ? 'crossing' : 'crossings'}`;
  const normalize = value => String(value ?? '').toLocaleLowerCase();
  const byId = new Intl.Collator(undefined, {numeric:true, sensitivity:'base'});
  const keySort = (a,b) => byId.compare(a.id,b.id);
  const make = (tag, className, text) => { const el = document.createElement(tag); if (className) el.className = className; if (text !== undefined) el.textContent = text; return el; };
  const setNotice = (message, error=false) => { els.notice.textContent = message || ''; els.notice.hidden = !message; els.notice.classList.toggle('error', error); };
  const datasetUrl = descriptor => new URL(descriptor.path, manifestUrl);
  const recordImageUrl = record => {
    if (!record.diagram) return '';
    const image = new URL(record.diagram, document.baseURI);
    const assetRoot = new URL('assets/', document.baseURI);
    return image.origin === assetRoot.origin && image.pathname.startsWith(assetRoot.pathname) ? image.href : '';
  };
  const prettyId = id => String(id).replace(/_(\d+)$/, (_, digits) => digits.replace(/\d/g, d => '₀₁₂₃₄₅₆₇₈₉'[Number(d)]));
  const coloredId = (id, color, className, tag='span') => {
    const node=make(tag, `${className} label-${['black','red','blue'].includes(color) ? color : 'black'}`, prettyId(id));
    if (/^\d+_\d+$/.test(id) && window.KnotoidMath) window.KnotoidMath.render(node,id,id.replace(/_(\d+)$/, '_{$1}'));
    return node;
  };
  const kindLabel = record => record.knotType ? 'Knot type' : 'Proper knotoid';
  const descriptorsForSpace = space => state.descriptors.filter(d => d.space === space);

  async function loadManifest() {
    const response = await fetch(manifestUrl, {headers:{Accept:'application/json'}});
    if (!response.ok) throw new Error(`Manifest request failed (${response.status}).`);
    const data = await response.json();
    if (!data || data.schemaVersion !== 1 || !Array.isArray(data.datasets)) throw new Error('The catalogue manifest has an unsupported format.');
    state.manifest = data;
    state.descriptors = data.datasets.filter(d => d && typeof d.path === 'string' && ['planar','spherical'].includes(d.space));
    if (!state.descriptors.length) throw new Error('No planar or spherical datasets are listed in the manifest.');
    const hashSpace = new URLSearchParams(location.hash.slice(1)).get('space');
    if (hashSpace === 'spherical' && state.descriptors.some(d => d.space === 'spherical')) state.space = 'spherical';
    await loadSpace(state.space);
    syncControlsFromHash();
  }

  async function loadSpace(space) {
    const requestId = ++latestLoad;
    state.requestedSpace = space;
    state.loading = true; els.cardGrid.setAttribute('aria-busy','true'); renderCards();
    const descriptors = descriptorsForSpace(space);
    if (!descriptors.length) {
      state.records = []; state.loading = false; state.space = space; els.cardGrid.setAttribute('aria-busy','false');
      setNotice(`No ${space} catalogue is available in the manifest.`); updateSpaceButtons(); render(); return;
    }
    setNotice('');
    const settled = await Promise.allSettled(descriptors.map(async descriptor => {
      const url = datasetUrl(descriptor);
      const response = await fetch(url, {headers:{Accept:'application/json'}});
      if (!response.ok) throw new Error(`${descriptor.title || descriptor.id}: request failed (${response.status}).`);
      const payload = await response.json();
      if (!payload || payload.schemaVersion !== 1 || !Array.isArray(payload.records)) throw new Error(`${descriptor.title || descriptor.id}: unsupported dataset format.`);
      return {descriptor, url, records:payload.records};
    }));
    if (requestId !== latestLoad) return;
    const merged = []; const errors = [];
    settled.forEach(result => {
      if (result.status === 'rejected') { errors.push(result.reason?.message || 'A dataset could not be loaded.'); return; }
      for (const record of result.value.records) {
        if (!record || record.space !== space || typeof record.id !== 'string') continue;
        merged.push({...record, _datasetUrl:result.value.url.href, _descriptor:result.value.descriptor});
      }
    });
    state.records = merged; state.space = space; state.loading = false; state.page = 1;
    els.cardGrid.setAttribute('aria-busy','false'); updateSpaceButtons();
    setNotice(errors.length ? `Some catalogue files could not be loaded: ${errors.join(' ')}` : '', errors.length > 0);
    render();
  }

  function currentRecords() {
    const q = normalize(state.search.trim());
    return state.records.filter(r => {
      if (state.crossing !== '' && Number(r.crossings) !== Number(state.crossing)) return false;
      if (state.status && r.status !== state.status) return false;
      if (!q) return true;
      const gauss = r.gauss || {};
      if (/^\d+_\d+$/.test(q)) return r.id === q;
      const invariantStrings = Object.values(r.invariants || {}).flatMap(item => item && typeof item === 'object' ? [item.value, item.source, item.match] : [item]);
      return [r.id,r.status,r.space, r.knotType === true ? 'knot' : '', JSON.stringify(gauss.visits ?? ''),gauss.signs,JSON.stringify(gauss.exterior ?? ''),...invariantStrings].some(v => normalize(v).includes(q));
    }).sort((a,b) => {
      if (state.sort === 'cross-desc') return Number(b.crossings)-Number(a.crossings) || keySort(a,b);
      if (state.sort === 'name') return keySort(a,b);
      return Number(a.crossings)-Number(b.crossings) || keySort(a,b);
    });
  }

  function render() {
    const records = currentRecords(); const pages = Math.max(1, Math.ceil(records.length/PAGE_SIZE));
    if (state.page > pages) state.page = pages;
    const from = (state.page-1)*PAGE_SIZE;
    const visible = records.slice(from, from+PAGE_SIZE);
    els.resultCount.textContent = state.loading ? 'Loading diagrams…' : `${records.length.toLocaleString()} ${records.length === 1 ? 'diagram' : 'diagrams'}${records.length ? ` · ${from+1}–${from+visible.length}` : ''}`;
    els.cardGrid.setAttribute('aria-busy', String(state.loading));
    renderCards(visible);
    els.emptyState.hidden = state.loading || records.length > 0;
    els.pagination.hidden = records.length <= PAGE_SIZE || state.loading;
    els.pageLabel.textContent = `Page ${state.page} of ${pages}`;
    els.previousPage.disabled = state.page <= 1; els.nextPage.disabled = state.page >= pages;
    els.exportFiltered.disabled = state.loading || records.length === 0;
    updateCoverage(records.length);
    populateCrossingOptions();
  }

  function renderCards(records=currentRecords().slice(0,PAGE_SIZE)) {
    els.cardGrid.replaceChildren();
    if (state.loading) {
      for (let i=0;i<8;i++) { const skeleton=make('div','skeleton-card'); skeleton.setAttribute('aria-hidden','true'); els.cardGrid.append(skeleton); }
      return;
    }
    const frag=document.createDocumentFragment();
    for(const record of records) frag.append(makeCard(record));
    els.cardGrid.append(frag);
  }

  function makeCard(record) {
    const button=make('button','record-card'); button.type='button'; button.setAttribute('aria-label',`${record.id}, ${crossingLabel(record.crossings)}, ${titleCase(record.status)}. Open details.`);
    const frame=make('span','diagram-frame');
    const src=recordImageUrl(record);
    if(src){const img=make('img');img.src=src;img.alt=`Diagram ${record.id}`;img.loading='lazy';img.decoding='async';img.addEventListener('error',()=>{img.remove();frame.append(make('span','diagram-placeholder','∿'));},{once:true});frame.append(img)} else frame.append(make('span','diagram-placeholder','∿'));
    const body=make('span','record-body'); const heading=make('span','record-heading');
    heading.append(make('span',`label-mark ${record.labelColor || 'black'}`),coloredId(record.id,record.labelColor,'record-id'),make('span','record-label',titleCase(record.status)));
    const meta=make('span','record-meta');meta.append(make('span','',crossingLabel(record.crossings)),make('strong','',kindLabel(record)));
    const inv=make('span','record-invariant'); const entries=Object.entries(record.invariants||{}); const first=entries.find(([,v])=>v && (typeof v !== 'object' || v.value !== null && v.value !== undefined)) || entries[0];
    const value=make('span','',first ? safeText(first[1] && typeof first[1]==='object' ? first[1].value : first[1]) : 'Not available');
    inv.append(make('b','',first ? first[0].replaceAll('_',' ') : 'Invariant'),value);
    if(first && first[1] && typeof first[1]==='object' && window.KnotoidMath) window.KnotoidMath.render(value, first[1].value, first[1].tex);
    body.append(heading,meta,inv);button.append(frame,body);button.addEventListener('click',()=>openRecord(record,button));return button;
  }

  function renderDetail(record) {
    const root=els.dialogContent;root.replaceChildren();
    const top=make('div','detail-top');const titleBlock=make('div');titleBlock.append(make('p','detail-kicker',record.space==='planar'?'Planar diagram':'Spherical diagram'));
    const titleWrap=make('div','detail-id-wrap');const detailTitle=coloredId(record.id,record.labelColor,'detail-title','h2');detailTitle.id='dialog-title';titleWrap.append(make('span',`label-mark ${record.labelColor||'black'}`),detailTitle);titleBlock.append(titleWrap,make('p','detail-subtitle',`${crossingLabel(record.crossings)} · ${kindLabel(record)}`));
    top.append(titleBlock,make('span',`detail-status status-${record.status||''}`,titleCase(record.status)));root.append(top);
    const layout=make('div','detail-layout'); const left=make('div');const diagram=make('div','detail-diagram');const src=recordImageUrl(record);
    if(src){const img=make('img');img.src=src;img.alt=`Diagram ${record.id}`;img.addEventListener('error',()=>{img.remove();diagram.append(make('span','diagram-placeholder','∿'));},{once:true});diagram.append(img)}else diagram.append(make('span','diagram-placeholder','∿'));left.append(diagram);
    const actions=make('div','detail-actions');if(src){const full=make('a','button button-quiet','Open full-size SVG');full.href=src;full.target='_blank';full.rel='noopener';actions.append(full)}actions.append(actionButton('Copy invariant values',()=>copyInvariants(record)),actionButton('Copy Gauss code',()=>copyGauss(record)),actionButton('Download record JSON',()=>downloadRecord(record)));left.append(actions,make('p','copy-feedback',''));
    const right=make('div');
    const invPanel=make('section','detail-panel');invPanel.append(make('h3','','Invariants'));
    invPanel.append(make('p','invariant-description','Values refer to the displayed orientation. Reversal counts are labelled separately; equal values do not prove equivalence.'));const guide=make('a','invariant-guide','Definitions and conventions');guide.href='invariants.html';guide.target='_blank';guide.rel='noopener';invPanel.append(guide);const declared=record._descriptor?.invariants||[]; const descriptors=[...declared];
    for(const key of Object.keys(record.invariants||{})) if(!descriptors.some(d=>d.key===key)) descriptors.push({key,label:record.invariants[key]?.label||titleCase(key)});
    for(const descriptor of descriptors){const key=descriptor.key;const item=record.invariants?.[key];const row=make('p','math-value');const val=item && typeof item==='object'?item.value:item;const label=make('span','invariant-label',`${descriptor.label||titleCase(key)}`);const value=make('span','invariant-value',(val==null&&item?.status==='not_applicable')?'Not applicable':safeText(val));row.append(label,value);if(item&&typeof item==='object'&&item.description)row.append(make('span','invariant-description',item.description));if(val!==null&&val!==undefined&&window.KnotoidMath)window.KnotoidMath.render(value, val, item&&typeof item==='object'?item.tex:null);invPanel.append(row)}
    right.append(invPanel);
    const gauss=record.gauss||{}; const gaussPanel=make('section','detail-panel');gaussPanel.append(make('h3','', 'Gauss data'));
    addDetailRow(gaussPanel,'Visits',Array.isArray(gauss.visits)?gauss.visits.join(' '):safeText(gauss.visits));addDetailRow(gaussPanel,'Signs',safeText(gauss.signs));
    if(record.space==='planar')addDetailRow(gaussPanel,'Exterior arcs',Array.isArray(gauss.exterior)?gauss.exterior.join(' '):safeText(gauss.exterior));
    right.append(gaussPanel);
    if(record.provenance){const provenance=make('section','detail-panel');provenance.append(make('h3','', 'Provenance'));addDetailRow(provenance,'Catalogue',safeText(record.provenance.catalogue));if(record.provenance.notes)addDetailRow(provenance,'Notes',safeText(record.provenance.notes));right.append(provenance)}
    const foot=make('div','detail-footer');foot.append(make('span','',`${record.space} space`),make('span','',crossingLabel(record.crossings)));if(record.space==='planar'&&record.sphericalRepresentative)foot.append(make('span','','Spherical representative'));right.append(foot);
    layout.append(left,right);root.append(layout);
  }
  function addDetailRow(parent,label,value){const row=make('p','');row.append(make('strong','',`${label}: `),document.createTextNode(safeText(value)));parent.append(row)}
  function actionButton(label,handler){const b=make('button','button button-quiet',label);b.type='button';b.addEventListener('click',handler);return b}
  async function copyText(text){try{await navigator.clipboard.writeText(text);feedback('Copied to clipboard.')}catch{const area=document.createElement('textarea');area.value=text;area.style.position='fixed';area.style.opacity='0';document.body.append(area);area.select();try{document.execCommand('copy');feedback('Copied to clipboard.')}catch{feedback('Copy is unavailable in this browser.')}area.remove()}}
  function feedback(message){const el=els.dialogContent.querySelector('.copy-feedback');if(el)el.textContent=message}
  function copyInvariants(record){const lines=Object.entries(record.invariants||{}).map(([key,item])=>`${key}: ${safeText(item&&typeof item==='object'?item.value:item)}`);copyText(lines.join('\n')||'No invariant values available.')}
  function copyGauss(record){const g=record.gauss||{};const parts=[`ID: ${record.id}`,`Visits: ${Array.isArray(g.visits)?g.visits.join(' '):safeText(g.visits)}`,`Signs: ${safeText(g.signs)}`];if(record.space==='planar')parts.push(`Exterior arcs: ${Array.isArray(g.exterior)?g.exterior.join(' '):safeText(g.exterior)}`);copyText(parts.join('\n'))}
  function downloadRecord(record){downloadJson(`${record.space}-${record.id}.json`,stripInternal(record))}
  function stripInternal(record){const clean={...record};delete clean._datasetUrl;delete clean._descriptor;return clean}
  function downloadJson(name,data){const blob=new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'});const url=URL.createObjectURL(blob);const a=make('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}
  function openRecord(record,trigger){state.selected=record;state.returnFocus=trigger;renderDetail(record);const params=new URLSearchParams();params.set('space',record.space);if(state.crossing)params.set('crossings',state.crossing);params.set('id',record.id);history.pushState({atlas:true},'',`#${params}`);if(!els.recordDialog.open)els.recordDialog.showModal()}
  function removeIdFromHash(){const params=new URLSearchParams(location.hash.slice(1));params.delete('id');if(!params.has('space'))params.set('space',state.space);const url=new URL(location.href);url.hash=params.toString();history.replaceState(history.state,'',url)}
  function closeRecord(){if(els.recordDialog.open)els.recordDialog.close();state.selected=null;removeIdFromHash();state.returnFocus?.focus();state.returnFocus=null}
  function updateSpaceButtons(){document.querySelectorAll('[data-space]').forEach(button=>{const active=button.dataset.space===state.space;button.classList.toggle('is-active',active);button.setAttribute('aria-pressed',String(active))});const canSpherical=descriptorsForSpace('spherical').length>0;document.querySelector('[data-space="spherical"]').disabled=!canSpherical;document.querySelector('[data-planar-only]').hidden=state.space!=='planar'}
  function populateCrossingOptions(){const values=[...new Set(state.records.map(r=>Number(r.crossings)).filter(Number.isFinite))].sort((a,b)=>a-b);const select=els.crossingFilter;const selected=state.crossing;select.replaceChildren(new Option('All crossings',''));for(const n of values)select.append(new Option(`${n} crossing${n===1?'':'s'}`,String(n)));select.value=selected}
  function updateCoverage(filteredCount) {
    const count = state.records.length;
    const max = Math.max(0, ...state.records.map(r => Number(r.crossings) || 0));
    els.coverageLine.textContent = count
      ? `${titleCase(state.space)} catalogue · ${count.toLocaleString()} diagrams · through ${max} crossings`
      : 'No records loaded';
    els.footerCoverage.textContent = `${filteredCount.toLocaleString()} shown · ${count.toLocaleString()} in ${state.space} catalogue`;
  }
  function writeCrossingFilter() {
    const params = new URLSearchParams({space:state.space});
    if (state.crossing) params.set('crossings',state.crossing);
    history.replaceState(history.state,'','#'+params);
  }
  function readCrossingFilter(params) {
    const value = params.get('crossings');
    const crossing = state.records.some(r => String(r.crossings) === value) ? value : '';
    if (state.crossing !== crossing) {
      state.crossing = crossing;
      state.page = 1;
    }
  }
  function resetFilters(){state.search='';state.crossing='';state.status='';state.sort='cross-asc';state.page=1;els.search.value='';els.crossingFilter.value='';els.statusFilter.value='';els.sortFilter.value='cross-asc';writeCrossingFilter();render()}
  function syncControlsFromHash(){const params=new URLSearchParams(location.hash.slice(1));const space=params.get('space');if(space==='planar'||space==='spherical')state.space=space;readCrossingFilter(params);const id=params.get('id');if(id){const record=state.records.find(r=>r.id===id);if(record){renderDetail(record);els.recordDialog.showModal()}}updateSpaceButtons();render()}

  els.search.addEventListener('input',()=>{state.search=els.search.value;state.page=1;render()});els.crossingFilter.addEventListener('change',()=>{state.crossing=els.crossingFilter.value;state.page=1;writeCrossingFilter();render()});els.statusFilter.addEventListener('change',()=>{state.status=els.statusFilter.value;state.page=1;render()});els.sortFilter.addEventListener('change',()=>{state.sort=els.sortFilter.value;state.page=1;render()});els.resetFilters.addEventListener('click',resetFilters);document.querySelector('[data-reset]').addEventListener('click',resetFilters);
  els.previousPage.addEventListener('click',()=>{if(state.page>1){state.page--;render();document.getElementById('catalogue').scrollIntoView({block:'start'})}});els.nextPage.addEventListener('click',()=>{state.page++;render();document.getElementById('catalogue').scrollIntoView({block:'start'})});
  els.exportFiltered.addEventListener('click',()=>{const records=currentRecords().map(stripInternal);downloadJson(`${state.space}-filtered-records.json`,{schemaVersion:1,space:state.space,count:records.length,records})});
  document.querySelectorAll('[data-space]').forEach(button=>button.addEventListener('click',async()=>{const space=button.dataset.space;if(space===state.requestedSpace||button.disabled)return;state.search='';state.crossing='';state.status='';state.sort='cross-asc';els.search.value='';els.statusFilter.value='';els.sortFilter.value='cross-asc';await loadSpace(space);if(space===state.space)history.replaceState(history.state,'',`#space=${space}`)}));
  els.recordDialog.querySelector('.dialog-close').addEventListener('click',closeRecord);els.recordDialog.addEventListener('click',event=>{if(event.target===els.recordDialog)closeRecord()});els.recordDialog.addEventListener('close',()=>{if(ignoreNextDialogCloseHash)ignoreNextDialogCloseHash=false;else if(location.hash.includes('id='))removeIdFromHash();state.selected=null;state.returnFocus?.focus();state.returnFocus=null});
  window.addEventListener('popstate',async()=>{const params=new URLSearchParams(location.hash.slice(1));const space=params.get('space')==='spherical'?'spherical':'planar';if(space!==state.space)await loadSpace(space);if(state.space!==space)return;if(els.recordDialog.open){ignoreNextDialogCloseHash=true;els.recordDialog.close()}state.selected=null;const prior=state.crossing;readCrossingFilter(params);if(state.crossing!==prior)render();const id=params.get('id');if(id){const record=state.records.find(r=>r.id===id);if(record){renderDetail(record);els.recordDialog.showModal()}}});
  window.addEventListener('keydown',event=>{if(event.key==='/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && !els.recordDialog.open){event.preventDefault();els.search.focus()}});
  loadManifest().catch(error=>{state.loading=false;els.cardGrid.setAttribute('aria-busy','false');els.cardGrid.replaceChildren();els.resultCount.textContent='Catalogue unavailable';els.coverageLine.textContent='';setNotice(`${error.message} Check that the site is being served with its data/manifest.json file.`,true);els.emptyState.hidden=true;els.exportFiltered.disabled=true;});
})();
