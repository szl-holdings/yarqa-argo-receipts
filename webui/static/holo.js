// Holographic front end for the Argo / YARQA-ATTN CPU demo. Every number on the page comes from the back end.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (x) => typeof x === "number" ? (x !== 0 && Math.abs(x) < 1e-3 ? x.toExponential(2) : (+x.toFixed(6)).toString()) : x;
async function j(u, o) { const r = await fetch(u, o); if (!r.ok) throw new Error(`${r.status} ${await r.text()}`); return r.json(); }
const PARAMS = new URLSearchParams(location.search);
const LANE_NAMES = { exact_lookup: "Exact identity lookup", bm25: "BM25 baseline", yarqa_attn_1canal: "YARQA-ATTN · 1 canal",
  yarqa_attn_2canal: "YARQA-ATTN · 2 canals", yarqa_attn_4canal: "YARQA-ATTN · 4 canals" };
const LANE_ORDER = ["exact_lookup", "bm25", "yarqa_attn_1canal", "yarqa_attn_2canal", "yarqa_attn_4canal"];
const S = { meta: null, scene: null, stages: null, last: null, query: null, docs: {}, profileByCycle: {}, view: null };

// ------------------------------------------------------------------ header, scope, footer
function renderHeader() {
  const m = S.meta, d = m.dataset;
  $("ds").innerHTML = `${esc(d.name)} · <a href="${esc(d.doi)}" target="_blank" rel="noopener">${esc(d.doi)}</a> · ${esc(d.license)}`;
  $("scope").textContent = m.scope;
  $("chips").innerHTML = [
    `<span class="chip real" title="Public Argo GDAC files, pinned by SHA-256">REAL · ARGO GDAC</span>`,
    `<span class="chip meas" title="Numbers read from the receipt bundle of this run">MEASURED · ${m.admission_totals.admitted}/${m.admission_totals.levels} LEVELS ADMITTED</span>`,
    `<span class="chip" title="${esc(JSON.stringify(m.versions))}">CPU · PY ${esc(m.versions.python)} · TORCH ${esc(m.versions.torch)}</span>`,
    `<span class="chip hash" id="hashchip" title="click to copy the deterministic receipt hash">RECEIPT ${m.deterministic_sha256.slice(0, 12)}…</span>`,
  ].join("");
  $("hashchip").onclick = () => navigator.clipboard?.writeText(m.deterministic_sha256);
  $("sha").textContent = m.deterministic_sha256;
  const k = m.kernel_upstream;
  $("foot").innerHTML = `<b>Scope.</b> ${esc(m.scope)}<ul>
    <li><b>Data:</b> ${esc(d.citation)} ${esc(d.acknowledgement)}</li>
    <li><b>Kernel:</b> YARQA-ATTN v0 CPU source vendored unmodified from <a href="${esc(k.repo)}" target="_blank" rel="noopener">${esc(k.repo)}</a> @ <code>${esc(k.commit.slice(0, 12))}</code> (${esc(k.license)}), used as an untrained lexical scorer.</li>
    <li><b>Known negative result:</b> with more than one canal the query (position 0) can only attend to the first canal, so recall falls. It is shown, not hidden.</li>
    <li>Brand assets © 2026 SZL Holdings, CC BY 4.0 (szl-brand KANCHAY). three.js r0.183.0 (MIT) is served locally; the page needs no internet. <a href="/classic">Classic 2D page</a>.</li></ul>`;
}

// ------------------------------------------------------------------ queries + answers
function renderQueryChips() {
  $("qchips").innerHTML = S.meta.queries.map((q) => `<button class="qchip ${q.expected ? "pos" : "neg"}" data-q="${esc(q.text)}" title="${esc(q.note)}"><b>${q.id}</b>${esc(q.text)}${q.expected ? "" : " · negative"}</button>`).join("");
  document.querySelectorAll(".qchip").forEach((b) => (b.onclick = () => search(b.dataset.q)));
}
function fixedFor(text) { return S.meta.queries.find((q) => q.text.toLowerCase() === text.trim().toLowerCase()) || null; }

