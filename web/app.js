// Catalogue search — Supabase-backed, with a bundled demo fallback.
const CFG = window.CATALOGUE_CONFIG || {};
const LIVE = !!CFG.SUPABASE_URL;
let DEMO = null;              // {records, places}
const THEME_LABEL = {placemaking:'Placemaking & Urban Design', climate:'Climate Resilience',
  social:'Social Resilience', heritage:'Heritage, Culture & Arts', activate:'Activate & Manage'};

async function sb(path, body){
  const r = await fetch(`${CFG.SUPABASE_URL}/rest/v1/${path}`, {
    method:'POST', headers:{'apikey':CFG.SUPABASE_ANON_KEY,
      'Authorization':`Bearer ${CFG.SUPABASE_ANON_KEY}`,'Content-Type':'application/json'},
    body: JSON.stringify(body||{})});
  if(!r.ok) throw new Error(await r.text());
  return r.json();
}
/* 138 of 203 records carry the portal's own URL in access_url, so "Open
   source" sent people to the Analytics Portal rather than to the publisher -
   and sat next to an "Open in portal" button going to the same place. Until
   those records carry a real upstream link, fall back to the source's own
   site from vocab_source, which covers all but the single 'other' record. */
var SRCURL=null;
async function sourceUrls(){
  if(SRCURL) return SRCURL;
  SRCURL={};
  if(LIVE){
    try{
      const r=await fetch(`${CFG.SUPABASE_URL}/rest/v1/vocab_source?select=code,url`,
        {headers:{apikey:CFG.SUPABASE_ANON_KEY, Authorization:`Bearer ${CFG.SUPABASE_ANON_KEY}`}});
      if(r.ok) (await r.json()).forEach(v=>{ if(v.url) SRCURL[v.code]=v.url; });
    }catch(e){}
  }
  return SRCURL;
}
function sourceHref(r){
  var u=r.access_url;
  if(u && CFG.PORTAL_URL && u.replace(/\/$/,'')===CFG.PORTAL_URL.replace(/\/$/,'')){
    u=(SRCURL&&SRCURL[r.source_code])||null;   /* portal link is not a source */
  }
  return u||null;
}
async function loadDemo(){ if(!DEMO){ DEMO = await (await fetch('demo-data.json')).json(); } return DEMO; }

// ── search ──────────────────────────────────────────────────────────────────
async function search(p){
  if(LIVE) return sb('rpc/search_datasets', {q:p.q||null, p_geo:p.geo||null, p_year:p.year||null,
    p_theme:p.theme||null, p_resolution:p.resolution||null, p_format:p.format||null, p_source:p.source||null,
    p_class:p.cls||null});
  const {records} = await loadDemo();
  const q = (p.q||'').toLowerCase().trim();
  return records.filter(r=>{
    if(r.status!=='approved') return false;
    if(q){ const hay=(r.title+' '+(r.description||'')+' '+(r.keywords||[]).join(' ')).toLowerCase();
           if(!hay.includes(q)) return false; }
    if(p.theme && r.theme!==p.theme) return false;
    if(p.resolution && r.spatial_resolution!==p.resolution) return false;
    if(p.format && r.format!==p.format) return false;
    if(p.source && r.source_code!==p.source) return false;
    if(p.cls && (r.catalogue_class||'portal')!==p.cls) return false;
    if(p.year){ const ys=r.time_start&&+r.time_start.slice(0,4), ye=r.time_end&&+r.time_end.slice(0,4);
      if(ys||ye){ if(p.year < (ys||p.year) || p.year > (ye||p.year)) return false; } }
    return true;
  }).map(r=>({...r, theme_label:THEME_LABEL[r.theme], source_label:r.source_code,
              geo_codes:(r.geo||['MYS'])}));
}
async function resolvePlace(term){
  if(LIVE) return sb('rpc/resolve_place', {term});
  const {places} = await loadDemo(); const t=term.toLowerCase();
  return places.filter(x=> x.name.toLowerCase().includes(t) ||
    (x.aliases||[]).some(a=>a.toLowerCase().includes(t))).slice(0,10);
}

