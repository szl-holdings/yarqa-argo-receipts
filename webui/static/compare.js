// Cross-source comparison + revision watch panels (additive). Reads /api/live/compare and /api/live/revisions.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const COL = {O3:"#5cc4bf", J1:"#d7b96b", P1:"#DF735F"};
const et = (u) => { try { return new Date(u).toLocaleString("en-US",{timeZone:"America/New_York",dateStyle:"medium",timeStyle:"short"})+" ET"; } catch { return u; } };
const f = (v, d=2) => v==null ? "—" : Number(v).toFixed(d);

function chart(series, key, h=150){
  const W=760, pad=28; const ok=series.filter(s=>s[key]);
  if(!ok.length) return "";
  const n=Math.max(...ok.map(s=>s[key].length)); let lo=Infinity, hi=-Infinity;
  ok.forEach(s=>s[key].forEach(v=>{ if(v!=null){ lo=Math.min(lo,v); hi=Math.max(hi,v);} }));
  if(!isFinite(lo)) return "";
  const x=i=>pad+i*(W-2*pad)/(n-1), y=v=>h-pad/2-(v-lo)*(h-pad)/(hi-lo||1);
  const paths=ok.map(s=>{ let d="", pen=false; s[key].forEach((v,i)=>{ if(v==null){pen=false;return;} d+=(pen?"L":"M")+x(i).toFixed(1)+" "+y(v).toFixed(1)+" "; pen=true; });
    return '<path d="'+d+'" fill="none" stroke="'+(COL[s.source_id]||"#aab7c9")+'" stroke-width="1.6"/>'; }).join("");
  const zero = lo<0&&hi>0 ? '<line x1="'+pad+'" x2="'+(W-pad)+'" y1="'+y(0)+'" y2="'+y(0)+'" stroke="rgba(154,167,189,.35)" stroke-dasharray="3 4"/>' : "";
  return '<svg viewBox="0 0 '+W+' '+h+'" style="width:100%;height:auto;background:rgba(5,7,12,.35);border-radius:8px">'+zero+paths
    +'<text x="'+pad+'" y="12" fill="#8B98AC" font-size="10">'+f(hi)+' m</text><text x="'+pad+'" y="'+(h-2)+'" fill="#8B98AC" font-size="10">'+f(lo)+' m · hour index →</text></svg>'
    +'<div class="legend">'+ok.map(s=>'<span><b style="color:'+(COL[s.source_id]||"#aab7c9")+'">━</b> '+esc(s.label)+'</span>').join("")+'</div>';
}

function row(s, withResid){
  if(s.values_withheld) return '<tr><td><b>'+esc(s.source_id)+'</b> '+esc(s.label)+'</td><td colspan="7"><span class="lc no">values withheld</span> <span class="dim">'+esc(s.values_withheld)+'</span></td></tr>';
  if(!s.ok) return '<tr><td><b>'+esc(s.source_id)+'</b> '+esc(s.label)+'</td><td colspan="7" class="warn">'+esc(s.error||"not fetched")+'</td></tr>';
  const m=s.summary||{}, fit=m.fit||{}, r=m.residual_obs_minus_pred;
  return '<tr><td><b>'+esc(s.source_id)+'</b> '+esc(s.label)+(s.redistribute!=="yes"?' <span class="lc no">local only</span>':'')+'<div class="lic">'+esc((s.meta||{}).datum||"")+'</div></td>'
    +'<td class="mono">'+esc((m.window_utc||[]).map(x=>x.slice(0,10)).join(" → "))+'</td><td>'+m.hours_present+'/'+m.hours_expected+(m.hours_missing?' <span class="warn">gap '+m.longest_gap_h+' h</span>':'')+'</td>'
    +'<td>'+f(m.range)+'</td><td>'+f(fit.semidiurnal_band_amp)+'</td><td>'+f(fit.diurnal_band_amp)+'</td>'
    +'<td>'+(r? f(r.rms)+' <span class="dim">max '+f(r.max)+' @ '+esc(et(r.max_at_utc))+'</span>' : '<span class="dim">no official prediction used</span>')+'</td></tr>';
}

function table(series){
  return '<div class="tw"><table class="lt small"><thead><tr><th>series</th><th>window (UTC)</th><th>hours</th><th>range m</th><th>fitted M2-freq amp m</th><th>fitted K1-freq amp m</th><th>obs − pred RMS m</th></tr></thead><tbody>'
    + series.map(s=>row(s)).join("") + '</tbody></table></div>';
}

