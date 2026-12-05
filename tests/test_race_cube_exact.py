"""La DP exacte de videau en fin de course (issue #42) — ses ancres.

Une vérité qui n'a pas été vérifiée ne juge rien : chaque ancre ci-dessous est
une identité que la DP doit tenir **sans qu'on la lui impose**.
"""

from __future__ import annotations

import random
from pathlib import Path

import numpy as np
import pytest

from gammonnet import race_cube_exact as rc
from gammonnet.met import MatchState

ROOT = Path(__file__).resolve().parent.parent
DATABASE = ROOT / "gnu_bearoff_database" / "gnubg_ts6x11.bd"


@pytest.fixture(scope="module")
def sides():
    return rc.Sides(3)


def playable(sides):
    pip = sides.pip
    return np.nonzero((pip[:, None] > 0) & (pip[None, :] > 0))


def test_every_roll_weight_sums_to_one():
    assert rc.ROLL_WEIGHTS.sum() == pytest.approx(1.0, abs=1e-15)


def test_successors_remove_exactly_the_dice(sides):
    """Un coup de bearoff retire au plus la somme des dés, et au moins un pip."""
    succ = sides.successors
    for s, side in enumerate(sides.all):
        if sum(side) == 0:
            continue
        for r, (d1, d2) in enumerate(rc.ROLLS):
            budget = 4 * d1 if d1 == d2 else d1 + d2
            for t in succ[s, r]:
                if t < 0:
                    continue
                removed = sides.pip[s] - sides.pip[t]
                assert 1 <= removed <= budget


def test_dmp_is_the_cubeless_winning_chance(sides):
    """À 1-away/1-away le videau n'existe plus : la MWC est P(gain), exactement."""
    exact = rc.solve(sides, rc.match_states(1, 1))
    xs, ys = playable(sides)
    for state in exact.states:
        np.testing.assert_allclose(exact.value[state][xs, ys], exact.win[xs, ys],
                                   rtol=0, atol=1e-12)


def test_crawford_is_the_cubeless_match_equity(sides):
    """Crawford : aucun double, la valeur est la MWC cubeless sans gammon."""
    exact = rc.solve(sides, rc.match_states(1, 3, crawford=True))
    xs, ys = playable(sides)
    for state in exact.states:
        assert not state.can_double
        win = state.match().after(1, True)
        lose = state.match().after(1, False)
        expected = exact.win[xs, ys] * win + (1 - exact.win[xs, ys]) * lose
        np.testing.assert_allclose(exact.value[state][xs, ys], expected,
                                   rtol=0, atol=1e-12)


def test_option_never_hurts_and_order_holds(sides):
    """Doubler est une option : `value ≥ roll`. Et le possesseur vaut au moins
    le centré, qui vaut au moins l'adverse — en money comme au score."""
    for states in (rc.money_states(), rc.match_states(3, 5)):
        exact = rc.solve(sides, states)
        xs, ys = playable(sides)
        for s in states:
            assert np.all(exact.value[s][xs, ys] >= exact.roll[s][xs, ys] - 1e-15)
    exact = rc.solve(sides, rc.money_states())
    centred, owned, opponent = rc.money_states()
    assert np.all(exact.roll[owned][xs, ys] >= exact.roll[centred][xs, ys] - 1e-12)
    assert np.all(exact.roll[centred][xs, ys] >= exact.roll[opponent][xs, ys] - 1e-12)


def test_match_values_are_chances(sides):
    exact = rc.solve(sides, rc.match_states(2, 4))
    xs, ys = playable(sides)
    for s in exact.states:
        v = exact.value[s][xs, ys]
        assert np.all((v >= 0.0) & (v <= 1.0))


def test_states_are_closed_under_mirror_and_double():
    states = set(rc.match_states(3, 5))
    for s in states:
        assert s.mirrored() in states
        if s.can_double:
            assert s.doubled() in states
    # 3-away/5-away : le videau va jusqu'à 8, puis ne bouge plus.
    assert max(s.cube for s in states) == 8


def test_last_roll_cube_is_dead():
    """Un pion sur le point 1 contre un pion sur le point 1, au trait : je gagne
    à coup sûr. En money le double est passé et vaut +1."""
    sides = rc.Sides(1)
    exact = rc.solve(sides, rc.money_states())
    mine = sides.index[(1, 0, 0, 0, 0, 0)]
    centred = rc.money_states()[0]
    assert exact.win[mine, mine] == 1.0
    assert exact.value[centred][mine, mine] == 1.0


