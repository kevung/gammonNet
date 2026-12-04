#!/usr/bin/env python3
"""Check the committed third-party snapshot, and build what it compiles to.

gammonNet used to fetch `puretd` (Alexander Strehl, MIT) from GitHub at a pinned
commit. On 2026-12-02 that repository was re-created with a rewritten history:
the pinned commits vanished, and with them the weights gammonNet publishes. The
repository is now self-sufficient instead: the upstream files actually used are
COMMITTED, verbatim, under `third_party/`, and `third_party/puretd.json` records
for each one the upstream commit it was taken from and its SHA-256.

    third_party/puretd/           files of upstream commit 7184e2f (same layout)
    third_party/puretd-weights/   weights of later upstream commits, one
                                  directory per commit (`<commit>/best_models/...`)

Nothing here is edited by hand: a changed byte fails `verify`. Licences are in
THIRD-PARTY.md.

    python tools/third_party.py            # verify, then build libbg_engine.so
    python tools/third_party.py --no-build # verify only
    python tools/third_party.py --snapshot REPO  # rewrite the manifest from a
                                                 # git clone holding the commits
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIRD_PARTY = ROOT / "third_party"
MANIFEST = THIRD_PARTY / "puretd.json"
SOURCES = THIRD_PARTY / "puretd"
WEIGHTS = THIRD_PARTY / "puretd-weights"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text())


def snapshot_files() -> list[Path]:
    """Every committed file of the snapshot, generated ones excluded."""
    return sorted(
        p for d in (SOURCES, WEIGHTS) for p in d.rglob("*")
        if p.is_file() and p.suffix not in {".so", ".pyc"} and "__pycache__" not in p.parts
    )


def verify() -> list[str]:
    """Return the discrepancies between the manifest and the files on disk."""
    files = load_manifest()["files"]
    errors = []
    on_disk = {p.relative_to(THIRD_PARTY).as_posix() for p in snapshot_files()}
    for rel in sorted(on_disk - files.keys()):
        errors.append(f"{rel}: absent du manifeste")
    for rel, entry in sorted(files.items()):
        path = THIRD_PARTY / rel
        if not path.is_file():
            errors.append(f"{rel}: absent")
        elif sha256(path) != entry["sha256"]:
            errors.append(f"{rel}: SHA-256 différent du manifeste (commit {entry['commit'][:7]})")
    return errors


def upstream_path(rel: str) -> tuple[str | None, str]:
    """(commit directory or None for the source pin, path inside the upstream tree)."""
    parts = Path(rel).parts
    if parts[0] == "puretd":
        return None, Path(*parts[1:]).as_posix()
    return parts[1], Path(*parts[2:]).as_posix()


def snapshot(repo: Path) -> int:
    """Rewrite the manifest from a clone: each file must equal its upstream blob."""
    manifest = load_manifest()
    pin = manifest["source_commit"]
    files = {}
    for path in snapshot_files():
        rel = path.relative_to(THIRD_PARTY).as_posix()
        commit_dir, inner = upstream_path(rel)
        commit = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", f"{commit_dir or pin}^{{commit}}"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        blob = subprocess.run(
            ["git", "-C", str(repo), "show", f"{commit}:{inner}"],
            capture_output=True, check=True,
        ).stdout
        if blob != path.read_bytes():
            print(f"{rel}: différent de {commit[:7]}:{inner}", file=sys.stderr)
            return 1
        files[rel] = {"commit": commit, "upstream_path": inner,
                      "sha256": hashlib.sha256(blob).hexdigest()}
    manifest["files"] = files
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(files)} fichiers vérifiés contre {repo}")
    return 0


def build_reference_engine() -> None:
    """The reference C rules engine for the Python side -- ~20x faster than pure Python."""
    c_engine = SOURCES / "c_engine"
    cmd = ["gcc", "-O2", "-shared", "-fPIC", "-o", "libbg_engine.so", "bg_engine.c", "-Wall"]
    print(f"    $ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=c_engine, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-build", action="store_true", help="verify only")
    parser.add_argument("--snapshot", type=Path, metavar="REPO",
                        help="rewrite the manifest from a git clone holding the commits")
    args = parser.parse_args()

    if args.snapshot:
        return snapshot(args.snapshot)
    errors = verify()
    if errors:
        print("third_party/ ne correspond pas à son manifeste :", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    print(f"==> third_party/ : {len(load_manifest()['files'])} fichiers conformes au manifeste")
    if not args.no_build:
        build_reference_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
