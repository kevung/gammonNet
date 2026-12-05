"""Issue #42 — le joueur exploratoire à tête de videau de course.

Deux familles de garanties :

1. **La production n'est pas touchée.** Aucun module de production n'importe le
   joueur, et le joueur de production n'a pas changé de forme.
2. **Le branchement est fidèle à ce qui a été mesuré.** Dans son domaine, le
   joueur rend les décisions de la colonne « tête » du banc, des deux côtés
   de la table ; hors de son domaine, il rend exactement celles du moteur.
"""

from __future__ import annotations

import dataclasses
import random
import re
from pathlib import Path

import numpy as np
import pytest

from gammonnet import race_cube_exact as rc
from gammonnet import race_cube_head as rh
from gammonnet.cube import CubeOwner, verdict
from gammonnet.cubeful import _DOUBLES, GammonNetCubePlayer
from gammonnet.met import MatchState
from gammonnet.rules import BLACK, NUM_POINTS, WHITE, Position

ROOT = Path(__file__).resolve().parent.parent
HEAD = ROOT / "build" / "i42-heads" / "race_head_v5.bin"

needs_head = pytest.mark.skipif(not HEAD.exists(), reason="tête i42 v5 absente (non versionnée)")


# ── 1. La production n'est pas touchée ───────────────────────────────


PRODUCTION = [ROOT / "python" / "gammonnet", ROOT / "src", ROOT / "web",
              ROOT / "tools" / "serve.py", ROOT / "tools" / "package_artifact.py"]


def test_no_production_module_imports_the_exploratory_player():
    offenders = []
    for root in PRODUCTION:
        files = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file()]
        for path in files:
            if path.name == "race_cube_player.py" or path.suffix not in {".py", ".c", ".h", ".js", ".ts"}:
                continue
            if re.search(r"race_cube_player|RaceHeadCubePlayer", path.read_text(errors="ignore")):
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_the_production_player_has_no_head():
    names = {f.name for f in dataclasses.fields(GammonNetCubePlayer)}
    assert not any("head" in n for n in names)


# ── 2. Le domaine ────────────────────────────────────────────────────


def position_of(mover, opponent, turn):
    """La paire `(au trait, adversaire)` posée sur la table, `turn` au trait."""
    white, black = (mover, opponent) if turn == WHITE else (opponent, mover)
    points = [0] * NUM_POINTS
    for i, n in enumerate(white):
        points[i] += n
    for i, n in enumerate(black):
        points[NUM_POINTS - 1 - i] -= n
    off = (15 - sum(white), 15 - sum(black))
    return Position(points=tuple(points), bar=(0, 0), off=off, turn=turn)


def test_mover_sides_reads_both_orientations():
    from gammonnet.race_cube_player import mover_sides
    mover, opponent = (1, 0, 2, 0, 0, 1), (0, 3, 0, 0, 1, 0)
    for turn in (WHITE, BLACK):
        assert mover_sides(position_of(mover, opponent, turn)) == (mover, opponent)


def test_out_of_domain_positions_are_refused():
    from gammonnet.race_cube_player import mover_sides
    assert mover_sides(position_of((2, 2, 2, 1, 0, 0), (1, 0, 0, 0, 0, 0), WHITE)) is None
    points = [0] * NUM_POINTS
    points[0], points[7], points[NUM_POINTS - 1] = 2, 1, -2     # un pion hors du jan
    assert mover_sides(Position(points=tuple(points), bar=(0, 0), off=(12, 13),
                                turn=WHITE)) is None


class _Engine(Exception):
    """Ce que le moteur d'avant aurait répondu : levé pour être reconnu."""


@pytest.fixture
def player(monkeypatch):
    from gammonnet.race_cube_player import RaceHeadCubePlayer

    def engine(*_args, **_kwargs):
        raise _Engine
    monkeypatch.setattr(GammonNetCubePlayer, "wants_double", engine)
    monkeypatch.setattr(GammonNetCubePlayer, "accepts_double", engine)
    return RaceHeadCubePlayer()


def test_money_and_far_scores_go_to_the_engine(player):
    pos = position_of((1, 1, 0, 0, 0, 0), (0, 0, 1, 1, 0, 0), WHITE)
    for match in (None, MatchState(9, 3), MatchState(3, 8, cube=2)):
        cube = 1 if match is None else match.cube
        with pytest.raises(_Engine):
            player.wants_double(pos, cube, CubeOwner.CENTRED, match)
        with pytest.raises(_Engine):
            player.accepts_double(pos, cube, CubeOwner.CENTRED, match)


def test_out_of_domain_positions_go_to_the_engine(player):
    pos = position_of((2, 2, 2, 1, 0, 0), (1, 0, 0, 0, 0, 0), WHITE)
    with pytest.raises(_Engine):
        player.wants_double(pos, 1, CubeOwner.CENTRED, MatchState(3, 5))


# ── 3. Fidèle à la mesure ────────────────────────────────────────────


@needs_head
def test_a_wrong_head_file_is_refused(tmp_path):
    from gammonnet.race_cube_player import RaceHeadCubePlayer
    fake = tmp_path / "head.bin"
    fake.write_bytes(HEAD.read_bytes()[:-4] + b"\0\0\0\0")
    player = RaceHeadCubePlayer(head=str(fake))
    pos = position_of((1, 1, 0, 0, 0, 0), (0, 0, 1, 1, 0, 0), WHITE)
    with pytest.raises(ValueError, match="empreinte"):
        player.wants_double(pos, 1, CubeOwner.CENTRED, MatchState(3, 5))


@needs_head
def test_decisions_are_those_the_bench_measured(player):
    """Sur des paires tirées au hasard et tous les états de 3:5, les deux
    réponses du joueur sont celles que la colonne « tête » du banc a jugées :
    même goulot, même contexte, même règle §4. Les deux couleurs au trait."""
    net = rh.RaceCubeHead.load(HEAD)
    from gammonnet.bearoff_net import side_features
    sides = rc.Sides(rc.POINTS)
    inputs = np.concatenate([side_features(np.array(sides.all, dtype=np.int16)),
                             net.embedding], axis=1).astype(np.float32)
    rng = random.Random(42)
    playable = [s for s in sides.all if sum(s) > 0]
    checked = 0
    for state in rc.match_states(3, 5):
        match = state.match()
        for _ in range(40):
            mover, opponent = rng.choice(playable), rng.choice(playable)
            z = net.bottleneck(inputs[[sides.index[mover]]], inputs[[sides.index[opponent]]])
            nd = rh.denormalise(state, net.value(z, rh.context(state))[0])
            dt = rh.denormalise(state.doubled(),
                                net.value(z, rh.context(state.doubled()))[0])
            dp = state.win()
            wants = state.can_double and verdict(nd, dt, dp) in _DOUBLES
            for turn in (WHITE, BLACK):
                pos = position_of(mover, opponent, turn)
                assert player.wants_double(pos, state.cube, CubeOwner(state.owner), match) == wants
                assert player.accepts_double(pos, state.cube, CubeOwner(state.owner),
                                             match) == (dt < dp)
                checked += 1
    assert player.calls["head"] == 2 * checked
    assert player.calls["engine"] == 0


@needs_head
def test_crawford_never_doubles(player):
    pos = position_of((1, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 6), WHITE)
    assert player.wants_double(pos, 1, CubeOwner.CENTRED, MatchState(1, 4, crawford=True)) is False
