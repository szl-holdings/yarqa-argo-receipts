#!/usr/bin/env bash
# One-command demo: fetch (if needed) -> full run -> clean replay -> tamper test -> kill+resume -> tests.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if [[ "${SETUP_VENV:-0}" == "1" ]]; then
  "$PY" -m venv .venv && PY=.venv/bin/python
  "$PY" -m pip install -q --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu
  "$PY" -m pip install -q $(grep -v '^torch' requirements.txt | grep -v '^#')
fi
mkdir -p logs
LOG=logs/demo_run.log
{
echo "=== YARQA / Argo CPU demo  $(date -u +%Y-%m-%dT%H:%M:%SZ) (UTC) / $(TZ=America/New_York date '+%Y-%m-%d %H:%M %Z') ==="
"$PY" -c "import platform,torch,numpy;print('python',platform.python_version(),'| torch',torch.__version__,'| numpy',numpy.__version__,'| cuda available:',torch.cuda.is_available())"
rm -rf runs
echo; echo "--- 1. full run (manifest -> schema -> corpus -> YARQA-ATTN -> NumPy cross-check -> BM25 -> evaluate -> bundle)"
"$PY" -m yarqa_demo.pipeline run --out runs/main --fetch
echo; echo "--- 2. clean replay in a fresh process and temp directory"
"$PY" -m yarqa_demo.pipeline replay --bundle runs/main/receipt_bundle.json
echo; echo "--- 3. tamper test: change a metric, rehash the bundle, replay must reject"
"$PY" -m yarqa_demo.pipeline tamper-test --bundle runs/main/receipt_bundle.json
echo; echo "--- 4. interruption: hard SIGKILL after the 'attention' stage"
set +e; "$PY" -m yarqa_demo.pipeline run --out runs/interrupted --interrupt-after attention; rc=$?; set -e
echo "process exit code: $rc (137 = killed by SIGKILL); receipt bundle present: $([[ -f runs/interrupted/receipt_bundle.json ]] && echo yes || echo no)"
echo; echo "--- 5. resume from checkpoints"
"$PY" -m yarqa_demo.pipeline run --out runs/interrupted --resume
A=$("$PY" -c "import json;print(json.load(open('runs/main/receipt_bundle.json'))['deterministic_sha256'])")
B=$("$PY" -c "import json;print(json.load(open('runs/interrupted/receipt_bundle.json'))['deterministic_sha256'])")
echo "uninterrupted: $A"; echo "resumed:       $B"; [[ "$A" == "$B" ]] && echo "RECOVERY MATCH: identical deterministic hash" || { echo "RECOVERY MISMATCH"; exit 1; }
echo; echo "--- 6. tests"
"$PY" -m pytest -q tests
echo; echo "--- 7. metrics"
"$PY" -m yarqa_demo.report runs/main/receipt_bundle.json
} 2>&1 | tee "$LOG"