async function search(q) {
  q = (q || "").trim(); if (!q) return;
  $("q").value = q; S.query = fixedFor(q);
  document.querySelectorAll(".qchip").forEach((b) => b.classList.toggle("on", b.dataset.q === q));
  let r; $("go").disabled = true; $("answers").setAttribute("aria-busy", "true");
  try { r = await j("/api/search?q=" + encodeURIComponent(q)); }
  catch (e) { $("go").disabled = false; $("answers").setAttribute("aria-busy", "false"); $("answers").innerHTML = `<div class="ans abs"><span class="l">error</span><span class="v">${esc(e.message)}</span></div>`; return; }
  $("go").disabled = false; $("answers").setAttribute("aria-busy", "false");
  S.last = r;
  Object.values(r.lanes).flat().forEach((h) => (S.docs[h.doc_id] = h.provenance));
  renderAnswers(r); renderLanes(r); renderCross(r);
  const tops = LANE_ORDER.map((l) => (r.lanes[l] || [])[0]).filter(Boolean).map((h) => h.doc_id);
  S.view?.highlight(tops);
  // Show provenance only for a record that some lane actually answered with. When every lane abstains, say so and do
  // not pre-select a nearby top hit (it could be mistaken for a substituted answer); clicking a hit or a 3D point still
  // shows that record's trail.
  const answered = LANE_ORDER.map((l) => r.answers?.[l]).find((a) => a && typeof a === "object");
  if (answered) select(answered.doc_id);
  else { document.querySelectorAll(".hit").forEach((h) => h.classList.remove("sel")); $("lineage").innerHTML = `<div class="empty"><b>No admitted record answered this query.</b> Every lane abstained, so no value is shown or substituted. The ranked hits above are not answers; click one, or a point in the 3D view, to inspect that record's provenance.</div>`; S.view?.select(null); }
}

function answerText(a) {
  if (a && typeof a === "object") return { cls: "ok", t: `ANSWER ${a.variable} = ${a.value} ${a.units} (QC ${a.qc}) · ${a.doc_id}` };
  if (a === "ABSTAIN") return { cls: "abs", t: "ABSTAIN · top hit is not the requested record" };
  return { cls: "na", t: a };
}
function renderAnswers(r) {
  const exp = S.query ? (S.query.expected ? `expected: <code>${S.query.expected}</code>` : `negative query: correct behaviour is to abstain (${esc(S.query.note)})`) : "free-text query (not part of the fixed set)";
  $("answers").innerHTML = `<div class="note">${exp}</div>` + LANE_ORDER.filter((l) => l in r.answers).map((l) => {
    const a = answerText(r.answers[l]);
    return `<div class="ans ${a.cls}"><span class="l">${LANE_NAMES[l]}</span><span class="v">${esc(a.t)}</span></div>`;
  }).join("");
}

function renderLanes(r) {
  $("lanes").innerHTML = LANE_ORDER.filter((l) => l in r.lanes).map((l) => {
    const hits = r.lanes[l], m = S.meta.metrics[l], max = Math.max(...hits.map((h) => h.score), 1e-12);
    const neg = l.endsWith("2canal") || l.endsWith("4canal");
    return `<div class="lane ${neg ? "neg" : ""}"><h3>${LANE_NAMES[l]}</h3>
      <div class="m">fixed set: ${m.answered_correctly}/${m.positive_queries} · MRR ${m.mrr.toFixed(3)} · FA ${m.negative_false_accepts}/${m.negative_queries}</div>
      ${neg ? `<div class="flag">KNOWN NEGATIVE RESULT</div>` : ""}
      ${hits.length ? hits.map((h) => `<div class="hit ${S.query && S.query.expected === h.doc_id ? "expected" : ""}" data-id="${h.doc_id}">
        <span class="id">#${h.rank} ${h.doc_id}</span><span class="s">${fmt(h.score)}</span>
        <div class="barw"><i style="width:${Math.max(2, (100 * h.score) / max).toFixed(1)}%"></i></div></div>`).join("") : `<div class="empty">no ranked hits</div>`}
    </div>`;
  }).join("");
  document.querySelectorAll(".hit").forEach((el) => (el.onclick = () => select(el.dataset.id)));
}

function renderCross(r) {
  const tol = S.meta.crosscheck.tolerance.atol, lo = 1e-12;
  const pos = (e) => Math.max(0, Math.min(100, (100 * (Math.log10(Math.max(e, lo)) - Math.log10(lo))) / (Math.log10(tol) - Math.log10(lo))));
  $("cross").innerHTML = `<table><tr><th>Canals</th><th>Compartment bounds</th><th>Docs the query can see</th><th>max |kernel − NumPy|</th><th>vs tolerance ${tol}</th><th></th></tr>` +
    r.crosscheck.map((c) => `<tr><td class="num">${c.canals}</td><td><code>${c.bounds.join(", ")}</code></td><td class="num">${c.docs_visible_to_query}</td>
      <td class="num">${c.max_abs_error.toExponential(3)}</td><td><div class="errbar" title="log scale 1e-12 … ${tol}"><i style="width:${pos(c.max_abs_error)}%"></i><b></b></div></td>
      <td class="${c.within_tolerance ? "pass" : "fail"}">${c.within_tolerance ? "WITHIN" : "OUTSIDE"}</td></tr>`).join("") +
    `</table><div class="note">This query, live: the kernel output is recomputed by an independent float64 NumPy implementation. Receipt (all 13 fixed queries × 3 canal settings): ${S.meta.crosscheck.comparisons} comparisons, max |diff| ${S.meta.crosscheck.max_abs_error.toExponential(3)}, all within tolerance: ${S.meta.crosscheck.all_within_tolerance}.</div>`;
}