// ── facets ──────────────────────────────────────────────────────────────────
async function facetValues(){
  const {records, places} = await loadDemo().catch(()=>({records:[],places:[]}));
  const uniq = (k)=>[...new Set((records||[]).map(r=>r[k]).filter(Boolean))].sort();
  return {
    themes: Object.entries(THEME_LABEL),
    resolutions: uniq('spatial_resolution'),
    formats: uniq('format'),
    sources: uniq('source_code'),
    // what kind of record it is: a layer the portal holds, or a published
    // source Think City does not hold. Labels rather than codes, because
    // "portal" and "external" mean nothing to someone searching for data.
    classes: [['portal','In the Analytics Portal'],['external','Published source']],
    places: places||[],
  };
}

// ── render ──────────────────────────────────────────────────────────────────
function card(r){
  const restricted = r.sensitivity==='restricted' || r.availability==='restricted';
  const gap = r.availability==='gap';
  const geo = (r.geo_codes||[]).includes('MYS') ? 'Malaysia' : (r.geo_codes||[]).join(', ');
  const yr = r.time_start ? (r.time_end && r.time_end.slice(0,4)!==r.time_start.slice(0,4)
      ? `${r.time_start.slice(0,4)}–${r.time_end.slice(0,4)}` : r.time_start.slice(0,4)) : '';
  const chips = [
    r.theme_label && `<span class="chip">${r.theme_label}</span>`,
    geo && `<span class="chip geo">${geo}${r.spatial_resolution?' · '+r.spatial_resolution:''}</span>`,
    yr && `<span class="chip year">${yr}</span>`,
    r.format && `<span class="chip">${r.format}</span>`,
    r.source_label && `<span class="chip">${r.source_label}</span>`,
    r.sensitivity && `<span class="chip ${restricted?'sens-restricted':''}">${r.sensitivity}</span>`,
    (r.catalogue_class==='external') && `<span class="chip cls-ext">published source</span>`,
  ].filter(Boolean).join('');
  let actions = '';
  if(gap || restricted){
    actions += `<button class="btn warn" onclick="openRequest('${enc(r.title)}')">${
      restricted?'Request access':'Request this data'}</button>`;
  } else {
    const href=sourceHref(r);
    if(href) actions += `<a class="btn ghost" href="${href}" target="_blank" rel="noopener">Open source ↗</a>`;
  }
  if(r.portal_layer_id){
    actions += `<a class="btn primary" target="_blank" rel="noopener"
      href="${CFG.PORTAL_URL}?layer=${encodeURIComponent(r.portal_layer_id)}">Open in portal ↗</a>`;
  }
  return `<div class="card-ds"><h2>${esc(r.title)}</h2>
    <p class="desc">${esc(r.description||'')}</p>
    <div class="chips">${chips}</div>
    <div class="actions">${actions}</div>
    ${restricted?`<div class="meta">Restricted — metadata shown, direct link withheld.</div>`:''}</div>`;
}
function esc(s){return (s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function enc(s){return (s||'').replace(/'/g,"\\'");}

function openRequest(q){
  const el = document.getElementById('reqModal');
  document.getElementById('reqQuery').value = q || document.getElementById('q').value || '';
  el.showModal();
}
async function submitRequest(e){
  e.preventDefault();
  const payload = {query_text:document.getElementById('reqQuery').value,
    requester:document.getElementById('reqWho').value, purpose:document.getElementById('reqWhy').value};
  if(LIVE){ try{ await sb('request', payload);}catch(err){} }
  document.getElementById('reqModal').close();
  document.getElementById('reqDone').style.display='block';
  setTimeout(()=>document.getElementById('reqDone').style.display='none', 4000);
}
