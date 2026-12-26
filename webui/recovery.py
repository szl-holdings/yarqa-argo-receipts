"""Evidence required before the demo can claim an interrupted run resumed."""

import json
import os
import signal


class RecoveryError(RuntimeError):
    """A controlled interruption or recovery could not be verified."""


def interrupted_after_attention(child, *, windows):
    # pipeline.run flushes this line immediately before os.kill(self, ...).
    # Windows TerminateProcess reports the positive signal argument as an exit code.
    method = "TerminateProcess" if windows else "SIGKILL"
    code = int(signal.SIGTERM) if windows else -int(signal.SIGKILL)
    marker = f"[kill]   simulating hard interruption ({method}) after stage 'attention'"
    return child.returncode == code and child.stdout.splitlines()[-1:] == [marker]


def checked_resume(child, out, data, pipeline, recorded):
    """Refuse a fresh recomputation disguised as a successful recovery."""
    if not interrupted_after_attention(child, windows=os.name == "nt"):
        raise RecoveryError("Expected interruption after attention was not observed")
    prefix = list(pipeline.STAGES[:pipeline.STAGES.index("attention") + 1])
    expected = [f"{index:02d}_{stage}.json" for index, stage in enumerate(prefix)]
    checkpoints = sorted(p.name for p in (out / "checkpoints").glob("*.json") if p.is_file())
    if checkpoints != expected:
        raise RecoveryError("Unexpected checkpoint set at interruption")

    # The pipeline validates each checkpoint's stage, binding and output digest.
    # Read its structured record of reuse, not human-readable log messages.
    try:
        bundle = pipeline.run(out, data, resume=True, log=lambda *_: None)
    except (json.JSONDecodeError, KeyError, RuntimeError) as exc:
        raise RecoveryError("Checkpoint validation or recovery failed") from exc
    if not isinstance(bundle, dict) or not isinstance(bundle.get("run_meta"), dict):
        raise RecoveryError("Missing or malformed recovery metadata")
    resumed = bundle["run_meta"].get("resumed_stages")
    if resumed != prefix:
        raise RecoveryError("Recovery did not reuse the complete checkpoint prefix")
    if not (pipeline.verify_bundle_self(recorded) and pipeline.verify_bundle_self(bundle)):
        raise RecoveryError("Receipt contents disagree with their digest")
    return {
        "child_returncode": child.returncode,
        "killed": True,
        "checkpoints_before_resume": checkpoints,
        "resumed_stages": resumed,
        "resumed_deterministic_sha256": bundle["deterministic_sha256"],
        "recorded_deterministic_sha256": recorded["deterministic_sha256"],
        "match": bundle["deterministic_sha256"] == recorded["deterministic_sha256"],
    }
