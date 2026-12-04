#!/usr/bin/env python3
"""Fetch the third-party sources gammonNet builds on, pinned to an exact commit.

Nothing fetched here is committed to this repository: `vendor/` is gitignored.
What IS committed is the pin below — so that any measurement can be traced back
to the exact upstream tree that produced it.

Licences are recorded in THIRD-PARTY.md. Read it before adding a source here.

Upstream history is NOT a durable store. On 2026-12-02 the `puretd` repository
was re-created with a rewritten history: the source pin and both weights commits
below vanished from it. A fresh clone therefore no longer contains them, and the
commits are taken from a git bundle archived before the rewrite (kept privately,
outside this repository -- see THIRD-PARTY.md). Every pin is a FULL commit id:
git checks each object against its id, so a bundle either yields exactly the
pinned tree or fails, whatever file it came from.

Usage:
    python tools/fetch_vendor.py             # fetch, pin, and build
    python tools/fetch_vendor.py --no-build  # fetch and pin only
    python tools/fetch_vendor.py --bundle PATH
    GAMMONNET_PURETD_BUNDLE=PATH python tools/fetch_vendor.py
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"

#: Environment variable naming the bundle of the pinned commits.
BUNDLE_ENV = "GAMMONNET_PURETD_BUNDLE"


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    #: The commit checked out and compiled.
    commit: str
    licence: str
    #: Other commits that must be present in the clone: the weights commits
    #: `tools/export_model.py` reads with `git show`.
    also_required: tuple[str, ...] = ()

    @property
    def required(self) -> tuple[str, ...]:
        return (self.commit, *self.also_required)


SOURCES = (
    Source(
        name="puretd",
        url="https://github.com/alexstrehl/puretd.git",
        commit="7184e2fe6016c553693d0d1f9bf7a6e1de8c14cb",
        licence="MIT",
        also_required=(
            "c373141ca2797586170baced058617f9d5642f5f",  # WEIGHTS_COMMIT
            "ea604e764878256fccda224dbee32304611d312a",  # candidate, #39
        ),
    ),
)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f"    $ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=cwd, check=True)


def has_commit(repo: Path, commit: str) -> bool:
    return subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
    ).returncode == 0


def missing_commits(repo: Path, source: Source) -> list[str]:
    return [c for c in source.required if not has_commit(repo, c)]


def fetch(source: Source, bundle: Path | None) -> None:
    dest = VENDOR / source.name

    if not (dest / ".git").is_dir():
        print(f"==> cloning {source.name} ({source.licence})")
        cloned = subprocess.run(["git", "clone", source.url, str(dest)]).returncode == 0
        if not cloned:
            if bundle is None:
                raise SystemExit(f"clone of {source.url} failed and no bundle was given")
            print(f"==> upstream unreachable, cloning {source.name} from {bundle}")
            run(["git", "clone", "--no-checkout", str(bundle), str(dest)])
    else:
        print(f"==> updating {source.name} ({source.licence})")
        # Tags first: a fetch that moves a rewritten branch must not leave the
        # pinned commits unreachable (and prunable by gc) in the meantime.
        protect(dest, source)
        if subprocess.run(["git", "fetch", "--all", "--tags"], cwd=dest).returncode != 0:
            print("    upstream fetch failed; continuing with what the clone holds")

    missing = missing_commits(dest, source)
    if missing and bundle is not None:
        print(f"==> {len(missing)} pinned commit(s) absent upstream, fetching from {bundle}")
        run(["git", "fetch", str(bundle), "refs/tags/*:refs/tags/*"], cwd=dest)
        missing = missing_commits(dest, source)
    if missing:
        raise SystemExit(
            f"vendor/{source.name}: commit(s) {', '.join(c[:7] for c in missing)} not found.\n"
            "Upstream rewrote its history on 2026-12-02 and no longer holds them.\n"
            f"Give the archived bundle with --bundle PATH or {BUNDLE_ENV}=PATH "
            "(THIRD-PARTY.md, section puretd)."
        )

    protect(dest, source)
    run(["git", "checkout", "--quiet", source.commit], cwd=dest)
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=dest,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    print(f"    {source.name} @ {head}")


def protect(repo: Path, source: Source) -> None:
    """Tag every pinned commit present, so no later fetch can orphan it."""
    for commit in source.required:
        if has_commit(repo, commit):
            subprocess.run(
                ["git", "-C", str(repo), "tag", "-f", f"gammonnet-pin-{commit[:7]}", commit],
                capture_output=True, check=True,
            )


def build_reference_engine() -> None:
    """Build the reference C rules engine — ~20x faster than its pure-Python path."""
    c_engine = VENDOR / "puretd" / "c_engine"
    print("==> building the reference C rules engine")
    run(
        ["gcc", "-O2", "-shared", "-fPIC", "-o", "libbg_engine.so", "bg_engine.c", "-Wall"],
        cwd=c_engine,
    )
    print(f"    {c_engine / 'libbg_engine.so'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-build", action="store_true", help="fetch and pin only, do not compile"
    )
    parser.add_argument(
        "--bundle", type=Path, default=os.environ.get(BUNDLE_ENV) or None,
        help=f"git bundle holding the pinned commits (default: ${BUNDLE_ENV})",
    )
    args = parser.parse_args()
    bundle = Path(args.bundle).expanduser().resolve() if args.bundle else None
    if bundle is not None and not bundle.is_file():
        print(f"bundle introuvable : {bundle}", file=sys.stderr)
        return 1

    VENDOR.mkdir(exist_ok=True)
    for source in SOURCES:
        fetch(source, bundle)

    if not args.no_build:
        build_reference_engine()

    print("done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
