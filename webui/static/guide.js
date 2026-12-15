// Guided start + audience modes (New here / Investor / Developer). Additive: reads the same public APIs as the
// rest of the page, adds plain-language captions per panel and a short step-by-step tour. No new claims: every
// number shown here is read from /api/meta, /api/stages or /api/live/sources at load time.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const PARAMS = new URLSearchParams(location.search);
const MODES = { newcomer: "New here", investor: "Investor", developer: "Developer" };
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };
async function j(u) { const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u); return r.json(); }
const G = { meta: null, stages: null, live: null, mode: "newcomer" };

// Per-panel captions, keyed by the panel's tag text.
const CAP = {
  newcomer: {
    REAL: "Each column is one dive of a single ocean robot (Argo float). Teal points passed the official quality checks; red points failed and are never used.",
    QUERY: "Pick a question. If no checked reading matches it exactly, every method says it abstains instead of guessing.",
    LOOP: "The whole run as one loop: look at the data, score it, check it, decide, write a receipt, then replay it.",
    RECEIPT: "Seven steps run in order. Each one writes a fingerprint (hash) of its output, so a replay can check whether those recorded outputs still match.",
    LANES: "Five ways of finding the answer, side by side, so you can see which ones agree.",
    LINEAGE: "Where the selected number came from: the file, the dive and the depth level.",
    CHECK: "The scoring code is checked against a second, independent calculation. They should agree almost exactly.",
    MEASURED: "How each method did on the questions that were written down before anything ran.",
    VERIFY: "The receipt holds fingerprints of the recorded outputs. Clean replay should match them; Tamper test changes the bundle and should be caught.",
    LIVE: "A separate, newer part of the demo downloads public tide and ocean data. Each source has a rule about whether its values can be shared.",
    COMPARE: "Tide curves from three places are drawn together to compare their shapes. Different dates and different reference levels for sea height are labelled, not hidden.",
    "REVISION WATCH": "We download data for the same time period again and check whether the source has changed its numbers without saying so.",
  },
  investor: {
    REAL: "Real public data (Argo GDAC, delayed-mode). Only quality-passed levels are admitted; the rejected ones stay visible.",
    QUERY: "Pre-declared questions, including ones that must be refused. Honest abstention is part of what is measured.",
    LOOP: "The audit loop: every state shown here is read from the recorded receipt or from a live check on this server.",
    RECEIPT: "Reproducibility: re-running the seven stages on a pinned environment gives the same output hashes.",
    LANES: "Baselines (exact lookup, BM25) next to the YARQA-ATTN kernel, so results are compared, not asserted.",
    LINEAGE: "Provenance for each selected Argo answer: the value traces to its source file, profile and depth level.",
    CHECK: "Correctness check of the kernel against an independent NumPy reference.",
    MEASURED: "Measured on 13 fixed queries. The weaker multi-canal results are reported, not hidden.",
    VERIFY: "Tamper evidence: a clean replay matches; a modified bundle is rejected.",
    LIVE: "Licence-gated live data: sources that do not allow redistribution show provenance only on the public site.",
    COMPARE: "Cross-source tide comparison, shape only. A gap from prediction is not proof of storm surge.",
    "REVISION WATCH": "Detects silent upstream data changes by re-fetching fixed windows and comparing hashes.",
  },
  developer: {
    REAL: "GET /api/scene · five profiles with admitted / rejected levels and per-level provenance.",
    QUERY: "GET /api/search?q=…&k=5 · lanes answer only if the top hit is the exact float/cycle/level, else ABSTAIN.",
    LOOP: "GET /api/loop · POST /api/replay · POST /api/tamper · POST /api/resume (hard kill + resume).",
    RECEIPT: "GET /api/stages · GET /api/run/stream (SSE) re-runs every stage in a temp dir and compares hashes.",
    LANES: "exact_lookup · bm25 · yarqa_attn_{1,2,4}canal, all scored by the same abstention rule.",
    LINEAGE: "provenance object: file, profile_index, level_index, QC flags, units, source sha256.",
    CHECK: "crosscheck stage: kernel vs reference_numpy.py, atol = rtol = 1e-5.",
    MEASURED: "metrics block of the receipt bundle (GET /api/receipt).",
    VERIFY: "deterministic_sha256 covers the deterministic section; GET /api/receipt/download for the bundle.",
    LIVE: "GET /api/live/sources · GET /api/live/sample/{id} · POST /api/live/fetch/{id} · licence gate in webui/app.py::_gate.",
    COMPARE: "GET /api/live/compare · POST /api/live/compare/run · live/compare.py.",
    "REVISION WATCH": "GET /api/live/revisions · POST /api/live/revisions/run · live/revisions.py.",
  },
};

