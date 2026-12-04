"""`tools/fetch_vendor.py` must survive an upstream that rewrote its history.

On 2026-12-02 the upstream reference repository was re-created: the pinned
commits vanished from it. These tests rebuild that situation with throwaway
repositories -- an "upstream" whose history no longer holds the pin, and a
bundle archived before the rewrite -- and check that the pin is taken from the
bundle, and that without a bundle the refusal is explicit, never a silent
checkout of something else.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import export_model  # noqa: E402
import fetch_vendor  # noqa: E402

sys.path.remove(str(ROOT / "tools"))


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
        env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
             "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin"},
    ).stdout.strip()


def commit(repo: Path, name: str, text: str) -> str:
    (repo / name).write_text(text)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", text)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def rewritten(tmp_path, monkeypatch):
    """An old history (pin + weights commit), its bundle, and a rewritten upstream."""
    old = tmp_path / "old"
    old.mkdir()
    git(old, "init", "-q", "-b", "main")
    pin = commit(old, "engine.c", "pinned engine")
    weights = commit(old, "weights.pt", "pinned weights")
    git(old, "tag", "a", pin)
    git(old, "tag", "b", weights)
    bundle = tmp_path / "pins.bundle"
    git(old, "bundle", "create", str(bundle), "refs/tags/a", "refs/tags/b")

    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q", "-b", "main")
    commit(upstream, "engine.c", "rewritten engine")

    source = fetch_vendor.Source(
        name="ref", url=str(upstream), commit=pin, licence="MIT", also_required=(weights,),
    )
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    monkeypatch.setattr(fetch_vendor, "VENDOR", vendor)
    return source, bundle, vendor / "ref"


def test_a_fresh_clone_takes_the_pins_from_the_bundle(rewritten):
    source, bundle, dest = rewritten
    fetch_vendor.fetch(source, bundle)
    assert git(dest, "rev-parse", "HEAD") == source.commit
    assert (dest / "engine.c").read_text() == "pinned engine"
    assert git(dest, "show", f"{source.also_required[0]}:weights.pt") == "pinned weights"


def test_without_a_bundle_the_refusal_names_the_missing_commits(rewritten):
    source, _, dest = rewritten
    with pytest.raises(SystemExit) as refusal:
        fetch_vendor.fetch(source, None)
    assert source.commit[:7] in str(refusal.value)
    assert fetch_vendor.BUNDLE_ENV in str(refusal.value)


def test_an_existing_clone_tags_the_pins_so_a_rewrite_cannot_orphan_them(rewritten):
    source, bundle, dest = rewritten
    fetch_vendor.fetch(source, bundle)
    fetch_vendor.fetch(source, None)  # second run: everything is already there
    tags = git(dest, "tag", "-l", "gammonnet-pin-*").split()
    assert sorted(tags) == sorted(f"gammonnet-pin-{c[:7]}" for c in source.required)


def test_every_weights_commit_the_exporter_reads_is_fetched():
    """`export_model.py` reads weights with `git show <commit>`: each must be required."""
    required = next(s for s in fetch_vendor.SOURCES if s.name == "puretd").required
    for short in export_model.WEIGHTS_MD5_BY_COMMIT:
        assert any(full.startswith(short) for full in required), short


def test_pins_are_full_commit_ids():
    """A short id is resolved by git within the clone; a full one is checked."""
    for source in fetch_vendor.SOURCES:
        for c in source.required:
            assert len(c) == 40 and all(ch in "0123456789abcdef" for ch in c), c
