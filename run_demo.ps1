# (python output is piped through Out-Host so Windows PowerShell 5.1 records it in the transcript)
# Windows equivalent of run_demo.sh: full run -> clean replay -> tamper test -> hard kill + resume -> tests -> metrics.
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "setup_windows.ps1") }
New-Item -ItemType Directory -Force -Path logs | Out-Null
$log = Join-Path $PSScriptRoot "logs\demo_run_windows.log"
Start-Transcript -Path $log -Force | Out-Null
$ok = $true
Write-Host ("=== YARQA / Argo CPU demo  {0} (local time) ===" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
& $py -c "import platform,torch,numpy;print('python',platform.python_version(),'| torch',torch.__version__,'| numpy',numpy.__version__,'| cuda available:',torch.cuda.is_available(),'|',platform.platform())" | Out-Host
if (Test-Path runs) { Remove-Item runs -Recurse -Force }
Write-Host "`n--- 1. full run"
& $py -m yarqa_demo.pipeline run --out runs/main --fetch | Out-Host; if ($LASTEXITCODE -ne 0) { $ok = $false }
Write-Host "`n--- 2. clean replay in a fresh process and temp directory"
& $py -m yarqa_demo.pipeline replay --bundle runs/main/receipt_bundle.json | Out-Host; if ($LASTEXITCODE -ne 0) { $ok = $false }
Write-Host "`n--- 3. tamper test: change a metric, rehash the bundle, replay must reject"
& $py -m yarqa_demo.pipeline tamper-test --bundle runs/main/receipt_bundle.json | Out-Host; if ($LASTEXITCODE -ne 0) { $ok = $false }
Write-Host "`n--- 4. interruption: hard kill (TerminateProcess) after the 'attention' stage"
& $py -m yarqa_demo.pipeline run --out runs/interrupted --interrupt-after attention | Out-Host
Write-Host ("process exit code: {0} (non-zero = killed); receipt bundle present: {1}" -f $LASTEXITCODE, (Test-Path runs/interrupted/receipt_bundle.json))
Write-Host "`n--- 5. resume from checkpoints"
& $py -m yarqa_demo.pipeline run --out runs/interrupted --resume | Out-Host
$A = & $py -c "import json;print(json.load(open('runs/main/receipt_bundle.json'))['deterministic_sha256'])"
$B = & $py -c "import json;print(json.load(open('runs/interrupted/receipt_bundle.json'))['deterministic_sha256'])"
Write-Host "uninterrupted: $A"; Write-Host "resumed:       $B"
if ($A -and ($A -eq $B)) { Write-Host "RECOVERY MATCH: identical deterministic hash" } else { Write-Host "RECOVERY MISMATCH"; $ok = $false }
Write-Host "`n--- 6. tests"
& $py -m pytest -q tests -p no:cacheprovider | Out-Host; if ($LASTEXITCODE -ne 0) { $ok = $false }
Write-Host "`n--- 7. metrics"
& $py -m yarqa_demo.report runs/main/receipt_bundle.json | Out-Host
Write-Host ("`nOVERALL: {0}" -f $(if ($ok) { "PASS" } else { "FAIL - see log above" }))
Stop-Transcript | Out-Null
Write-Host "Log saved to $log"
