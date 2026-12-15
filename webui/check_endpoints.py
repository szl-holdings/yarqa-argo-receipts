"""Smoke-check every endpoint of the holo web demo. Usage: python webui/check_endpoints.py [base_url]"""
import json, sys, urllib.error, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8766").rstrip("/")
results = []


def req(path, method="GET", timeout=120):
    r = urllib.request.Request(BASE + path, method=method, data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as f:
            return f.status, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


s, b = req("/api/health"); h = json.loads(b); sha = h["deterministic_sha256"]
check("/api/health", s == 200 and h["ok"], sha)
for p in ["/", "/classic", "/static/holo.js", "/static/scene3d.js", "/static/holo.css", "/static/vendor/three/three.module.min.js",
          "/static/vendor/three/addons/controls/OrbitControls.js", "/static/vendor/three/addons/postprocessing/UnrealBloomPass.js",
          "/static/brand/szl-tokens.css"]:
    s, b = req(p); check(p, s == 200 and len(b) > 100, f"{len(b)} bytes")
s, b = req("/api/meta"); m = json.loads(b); check("/api/meta", s == 200 and m["deterministic_sha256"] == sha, f"{len(m['queries'])} queries")
s, b = req("/api/scene"); sc = json.loads(b)
check("/api/scene", s == 200 and len(sc["profiles"]) > 0, f"{len(sc['profiles'])} profiles, admitted {sum(p['admitted'] for p in sc['profiles'])}, rejected {sum(p['rejected'] for p in sc['profiles'])}")
s, b = req("/api/stages"); st = json.loads(b); check("/api/stages", s == 200 and len(st["stages"]) > 0, f"{len(st['stages'])} stages")
s, b = req("/api/extensions"); check("/api/extensions", s == 200 and "extensions" in json.loads(b), b.decode()[:60])
s, b = req("/api/search?q=salinity%20at%20cycle%2050%20level%2012"); r = json.loads(b)
check("/api/search positive", s == 200 and isinstance(r["answers"].get("exact_lookup"), dict) and r["answers"]["exact_lookup"].get("doc_id") == "1900379:50:12", str(r["answers"].get("exact_lookup"))[:70])
s, b = req("/api/search?q=hello"); check("/api/search empty query -> 400", s == 400)
s, b = req("/api/search?q=temperature%20at%20cycle%2020%20level%200"); r = json.loads(b)
check("/api/search negative (abstains)", s == 200 and all(v == "ABSTAIN" for v in r["answers"].values()), str(r["answers"])[:70])
s, b = req("/api/receipt"); check("/api/receipt", s == 200 and json.loads(b)["deterministic_sha256"] == sha)
s, b = req("/api/receipt/download"); check("/api/receipt/download", s == 200 and len(b) > 1000, f"{len(b)} bytes")
s, b = req("/api/replay", "POST"); r = json.loads(b); check("/api/replay", s == 200 and r.get("match") is True, str({k: r.get(k) for k in ('match',)}))
s, b = req("/api/tamper", "POST"); r = json.loads(b); check("/api/tamper", s == 200 and r.get("rejected") is True, str({k: r.get(k) for k in ('rejected',)}))
s, b = req("/api/loop"); L = json.loads(b)
check("/api/loop", s == 200 and len(L["stations"]) == 6 and L["deterministic_sha256"] == sha, " ".join(f"{x['id']}={x['evidence']['state']}" for x in L["stations"]))
s, b = req("/api/resume", "POST"); r = json.loads(b)
check("/api/resume (hard kill + resume)", s == 200 and r.get("killed") and r.get("match") is True, f"resumed {len(r.get('resumed_stages', []))} stages")
s, b = req("/api/run/stream", timeout=300); ev = [json.loads(l[5:]) for l in b.decode().splitlines() if l.startswith("data:")]
done = [e for e in ev if e.get("type") == "done"]
check("/api/run/stream (live pipeline)", s == 200 and done and done[0].get("match") is True,
      f"{sum(e.get('type') == 'stage' for e in ev)} stage events, fresh={done[0].get('fresh_deterministic_sha256', '')[:16] if done else None}")
print(f"\n{sum(results)}/{len(results)} checks passed against {BASE}")
sys.exit(0 if all(results) else 1)
