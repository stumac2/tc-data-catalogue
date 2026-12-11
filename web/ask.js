// Narrative search: describe what you want to know, get catalogue records back.
// Sits alongside the keyword search rather than replacing it - keyword search
// is deterministic and should stay that way for anyone who knows what they want.
//
// Depends on card(), esc() and CFG from app.js, which loads first.

const ASK = { thread: [], busy: false };

function askEl(id){ return document.getElementById(id); }

function askBubble(role, html){
  const d = document.createElement('div');
  d.className = 'ask-turn ask-' + role;
  d.innerHTML = html;
  askEl('askThread').appendChild(d);
  d.scrollIntoView({behavior:'smooth', block:'nearest'});
  return d;
}

function askReset(){
  ASK.thread = [];
  askEl('askThread').innerHTML = '';
  askEl('askThread').hidden = true;
  askEl('askInput').value = '';
  askEl('askReset').hidden = true;
}

async function askSend(text){
  if(ASK.busy) return;
  const q = (text || askEl('askInput').value || '').trim();
  if(!q) return;

  if(!CFG.ASK_URL){
    askEl('askThread').hidden = false;
    askBubble('error', 'Narrative search is not switched on for this site yet. '
      + 'The keyword search above still works.');
    return;
  }

  ASK.busy = true;
  askEl('askThread').hidden = false;
  askEl('askReset').hidden = false;
  askEl('askInput').value = '';
  askBubble('user', esc(q));
  ASK.thread.push({role:'user', content:q});

  const thinking = askBubble('bot', '<span class="ask-dots"><i></i><i></i><i></i></span>');

  try{
    const r = await fetch(CFG.ASK_URL, {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({messages: ASK.thread})
    });
    const data = await r.json().catch(()=>({error:'bad response'}));

    if(!r.ok || data.error){
      thinking.className = 'ask-turn ask-error';
      thinking.innerHTML = esc(data.summary || 'That did not work. The keyword search above still does.');
      return;
    }

    if(data.mode === 'question'){
      thinking.className = 'ask-turn ask-bot';
      thinking.innerHTML = `<p class="ask-q">${esc(data.question)}</p>`;
      ASK.thread.push({role:'assistant', content:data.question});
      askEl('askInput').placeholder = 'Your answer…';
      askEl('askInput').focus();
      return;
    }

    // picks: look each key up in the catalogue and render the normal card
    const recs = await askResolve(data.picks.map(p=>p.key));
    const byKey = new Map(recs.map(r=>[r.external_key || r.portal_layer_id || String(r.id), r]));

    let html = data.summary ? `<p class="ask-sum">${esc(data.summary)}</p>` : '';
    if(!data.picks.length){
      html += `<p class="ask-none">Nothing in the catalogue answers that. `
        + `If you know of a source that would, you can ask for it to be added.</p>`;
    }
    data.picks.forEach(p=>{
      const rec = byKey.get(p.key);
      if(!rec) return;
      html += `<div class="ask-pick"><p class="ask-why">${esc(p.why)}</p>${card(rec)}</div>`;
    });
    thinking.className = 'ask-turn ask-bot';
    thinking.innerHTML = html;
    ASK.thread.push({role:'assistant', content:(data.summary||'') + ' ' +
      data.picks.map(p=>p.key).join(', ')});
    askEl('askInput').placeholder = 'Ask something else…';
  }catch(err){
    thinking.className = 'ask-turn ask-error';
    thinking.innerHTML = 'Could not reach the search service. The keyword search above still works.';
  }finally{
    ASK.busy = false;
  }
}

// Fetch the full records for the keys the model returned, so the cards carry
// the same fields as a keyword search result rather than a thinner copy.
async function askResolve(keys){
  if(!keys.length) return [];
  if(!LIVE){
    const {records} = await loadDemo();
    return records.filter(r=>keys.includes(r.external_key||r.portal_layer_id||String(r.id)));
  }
  const inList = '(' + keys.map(k=>'"'+k.replace(/"/g,'')+'"').join(',') + ')';
  const cols = 'id,title,description,theme,keywords,spatial_resolution,time_start,time_end,'
             + 'source_code,access_url,format,licence,sensitivity,availability,portal_layer_id,'
             + 'origin,unit,catalogue_class,external_key';
  const url = `${CFG.SUPABASE_URL}/rest/v1/dataset?select=${cols}`
            + `&or=(external_key.in.${inList},portal_layer_id.in.${inList})`;
  const r = await fetch(url, {headers:{apikey:CFG.SUPABASE_ANON_KEY,
    Authorization:`Bearer ${CFG.SUPABASE_ANON_KEY}`}});
  if(!r.ok) return [];
  const rows = await r.json();
  return rows.map(x=>({...x, theme_label:THEME_LABEL[x.theme], source_label:x.source_code,
                       geo_codes:['MYS']}));
}

function askKey(e){ if(e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); askSend(); } }
