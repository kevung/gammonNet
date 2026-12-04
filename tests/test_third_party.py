"""The third-party snapshot: complete, verbatim, and consistent with its readers.

`tools/third_party.py` is the only guard between a committed upstream file and
the build. These tests check that guard itself: that it notices a changed byte
and an unrecorded file, and that every weights commit the exporter may read is
actually committed.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import export_model  # noqa: E402
import third_party  # noqa: E402

sys.path.remove(str(ROOT / "tools"))


@pytest.fixture
def copy(tmp_path, monkeypatch):
    """A copy of third_party/ the test may damage, the guard pointed at it."""
    dest = tmp_path / "third_party"
    shutil.copytree(third_party.THIRD_PARTY, dest,
                    ignore=shutil.ignore_patterns("*.so", "__pycache__"))
    monkeypatch.setattr(third_party, "THIRD_PARTY", dest)
    monkeypatch.setattr(third_party, "MANIFEST", dest / "puretd.json")
    monkeypatch.setattr(third_party, "SOURCES", dest / "puretd")
    monkeypatch.setattr(third_party, "WEIGHTS", dest / "puretd-weights")
    return dest


def test_the_committed_snapshot_is_clean():
    assert third_party.verify() == []


def test_a_changed_byte_is_caught(copy):
    engine = copy / "puretd" / "c_engine" / "bg_engine.c"
    engine.write_bytes(engine.read_bytes() + b"\n")
    assert any("bg_engine.c" in e for e in third_party.verify())


def test_an_unrecorded_file_is_caught(copy):
    (copy / "puretd" / "extra.py").write_text("")
    assert any("extra.py: absent du manifeste" in e for e in third_party.verify())


def test_a_missing_file_is_caught(copy):
    (copy / "puretd" / "LICENSE").unlink()
    assert any("LICENSE: absent" in e for e in third_party.verify())


def test_every_weights_commit_the_exporter_reads_is_committed():
    """`export_model.py --weights-commit X` reads `puretd-weights/X/`: each must exist."""
    for commit, models in export_model.WEIGHTS_MD5_BY_COMMIT.items():
        for model in models:
            assert (export_model.WEIGHTS / commit / "best_models" / model).is_file(), (commit, model)


def test_the_licence_travels_with_the_code():
    licence = (third_party.SOURCES / "LICENSE").read_text()
    assert "MIT License" in licence and "strehl" in licence.lower()