@pytest.mark.skipif(not DATABASE.exists(), reason="table bilatérale gnubg absente")
def test_money_reproduces_the_gnubg_two_sided_table():
    """La DP money rend les quatre colonnes de la base exacte de GNU Backgammon,
    à quelques pas de quantification près (16 bits sur [−1, 1]). Les équités
    stockées sont « sans doubler à ce tour » (`roll`), convention de T39."""
    from gammonnet.bearoff import NativeBearoff

    sides = rc.Sides(4)
    exact = rc.solve(sides, rc.money_states())
    centred, owned, opponent = rc.money_states()
    table = NativeBearoff(str(DATABASE))
    rng = random.Random(42)
    quantum = 2.0 / 65535.0
    n = len(sides.all)
    for _ in range(2000):
        x, y = rng.randrange(n), rng.randrange(n)
        if sides.pip[x] == 0 or sides.pip[y] == 0:
            continue
        stored = table.equities(rc.white_position(sides.all[x], sides.all[y]))
        assert abs(2 * exact.win[x, y] - 1 - stored.cubeless) < 5 * quantum
        assert abs(exact.roll[owned][x, y] - stored.owned) < 5 * quantum
        assert abs(exact.roll[centred][x, y] - stored.centered) < 5 * quantum
        assert abs(exact.roll[opponent][x, y] - stored.opponent_owns) < 5 * quantum
    table.close()


# ── La tête de course au score (issue #42) ──────────────────────────

def test_money_context_is_the_stake_itself():
    from gammonnet import race_cube_head as head
    for s in rc.money_states():
        ctx = head.context(s)
        assert list(ctx[:6]) == [2, -2, 4, -4, 8, -8]


def test_normalisation_is_an_affine_bijection_and_flips_with_the_side():
    """`y` change de signe quand on change de camp : c'est ce qui fait de la
    valeur normalisée une fonction du seul contexte."""
    from gammonnet import race_cube_head as head
    for s in rc.match_states(3, 5):
        for v in (0.1, 0.37, 0.8):
            y = head.normalise(s, v)
            assert head.denormalise(s, y) == pytest.approx(v, abs=1e-12)
            assert head.normalise(s.mirrored(), 1.0 - v) == pytest.approx(-y, abs=1e-12)


def test_dead_cube_reads_in_the_context():
    from gammonnet import race_cube_head as head
    for s in rc.match_states(3, 5):
        dead = s.cube >= max(s.away_on_roll, s.away_opponent)
        flat = np.allclose(head.context(s)[:6], [1, -1, 1, -1, 1, -1])
        assert dead == flat


def test_head_weights_round_trip(tmp_path):
    from gammonnet import race_cube_head as head
    rng = np.random.default_rng(0)
    trunk = [(rng.normal(size=(10, 8)), rng.normal(size=8)),
             (rng.normal(size=(8, 4)), rng.normal(size=4))]
    layers = [(rng.normal(size=(4 + head.CONTEXT, 6)), rng.normal(size=6)),
              (rng.normal(size=(6, 1)), rng.normal(size=1))]
    net = head.RaceCubeHead(rng.normal(size=(7, 3)), trunk, layers)
    path = tmp_path / "h.bin"
    net.save(path)
    back = head.RaceCubeHead.load(path)
    a, b = rng.normal(size=(5, 5)), rng.normal(size=(5, 5))
    ctx = head.context(rc.money_states()[0])
    np.testing.assert_array_equal(net.value(net.bottleneck(a, b), ctx),
                                  back.value(back.bottleneck(a, b), ctx))


def test_doubled_link_matches_the_anchors():
    """Le lien affine `y_s = α y_d + β` de l'entraînement redonne la MWC."""
    from gammonnet import race_cube_head as head
    for s in rc.match_states(3, 5) + rc.money_states():
        if not s.can_double:
            continue
        d = s.doubled()
        alpha, beta = head.doubled_link(s)
        for y_d in (-0.5, 0.0, 0.7):
            taken = head.denormalise(d, y_d)
            if s.money:
                taken = 2.0 * taken
            assert alpha * y_d + beta == pytest.approx(head.normalise(s, taken), abs=1e-12)


def test_verdict_applies_the_written_criterion():
    """Le verdict : ÷10 sur les moyennes, seuil de pire cas, et une perte de
    Janowski au bruit flottant près ne compte pas comme une perte."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "verdict", Path(__file__).resolve().parent.parent / "tools" / "race_cube_head_verdict.py")
    verdict = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verdict)

    def decision(jd, hd, worst, jt=0.0, ht=0.0):
        return {"state": {"away_on_roll": 3, "away_opponent": 5, "cube": 1, "owner": "CENTRED"},
                "doubler": {"contested": {"mean_loss": jd}},
                "taker": {"mean_loss": jt},
                "head": {"doubler": {"contested": {"mean_loss": hd}, "all": {"worst_loss": worst}},
                         "taker": {"mean_loss": ht, "worst_loss": 0.0}}}

    def report(*decisions, score="3:5"):
        return {"scores": {score: {"decisions": list(decisions)}}}

    assert verdict.judge(report(decision(1e-3, 1e-5, 0.005)), {"3:5"})[0]
    assert not verdict.judge(report(decision(1e-3, 2e-4, 0.005)), {"3:5"})[0]
    assert not verdict.judge(report(decision(1e-3, 1e-5, 0.011)), {"3:5"})[0]
    assert verdict.judge(report(decision(5e-18, 1e-7, 0.001)), {"3:5"})[0]
    assert verdict.judge(report(decision(1e-3, 1e-5, 0.011)), {"4:6"})[0]   # entraîné : lu, non compté
    assert verdict.judge(report(decision(1e-3, 1e-5, 0.049), score="money"), set())[0]