// ------------------------------------------------------------------ lineage (provenance trail)
function profileOf(p) { return S.profileByCycle[p.cycle]; }
function select(docId) {
  const p = S.docs[docId]; if (!p) return;
  document.querySelectorAll(".hit").forEach((el) => el.classList.toggle("sel", el.dataset.id === docId));
  S.view?.select(docId);
  const prof = profileOf(p) || {}, m = p.measurements;
  const ranks = S.last ? LANE_ORDER.filter((l) => S.last.lanes[l]).map((l) => {
    const h = S.last.lanes[l].find((x) => x.doc_id === docId); return `${LANE_NAMES[l]}: ${h ? "#" + h.rank : "not in top 5"}`;
  }) : [];
  const answered = S.last ? LANE_ORDER.filter((l) => S.last.answers[l] && typeof S.last.answers[l] === "object" && S.last.answers[l].doc_id === docId).map((l) => LANE_NAMES[l]) : [];
  const st = S.stages.stages.reduce((a, s) => ((a[s.name] = s.output_sha256), a), {});
  const steps = [
    ["SOURCE FILE", `<a href="${esc(p.source_url)}" target="_blank" rel="noopener">${esc(p.file)}</a> · DATE_UPDATE ${esc(p.source_revision_date_update)}<br>SHA-256 <code>${esc(p.source_sha256)}</code><br>dataset <a href="${esc(p.dataset_doi)}" target="_blank" rel="noopener">${esc(p.dataset_doi)}</a>`],
    ["QC ADMISSION", `data mode ${esc(p.data_mode)} (delayed) · position QC ${esc(prof.position_qc)} · time QC ${esc(prof.time_qc)} · PRES/TEMP/PSAL QC ${m.PRES.qc}/${m.TEMP.qc}/${m.PSAL.qc}<br><span style="color:var(--g400)">${esc(S.scene.policy)}</span>`],
    ["RECORD", `<code>${esc(docId)}</code> · float ${esc(p.float_wmo)} · cycle ${p.cycle} · level ${p.level_index} · ${esc(p.time_utc)} · ${p.latitude}°, ${p.longitude}°<br>
      PRES ${m.PRES.value} ${esc(m.PRES.units)} ± ${m.PRES.error} · TEMP ${m.TEMP.value} ${esc(m.TEMP.units)} ± ${m.TEMP.error} · PSAL ${m.PSAL.value} ${esc(m.PSAL.units)} ± ${m.PSAL.error}<br>
      <span style="color:var(--g400)">${esc((p.transformations || []).join("; "))}</span>`],
  ];
  if (ranks.length) steps.push(["RANKING (THIS QUERY)", esc(ranks.join(" · "))]);
  if (S.last) steps.push(["GATED ANSWER", answered.length ? `answered by ${esc(answered.join(", "))}` : "no lane answered with this record"]);
  steps.push(["RECEIPT", `corpus stage <code>${st.corpus.slice(0, 16)}…</code> · evaluate stage <code>${st.evaluate.slice(0, 16)}…</code><br>bundle <code>${esc(S.meta.deterministic_sha256)}</code>`]);
  $("lineage").innerHTML = steps.map((s, i) => `<div class="ln ${i === steps.length - 1 ? "coral" : ""}"><div class="rl"><i></i></div><div class="bx"><span class="k">${s[0]}</span><div>${s[1]}</div></div></div>`).join("");
}