const TOURS = {
  newcomer: [
    ["REAL", "1 · Real ocean data", "These columns are five dives of one ocean robot. Teal = passed the quality checks. Red = failed, never used. Drag to spin it."],
    ["QUERY", "2 · Ask a question", "We'll ask Q01. Watch every method answer, or abstain when the data isn't there.", "q01"],
    ["LANES", "3 · Methods side by side", "Each column is a different way of finding the answer. Same rule for all: exact match or abstain."],
    ["LINEAGE", "4 · Where it came from", "The answer traces back to the original file, the dive and the depth level."],
    ["VERIFY", "5 · Check the receipt", "We'll run Clean replay: the recorded run is checked again from scratch. The fingerprint should match.", "replay"],
    ["LIVE", "6 · Live, with licence rules", "A newer lane fetches public tide and ocean data live. Sources that don't allow sharing show only where the data came from."],
  ],
  investor: [
    ["REAL", "What it is", "A bounded CPU research prototype: real public Argo ocean data, quality-gated, with provenance on every value."],
    ["MEASURED", "What is measured", "13 questions declared before anything ran. Baselines and kernel compared on the same rule; the weaker results are shown."],
    ["VERIFY", "Why trust it", "We'll run Clean replay. Same inputs, same pinned environment, same fingerprint. Tamper test shows a change is caught.", "replay"],
    ["LIVE", "Live data, licence-gated", "27 sources scouted. Values from sources that do not allow redistribution are withheld on the public site."],
    ["COMPARE", "Beyond one dataset", "Cross-source tide shapes from Atlantic Canada / Maine and Japan, with every caveat labelled."],
    ["GUIDE", "What is not proven", "Not production, not a trained model, not a held-out benchmark, not scientific validation, no GPU claim. The scope line at the top says so too."],
  ],
  developer: [
    ["RECEIPT", "Pipeline stages", "Seven stages, each with a recorded output hash. Run live pipeline re-executes them in a temp dir and compares.", "live"],
    ["CHECK", "Independent cross-check", "Kernel output vs an independent NumPy reference on every comparison, atol = rtol = 1e-5."],
    ["VERIFY", "Replay and tamper", "We'll run Tamper test: the modified bundle should be rejected.", "tamper"],
    ["LOOP", "Kill and resume", "Close the loop runs replay, tamper and a hard-kill-and-resume check, all from this server."],
    ["LIVE", "Live lane + licence gate", "Additive lane; does not read or write the Argo receipt. Public mode strips values for redistribute != yes."],
    ["REVISION WATCH", "Revision watch", "Fixed windows re-fetched; payload and parsed-value SHA-256 compared with earlier fetches."],
  ],
};

function panelByTag(tag) {
  if (tag === "GUIDE") return $("guide");
  for (const t of document.querySelectorAll(".panel-h .tag")) if (t.textContent.trim() === tag) return t.closest(".panel");
  return null;
}

function lane(m, k) { const x = m && m[k]; return x ? x.answered_correctly + "/" + x.positive_queries : "—"; }

