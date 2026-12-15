"""Stage 1: manifest and access boundary.

Only files listed in manifest.json, with matching SHA-256, may enter the pipeline.
Anything else in the data folder is refused and reported (never silently used).
"""
import json
import urllib.request
from pathlib import Path

from .common import ROOT, sha256_file


class AccessBoundaryError(Exception):
    pass


def load_manifest(path: Path = ROOT / "manifest.json") -> dict:
    return json.loads(Path(path).read_text())


def fetch_missing(manifest: dict, data_dir: Path) -> list:
    """Download any missing pinned file from its recorded source URL. Returns names fetched."""
    data_dir.mkdir(parents=True, exist_ok=True)
    fetched = []
    for f in manifest["files"]:
        dest = data_dir / f["name"]
        if not dest.exists():
            with urllib.request.urlopen(f["source_url"], timeout=60) as r:
                dest.write_bytes(r.read())
            fetched.append(f["name"])
    return fetched


def check_manifest(manifest: dict, data_dir: Path) -> dict:
    """Verify permission record, pins and access boundary. Raises on any violation."""
    perm = manifest.get("permission", {})
    if perm.get("status") not in ("public_open_with_citation", "explicitly_permitted"):
        raise AccessBoundaryError("dataset permission not recorded")
    allowed = {f["name"]: f for f in manifest["files"]}
    present = sorted(p.name for p in data_dir.glob("*.nc"))
    refused = [n for n in present if n not in allowed]
    verified = []
    for name, f in sorted(allowed.items()):
        p = data_dir / name
        if not p.exists():
            raise AccessBoundaryError(f"pinned file missing: {name}")
        digest = sha256_file(p)
        if digest != f["sha256"]:
            raise AccessBoundaryError(f"source bytes differ from pinned SHA-256: {name}")
        verified.append({"name": name, "sha256": digest, "bytes": p.stat().st_size})
    return {
        "dataset": manifest["dataset"],
        "permission": perm,
        "verified_files": verified,
        "refused_files_outside_manifest": refused,
    }
