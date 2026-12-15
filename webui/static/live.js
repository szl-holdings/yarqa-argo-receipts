// Live jack-in panel (additive). Reads /api/live/*; the existing views are untouched.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const CH = {yes:"ok", no:"no", unclear:"unc", needs_key:"unc"};
const ST = {live_publishable:"live · publishable", live_metadata_only:"live · metadata only", live_local_only:"live · local only", allowed_not_wired:"allowed · not wired", blocked:"blocked", unclear:"unclear", needs_key:"needs key"};
let SRC = [];
function etTime(t){ try { return new Date(t.utc).toLocaleString("en-US",{timeZone:"America/New_York",dateStyle:"medium",timeStyle:"short"})+" ET"; } catch { return "—"; } }
async function getJSON(u,o){ let r; try { r = await fetch(u,o); } catch(e){ throw new Error("network error: "+e.message); } const t = await r.text(); let d; try { d = JSON.parse(t); } catch { throw new Error(r.status+" "+t.slice(0,200)); } if(!r.ok && !(d && typeof d==="object" && d.id)) throw new Error(r.status+" "+(d.detail||t).toString().slice(0,200)); return d; }
function busy(b,on){ if(b){ b.disabled=on; b.setAttribute("aria-busy", on?"true":"false"); } }
async function load(){
  let d; try { d = await getJSON("/api/live/sources"); } catch(e){ $("liveTable").innerHTML='<div class="warn">Could not load the source registry: '+esc(e.message)+'</div>'; return; } SRC = d.sources;
  $("liveCounts").innerHTML = Object.entries(d.counts).map(([k,v])=>'<span class="chip">'+esc(ST[k]||k)+' · '+v+'</span>').join(" ")
    + ' <span class="chip hash" title="Argo receipt is unchanged by the live lane">argo receipt '+esc(d.argo_receipt_sha256.slice(0,12))+'…</span>';
  $("liveTable").innerHTML = '<table class="lt"><thead><tr><th>id</th><th>source</th><th>region</th><th>live fetch</th><th>redistribute</th><th>status</th><th>last fetch</th><th></th></tr></thead><tbody>'
    + SRC.map(s=>'<tr data-id="'+s.id+'"><td><b>'+s.id+'</b></td><td title="'+esc(s.reason)+'">'+esc(s.name)+'<div class="lic">'+esc(s.licence)+'</div></td><td>'+esc(s.region)+'</td>'
      +'<td><span class="lc '+(CH[s.live_fetch]||"unc")+'">'+esc(s.live_fetch)+'</span></td><td><span class="lc '+(CH[s.redistribute]||"unc")+'">'+esc(s.redistribute)+'</span></td>'
      +'<td><span class="st st-'+s.status+'">'+esc(ST[s.status]||s.status)+'</span></td><td class="dim">'+(s.last? (s.last.ok?etTime(s.last.retrieved):"failed")+(s.last.served_from_cache?" (cache)":""):"—")+'</td>'
      +'<td>'+(s.wired?'<button class="ghost lf" data-id="'+s.id+'">fetch</button> ':'')+(s.last&&s.last.ok?'<button class="ghost lv" data-id="'+s.id+'">view</button>':'')+'</td></tr>').join("")
    + '</tbody></table>';
  document.querySelectorAll("button.lf").forEach(b=>b.onclick=()=>fetchOne(b.dataset.id));
  document.querySelectorAll("button.lv").forEach(b=>b.onclick=()=>view(b.dataset.id));
  document.querySelectorAll("#liveTable tr[data-id]").forEach(tr=>{ tr.tabIndex=0; tr.onclick=(e)=>{ if(e.target.tagName!=="BUTTON") explain(tr.dataset.id); }; tr.onkeydown=(e)=>{ if((e.key==="Enter"||e.key===" ") && e.target===tr){ e.preventDefault(); explain(tr.dataset.id); } }; });
}
function explain(id){ const s=SRC.find(x=>x.id===id); $("liveDetail").innerHTML='<h3>'+esc(s.id+" · "+s.name)+'</h3><p>'+esc(s.reason)+'</p><p class="dim">Licence: <a href="'+esc(s.licence_url)+'" target="_blank" rel="noopener">'+esc(s.licence)+'</a><br>Endpoint: <code>'+esc(s.endpoint)+'</code></p>'; }
function render(r){
  const s=SRC.find(x=>x.id===r.id);
  if(!r.ok && !r.served_from_cache && !r.values_withheld){ $("liveDetail").innerHTML='<h3>'+esc(r.id)+'</h3><div class="warn">'+esc(r.error||r.reason||"not fetched")+'</div>'; return; }
  const smp=r.sample||{columns:[],rows:[]};
  const banner = r.values_withheld ? '<div class="warn">VALUES WITHHELD · redistribute = '+esc(s.redistribute)+'. This public deployment shows provenance and hashes only; measured values are displayed only on a local install.</div>'
              : r.local_only ? '<div class="warn">LOCAL ONLY · redistribute = '+esc(s.redistribute)+'. Shown here for local research use; values are never written to the publishable tree (live_publish/ holds the receipt without values).</div>'
                              : '<div class="okb">Publishable with attribution · '+esc(s.licence)+'</div>';
  const cache = r.served_from_cache ? '<div class="warn">Source unreachable just now ('+esc(r.live_error||"")+'); showing the last good receipt'+(r.cache_original_retrieved?' from '+esc(etTime(r.cache_original_retrieved)):'')+'. It is not marked live.</div>' : "";
  $("liveDetail").innerHTML = '<h3>'+esc(r.id+" · "+r.name)+'</h3>'+banner+cache
    +'<div class="tw"><table class="lt small"><thead><tr>'+smp.columns.map(c=>'<th>'+esc(c)+'</th>').join("")+'</tr></thead><tbody>'
    +smp.rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>'
    +'<div class="prov"><div><b>retrieved</b> '+esc(etTime(r.retrieved))+' <span class="dim">('+esc((r.retrieved||{}).utc)+')</span></div>'
    +'<div><b>payload sha256</b> <code>'+esc(r.payload_sha256)+'</code></div><div><b>record sha256</b> <code>'+esc(r.record_sha256||"")+'</code></div>'
    +'<div><b>licence</b> '+esc(r.licence)+(r.licence_attribute_at_fetch?' <span class="dim">· license attribute at fetch: '+esc(r.licence_attribute_at_fetch).slice(0,140)+'</span>':'')+'</div>'
    +(r.attribution?'<div><b>attribution</b> '+esc(r.attribution)+'</div>':'')
    +(r.conditions?'<div class="warn">'+esc(r.conditions)+'</div>':'')+(r.data_status?'<div><b>data status</b> '+esc(r.data_status)+'</div>':'')+(r.required_attribution?'<div><b>attribution</b> '+esc(r.required_attribution)+'</div>':'')+'<div><b>units</b> <code>'+esc(JSON.stringify(r.units))+'</code></div><div><b>identifiers</b> <code>'+esc(JSON.stringify(r.identifiers))+'</code></div>'
    +'<div><b>requests</b><ol>'+(r.requests||[]).map(q=>'<li><code>'+esc(q.url)+'</code> · HTTP '+esc(q.http_status??q.error)+' · '+esc(q.bytes??"")+' B · sha256 '+esc((q.sha256||"").slice(0,16))+'…</li>').join("")+'</ol></div></div>';
}
async function view(id){ try { render(await getJSON("/api/live/sample/"+id)); } catch(e){ $("liveDetail").innerHTML='<div class="warn">'+esc(e.message)+'</div>'; } }
async function fetchOne(id){ $("liveDetail").innerHTML='<div class="dim" role="status">fetching '+esc(id)+' live…</div>'; document.querySelectorAll("button.lf").forEach(b=>busy(b,true)); try { render(await getJSON("/api/live/fetch/"+id,{method:"POST"})); } catch(e){ $("liveDetail").innerHTML='<div class="warn">'+esc(id)+' fetch failed: '+esc(e.message)+'</div>'; } load(); }
$("liveAll").onclick = async ()=>{ const btn=$("liveAll"); if(btn.disabled) return; busy(btn,true); $("liveDetail").innerHTML='<div class="dim" role="status">fetching every allowed source (bounded requests, ~15–60 s)…</div>';
  let d; try { d = await getJSON("/api/live/fetch_all",{method:"POST"}); } catch(e){ $("liveDetail").innerHTML='<div class="warn">Fetch all failed: '+esc(e.message)+'</div>'; busy(btn,false); return; } busy(btn,false);
  $("liveDetail").innerHTML='<div class="okb">live: '+esc((d.ok||[]).join(", "))+'</div>'+(d.cache&&d.cache.length?'<div class="warn">live fetch failed; last good receipt kept: '+d.cache.map(i=>esc(i)+' (receipt from '+esc(etTime((d.cache_original||{})[i])||"earlier")+'; reason: '+esc(((d.errors||{})[i]||"").slice(0,160))+')').join("; ")+'</div>':'')
    +(d.failed&&d.failed.length?'<div class="warn">failed, no earlier receipt to keep: '+d.failed.map(i=>esc(i)+' ('+esc(((d.errors||{})[i]||"").slice(0,160))+')').join("; ")+'</div>':'')+'<div class="dim">not fetched (blocked / unclear / needs key / not wired): '+esc((d.skipped||[]).join(", "))+'</div><div class="dim">live receipt index sha256 <code>'+esc(d.summary.index_sha256)+'</code></div>'; load(); };
load();
// deep link: /#live=E5 opens that source's latest sample
const m = location.hash.match(/^#live=([A-Z]\d+)$/);
if (m) { setTimeout(() => { view(m[1]); document.getElementById("livePanel").scrollIntoView(); }, 600); }
