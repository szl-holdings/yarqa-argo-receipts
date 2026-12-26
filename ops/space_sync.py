"""Verify the public YARQA Space and optionally publish a reviewed Git delta."""
import argparse
import hashlib
import json
import re
import subprocess
from urllib.request import urlopen

SPACE = "SZLHOLDINGS/yarqa-argo-receipts"
API = "https://huggingface.co/api/spaces/" + SPACE
LIVE = "https://szlholdings-yarqa-argo-receipts.hf.space/api/"
SOURCE = "https://github.com/szl-holdings/yarqa-argo-receipts.git"
LINUX = "6a2bf52992f6db3c1845b9487ac4137627f190f255f0e4b89c6b63a0b7bd2b58"
CARD = "HF_SPACE_README.md"
OID = re.compile("[0-9a-f]{40}")


def validate(files):
    if not files:
        raise ValueError("empty file set")
    folded = set()
    for path, oid in files.items():
        if (not re.fullmatch(r"[a-zA-Z0-9._ /+-]+", path)
                or any(part in ("", ".", "..", ".git") or part != part.strip()
                       for part in path.lower().split("/"))
                or path.casefold() in folded or not OID.fullmatch(oid)):
            raise ValueError(f"unsafe or ambiguous tree entry: {path!r}")
        folded.add(path.casefold())


def project(blobs):
    """Space metadata lives in the tracked card, not the GitHub README."""
    validate(blobs)
    if not {CARD, "Dockerfile"} <= blobs.keys():
        raise ValueError("missing Dockerfile or Space card")
    result = {}
    for path, oid in blobs.items():
        if path.startswith((".github/", "ops/")) or path in ("README.md", ".gitattributes"):
            continue
        if any(p.startswith(".") and p not in (".dockerignore", ".gitignore")
               or p in ("live_cache", "logs", "runs", "private", "__pycache__")
               or p.endswith((".key", ".pem", ".env")) for p in path.lower().split("/")):
            raise ValueError(f"excluded path: {path!r}")
        result["README.md" if path == CARD else path] = oid
    validate(result)
    return result


def plan_sync(base, head, remote):
    """Never resurrect missing files, overwrite third-party edits or delete."""
    remote = {p: oid for p, oid in remote.items() if p != ".gitattributes"}
    for files in (base, head, remote):
        validate(files)
    if base.keys() - head.keys() or base.keys() - remote.keys() or remote.keys() - head.keys():
        raise ValueError("unexpected path drift or deletion")
    for path, actual in remote.items():
        if actual not in (base.get(path), head[path]):
            raise ValueError(f"unrecognized Space change: {path}")
    return sorted(path for path, oid in head.items() if remote.get(path) != oid)


def git(*args):
    return subprocess.check_output(["git", *args])


def snapshot(rev):
    if not OID.fullmatch(rev):
        raise ValueError("full Git commit required")
    files = {}
    for entry in git("ls-tree", "-rz", rev).split(b"\0"):
        if not entry:
            continue
        meta, path = entry.decode().split("\t", 1)
        mode, kind, oid = meta.split()
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError("symlinks and submodules are unsupported")
        files[path] = oid
    return project(files)


def read_json(url):
    with urlopen(url, timeout=25) as response:
        if 'rel="next"' in response.headers.get("Link", ""):
            raise ValueError("refusing partial tree")
        content = response.read(8_000_001)
    if len(content) > 8_000_000:
        raise ValueError("unexpectedly large response")
    return json.loads(content)


def deployed():
    info = read_json(API)
    rev = info["sha"]
    if (info["id"] != SPACE or info["private"] is not False or info["sdk"] != "docker"
            or not OID.fullmatch(rev) or info["runtime"]["stage"] != "RUNNING"
            or info["runtime"]["sha"] != rev):
        raise ValueError("Space identity or running revision mismatch")
    rows = read_json(f"{API}/tree/{rev}?recursive=true")
    result = {}
    for row in rows:
        if row["type"] == "directory":
            continue
        if row["type"] != "file" or row.get("lfs") or row["path"] in result:
            raise ValueError("unsupported, LFS or duplicate Hub entry")
        result[row["path"]] = row["oid"]
    if set(result) != {f["rfilename"] for f in info["siblings"]}:
        raise ValueError("incomplete Space inventory")
    return rev, result


def verify_receipt():
    health = read_json(LIVE + "health")
    bundle = read_json(LIVE + "receipt")
    payload = json.dumps(bundle["deterministic"], sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False).encode()
    if (health.get("ok") is not True or hashlib.sha256(payload).hexdigest() != LINUX
            or health["deterministic_sha256"] != LINUX or bundle["deterministic_sha256"] != LINUX):
        raise ValueError("live health or canonical Linux receipt mismatch")


def publish(base, head, parent, delta, files):
    from huggingface_hub import CommitOperationAdd, HfApi
    if git("ls-remote", SOURCE, "refs/heads/main").split()[0].decode() != head:
        raise ValueError("candidate is no longer GitHub main")
    if git("rev-parse", head + "^1").strip().decode() != base:
        raise ValueError("expected the first parent of main")
    ops = []
    for path in delta:
        data = git("cat-file", "blob", files[path])
        if len(data) > 5_000_000 or data.startswith(b"version https://git-lfs.github.com/"):
            raise ValueError("large or LFS content requires separate review")
        ops.append(CommitOperationAdd(path_in_repo=path, path_or_fileobj=data))
    result = HfApi(endpoint="https://huggingface.co").create_commit(
        repo_id=SPACE, repo_type="space", parent_commit=parent, operations=ops,
        commit_message=f"Sync reviewed GitHub revision {head}")
    print(f"Submitted {result.oid}. Wait for the build, then run verification again.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="reviewed GitHub base SHA for a read-only plan")
    parser.add_argument("--publish-to-parent", help="expected current HF SHA for explicit publication")
    args = parser.parse_args()
    head = git("rev-parse", "HEAD").decode().strip()
    files = snapshot(head)
    rev, remote = deployed()
    verify_receipt()
    if read_json(API)["sha"] != rev:
        raise ValueError("Space moved during verification")
    print(f"GitHub={head} Space={rev} LinuxReceipt={LINUX} projected_files={len(files)}")
    if args.publish_to_parent and (not args.base or args.publish_to_parent != rev):
        raise ValueError("base required and Space parent must match")
    if not args.base:
        if files != {p: h for p, h in remote.items() if p != ".gitattributes"}:
            raise ValueError("deployed Space differs from the GitHub projection")
        print("Full projected file parity and live receipt verified.")
        return
    delta = plan_sync(snapshot(args.base), files, remote)
    print("Planned uploads:", json.dumps(delta))
    if args.publish_to_parent and delta:
        publish(args.base, head, rev, delta, files)


if __name__ == "__main__":
    main()