// ------------------------------------------------------------------ metrics + rail
function renderMetrics() {
  const M = S.meta.metrics;
  $("metrics").innerHTML = `<table><tr><th>Lane</th><th>R@1</th><th>R@5</th><th>MRR</th><th>Correct</th><th>Abstained (pos)</th><th>False accepts (neg)</th></tr>` +
    LANE_ORDER.map((l) => { const m = M[l], neg = m.answered_correctly < m.positive_queries;
      return `<tr class="${neg ? "neg" : ""}"><td>${LANE_NAMES[l]}</td><td class="num">${m.recall_at_1.toFixed(3)}</td><td class="num">${m.recall_at_5.toFixed(3)}</td><td class="num">${m.mrr.toFixed(3)}</td><td class="num">${m.answered_correctly}/${m.positive_queries}</td><td class="num">${m.abstained_on_positive}</td><td class="num">${m.negative_false_accepts}/${m.negative_queries}</td></tr>`; }).join("") +
    `</table><div class="callout"><b>Negative result, reported:</b> with 2 and 4 canals YARQA-ATTN answers ${M.yarqa_attn_2canal.answered_correctly}/8 and ${M.yarqa_attn_4canal.answered_correctly}/8, because the query sits at position 0 and can only see the first canal. Exact lookup and BM25 tie the 1-canal kernel here (${M.bm25.answered_correctly}/8). ${S.meta.queries.length} identifier-style queries on one float: a smoke test, not a benchmark.</div>`;
}
function renderRail(live = {}) {
  $("rail").innerHTML = S.stages.stages.map((s, i) => {
    const L = live[s.name]; const cls = L ? (L.ok ? "lit" : "bad") : (live.__running && !L ? (i === live.__next ? "running" : "") : "lit");
    return `<div class="st ${cls}"><div class="dot"></div><div class="n">${i + 1} · ${s.name}</div><code>${s.output_sha256.slice(0, 16)}</code>
      <div class="t">${L ? (L.ok ? `fresh = recorded · ${L.t.toFixed(1)} s` : `fresh ${L.sha} ≠ recorded`) : (live.__running ? "waiting" : "recorded")}</div></div>`;
  }).join("");
}
function runLive() {
  const btn = $("live"); btn.disabled = true; const live = { __running: true, __next: 0 }; renderRail(live);
  $("liveNote").textContent = "Running all seven stages in a fresh temporary directory…"; S.view?.scan(true);
  const es = new EventSource("/api/run/stream");
  es.onmessage = (ev) => {
    const d = JSON.parse(ev.data);
    if (d.type === "stage") { live[d.name] = { ok: d.sha256_16 === d.recorded_sha256_16, sha: d.sha256_16, t: d.elapsed_s }; live.__next = S.stages.stages.findIndex((s) => s.name === d.name) + 1; renderRail(live); }
    else if (d.type === "done") { es.close(); live.__running = false; renderRail(live); btn.disabled = false; S.view?.scan(false);
      $("liveNote").innerHTML = `<span class="${d.match ? "pass" : "fail"}">${d.match ? "LIVE RUN MATCHES THE RECEIPT" : "LIVE RUN DIFFERS FROM THE RECEIPT"}</span> · fresh <code>${d.fresh_deterministic_sha256.slice(0, 16)}…</code> vs recorded <code>${d.recorded_deterministic_sha256.slice(0, 16)}…</code> · ${d.elapsed_s.toFixed(1)} s`;
      S.view?.flash(d.match ? "ok" : "bad"); }
    else if (d.type === "error") { es.close(); btn.disabled = false; S.view?.scan(false); $("liveNote").innerHTML = `<span class="fail">error:</span> ${esc(d.message)}`; }
  };
  es.onerror = () => { if (btn.disabled) { es.close(); btn.disabled = false; S.view?.scan(false); $("liveNote").innerHTML = `<span class="fail">Live run unavailable</span> (another run may be in progress). Try again in a minute.`; } };
}

// ------------------------------------------------------------------ verify panel
async function doReplay() {
  const b = $("replay"); b.disabled = true; S.view?.scan(true);
  $("verifyOut").insertAdjacentHTML("afterbegin", `<div class="vcard" id="vpending">Clean replay running in a fresh process and temporary directory…</div>`);
  try { const r = await j("/api/replay", { method: "POST" }); $("vpending")?.remove();
    $("verifyOut").insertAdjacentHTML("afterbegin", `<div class="vcard ${r.match ? "good" : "reject"}"><div class="big">${r.match ? "REPLAY MATCH" : "REPLAY MISMATCH"}</div>recorded <code>${r.recorded_deterministic_sha256}</code><br>replayed <code>${r.replayed_deterministic_sha256}</code><br>differing stages: ${r.differing_stages.length ? esc(r.differing_stages.join(", ")) : "none"} · replayed at ${esc(r.replayed_at.et)} (ET)</div>`);
    S.view?.flash(r.match ? "ok" : "bad");
  } catch (e) { $("vpending")?.remove(); $("verifyOut").insertAdjacentHTML("afterbegin", `<div class="vcard reject">${esc(e.message)}</div>`); }
  b.disabled = false; S.view?.scan(false);
}
async function doTamper() {
  const b = $("tamper"); b.disabled = true;
  $("verifyOut").insertAdjacentHTML("afterbegin", `<div class="vcard" id="tpending">Tamper test: editing a metric, re-hashing the bundle, replaying…</div>`);
  try { const r = await j("/api/tamper", { method: "POST" }); $("tpending")?.remove();
    $("verifyOut").insertAdjacentHTML("afterbegin", `<div class="vcard ${r.rejected ? "reject" : "good"}"><div class="big">${r.rejected ? "FORGED BUNDLE REJECTED" : "FORGERY NOT DETECTED"}</div>forged bundle's own hash valid: ${r.forged_bundle_self_hash_valid} · replay match: ${r.replay_match} · rejected: ${r.rejected}</div>`);
    S.view?.flash("bad");
  } catch (e) { $("tpending")?.remove(); $("verifyOut").insertAdjacentHTML("afterbegin", `<div class="vcard reject">${esc(e.message)}</div>`); }
  b.disabled = false;
}

