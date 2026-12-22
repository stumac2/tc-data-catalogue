/* Guided tour engine.
 *
 * Canonical source: analytics-portal/tour.js
 * Copy lives at:    tc-data-catalogue/web/tour.js  - keep the two identical.
 *
 * Extracted from the portal's inline portalTourV2 block so the Data Atlas can
 * use the same engine rather than growing a second one. The portal already had
 * two tour implementations; this is the live one. Behaviour is unchanged -
 * everything portal-specific is passed in rather than hardcoded.
 *
 *   createTour({
 *     steps:      [{id,target,title,text,action,arm(done)->teardown}],
 *     lsKey:      localStorage key marking the tour as seen,
 *     buttonId:   element id that launches it (optional),
 *     hiddenNote: shown when a step's target is not visible in this view,
 *     finish:     {title, text},
 *     onFinish:   called once the last step completes (optional)
 *   }) -> {start, show, close, steps}
 */
(function(){
  'use strict';
  if(window.createTour) return;

  var CSS = ".t2-ov{position:fixed;inset:0;z-index:9998;pointer-events:none;opacity:0;transition:opacity .25s}\n.t2-ov.on{opacity:1}\n.t2-spot{position:fixed;z-index:9999;border-radius:10px;pointer-events:none;box-shadow:0 0 0 9999px rgba(0,0,0,.48);transition:left .3s,top .3s,width .3s,height .3s}\n.t2-card{position:fixed;z-index:10000;pointer-events:auto;width:330px;max-width:92vw;box-sizing:border-box;background:var(--panel, #fff,#fff);color:var(--ink, #15171a,#1a1a1a);border:1px solid var(--line, #e3e6ea,#e0e0e0);border-radius:14px;padding:18px 20px 12px;box-shadow:0 14px 44px rgba(0,0,0,.22);font-family:var(--display, system-ui,-apple-system,Segoe UI,Roboto,sans-serif,system-ui);opacity:0;transition:opacity .25s}\n.t2-card.show{opacity:1}\n.t2-card h3{margin:0 0 7px;font-size:16px;font-weight:700;color:var(--ink, #15171a,#1a1a1a)}\n.t2-card p{margin:0 0 12px;font-size:13.5px;line-height:1.55;color:var(--ink-2, #53585f,#555)}\n.t2-dots{display:flex;gap:5px;margin-bottom:12px}\n.t2-dots span{width:7px;height:7px;border-radius:50%;background:var(--line, #e3e6ea,#ddd)}\n.t2-dots span.on{background:var(--accent, #1a2bd6,#2563eb)}\n.t2-dots span.done{background:var(--accent, #1a2bd6,#2563eb);opacity:.45}\n.t2-act{display:flex;align-items:flex-start;gap:7px;font-size:12.5px;font-weight:600;color:var(--ink-2, #53585f,#666);background:var(--bg-2, #f5f7f9,#f5f5f5);border-radius:8px;padding:8px 10px;margin:0 0 12px!important}\n.t2-act.ok{color:var(--done, #1f9d55,#15803d)}\n.t2-act.na{color:var(--ink-3, #8b9199,#999);font-style:italic}\n.t2-tick{font-size:13px;line-height:1.3}\n.t2-tick.ok{color:var(--done, #1f9d55,#15803d);font-weight:800}\n.t2-row{display:flex;gap:8px;align-items:center}\n.t2-sp{flex:1}\n.t2-row button{font-family:var(--display, system-ui,-apple-system,Segoe UI,Roboto,sans-serif,system-ui);font-size:13px;font-weight:600;border-radius:8px;padding:8px 14px;cursor:pointer;border:none}\n.t2-skip{background:transparent;color:var(--ink-3, #8b9199,#999);padding-left:0!important}\n.t2-skip:hover{color:var(--ink, #15171a,#333)}\n.t2-back{background:transparent;color:var(--ink-2, #53585f,#666);border:1px solid var(--line, #e3e6ea,#ddd)!important}\n.t2-next{background:var(--accent, #1a2bd6,#2563eb);color:#fff}\n.t2-next:disabled{opacity:.4;cursor:not-allowed}\n.t2-next:not(:disabled):hover{filter:brightness(1.1)}\n.t2-bypass{display:block;width:100%;margin-top:8px;background:none;border:none;font-family:inherit;font-size:11.5px;color:var(--ink-3, #8b9199,#aaa);cursor:pointer;text-decoration:underline;text-underline-offset:2px;padding:4px 0}\n.t2-bypass:hover{color:var(--ink-2, #53585f,#666)}";

  function injectCss(){
    if(document.getElementById('tour-engine-css')) return;
    var s=document.createElement('style');
    s.id='tour-engine-css'; s.textContent=CSS;
    document.head.appendChild(s);
  }

  /* ---------- helpers, also exposed for step authors ---------- */
  function vis(el){
    if(!el) return false;
    var r=el.getBoundingClientRect();
    if(r.width<4||r.height<4) return false;
    var s=getComputedStyle(el);
    return s.display!=='none'&&s.visibility!=='hidden';
  }
  function pick(sel){
    var parts=String(sel).split(',');
    for(var i=0;i<parts.length;i++){
      var el=document.querySelector(parts[i].trim());
      if(vis(el)) return el;
    }
    return null;
  }
  function poll(test,done){
    var t=setInterval(function(){ if(test()) done(); },300);
    return function(){ clearInterval(t); };
  }
  function onClick(sel,done){
    var h=function(e){ if(e.target.closest&&e.target.closest(sel)) setTimeout(done,150); };
    document.addEventListener('click',h,true);
    return function(){ document.removeEventListener('click',h,true); };
  }

  window.createTour=function(cfg){
    cfg=cfg||{};
    var STEPS=cfg.steps||[];
    var LS_SEEN=cfg.lsKey||'tour_seen';
    var HIDDEN=cfg.hiddenNote||'Not available in this view';
    var FIN=cfg.finish||{title:'You\u2019re all set',text:'You can take this tour again at any time.'};
    var ov,spot,card,cur=-1,teardown=null,unlocked=false,repos=null;

    function build(){
      injectCss();
      ov=document.createElement('div'); ov.className='t2-ov';
      spot=document.createElement('div'); spot.className='t2-spot';
      card=document.createElement('div'); card.className='t2-card';
      card.setAttribute('role','dialog'); card.setAttribute('aria-label','Tour step');
      ov.appendChild(spot); ov.appendChild(card);
      document.body.appendChild(ov);
      card.addEventListener('click',function(e){
        var b=e.target.closest('[data-t2]'); if(!b) return;
        e.stopPropagation();
        var k=b.getAttribute('data-t2');
        if(k==='next') show(cur+1);
        else if(k==='back') show(cur-1);
        else if(k==='skipstep') show(cur+1);
        else close();
      });
    }

    function place(el){
      if(!card) return;
      if(!el){
        spot.style.display='none';
        card.style.left='50%'; card.style.top='50%'; card.style.transform='translate(-50%,-50%)';
        return;
      }
      var r=el.getBoundingClientRect(), pad=8;
      var vw=window.innerWidth, vh=window.innerHeight;
      spot.style.display='block';
      spot.style.left=(r.left-pad)+'px';
      spot.style.top=(r.top-pad)+'px';
      spot.style.width=(r.width+pad*2)+'px';
      spot.style.height=(r.height+pad*2)+'px';
      card.style.transform='none';
      var cw=card.offsetWidth||330, ch=card.offsetHeight||200, gap=14, L, T;
      if(r.right+gap+cw<=vw-8)      { L=r.right+gap;      T=r.top; }
      else if(r.left-gap-cw>=8)     { L=r.left-gap-cw;    T=r.top; }
      else if(r.bottom+gap+ch<=vh-8){ L=r.left;           T=r.bottom+gap; }
      else                          { L=r.left;           T=r.top-gap-ch; }
      card.style.left=Math.max(8,Math.min(L,vw-cw-8))+'px';
      card.style.top =Math.max(8,Math.min(T,vh-ch-8))+'px';
    }

    function render(step,i){
      var dots='<div class="t2-dots">';
      for(var d=0;d<STEPS.length;d++) dots+='<span class="'+(d<i?'done':d===i?'on':'')+'"></span>';
      dots+='</div>';
      card.innerHTML=dots+
        '<h3>'+step.title+'</h3><p>'+step.text+'</p>'+
        '<p class="t2-act"><span class="t2-tick">\u25cb</span> '+step.action+'</p>'+
        '<div class="t2-row">'+
          '<button type="button" class="t2-skip" data-t2="close">Skip tour</button>'+
          '<span class="t2-sp"></span>'+
          (i>0?'<button type="button" class="t2-back" data-t2="back">Back</button>':'')+
          '<button type="button" class="t2-next" data-t2="next" disabled>'+(i===STEPS.length-1?'Finish':'Next \u2192')+'</button>'+
        '</div>'+
        '<button type="button" class="t2-bypass" data-t2="skipstep">Skip this step</button>';
    }

    function unlock(){
      if(unlocked) return;
      unlocked=true;
      var b=card.querySelector('.t2-next'); if(b) b.disabled=false;
      var t=card.querySelector('.t2-tick'); if(t){ t.textContent='\u2713'; t.className='t2-tick ok'; }
      var a=card.querySelector('.t2-act'); if(a) a.classList.add('ok');
      var by=card.querySelector('.t2-bypass'); if(by) by.style.display='none';
    }

    function show(i){
      if(teardown){ try{ teardown(); }catch(e){} teardown=null; }
      if(i<0) i=0;
      if(i>=STEPS.length){ finish(); return; }
      cur=i; unlocked=false;
      var step=STEPS[i], el=pick(step.target);
      render(step,i);
      ov.classList.add('on');
      if(!el){
        var a=card.querySelector('.t2-act');
        if(a){ a.classList.add('na'); a.innerHTML='<span class="t2-tick">\u2013</span> '+HIDDEN; }
        var nb=card.querySelector('.t2-next'); if(nb) nb.disabled=false;
        var by=card.querySelector('.t2-bypass'); if(by) by.style.display='none';
        clearInterval(repos);
        place(null);
        setTimeout(function(){ card.classList.add('show'); },120);
        return;
      }
      el.scrollIntoView({behavior:'smooth',block:'center'});
      setTimeout(function(){ place(el); card.classList.add('show'); },420);
      clearInterval(repos);
      repos=setInterval(function(){ if(cur===i) place(pick(step.target)); },500);
      try{ teardown=step.arm?(step.arm(unlock)||null):(unlock(),null); }catch(e){ unlock(); }
    }

    function finish(){
      if(teardown){ try{ teardown(); }catch(e){} teardown=null; }
      clearInterval(repos);
      spot.style.display='none';
      card.innerHTML='<div style="text-align:center"><div style="font-size:30px;margin-bottom:6px">\ud83c\udf89</div>'+
        '<h3>'+FIN.title+'</h3><p>'+FIN.text+'</p>'+
        '<div class="t2-row" style="justify-content:center"><button type="button" class="t2-next" data-t2="close">Done</button></div></div>';
      place(null);
      if(typeof cfg.onFinish==='function'){ try{ cfg.onFinish(); }catch(e){} }
      try{ localStorage.setItem(LS_SEEN,'1'); }catch(e){}
    }

    function close(){
      if(teardown){ try{ teardown(); }catch(e){} teardown=null; }
      clearInterval(repos);
      cur=-1;
      if(ov){ ov.classList.remove('on'); card.classList.remove('show'); spot.style.display='none'; }
      try{ localStorage.setItem(LS_SEEN,'1'); }catch(e){}
    }

    function start(){
      if(!ov) build();
      document.querySelectorAll('.tour-overlay,.tour-welcome').forEach(function(n){ n.remove(); });
      show(0);
    }

    document.addEventListener('keydown',function(e){ if(e.key==='Escape'&&cur>=0) close(); });
    window.addEventListener('resize',function(){ if(cur>=0) place(pick(STEPS[cur].target)); });

    if(cfg.buttonId){
      var n=0;
      (function go(){
        var b=document.getElementById(cfg.buttonId);
        if(b){
          var c=b.cloneNode(true);
          b.parentNode.replaceChild(c,b);
          c.addEventListener('click',function(e){ e.preventDefault(); e.stopPropagation(); start(); });
          return;
        }
        if(++n<=40) setTimeout(go,250);
      })();
    }
    return {start:start,show:show,close:close,steps:STEPS};
  };

  window.createTour.helpers={vis:vis,pick:pick,poll:poll,onClick:onClick};
})();
