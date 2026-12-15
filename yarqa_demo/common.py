"""Shared helpers: canonical JSON and hashing."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(Path(p).read_bytes())


def sha256_obj(obj) -> str:
    return sha256_bytes(canonical(obj))