// ------------------------------------------------------------------ 3D view (WebGL) with 2D fallback
const TEMP_STOPS = [[0, [0.36, 0.42, 0.53]], [0.45, [0.36, 0.77, 0.75]], [1, [0.84, 0.73, 0.42]]]; // silver-500 -> yuyay teal -> hatun gold
function tempColor(t, lo, hi) {
  const x = Math.max(0, Math.min(1, (t - lo) / (hi - lo)));
  for (let i = 1; i < TEMP_STOPS.length; i++) if (x <= TEMP_STOPS[i][0]) {
    const [a, ca] = TEMP_STOPS[i - 1], [b, cb] = TEMP_STOPS[i], f = (x - a) / (b - a);
    return ca.map((v, k) => v + (cb[k] - v) * f);
  }
  return TEMP_STOPS[TEMP_STOPS.length - 1][1];
}
function hasWebGL() { try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; } }

async function mount3D(el, scene) {
  const { mount3D: m } = await import("/static/scene3d.js");
  const view = m(el, scene, { tempColor, onSelect: select, shot: PARAMS.has("shot"), reducedMotion: matchMedia("(prefers-reduced-motion: reduce)").matches,
    onHover: (id) => { const p = S.docs[id], q = p.measurements;
      return `<b>${esc(id)}</b> · ${esc(p.time_utc)}<br>PRES ${q.PRES.value} ${esc(q.PRES.units)} · TEMP ${q.TEMP.value} °C · PSAL ${q.PSAL.value} psu<br>QC ${q.PRES.qc}/${q.TEMP.qc}/${q.PSAL.qc} · ${esc(p.file)} · <span style="color:#8B98AC">click for full provenance</span>`; } });
  scene.profiles.forEach((p) => p.admitted_levels.forEach((l) => (S.docs[l.doc_id] = l.provenance)));
  $("spin").onclick = () => $("spin").setAttribute("aria-pressed", view.toggleAutoRotate());
  $("reset").onclick = () => view.reset();
  el.appendChild($("hint")); $("hint").classList.add("in3d");
  return view;
}

