
// 3D holographic view of the Argo profiles. Geometry is bound only to real data from /api/scene:
// admitted levels at their recorded pressure, rejected levels in quarantine stacks above the surface
// (no valid pressure, so never drawn at a depth). Labels are decluttered in screen space every frame.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

export function mount3D(el, scene, ctx) {
  const { tempColor, onSelect, onHover, shot, reducedMotion } = ctx;
  const W = () => el.clientWidth, H = () => el.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: shot, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); renderer.setSize(W(), H());
  renderer.setClearColor(0x03060b, 1); renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.95;
  el.appendChild(renderer.domElement);
  const sc = new THREE.Scene(); sc.fog = new THREE.FogExp2(0x03060b, 0.028);
  const cam = new THREE.PerspectiveCamera(42, W() / H(), 0.1, 200);
  const HOME = { pos: new THREE.Vector3(8.4, 3.6, 9.4), tgt: new THREE.Vector3(0, -1.7, 0) };
  cam.position.copy(HOME.pos);
  const ctl = new OrbitControls(cam, renderer.domElement); ctl.target.copy(HOME.tgt); ctl.enableDamping = true; ctl.dampingFactor = 0.08;
  ctl.minDistance = 4; ctl.maxDistance = 30; ctl.autoRotate = !shot && !reducedMotion; ctl.autoRotateSpeed = 0.45;

  // ---- post-processing: soft bloom for the holographic glow
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(sc, cam));
  const bloom = new UnrealBloomPass(new THREE.Vector2(W(), H()), 0.42, 0.35, 0.62); composer.addPass(bloom);
  composer.addPass(new OutputPass());

  // ---- coordinates (local, not to scale; stated in the legend)
  const P = scene.profiles;
  const lat0 = P.reduce((a, p) => a + p.latitude, 0) / P.length, lon0 = P.reduce((a, p) => a + p.longitude, 0) / P.length, K = 3.0;
  const adm = P.flatMap((p) => p.admitted_levels.map((l) => ({ p, l })));
  const maxP = Math.max(...adm.map((x) => x.l.measurements.PRES.value), 1);
  const DEPTH = 7.5, Y = (pres) => -(pres / maxP) * DEPTH, X = (lon) => (lon - lon0) * K, Z = (lat) => -(lat - lat0) * K;
  const temps = adm.map((x) => x.l.measurements.TEMP.value), tlo = Math.min(...temps), thi = Math.max(...temps);

  // ---- labels with priority-based screen-space declutter and optional leader lines
  const labels = [];
  const lab = (text, pos, { cls = "", prio = 1, leader = null, always = false } = {}) => {
    const d = document.createElement("div"); d.className = "label3d " + cls; d.textContent = text; el.appendChild(d);
    const L = { d, pos, prio, leader, always, w: 0, h: 0, on: true }; labels.push(L); return L;
  };
  const leaderSvg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); leaderSvg.setAttribute("class", "leaders"); el.appendChild(leaderSvg);

  // ---- holographic sea surface: animated grid + sweep ring (shader)
  const surfMat = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { uTime: { value: 0 }, uScan: { value: 0 } },
    vertexShader: `varying vec2 vUv; varying vec3 vP; void main(){ vUv=uv; vP=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `varying vec2 vUv; varying vec3 vP; uniform float uTime; uniform float uScan;
      float gridl(vec2 p, float s){ vec2 g=abs(fract(p/s-.5)-.5)/fwidth(p/s); return 1.-min(min(g.x,g.y),1.); }
      void main(){ vec2 p=vP.xy; float r=length(p); float fade=smoothstep(7.2,2.,r);
        float g=gridl(p,.5)*.35+gridl(p,2.5)*.6;
        float ring=smoothstep(.12,0.,abs(r-mod(uTime*1.6,8.)))*.55*(.4+uScan);
        vec3 col=vec3(.21,.67,.64)*g+vec3(.36,.77,.75)*ring;
        gl_FragColor=vec4(col,(g*.55+ring+.035)*fade); }` });
  surfMat.extensions = { derivatives: true };
  const surf = new THREE.Mesh(new THREE.PlaneGeometry(16, 16), surfMat); surf.rotation.x = -Math.PI / 2; sc.add(surf);

  // ---- depth axis with ticks (placed beside the admitted profile, away from the cycle labels)
  const pAdm = P.find((p) => p.admitted_levels.length) || P[0];
  const axX = X(pAdm.longitude) - 1.25, axZ = Z(pAdm.latitude) + 0.6;
  const axisMat = new THREE.LineBasicMaterial({ color: 0x9aa7bd, transparent: true, opacity: 0.8 });
  sc.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(axX, 0, axZ), new THREE.Vector3(axX, Y(maxP), axZ)]), axisMat));
  const tickPts = [];
  for (let d = 0; d <= maxP; d += 100) { const big = d % 500 === 0, y = Y(d), len = big ? 0.22 : 0.1; tickPts.push(axX, y, axZ, axX + len, y, axZ);
    if (big) lab(`${d} dbar`, new THREE.Vector3(axX - 0.12, y, axZ), { cls: "tick", prio: 5, always: true }); }
  const tg = new THREE.BufferGeometry(); tg.setAttribute("position", new THREE.Float32BufferAttribute(tickPts, 3));
  sc.add(new THREE.LineSegments(tg, axisMat));
  lab(`max ${maxP} dbar`, new THREE.Vector3(axX - 0.12, Y(maxP) - 0.35, axZ), { cls: "tick dim", prio: 2 });

  // ---- lat/lon edge ticks
  const lons = P.map((p) => p.longitude), lats = P.map((p) => p.latitude);
  for (let lo = Math.ceil(Math.min(...lons)); lo <= Math.floor(Math.max(...lons)); lo++) lab(`${Math.abs(lo)}°W`, new THREE.Vector3(X(lo), 0, 6.6), { cls: "dim", prio: 0 });
  for (let la = Math.ceil(Math.min(...lats)); la <= Math.floor(Math.max(...lats)); la++) lab(`${la}°N`, new THREE.Vector3(-6.6, 0, Z(la)), { cls: "dim", prio: 0 });

  // ---- glow sprite material for points
  const ptsMat = (size, opacity) => new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.NormalBlending,
    uniforms: { uSize: { value: size * renderer.getPixelRatio() }, uOpacity: { value: opacity }, uHover: { value: -1 } },
    vertexShader: `attribute vec3 color; attribute float aId; varying vec3 vC; varying float vH; uniform float uSize; uniform float uHover;
      void main(){ vC=color; vH=abs(aId-uHover)<.5?1.:0.; vec4 mv=modelViewMatrix*vec4(position,1.); gl_PointSize=uSize*(1.+vH*.9)*(14./-mv.z); gl_Position=projectionMatrix*mv; }`,
    fragmentShader: `varying vec3 vC; varying float vH; uniform float uOpacity;
      void main(){ float d=length(gl_PointCoord-.5); if(d>.5) discard; float core=smoothstep(.5,.0,d); float rim=smoothstep(.5,.38,d)-smoothstep(.38,.26,d);
        vec3 c=mix(vC,vec3(1.),vH*.35); gl_FragColor=vec4(c*(.5+core*.65)+rim*vH*.8, uOpacity*max(core,rim*vH)); }` });

  // ---- admitted levels at recorded pressure, coloured by temperature
  const admPos = [], admCol = [], admId = [], ids = [];
  adm.forEach(({ p, l }, i) => { admPos.push(X(p.longitude), Y(l.measurements.PRES.value), Z(p.latitude)); admCol.push(...tempColor(l.measurements.TEMP.value, tlo, thi)); admId.push(i); ids.push(l.doc_id); });
  const admGeo = new THREE.BufferGeometry();
  admGeo.setAttribute("position", new THREE.Float32BufferAttribute(admPos, 3)); admGeo.setAttribute("color", new THREE.Float32BufferAttribute(admCol, 3)); admGeo.setAttribute("aId", new THREE.Float32BufferAttribute(admId, 1));
  const admPts = new THREE.Points(admGeo, ptsMat(21, 1)); sc.add(admPts);
  // profile curve through the admitted levels (tube, temperature-coloured via vertex colours)
  for (const p of P) if (p.admitted_levels.length > 1) {
    const pts = p.admitted_levels.map((l) => new THREE.Vector3(X(p.longitude), Y(l.measurements.PRES.value), Z(p.latitude)));
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0x5cc4bf, transparent: true, opacity: 0.35, blending: THREE.AdditiveBlending }));
    sc.add(line);
  }

  // ---- rejected levels: quarantine stacks above the surface, distinct colour + hollow ring style
  const rejPos = [], rejCol = [], rejId = [], rejMeta = [];
  for (const p of P) p.rejected_levels.forEach((lv, i) => { rejPos.push(X(p.longitude), 0.22 + i * 0.022, Z(p.latitude)); rejCol.push(0.84, 0.3, 0.3); rejId.push(rejMeta.length); rejMeta.push({ p, lv }); });
  const rejGeo = new THREE.BufferGeometry();
  rejGeo.setAttribute("position", new THREE.Float32BufferAttribute(rejPos, 3)); rejGeo.setAttribute("color", new THREE.Float32BufferAttribute(rejCol, 3)); rejGeo.setAttribute("aId", new THREE.Float32BufferAttribute(rejId, 1));
  const rejPts = new THREE.Points(rejGeo, ptsMat(11, 0.7)); sc.add(rejPts);
  // translucent "quarantine" cylinders so rejected stacks read as a different kind of object
  for (const p of P) if (p.rejected) {
    const h = p.rejected * 0.022 + 0.1, cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, h, 20, 1, true),
      new THREE.MeshBasicMaterial({ color: 0xd65151, transparent: true, opacity: 0.08, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
    cyl.position.set(X(p.longitude), 0.17 + h / 2, Z(p.latitude)); sc.add(cyl);
  }

  // ---- surface positions + float track in cycle order, cycle badges with leader lines (staggered heights)
  const byCycle = [...P].sort((a, b) => a.cycle - b.cycle);
  const trackPts = byCycle.map((p) => new THREE.Vector3(X(p.longitude), 0.01, Z(p.latitude)));
  const curve = new THREE.CatmullRomCurve3(trackPts, false, "centripetal");
  const trackLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(curve.getPoints(200)), new THREE.LineDashedMaterial({ color: 0x9aa7bd, dashSize: 0.18, gapSize: 0.1, transparent: true, opacity: 0.8 }));
  trackLine.computeLineDistances(); sc.add(trackLine);
  const cycLabels = byCycle.map((p, i) => {
    const base = new THREE.Vector3(X(p.longitude), p.rejected ? 0.3 + p.rejected * 0.022 : 0.05, Z(p.latitude));
    const tip = base.clone().add(new THREE.Vector3(0, 0.55 + (i % 3) * 0.42, 0));
    return lab(`c${p.cycle}`, tip, { cls: p.admitted ? "ok badge" : "rej badge", prio: 4, leader: base, always: true });
  });

  // ---- animated float marker: plays back the recorded track and the recorded admitted levels (not real time)
  const floatMk = new THREE.Mesh(new THREE.OctahedronGeometry(0.12), new THREE.MeshBasicMaterial({ color: 0xe9eef6 }));
  const floatGlow = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute([0, 0, 0], 3)).setAttribute("color", new THREE.Float32BufferAttribute([0.8, 0.9, 1], 3)).setAttribute("aId", new THREE.Float32BufferAttribute([-9], 1)), ptsMat(70, 0.55));
  sc.add(floatMk, floatGlow);
  const profPts = pAdm.admitted_levels.map((l) => new THREE.Vector3(X(pAdm.longitude), Y(l.measurements.PRES.value), Z(pAdm.latitude)));
  const tAt = (t) => { // 0..1 drift along track, 1..2 descend to deepest recorded level, 2..3 ascend through recorded levels
    if (t < 1) return curve.getPoint(t);
    const s = t < 2 ? t - 1 : 3 - t, idx = s * (profPts.length - 1), a = Math.floor(idx), b = Math.min(profPts.length - 1, a + 1);
    return profPts[a].clone().lerp(profPts[b], idx - a);
  };
  const playLbl = lab("playback of recorded positions", new THREE.Vector3(), { cls: "dim", prio: 1 });

  // ---- SZL orbit (-22°), silver linework
  const orbit = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(new THREE.EllipseCurve(0, 0, 8.4, 3.7, 0, Math.PI * 2).getPoints(180).map((p) => new THREE.Vector3(p.x, 0, p.y))),
    new THREE.LineBasicMaterial({ color: 0x5c6b86, transparent: true, opacity: 0.3 }));
  orbit.rotation.z = (-22 * Math.PI) / 180; orbit.position.y = -3; sc.add(orbit);

  // ---- highlight rings (lane top hits) + single coral selection with a beam to the surface
  const hl = new THREE.Group(); sc.add(hl);
  const sel = new THREE.Mesh(new THREE.SphereGeometry(0.1, 24, 16), new THREE.MeshBasicMaterial({ color: 0xdf735f })); sel.visible = false; sc.add(sel);
  const selGlow = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute([0, 0, 0], 3)).setAttribute("color", new THREE.Float32BufferAttribute([0.87, 0.45, 0.37], 3)).setAttribute("aId", new THREE.Float32BufferAttribute([-9], 1)), ptsMat(80, 0.9));
  selGlow.visible = false; sc.add(selGlow);
  const beam = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0xdf735f, transparent: true, opacity: 0.7 })); beam.visible = false; sc.add(beam);
  const selLbl = lab("", new THREE.Vector3(), { cls: "sel", prio: 9 }); selLbl.on = false;
  const posOf = (id) => { const i = ids.indexOf(id); return i < 0 ? null : new THREE.Vector3(admPos[3 * i], admPos[3 * i + 1], admPos[3 * i + 2]); };

  // ---- scan plane (only while a run/replay is executing)
  const scan = new THREE.Mesh(new THREE.PlaneGeometry(16, 16), new THREE.MeshBasicMaterial({ color: 0x5cc4bf, transparent: true, opacity: 0.06, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
  scan.rotation.x = -Math.PI / 2; scan.visible = false; sc.add(scan);

  // ---- picking
  const ray = new THREE.Raycaster(); ray.params.Points.threshold = 0.32; const m2 = new THREE.Vector2();
  const tip = document.createElement("div"); tip.className = "tip"; el.appendChild(tip);
  function pick(ev) {
    const r = renderer.domElement.getBoundingClientRect(); m2.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(m2, cam); const hit = ray.intersectObjects([admPts, rejPts])[0];
    if (!hit) return null; return hit.object === admPts ? { kind: "adm", i: hit.index } : { kind: "rej", i: hit.index };
  }
  renderer.domElement.addEventListener("pointermove", (ev) => {
    const h = pick(ev); admPts.material.uniforms.uHover.value = h && h.kind === "adm" ? h.i : -1; rejPts.material.uniforms.uHover.value = h && h.kind === "rej" ? h.i : -1;
    if (!h) { tip.style.display = "none"; renderer.domElement.style.cursor = ""; return; }
    renderer.domElement.style.cursor = "pointer"; const r = el.getBoundingClientRect();
    tip.innerHTML = h.kind === "adm" ? onHover(ids[h.i]) : (() => { const { p, lv } = rejMeta[h.i];
      return `<b>REJECTED · cycle ${p.cycle} level ${lv.level_index}</b><br>${p.time_utc} · ${p.latitude}°, ${p.longitude}°<br>${lv.reasons.join(", ")}<br><span style="color:#8B98AC">no valid pressure, so not drawn at a depth</span>`; })();
    tip.style.display = "block"; tip.style.left = Math.min(ev.clientX - r.left + 14, W() - 290) + "px"; tip.style.top = ev.clientY - r.top + 12 + "px";
  });
  renderer.domElement.addEventListener("pointerleave", () => (tip.style.display = "none"));
  renderer.domElement.addEventListener("click", (ev) => { const h = pick(ev); if (h && h.kind === "adm") onSelect(ids[h.i]); });

  // ---- frame loop with label declutter
  const v = new THREE.Vector3(), v2 = new THREE.Vector3(); let frames = 0, playT = 0, last = 0;
  function overlaps(a, b) { return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h; }
  function placeLabels() {
    const placed = []; let svg = "";
    if (!(W() > 0 && H() > 0)) return;
    const order = labels.filter((L) => L.on).sort((a, b) => b.prio - a.prio);
    for (const L of labels) if (!L.on) L.d.style.display = "none";
    for (const L of order) {
      v.copy(L.pos).project(cam); if (v.z > 1 || Math.abs(v.x) > 1.05 || Math.abs(v.y) > 1.05) { L.d.style.display = "none"; continue; }
      const x = ((v.x + 1) / 2) * W(), y = ((1 - v.y) / 2) * H();
      if (!Number.isFinite(x) || !Number.isFinite(y)) { L.d.style.display = "none"; continue; }
      if (!L.w) { L.d.style.display = "block"; L.w = L.d.offsetWidth + 6; L.h = L.d.offsetHeight + 4; }
      const box = { x: x - L.w / 2, y: y - L.h / 2, w: L.w, h: L.h };
      if (placed.some((b) => overlaps(box, b)) && !(L.always && L.prio >= 5)) { L.d.style.display = "none"; continue; }
      placed.push(box); L.d.style.display = "block"; L.d.style.left = x + "px"; L.d.style.top = y + "px";
      if (L.leader && Number.isFinite(v2.copy(L.leader).project(cam).x)) { svg += `<line x1="${x}" y1="${y + L.h / 2 - 2}" x2="${((v2.x + 1) / 2) * W()}" y2="${((1 - v2.y) / 2) * H()}"/>`; }
    }
    leaderSvg.innerHTML = svg;
  }
  function loop(t) {
    const dt = Math.min(0.05, (t - last) / 1000 || 0); last = t;
    ctl.update(); surfMat.uniforms.uTime.value = t / 1000;
    if (scan.visible) scan.position.y = -(((t / 1000) * 0.9) % 1) * DEPTH;
    if (!reducedMotion) playT = (playT + dt / 6) % 3; else playT = 0;
    const fp = tAt(shot ? 1.35 : playT); floatMk.position.copy(fp); floatGlow.position.copy(fp); floatMk.rotation.y = t / 700; playLbl.pos.copy(fp).add(new THREE.Vector3(0.9, 0.15, 0));
    for (const g of hl.children) { const s = 1 + 0.2 * Math.sin(t / 280); g.scale.set(s, s, s); g.lookAt(cam.position); }
    composer.render(); placeLabels();
    if (!shot || ++frames < 90) requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
  new ResizeObserver(() => { if (!(W() > 0 && H() > 0)) return; renderer.setSize(W(), H()); composer.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix(); }).observe(el);

  return {
    backend: "webgl",
    setAutoRotate(on) { ctl.autoRotate = on; return ctl.autoRotate; }, toggleAutoRotate() { ctl.autoRotate = !ctl.autoRotate; return ctl.autoRotate; },
    reset() { cam.position.copy(HOME.pos); ctl.target.copy(HOME.tgt); },
    highlight(list) { hl.clear(); for (const id of new Set(list)) { const p = posOf(id); if (!p) continue;
      const ring = new THREE.Mesh(new THREE.RingGeometry(0.17, 0.21, 40), new THREE.MeshBasicMaterial({ color: 0x5cc4bf, transparent: true, opacity: 0.95, side: THREE.DoubleSide })); ring.position.copy(p); hl.add(ring); } },
    select(id) { const p = id && posOf(id); sel.visible = selGlow.visible = beam.visible = !!p; selLbl.on = !!p; if (!p) return;
      sel.position.copy(p); selGlow.position.copy(p); beam.geometry.dispose(); beam.geometry = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(p.x, 0, p.z), p]);
      const l = adm[ids.indexOf(id)].l.measurements; selLbl.d.textContent = `${id} · ${l.PRES.value} dbar · ${l.TEMP.value} °C`; selLbl.w = 0; selLbl.pos.copy(p).add(new THREE.Vector3(0.95, 0, 0)); },
    scan(on) { scan.visible = on; surfMat.uniforms.uScan.value = on ? 1 : 0; },
    flash(kind) { el.classList.remove("flash-red", "flash-ok"); void el.offsetWidth; el.classList.add(kind === "ok" ? "flash-ok" : "flash-red"); },
  };
}