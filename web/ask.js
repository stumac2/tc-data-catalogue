// Narrative search: describe what you want to know, get catalogue records back.
// Sits alongside the keyword search rather than replacing it - keyword search
// is deterministic and should stay that way for anyone who knows what they want.
//
// Depends on card(), esc() and CFG from app.js, which loads first.

const ASK = { thread: [], busy: false, pending: false };

/* Routing for the single search box. A few words are a keyword search; a
   sentence is a question. The test is deliberately loose in one direction:
   a sentence wrongly sent to keyword search just returns poor matches, while
   keywords wrongly sent to the model cost money for a worse answer than the
   index would have given. So it only calls the model when the input really
   looks like prose. */
const ASK_OPENERS = /^(how|what|where|which|why|when|who|is|are|does|do|can|could|should|i\s+(want|need|am|would)|show\s+me|tell\s+me|find\s+me|help\s+me)\b/i;
function askLooksNarrative(v){
  const s = (v||'').trim();
  if(!s) return false;
  if(s.includes('?')) return true;
  if(ASK_OPENERS.test(s)) return true;
  return s.split(/\s+/).length >= 6;
}
function askPending(){ return ASK.pending; }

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
  ASK.pending = false;
  askEl('askThread').innerHTML = '';
  askEl('ask').hidden = true;
  const q = askEl('q');
  if(q){ q.placeholder = 'Search or ask…'; }
}

async function askSend(text){
  if(ASK.busy) return;
  const q = (text || '').trim();
  if(!q) return;

  if(!CFG.ASK_URL){
    // Not an error, so it does not get the error styling: nothing has gone
    // wrong, the feature simply is not connected. Someone typing a question
    // has just shown they want it, which makes this the right moment to say
    // what it would do and what switching it on involves.
    askEl('ask').hidden = false;
    askBubble('off',
      '<h3>Narrative search is not connected yet</h3>'
    + '<p>The idea: instead of guessing which keyword the catalogue happens to use, '
    + 'you describe what you want to find out \u2014 <em>\u201chow exposed is Semporna '
    + 'to flooding\u201d</em> \u2014 and the Atlas reads that against every record it '
    + 'holds. Where the answer genuinely depends on something you have not said, it '
    + 'asks one question back. Then it returns the datasets that bear on it, with a '
    + 'line on what each would actually tell you and where it falls short.</p>'
    + '<p>That needs a language model connected through an API. The catalogue on its '
    + 'own can only match words against words.</p>'
    + '<ul>'
    + '<li><b>Open models</b> can be run free or near enough, but are slower and '
    + 'weaker at the part that matters here \u2014 picking the right record, and '
    + 'saying plainly when the Atlas holds nothing that fits.</li>'
    + '<li><b>Commercial models</b> answer in a few seconds and are markedly better '
    + 'at that judgement.</li>'
    + '<li><b>Cost is controllable.</b> It scales with questions asked, not with the '
    + 'size of the catalogue, and a daily limit per person is already built in.</li>'
    + '</ul>'
    + '<p class="ask-off-foot">Keyword search is unaffected \u2014 your results are '
    + 'below.</p>');
    return;
  }

  ASK.busy = true;
  ASK.pending = false;
  askEl('ask').hidden = false;
  askBubble('user', esc(q));
  ASK.thread.push({role:'user', content:q});

  const thinking = askBubble('bot', '<span class="ask-dots"><i></i><i></i><i></i></span>');

  try{
    // Supabase verifies a JWT on edge functions by default, so the anon key
    // goes in the Authorization header. It is already public (it is in this
    // file's config), and sending it means the function works whether or not
    // it was deployed with --no-verify-jwt.
    const r = await fetch(CFG.ASK_URL, {
      method:'POST',
      headers:{'Content-Type':'application/json',
               'Authorization':`Bearer ${CFG.SUPABASE_ANON_KEY||''}`,
               'apikey': CFG.SUPABASE_ANON_KEY||''},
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
      ASK.pending = true;                     // next submit answers this, not a new search
      const q1 = askEl('q');
      if(q1){ q1.placeholder = 'Your answer\u2026'; q1.focus(); }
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
    const q2 = askEl('q');
    if(q2){ q2.placeholder = 'Search or ask\u2026'; }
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