function mount2D(el, scene) {
  // Fallback when WebGL is unavailable: temperature-vs-pressure profile plus rejected-level counts per cycle.
  el.innerHTML = `<canvas class="fallback2d"></canvas>`; const cv = el.firstChild, ctx = cv.getContext("2d");
  const P = scene.profiles, adm = P.flatMap((p) => p.admitted_levels); adm.forEach((l) => (S.docs[l.doc_id] = l.provenance));
  const maxP = Math.max(...adm.map((l) => l.measurements.PRES.value)), T = adm.map((l) => l.measurements.TEMP.value), tlo = Math.min(...T), thi = Math.max(...T);
  let pts = [], selId = null;
  function draw() {
    const w = (cv.width = el.clientWidth * devicePixelRatio), h = (cv.height = el.clientHeight * devicePixelRatio), s = devicePixelRatio; ctx.scale(1, 1);
    ctx.fillStyle = "#04070d"; ctx.fillRect(0, 0, w, h); ctx.font = `${11 * s}px ui-monospace,monospace`;
    const L = 60 * s, R = w * 0.62, Tp = 30 * s, B = h - 30 * s; ctx.strokeStyle = "#2B3749"; ctx.strokeRect(L, Tp, R - L, B - Tp);
    ctx.fillStyle = "#8B98AC"; ctx.fillText("PRES (dbar) ↓", 6 * s, Tp - 10 * s); ctx.fillText("TEMP (°C) →", R - 90 * s, B + 20 * s);
    for (const d of [0, 500, 1000, 1500, 2000]) if (d <= maxP) { const y = Tp + (d / maxP) * (B - Tp); ctx.fillText(String(d), 8 * s, y + 4 * s); }
    pts = adm.map((l) => { const x = L + ((l.measurements.TEMP.value - tlo) / (thi - tlo)) * (R - L), y = Tp + (l.measurements.PRES.value / maxP) * (B - Tp); return { x, y, id: l.doc_id, t: l.measurements.TEMP.value }; });
    for (const p of pts) { const c = tempColor(p.t, tlo, thi).map((v) => Math.round(v * 255)); ctx.fillStyle = p.id === selId ? "#DF735F" : `rgb(${c})`; ctx.beginPath(); ctx.arc(p.x, p.y, (p.id === selId ? 6 : 3.5) * s, 0, 7); ctx.fill(); }
    const bx = w * 0.68, bw = w * 0.28; ctx.fillStyle = "#AAB7C9"; ctx.fillText("Levels per cycle (admitted / rejected)", bx, Tp - 10 * s);
    P.forEach((p, i) => { const y = Tp + i * 34 * s, f = bw / p.levels; ctx.fillStyle = "#5cc4bf"; ctx.fillRect(bx, y, p.admitted * f, 14 * s); ctx.fillStyle = "#d65151"; ctx.fillRect(bx + p.admitted * f, y, p.rejected * f, 14 * s);
      ctx.fillStyle = "#AAB7C9"; ctx.fillText(`cycle ${p.cycle}: ${p.admitted}/${p.levels} admitted`, bx, y + 26 * s); });
  }
  cv.addEventListener("click", (ev) => { const r = cv.getBoundingClientRect(), x = (ev.clientX - r.left) * devicePixelRatio, y = (ev.clientY - r.top) * devicePixelRatio;
    const best = pts.reduce((a, p) => { const d = (p.x - x) ** 2 + (p.y - y) ** 2; return d < a.d ? { d, p } : a; }, { d: 1e12 }); if (best.p && best.d < (20 * devicePixelRatio) ** 2) select(best.p.id); });
  new ResizeObserver(draw).observe(el); draw();
  $("spin").hidden = $("reset").hidden = true; $("hint").hidden = true;
  $("legend").insertAdjacentHTML("afterbegin", `<span style="color:var(--gold)">2D fallback (WebGL unavailable): temperature vs pressure of admitted levels · click a point for its provenance</span>`);
  return { backend: "2d", highlight() {}, select(id) { selId = id; draw(); }, scan() {}, flash(kind) { el.classList.remove("flash-red", "flash-ok"); void el.offsetWidth; el.classList.add(kind === "ok" ? "flash-ok" : "flash-red"); } };
}

function renderLegend(scene) {
  const adm = scene.profiles.flatMap((p) => p.admitted_levels), T = adm.map((l) => l.measurements.TEMP.value);
  const g = TEMP_STOPS.map(([o, c]) => `rgb(${c.map((v) => Math.round(v * 255))}) ${o * 100}%`).join(",");
  $("legend").innerHTML = `<span>TEMP ${Math.min(...T).toFixed(2)} °C<span class="bar" style="background:linear-gradient(90deg,${g})"></span>${Math.max(...T).toFixed(2)} °C</span>
    <span class="only3d"><i class="sw" style="background:#d65151"></i>rejected level (stacked above the surface: no valid pressure, never drawn at a depth)</span><span class="only2d"><i class="sw" style="background:#d65151"></i>rejected levels per cycle (right-hand bars)</span>
    <span><i class="sw" style="background:#5cc4bf"></i>ring = a lane's top hit</span><span><i class="sw" style="background:#DF735F"></i>selected record</span>
    <span class="only3d"><i class="sw" style="background:#E9EEF6;border-radius:2px;transform:rotate(45deg)"></i>playback marker: replays the recorded track and levels (not real time)</span>
    <span style="color:var(--g400)">admitted ${scene.totals.admitted} / ${scene.totals.levels} levels · axes not to scale</span>`;
  $("wmo").textContent = scene.profiles[0]?.float_wmo || "—";
}


