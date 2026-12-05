"""T81 — la tête de videau à tronc gelé et son juge."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pytest

from gammonnet.cube import CubeAction, CubeOwner
from gammonnet.t81_head import CubeHead, features

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench"))


def head(variant="B0", seed=0):
    rng = np.random.default_rng(seed)
    n = 5 if variant == "B0" else 6
    return CubeHead(variant, [(rng.normal(size=(n, 8)).astype(np.float32), np.zeros(8, np.float32)),
                              (rng.normal(size=(8, 3)).astype(np.float32), np.zeros(3, np.float32))])


def test_no_production_module_imports_the_t81_head():
    offenders = []
    for root in (ROOT / "python" / "gammonnet", ROOT / "src", ROOT / "web",
                 ROOT / "tools" / "serve.py", ROOT / "tools" / "package_artifact.py"):
        files = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file()]
        for path in files:
            if path.name == "t81_head.py" or path.suffix not in {".py", ".c", ".h", ".js", ".ts"}:
                continue
            if re.search(r"t81_head", path.read_text(errors="ignore")):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_round_trip_and_refusals(tmp_path):
    h = head("B")
    path = tmp_path / "b.npz"
    h.save(path, {"t": 1})
    back = CubeHead.load(path)
    x = features([.6, .2, .01, .1, .005], 0.1, "B")
    assert np.allclose(back.values(x), h.values(x))
    with pytest.raises(ValueError):
        back.values(features([.6, .2, .01, .1, .005], None, "B0"))
    with pytest.raises(ValueError):
        features([.6, .2, .01, .1, .005], None, "B")
    with pytest.raises(ValueError):
        back.decide(x, CubeOwner.OPPONENT)


def test_decision_reads_rule_four():
    """ND, DT = 2 × E_adverse, DP = 1 : la règle §4, rien d'autre."""
    h = CubeHead("B0", [(np.zeros((5, 3), np.float32), np.array([0.3, 0.5, 0.4], np.float32))])
    x = features([.5] * 5, None, "B0")
    action, nd, dt = h.decide(x, CubeOwner.CENTRED)
    assert (nd, dt) == pytest.approx((0.3, 0.8)) and action == CubeAction.DOUBLE_TAKE
    action, nd, _ = h.decide(x, CubeOwner.OWNED)
    assert nd == pytest.approx(0.5) and action == CubeAction.DOUBLE_TAKE


def test_judge_error_rule_and_mcnemar():
    import judge_t81 as j
    assert not j.wrong("TOO_GOOD", "DOUBLE_PASS", 1.0, 0.0)
    assert j.wrong("TOO_GOOD", "DOUBLE_PASS", 0.95, 0.0)
    assert j.wrong("NO_DOUBLE", "DOUBLE_TAKE", 0.4, 0.01)
    assert j.wrong("DOUBLE_TAKE", "DOUBLE_PASS", 0.4, 0.01)
    assert not j.wrong("NO_DOUBLE", "TOO_GOOD", 0.4, 0.01)
    assert j.mcnemar(0, 0) == 1.0
    assert j.mcnemar(10, 10) == 1.0
    assert j.mcnemar(0, 10) == pytest.approx(2 / 1024)


def test_contact_detection():
    import judge_t81 as j
    from gammonnet.rules import Position
    assert j.has_contact(Position.initial())
    points = [0] * 24
    points[2], points[20] = 3, -3
    assert not j.has_contact(Position(points=tuple(points), bar=(0, 0), off=(12, 12), turn=0))