function renderCompare(d){
  const tide=d.tide||{series:[]}, st=d.storm||{series:[]}, tp=d.temperature||{rows:[]};
  $("cmpBody").innerHTML =
    '<div class="chips" style="justify-content:flex-start"><span class="chip">generated '+esc(et((d.generated||{}).utc))+'</span><span class="chip hash">public view sha256 '+esc((d.public_sha256||"").slice(0,12))+'…</span>'+(d.public_mode?'<span class="chip">public mode · CHS withheld</span>':'<span class="chip meas">local install · CHS shown, never published</span>')+'</div>'
    + '<h3>Last 7 full UTC days · '+esc((tide.window_utc||[]).join(" → "))+'</h3>' + table(tide.series)
    + chart(tide.series, "demeaned")
    + '<h3>Storm window · '+esc(st.name||"")+' · '+esc((st.window_utc||[]).join(" → "))+'</h3>'
    + '<p class="dim">Observed minus the agency\'s own predicted water level (hourly). Fiona made landfall in Nova Scotia on 24 Sep 2022 and crossed the Gulf of St. Lawrence. A residual is not storm-surge attribution; the peaks are reported with their times, nothing more.</p>'
    + table(st.series) + chart(st.series, "residual")
    + '<h3>Near-surface temperature snapshot</h3><p class="dim">'+esc(tp.note)+'</p><div class="tw"><table class="lt small"><thead><tr><th>source</th><th>observed</th><th>lat, lon</th><th>depth/pressure</th><th>°C</th></tr></thead><tbody>'
    + tp.rows.map(r=>'<tr><td><b>'+esc(r.source_id)+'</b> '+esc(r.label)+'</td><td>'+esc(r.observed_utc||r.note||"—")+'</td><td>'+esc(r.lat!=null?f(r.lat,2)+", "+f(r.lon,2):"—")+'</td><td>'+esc(r.depth_or_pressure??"—")+'</td><td>'+f(r.temperature_C,2)+'</td></tr>').join("") + '</tbody></table></div>';
}

function renderRev(d){
  const L=d.latest||{targets:[]};
  $("revBody").innerHTML = '<div class="chips" style="justify-content:flex-start"><span class="chip">latest watch '+esc(et((L.generated||{}).utc))+'</span><span class="chip">runs recorded '+(d.history||[]).length+'</span></div>'
    + '<div class="tw"><table class="lt small"><thead><tr><th>target</th><th>window / file</th><th>retrieved</th><th>HTTP · bytes</th><th>payload sha256</th><th>values sha256</th><th>verdict</th></tr></thead><tbody>'
    + L.targets.map(t=>'<tr><td><b>'+esc(t.target)+'</b>'+(t.redistribute&&t.redistribute!=="yes"?' <span class="lc no">local only</span>':'')+'</td><td class="mono">'+esc((t.window||[]).join(" → "))+'</td><td>'+esc(t.retrieved?et(t.retrieved.utc):"—")+'</td>'
      +'<td>'+esc(t.http_status??"")+' · '+esc(t.bytes??"")+'</td><td><code>'+esc((t.payload_sha256||"").slice(0,12))+'</code></td><td><code>'+esc((t.values_sha256||"").slice(0,12))+'</code></td>'
      +'<td style="white-space:normal;min-width:300px">'+esc(t.verdict||t.skipped||t.error||"")+(t.note?'<div class="dim">'+esc(t.note)+'</div>':'')+'</td></tr>').join("")
    + '</tbody></table></div>';
}

async function req(u,o){ try { const r=await fetch(u,o); if(r.ok) return { ok:true, data: await r.json() }; return { ok:false, status:r.status, msg:(await r.text()).slice(0,300) }; } catch(e){ return { ok:false, status:0, msg:"network error: "+e.message }; } }
async function loadCmp(){ const r=await req("/api/live/compare"); if(r.ok) renderCompare(r.data); else $("cmpBody").innerHTML=r.status===0?'<div class="warn">'+esc(r.msg)+'</div>':'<div class="empty">No comparison yet. Click "Re-run comparison".</div>'; }
async function loadRev(){ const r=await req("/api/live/revisions"); if(r.ok) renderRev(r.data); else $("revBody").innerHTML=r.status===0?'<div class="warn">'+esc(r.msg)+'</div>':'<div class="empty">No revision watch yet. Click "Re-fetch watched windows".</div>'; }
async function runBtn(btn, body, msg, url, render){ if(btn.disabled) return; btn.disabled=true; btn.setAttribute("aria-busy","true"); $(body).innerHTML='<div class="dim" role="status">'+msg+'</div>';
  try { const r=await req(url,{method:"POST"}); if(r.ok) { try { render(r.data); } catch(e){ $(body).innerHTML='<div class="warn">Could not draw the result: '+esc(e.message)+'</div>'; } } else $(body).innerHTML='<div class="warn">'+esc((r.status?r.status+" ":"")+r.msg)+'</div>'; }
  finally { btn.disabled=false; btn.setAttribute("aria-busy","false"); } }
$("cmpRun").onclick = ()=>runBtn($("cmpRun"),"cmpBody","fetching bounded windows (Eastport, Tokyo… ~20–60 s)…","/api/live/compare/run",renderCompare);
$("revRun").onclick = ()=>runBtn($("revRun"),"revBody","re-fetching the same windows…","/api/live/revisions/run",renderRev);
loadCmp(); loadRev();