function modeBody() {
  const m = G.meta, met = m?.metrics || {}, at = m?.admission_totals || {}, cc = m?.crosscheck || {}, v = m?.versions || {};
  const lc = G.live?.counts || {}, nsrc = G.live?.sources?.length;
  const sha = m?.deterministic_sha256 || "";
  const shaShort = sha ? sha.slice(0, 8) + "…" + sha.slice(-4) : "—";
  if (G.mode === "investor") return '<div class="g-cols">'
    + '<div><h3>What it is</h3><p>A bounded research prototype that runs on an ordinary CPU. It takes real public ocean data (one Argo float, five profiles), keeps only quality-passed readings, answers a fixed set of questions, and writes a receipt anyone can replay.</p></div>'
    + '<div><h3>Why it matters</h3><p>Research teams may need to show where a number came from and to check whether recorded outputs still match their receipt. Here that is checkable in about a minute: provenance for each answer, honest abstention, and a receipt that replays to the same fingerprint.</p></div>'
    + '<div><h3>What is shown on this run</h3><ul>'
    + '<li>Same fingerprint on replay: <code>' + esc(shaShort) + '</code> (Python ' + esc(v.python || "") + ', CPU torch ' + esc(v.torch || "") + ')</li>'
    + '<li>A tampered bundle is rejected (try Tamper test below)</li>'
    + '<li>Kernel matches an independent reference on ' + esc(cc.comparisons ?? "—") + ' comparisons</li>'
    + '<li>Positive questions answered correctly: exact lookup ' + lane(met, "exact_lookup") + ', BM25 ' + lane(met, "bm25") + ', YARQA-ATTN with 1 canal ' + lane(met, "yarqa_attn_1canal") + ', 2 canals ' + lane(met, "yarqa_attn_2canal") + ', 4 canals ' + lane(met, "yarqa_attn_4canal") + ' (weaker results reported as is)</li>'
    + '<li>' + esc(nsrc ?? "—") + ' live sources scouted, ' + esc(lc.live_publishable ?? "—") + ' publishable, ' + esc(lc.live_local_only ?? "—") + ' local only</li></ul></div>'
    + '<div><h3>What is not proven</h3><ul><li>Not production, not for navigation</li><li>Not a trained model and not a held-out benchmark</li><li>Not ocean-science or clinical validation</li><li>No GPU claim; tiny sample (' + esc(at.levels ?? "—") + ' levels, ' + esc(at.admitted ?? "—") + ' admitted)</li></ul></div></div>';
  if (G.mode === "developer") {
    const st = (G.stages?.stages || G.stages || []).map((s) => '<code>' + esc(s.name || s.id || s) + '</code>').join(" → ");
    const apis = ["/api/health", "/api/meta", "/api/stages", "/api/receipt", "/api/loop", "/api/live/sources", "/api/live/compare", "/api/live/revisions", "/docs"];
    return '<div class="g-cols">'
      + '<div><h3>Pipeline</h3><p>' + (st || "—") + '</p><p class="dim">Each stage writes an output hash into the receipt bundle; <code>deterministic_sha256</code> = <code>' + esc(shaShort) + '</code>.</p></div>'
      + '<div><h3>Reproduce</h3><pre class="g-pre">python -m yarqa_demo.pipeline run --out runs/main\nLIVE_OFFLINE=1 python -m pytest -q tests\npython webui/check_endpoints.py http://127.0.0.1:8766</pre><p class="dim">Python ' + esc(v.python || "") + ' · torch ' + esc(v.torch || "") + ' · numpy ' + esc(v.numpy || "") + '. The interpreter version is part of the hashed receipt. The fingerprint reproduces on the same platform and pinned software; Windows and Linux differ in the last float32 bits of the kernel output (Windows 17faab61…, Linux 6a2bf529…) while rankings and metrics match.</p></div>'
      + '<div><h3>Read-only APIs</h3><p class="g-apis">' + apis.map((a) => '<a href="' + a + '" target="_blank" rel="noopener">' + a + '</a>').join(" ") + '</p><p class="dim">POST: /api/replay · /api/tamper · /api/resume · /api/live/fetch/{id}</p></div>'
      + '<div><h3>Guarantees and limits</h3><ul><li>Abstain unless the top hit is the exact float / cycle / level</li><li>Kernel vs NumPy reference, max abs error ' + esc(cc.max_abs_error != null ? Number(cc.max_abs_error).toExponential(1) : "—") + '</li><li>Public mode (SPACE_ID or YARQA_PUBLIC=1) withholds values for redistribute != yes</li><li>Source: <a href="https://github.com/szl-holdings/yarqa-argo-receipts" target="_blank" rel="noopener">szl-holdings/yarqa-argo-receipts</a></li></ul></div></div>';
  }
  return '<div class="g-cols">'
    + '<div><h3>1 · Real data</h3><p>An ocean robot (an Argo float) dives and measures temperature, salt and pressure. We use five of its dives: ' + esc(at.levels ?? "—") + ' readings, of which ' + esc(at.admitted ?? "—") + ' pass the official quality checks.</p></div>'
    + '<div><h3>2 · Answer or abstain</h3><p>We ask ' + esc(m?.queries?.length ?? "—") + ' questions written down in advance. Some have an answer; some deliberately don\'t, and the right move there is to say "I don\'t know".</p></div>'
    + '<div><h3>3 · A receipt</h3><p>The run ends with a fingerprint (<code>' + esc(shaShort) + '</code>). Replaying the same inputs with the same recorded software setup should give the same fingerprint, and the separate tamper test checks that a modified bundle is rejected.</p></div>'
    + '<div><h3>Words used here</h3><ul><li><b>abstain</b>: refuse to answer rather than guess</li><li><b>hash</b>: a fingerprint of data</li><li><b>provenance</b>: where a value came from</li><li><b>live lane</b>: newer, separate public data feeds</li></ul></div></div>';
}