// ------------------------------------------------------------------ loop view (labels existing stages with loop stations)
const STATE_COL = { green: "#5cc4bf", advisory: "#d7b96b", blocked: "#d65151", pending: "#9AA7BD" };
const short = (h) => (h || "").slice(0, 12);
function stationLines(s) {
  const e = s.evidence;
  switch (s.id) {
    case "observe": return [`${e.profiles_admitted} profiles · ${e.levels} levels`, `${e.admitted} admitted · ${e.rejected} refused with reasons`];
    case "reason": return [`${e.lanes.length} lanes ranked`, `YARQA-ATTN canals ${e.canals.join(" / ")} + BM25`];
    case "verify": return [`${e.comparisons} comparisons vs NumPy`, `max |diff| ${fmt(e.max_abs_error)} (atol ${e.tolerance.atol})`];
    case "decide": { const m = Object.entries(e.lanes_that_abstained_on_answerable);
      return [`false accepts: ${e.false_accepts_total} across ${Object.keys(e.lanes).length} lanes`,
        m.length ? `abstained on answerable: ${m.map(([k, v]) => `${LANE_NAMES[k] || k} ${v}/${e.lanes[k].positive_queries}`).join(", ")} (negative result kept)` : "no abstentions on answerable queries"]; }
    case "receipt": return [`bundle ${short(e.deterministic_sha256)}…`, `code tree ${short(e.code_tree_sha256)}…`];
    case "learn": return e.lines || [e.note];
  }
  return [];
}
function renderLoop() {
  const L = S.loop, st = L.stations, n = st.length, W = 360, H = 300, cx = W / 2, cy = H / 2, rx = 140, ry = 96, tilt = -22 * Math.PI / 180;
  const pos = st.map((_, i) => { const a = -Math.PI / 2 + (i / n) * 2 * Math.PI, x = rx * Math.cos(a), y = ry * Math.sin(a);
    return [cx + x * Math.cos(tilt) - y * Math.sin(tilt), cy + x * Math.sin(tilt) + y * Math.cos(tilt)]; });
  const arcs = pos.map((p, i) => { const q = pos[(i + 1) % n]; return `<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" class="larc ${i === n - 1 ? "close" : ""}" marker-end="url(#arr)"/>`; }).join("");
  const nodes = st.map((s, i) => { const [x, y] = pos[i], c = s.id === "receipt" ? "#DF735F" : STATE_COL[s.evidence.state];
    return `<g class="lnode" data-id="${s.id}"><circle cx="${x}" cy="${y}" r="17" fill="rgba(8,11,18,.9)" stroke="${c}" stroke-width="2"/><circle cx="${x}" cy="${y}" r="5" fill="${c}"/>
      <text x="${x}" y="${y + (y > cy ? 32 : -24)}" text-anchor="middle">${esc(s.id)}</text></g>`; }).join("");
  const ok = st.every((s) => s.evidence.state !== "blocked");
  $("loopRing").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="loop of ${n} stations">
    <defs><marker id="arr" viewBox="0 0 10 10" refX="22" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#9AA7BD"/></marker>
    <radialGradient id="lg"><stop offset="0" stop-color="rgba(92,196,191,.18)"/><stop offset="1" stop-color="rgba(92,196,191,0)"/></radialGradient></defs>
    <ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" transform="rotate(-22 ${cx} ${cy})" fill="url(#lg)" stroke="rgba(233,238,246,.18)" stroke-dasharray="2 5"/>
    ${arcs}${nodes}
    <text x="${cx}" y="${cy - 6}" text-anchor="middle" class="lcenter">${L.bounded_steps} bounded stages</text>
    <text x="${cx}" y="${cy + 12}" text-anchor="middle" class="lcenter ${ok ? "okc" : "badc"}">terminal: ${esc(L.terminal_state)}</text></svg>`;
  $("loopCards").innerHTML = st.map((s) => `<div class="lcard st-${s.evidence.state}" data-id="${s.id}">
    <div class="lch"><span class="ldot" style="background:${s.id === "receipt" ? "#DF735F" : STATE_COL[s.evidence.state]}"></span><b>${esc(s.label)}</b><span class="lstate">${esc(s.evidence.state.toUpperCase())}</span></div>
    <div class="lstages">${s.stages.map((g) => `<code>${esc(g)}</code>`).join(" ")}</div>
    ${stationLines(s).map((l) => `<div class="lline">${esc(l)}</div>`).join("")}
    ${s.hashes.length ? `<div class="lhash">${s.hashes.map((h) => `${esc(h.stage)} ${short(h.sha256)}`).join(" · ")}</div>` : ""}</div>`).join("");
  const c = L.captions, chip = (t, out) => `<span class="lchip ${out ? "out" : ""}">${esc(t)}${out ? " · out of scope for this CPU demo (no training)" : ""}</span>`;
  $("loopCaps").innerHTML = `
    <div class="lcap"><b>Control loop</b><div>${c.control.map((t) => chip(t)).join("<i>→</i>")}</div><p>Here: observe = manifest + schema, reason = scoring lanes, decide = gate or abstain, execute = the run itself, verify = NumPy cross-check, learn = replay.</p></div>
    <div class="lcap"><b>Backend honesty loop</b><div>${c.honesty.map((t) => chip(t, c.honesty_out_of_scope.includes(t))).join("<i>→</i>")}</div><p>Here: the gate prefers ABSTAIN to a wrong answer, negative results are kept, and nothing is promoted without a receipt.</p></div>
    <div class="lcap"><b>Ouroboros loop</b><div>${c.ouroboros.map((t) => chip(t)).join("<i>→</i>")}</div><p>Here: ${L.bounded_steps} fixed stages, a declared terminal state, and a receipt that replay, tamper test and resume feed back into.</p></div>`;
}
async function closeLoop() {
  const b = $("closeLoop"); b.disabled = true; S.view?.scan(true);
  const learn = S.loop.stations.find((s) => s.id === "learn");
  learn.evidence = { state: "pending", lines: ["running replay, tamper test, interrupt + resume…"] }; renderLoop();
  try {
    const rp = await j("/api/replay", { method: "POST" }), tp = await j("/api/tamper", { method: "POST" }), rs = await j("/api/resume", { method: "POST" });
    const good = rp.match && tp.rejected && rs.match && rs.killed;
    learn.evidence = { state: good ? "green" : "blocked", lines: [
      `replay ${rp.match ? "MATCH" : "MISMATCH"} · ${short(rp.replayed_deterministic_sha256)}…`,
      `forged bundle ${tp.rejected ? "REJECTED" : "ACCEPTED"} (its own hash valid: ${tp.forged_bundle_self_hash_valid})`,
      `hard kill after attention, resumed ${rs.resumed_stages.length} stages · ${rs.match ? "MATCH" : "MISMATCH"}`] };
    learn.hashes = [{ stage: "replay", sha256: rp.replayed_deterministic_sha256 }, { stage: "resume", sha256: rs.resumed_deterministic_sha256 }];
    S.view?.flash(good ? "ok" : "bad");
  } catch (e) { learn.evidence = { state: "blocked", lines: [e.message] }; }
  renderLoop(); b.disabled = false; S.view?.scan(false);
}

// ------------------------------------------------------------------ extension hook
// A later pipeline stage or panel plugs in here without touching the rest of the page:
//   window.YARQA_EXTENSIONS.push({ id: "my-panel", title: "…", render: async (el, S) => { … } });
// Stages come from the back end (/api/stages, i.e. pipeline.STAGES), so a stage added there appears on the rail
// automatically. /api/extensions lists server-side extensions (empty by default).
window.YARQA_EXTENSIONS = window.YARQA_EXTENSIONS || [];
async function mountExtensions() {
  let server = [];
  try { server = (await j("/api/extensions")).extensions || []; } catch { /* optional */ }
  const all = [...server.map((x) => ({ ...x, render: (el) => (el.innerHTML = `<div class="note">${esc(x.description || "")}</div>`) })), ...window.YARQA_EXTENSIONS];
  const host = $("extensions"); host.hidden = all.length === 0;
  for (const x of all) { const sec = document.createElement("section"); sec.className = "panel";
    sec.innerHTML = `<div class="panel-h"><span class="tag">EXT</span><h2>${esc(x.title || x.id)}</h2></div><div></div>`; host.appendChild(sec); await x.render(sec.lastChild, S); }
}

// ------------------------------------------------------------------ boot
async function boot() {
  [S.meta, S.scene, S.stages, S.loop] = await Promise.all([j("/api/meta"), j("/api/scene"), j("/api/stages"), j("/api/loop")]);
  S.scene.profiles.forEach((p) => (S.profileByCycle[p.cycle] = p));
  renderHeader(); renderQueryChips(); renderMetrics(); renderRail(); renderLoop(); renderLegend(S.scene);
  const el = $("stage3d");
  try { S.view = (!PARAMS.has("force2d") && hasWebGL()) ? await mount3D(el, S.scene) : mount2D(el, S.scene); }
  catch (e) { console.error(e); S.view = mount2D(el, S.scene); }
  document.documentElement.dataset.renderer = S.view.backend;
  await mountExtensions();
  $("go").onclick = () => search($("q").value); $("q").onkeydown = (e) => { if (e.key === "Enter") search($("q").value); };
  $("live").onclick = runLive; $("closeLoop").onclick = closeLoop; $("replay").onclick = doReplay; $("tamper").onclick = doTamper;
  $("view").onclick = async () => { const pre = $("rjson"); if (!pre.hidden) { pre.hidden = true; $("view").setAttribute("aria-expanded", "false"); return; } try { pre.textContent = JSON.stringify(await j("/api/receipt"), null, 1); } catch (e) { pre.textContent = "Could not load the receipt: " + e.message; } pre.hidden = false; $("view").setAttribute("aria-expanded", "true"); };
  if (PARAMS.get("q")) await search(PARAMS.get("q"));
  if (PARAMS.get("select")) select(PARAMS.get("select"));
  if (PARAMS.has("replay")) await doReplay();
  if (PARAMS.has("tamper")) await doTamper();
  if (PARAMS.has("live")) runLive();
  if (PARAMS.has("loop")) await closeLoop();
  document.documentElement.dataset.ready = "1";
}
boot().catch((e) => { document.body.insertAdjacentHTML("afterbegin", `<div class="scope" style="border-color:#d65151">Front end failed to load: ${esc(e.message)}</div>`); });