function renderGuide() {
  const g = $("guide"); if (!g) return;
  document.documentElement.dataset.audience = G.mode;
  g.querySelectorAll(".g-mode").forEach((b) => { const on = b.dataset.mode === G.mode; b.setAttribute("aria-selected", on ? "true" : "false"); b.tabIndex = on ? 0 : -1; });
  $("gBody").innerHTML = modeBody();
  // captions under each panel heading
  document.querySelectorAll(".panel-h .tag").forEach((t) => {
    const p = t.closest(".panel"); const key = t.textContent.trim(); const txt = CAP[G.mode][key];
    let c = p.querySelector(":scope > .aud"); if (!txt) { c?.remove(); return; }
    if (!c) { c = document.createElement("div"); c.className = "aud"; t.closest(".panel-h").insertAdjacentElement("afterend", c); }
    c.innerHTML = '<span class="aud-l">' + esc(MODES[G.mode]) + '</span> ' + esc(txt);
  });
}

function setMode(m, push) { if (!MODES[m]) m = "newcomer"; G.mode = m; store.set("yarqa.mode", m); renderGuide();
  if (push) { const u = new URL(location.href); u.searchParams.set("mode", m); history.replaceState(null, "", u); } }

// ------------------------------------------------------------ tour
let T = { i: -1, steps: [] };
function clearHi() { document.querySelectorAll(".tour-hi").forEach((e) => e.classList.remove("tour-hi")); }
function endTour() { T.i = -1; clearHi(); $("tour").hidden = true; $("gTour").focus(); }
function runAction(a) {
  if (a === "q01") document.querySelector(".qchip")?.click();
  else if (a === "replay") $("replay")?.click();
  else if (a === "tamper") $("tamper")?.click();
  else if (a === "live") $("live")?.click();
}
function showStep() {
  const s = T.steps[T.i]; if (!s) return endTour();
  const [tag, title, text, action] = s; const p = panelByTag(tag);
  clearHi(); if (p) { p.classList.add("tour-hi"); p.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); }
  $("tourStep").textContent = (T.i + 1) + " / " + T.steps.length + " · " + MODES[G.mode];
  $("tourTitle").textContent = title; $("tourText").textContent = text;
  $("tourDo").hidden = !action; $("tourDo").textContent = action === "q01" ? "Ask Q01" : action === "replay" ? "Run clean replay" : action === "tamper" ? "Run tamper test" : "Run live pipeline";
  $("tourDo").onclick = () => runAction(action);
  $("tourPrev").disabled = T.i === 0; $("tourNext").textContent = T.i === T.steps.length - 1 ? "Finish" : "Next";
  $("tour").hidden = false; $("tourNext").focus({ preventScroll: true });
}
function startTour() { T = { i: 0, steps: TOURS[G.mode] }; showStep(); }

function wire() {
  const tabs = [...document.querySelectorAll(".g-mode")];
  tabs.forEach((b, k) => { b.onclick = () => setMode(b.dataset.mode, true);
    b.onkeydown = (e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { const n = tabs[(k + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); setMode(n.dataset.mode, true); e.preventDefault(); } }; });
  $("gTour").onclick = startTour;
  $("gHide").onclick = () => { const g = $("guide"); const c = !g.classList.contains("collapsed"); g.classList.toggle("collapsed", c); $("gHide").setAttribute("aria-expanded", c ? "false" : "true"); $("gHide").textContent = c ? "show guide" : "hide guide"; store.set("yarqa.guide", c ? "collapsed" : "open"); };
  $("tourNext").onclick = () => { T.i++; T.i >= T.steps.length ? endTour() : showStep(); };
  $("tourPrev").onclick = () => { if (T.i > 0) { T.i--; showStep(); } };
  $("tourEnd").onclick = endTour;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && T.i >= 0) endTour(); });
}

async function boot() {
  wire();
  const want = PARAMS.get("mode") || store.get("yarqa.mode") || "newcomer";
  G.mode = MODES[want] ? want : "newcomer";
  if (store.get("yarqa.guide") === "collapsed" && !PARAMS.has("mode") && !PARAMS.has("tour")) $("gHide").click();
  renderGuide(); // render immediately with placeholders, then fill numbers
  const [meta, stages, live] = await Promise.allSettled([j("/api/meta"), j("/api/stages"), j("/api/live/sources")]);
  G.meta = meta.value || null; G.stages = stages.value || null; G.live = live.value || null;
  if (!G.meta) $("gBody").insertAdjacentHTML("beforeend", '<div class="warn">Could not load the receipt summary (' + esc(meta.reason?.message || "") + '). The rest of the page may still work; reload to retry.</div>');
  renderGuide();
  if (G.meta) $("gBody").querySelector(".warn")?.remove();
  if (PARAMS.has("tour")) { await new Promise((r) => { const w = () => document.documentElement.dataset.ready ? r() : setTimeout(w, 150); w(); }); startTour(); }
}
boot().catch((e) => console.error("guide:", e));
