#!/usr/bin/env python3
"""Issue #42, marches 1 et 2 — le modèle de videau du moteur contre la
décision EXACTE de fin de course, en money et au score.

## Ce que le banc fait

1. **La vérité.** `gammonnet.race_cube_exact` calcule par programmation
   dynamique, pour chaque paire de bearoffs « tout dans le jan » d'au plus
   `--chequers` pions par camp, la valeur exacte de chaque état du videau. En
   money, au score demandé sinon, terminaux lus dans la table d'équité de
   match active. Ni Janowski, ni `x`, ni hypothèse de jeu de pions.
2. **Le contrôle de justesse, avant toute comparaison.** En money, la DP doit
   rendre les quatre colonnes de la table bilatérale de GNU Backgammon
   (`gnubg_ts6x11.bd`, base exacte : table de fin de partie, autorisée par
   `CLAUDE.md`) à la quantification près. Si elle ne le fait pas, le banc
   s'arrête : une vérité non vérifiée ne juge rien.
3. **Le moteur.** Pour chaque paire et chaque état où le joueur au trait peut
   doubler, le moteur est interrogé comme il joue : `cube.decide` sur la
   distribution exacte (`P(gain)` de la DP, sans gammon), à l'efficacité de
   l'état (`t34-efficacite.json`), et la prise jugée comme `cubeful.py` la
   juge, à l'efficacité « adverse ». La distribution est exacte : ce qui est
   mesuré est **le modèle de videau seul**, pas le réseau.

## Ce qui est rendu, par score et par état

- l'accord de verdict (les quatre classes §4), global et sur le **contesté**
  (le verdict exact ou celui du modèle n'est pas « pas de double ») ;
- l'**équité perdue par le doubleur** : `max(ND, min(DT, DP))` moins la branche
  que son verdict choisit, l'adversaire répondant au mieux ;
- l'**équité perdue par le preneur** sur les positions où le double exact a
  lieu : `chosen − min(DT, DP)`, vue du doubleur ;
- le **`x` implicite** de la branche « doublé, pris » : le modèle étant
  linéaire en `x` à état fixé, `x* = (v_exact − v(0)) / (v(1) − v(0))` se
  calcule en forme close, et se range par compte de pips du preneur.

Au score, les pertes sont en **MWC** (chance de gagner le match) ; en money,
en points par unité de videau.

Ce banc mesure ; il ne règle rien. Aucun `x` n'en sort pour le moteur sans une
fiche qui le décide.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from gammonnet import race_cube_exact as rc  # noqa: E402
from gammonnet import race_cube_head as race_head  # noqa: E402
from gammonnet.cube import (CubeAction, CubeInputs, CubeOwner, decide,  # noqa: E402
                            value as cube_value, verdict)
from gammonnet.cubeful import measured_efficiency  # noqa: E402
from gammonnet.infer import Evaluation  # noqa: E402
from gammonnet.met import MatchState, table_name  # noqa: E402

DATABASE = ROOT / "gnu_bearoff_database" / "gnubg_ts6x11.bd"
DOUBLES = (CubeAction.DOUBLE_TAKE, CubeAction.DOUBLE_PASS)


def parse_score(text: str):
    """`money`, `3:5` (3-away au trait contre 5-away), ou `1:3c` (Crawford)."""
    if text == "money":
        return None
    crawford = text.endswith("c")
    a, b = text.rstrip("c").split(":")
    return int(a), int(b), crawford


# ── Le contrôle de justesse ─────────────────────────────────────────

def check_against_table(sides, exact, samples: int, seed: int) -> dict:
    from gammonnet.bearoff import NativeBearoff

    if not DATABASE.exists():
        raise SystemExit(f"table bilatérale absente ({DATABASE}) : le contrôle "
                         f"de justesse ne peut pas tourner, le banc s'arrête.")
    centred, owned, opponent = rc.money_states()
    table = NativeBearoff(str(DATABASE))
    rng = random.Random(seed)
    n = len(sides.all)
    worst = {"cubeless": 0.0, "owned": 0.0, "centered": 0.0, "opponent_owns": 0.0}
    squares = dict.fromkeys(worst, 0.0)
    checked = 0
    while checked < samples:
        x, y = rng.randrange(n), rng.randrange(n)
        if sides.pip[x] == 0 or sides.pip[y] == 0:
            continue
        stored = table.equities(rc.white_position(sides.all[x], sides.all[y]))
        ours = {"cubeless": 2.0 * exact.win[x, y] - 1.0,
                "owned": exact.roll[owned][x, y],
                "centered": exact.roll[centred][x, y],
                "opponent_owns": exact.roll[opponent][x, y]}
        for key, value in ours.items():
            delta = abs(value - getattr(stored, key))
            worst[key] = max(worst[key], delta)
            squares[key] += delta * delta
        checked += 1
    table.close()
    return {"samples": checked, "seed": seed,
            "quantum": 2.0 / 65535.0,
            "max_abs": worst,
            "rms": {k: (v / checked) ** 0.5 for k, v in squares.items()}}


# ── Le moteur, interrogé comme il joue ──────────────────────────────

def engine_answers(payload):
    """Un lot de (p, état) — rien n'est partagé entre processus."""
    wins, state_tuple, efficiency = payload
    state = rc.CubeState(*state_tuple)
    match = None if state.money else state.match()
    doubled = state.doubled()
    doubled_match = None if state.money else doubled.match()
    x_owner = efficiency[state.owner]
    x_taken = efficiency[rc.OPPONENT]
    out = []
    for p in wins:
        evaluation = Evaluation(float(p), 0.0, 0.0, 0.0, 0.0)
        d = decide(evaluation, CubeOwner(state.owner), x_owner, state=match,
                   jacoby=False)
        if state.money:
            # Sans gammon, W = L = 1 exactement : pas besoin de dénouer les
            # probabilités, et p = 0 ou 1 reste évaluable.
            inputs = CubeInputs(float(p), 1.0, 1.0)
            e_dt = 2.0 * inputs.equity(CubeOwner.OPPONENT, 1, x_taken)
            v0 = inputs.equity(CubeOwner.OPPONENT, 1, 0.0)
            v1 = inputs.equity(CubeOwner.OPPONENT, 1, 1.0)
            takes = e_dt < 1.0
        else:
            # `cube_value` est sur l'échelle 2·MWC − 1 ; on revient en MWC.
            e_dt = (cube_value(evaluation, CubeOwner.OPPONENT, x_taken, doubled_match) + 1) / 2
            v0 = (cube_value(evaluation, CubeOwner.OPPONENT, 0.0, doubled_match) + 1) / 2
            v1 = (cube_value(evaluation, CubeOwner.OPPONENT, 1.0, doubled_match) + 1) / 2
            takes = e_dt < state.win()
        out.append((int(d.action), bool(takes), v0, v1))
    return out


def ask_engine(wins: np.ndarray, state, efficiency, workers: int):
    state_tuple = (state.away_on_roll, state.away_opponent, state.cube,
                   state.owner, state.crawford)
    chunks = np.array_split(wins, max(1, workers * 4))
    payloads = [(chunk.tolist(), state_tuple, efficiency) for chunk in chunks if len(chunk)]
    if workers <= 1:
        parts = [engine_answers(p) for p in payloads]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            parts = list(pool.map(engine_answers, payloads))
    rows = [r for part in parts for r in part]
    action = np.array([r[0] for r in rows], dtype=np.int64)
    takes = np.array([r[1] for r in rows], dtype=bool)
    v0 = np.array([r[2] for r in rows])
    v1 = np.array([r[3] for r in rows])
    return action, takes, v0, v1


# ── Les mesures d'un état ───────────────────────────────────────────

def summarise(mask, agree, loss):
    n = int(mask.sum())
    if n == 0:
        return {"n": 0}
    l = loss[mask]
    return {"n": n,
            "agreement": float(agree[mask].mean()),
            "mean_loss": float(l.mean()),
            "worst_loss": float(l.max()),
            "errors": int((l > 0).sum()),
            "above_0.01": int((l > 0.01).sum())}


def head_column(net, bottleneck, state, nd, dt, dp, exact_action):
    """La tête apprise, jugée par la même règle §4 sur ses propres valeurs.
    Ni Janowski ni `x` : ND est sa sortie à l'état courant, DT sa sortie à
    l'état doublé ramenée à l'échelle de la décision, DP est exact."""
    doubled = state.doubled()
    nd_h = race_head.denormalise(state, net.value(bottleneck, race_head.context(state)))
    dt_h = race_head.denormalise(doubled, net.value(bottleneck, race_head.context(doubled)))
    if state.money:
        dt_h = 2.0 * dt_h
    return values_column(nd_h, dt_h, nd, dt, dp, exact_action)


def puretd_values(sides):
    """Le réseau cubeful money de PureTD (MIT, `third_party/puretd`), interrogé
    à `is_cube_action = 0` : la valeur « sans doubler à ce tour », par unité de
    videau, pour les trois possessions. La sémantique du drapeau a été MESURÉE
    contre la DP exacte avant d'être employée (fiche de l'issue #42), pas
    supposée. Sert de colonne de mesure ; rien n'en entre dans un artefact."""
    import torch
    from gammonnet import codec
    sys.path.insert(0, str(ROOT / "third_party" / "puretd"))
    from model import TDNetwork

    net = TDNetwork.load(str(ROOT / "third_party" / "puretd" / "best_models"
                             / "cubeful_money_512_512_256.pt"))
    net.eval()
    pip = sides.pip
    xs, ys = np.nonzero((pip[:, None] > 0) & (pip[None, :] > 0))
    base = np.array([codec.encode(rc.white_position(sides.all[x], sides.all[y]))
                     for x, y in zip(xs, ys)], dtype=np.float32)
    out = {}
    for owner in (rc.CENTRED, rc.OWNED, rc.OPPONENT):
        values = []
        for k in range(0, len(base), 65536):
            x = np.zeros((len(base[k:k + 65536]), 200), dtype=np.float32)
            x[:, :196] = base[k:k + 65536]
            x[:, 196 + owner] = 1.0
            with torch.no_grad():
                values.append(net(torch.from_numpy(x)).numpy().astype(np.float64))
        out[owner] = np.concatenate(values)
    return out


def values_column(nd_h, dt_h, nd, dt, dp, exact_action):
    """Une colonne jugée par la règle §4 sur ses propres ND et DT ; DP exact,
    pertes lues dans la vérité."""
    action = np.array([int(verdict(a, b, c)) for a, b, c in zip(nd_h, dt_h, dp)])
    double_value = np.minimum(dt, dp)
    best = np.maximum(nd, double_value)
    doubles = np.isin(action, [int(a) for a in DOUBLES])
    doubler_loss = best - np.where(doubles, double_value, nd)
    agree = action == exact_action
    contested = (exact_action != int(CubeAction.NO_DOUBLE)) | (action != int(CubeAction.NO_DOUBLE))
    exact_doubles = np.isin(exact_action, [int(a) for a in DOUBLES])
    takes = dt_h < dp
    taker_loss = np.where(takes, dt, dp) - double_value
    return {"doubler": {"all": summarise(np.ones_like(agree), agree, doubler_loss),
                        "contested": summarise(contested, agree, doubler_loss)},
            "taker": summarise(exact_doubles, takes == (dt < dp), taker_loss)}


def head_bottleneck(net, sides):
    """Le goulot de toutes les paires jouables, une fois pour toutes : le tronc
    est aveugle au score, il ne dépend pas de l'état."""
    from gammonnet.bearoff_net import side_features

    if net.embedding.shape[0] != len(sides.all):
        raise SystemExit(f"tête entraînée sur {net.embedding.shape[0]} camps, "
                         f"ce domaine en a {len(sides.all)} : refusé")
    inputs = np.concatenate([side_features(np.array(sides.all, dtype=np.int16)),
                             net.embedding], axis=1).astype(np.float32)
    pip = sides.pip
    xs, ys = np.nonzero((pip[:, None] > 0) & (pip[None, :] > 0))
    parts = [net.bottleneck(inputs[xs[k:k + 65536]], inputs[ys[k:k + 65536]])
             for k in range(0, len(xs), 65536)]
    return np.concatenate(parts)


def measure_state(sides, exact, state, efficiency, workers, pip_bin,
                  net=None, bottleneck=None, puretd=None):
    pip = sides.pip
    xs, ys = np.nonzero((pip[:, None] > 0) & (pip[None, :] > 0))
    wins = exact.win[xs, ys]

    nd = exact.roll[state][xs, ys]
    dt = exact.roll[state.doubled()][xs, ys]
    if state.money:
        dt = 2.0 * dt
    dp = np.full_like(nd, state.win())
    double_value = np.minimum(dt, dp)
    best = np.maximum(nd, double_value)

    exact_action = np.array([int(verdict(a, b, c)) for a, b, c in zip(nd, dt, dp)])
    action, takes, v0, v1 = ask_engine(wins, state, efficiency, workers)

    model_doubles = np.isin(action, [int(a) for a in DOUBLES])
    doubler_loss = best - np.where(model_doubles, double_value, nd)
    agree = action == exact_action

    exact_doubles = np.isin(exact_action, [int(a) for a in DOUBLES])
    contested = (exact_action != int(CubeAction.NO_DOUBLE)) | (action != int(CubeAction.NO_DOUBLE))
    taker_choice = np.where(takes, dt, dp)
    taker_loss = taker_choice - double_value
    exact_takes = dt < dp
    taker_agree = takes == exact_takes

    # Le `x` implicite de la branche « doublé, pris », vu du preneur. En money
    # `dt` est 2 × la valeur par unité ; v0, v1 sont par unité.
    taken_exact = dt / 2.0 if state.money else dt
    span = v1 - v0
    x_mask = exact_doubles & (np.abs(span) > 0.02)
    x_star = (taken_exact[x_mask] - v0[x_mask]) / span[x_mask]
    taker_pips = pip[ys][x_mask]
    by_pips = {}
    for lo in range(0, int(pip.max()) + 1, pip_bin):
        sel = (taker_pips >= lo) & (taker_pips < lo + pip_bin)
        if sel.sum() >= 20:
            q = np.quantile(x_star[sel], [0.1, 0.5, 0.9])
            by_pips[f"{lo}-{lo + pip_bin - 1}"] = {
                "n": int(sel.sum()), "p10": float(q[0]), "median": float(q[1]),
                "p90": float(q[2])}

    order = np.argsort(-np.maximum(doubler_loss, taker_loss * exact_doubles))[:15]
    worst = [{"mover": list(sides.all[xs[i]]), "opponent": list(sides.all[ys[i]]),
              "p": float(wins[i]), "exact": CubeAction(exact_action[i]).name,
              "engine": CubeAction(action[i]).name, "engine_takes": bool(takes[i]),
              "nd": float(nd[i]), "dt": float(dt[i]), "dp": float(dp[i]),
              "doubler_loss": float(doubler_loss[i]),
              "taker_loss": float(taker_loss[i]) if exact_doubles[i] else 0.0}
             for i in order]

    return {
        "state": {"away_on_roll": state.away_on_roll,
                  "away_opponent": state.away_opponent, "cube": state.cube,
                  "owner": ["CENTRED", "OWNED", "OPPONENT"][state.owner],
                  "crawford": state.crawford},
        "x_owner": efficiency[state.owner], "x_taken": efficiency[rc.OPPONENT],
        "pairs": int(len(xs)),
        "doubler": {"all": summarise(np.ones_like(agree), agree, doubler_loss),
                    "contested": summarise(contested, agree, doubler_loss)},
        "taker": summarise(exact_doubles, taker_agree, taker_loss),
        "taker_worst": float(taker_loss[exact_doubles].max()) if exact_doubles.any() else 0.0,
        "implied_x_taken": {
            "n": int(x_mask.sum()),
            "median": float(np.median(x_star)) if len(x_star) else None,
            "by_taker_pips": by_pips},
        "worst": worst,
        "head": (head_column(net, bottleneck, state, nd, dt, dp, exact_action)
                 if net is not None else None),
        "puretd": (values_column(puretd[state.owner], 2.0 * puretd[rc.OPPONENT],
                                 nd, dt, dp, exact_action)
                   if puretd is not None and state.money else None),
    }


def decision_states(states):
    return [s for s in states if s.can_double]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--chequers", type=int, default=6)
    parser.add_argument("--scores", default="money,3:5",
                        help="liste : money, a:b (a-away au trait), a:bc (Crawford)")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--check-samples", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--pip-bin", type=int, default=5)
    parser.add_argument("--head", default="",
                        help="tête de videau de course (issue #42) à juger à côté du modèle")
    parser.add_argument("--puretd", action="store_true",
                        help="colonne money : le réseau cubeful de PureTD, tel quel")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    efficiency = measured_efficiency()          # (centré, possédé, adverse)
    started = time.time()
    sides = rc.Sides(args.chequers)
    _ = sides.successors
    net = race_head.RaceCubeHead.load(args.head) if args.head else None
    bottleneck = head_bottleneck(net, sides) if net is not None else None
    puretd = puretd_values(sides) if args.puretd else None
    print(f"Issue #42 — videau exact de fin de course, ≤ {args.chequers} pions par camp")
    print(f"  {len(sides.all)} camps, {int(((sides.pip > 0).sum()) ** 2)} paires jouables, "
          f"table d'équité : {table_name()}")
    print(f"  x du moteur : centré {efficiency[0]:.3f}, possédé {efficiency[1]:.3f}, "
          f"adverse {efficiency[2]:.3f}\n", flush=True)

    report = {"issue": 42, "chequers": args.chequers, "met": table_name(),
              "efficiency": {"centred": efficiency[0], "owned": efficiency[1],
                             "opponent": efficiency[2]},
              "scores": {}}

    # La money passe toujours en premier : c'est elle qui porte le contrôle.
    scores = [s.strip() for s in args.scores.split(",") if s.strip()]
    if "money" not in scores:
        scores.insert(0, "money")
    scores.sort(key=lambda s: s != "money")

    for text in scores:
        score = parse_score(text)
        states = rc.money_states() if score is None else rc.match_states(*score)
        t0 = time.time()
        exact = rc.solve(sides, states)
        solved = time.time() - t0
        block = {"solve_seconds": solved, "states": len(states), "decisions": []}
        print(f"[{text}] {len(states)} états, DP en {solved:.1f} s", flush=True)

        if score is None:
            check = check_against_table(sides, exact, args.check_samples, args.seed)
            block["check_against_gnubg_table"] = check
            worst = max(check["max_abs"].values())
            print(f"  contrôle contre la table bilatérale : {check['samples']} paires, "
                  f"écart max {worst:.2e} ({worst / check['quantum']:.1f} pas de quantification)")
            if worst > 10 * check["quantum"]:
                raise SystemExit("la DP ne rend pas la table exacte : arrêt.")

        for state in decision_states(states):
            result = measure_state(sides, exact, state, efficiency, args.workers,
                                   args.pip_bin, net, bottleneck, puretd)
            block["decisions"].append(result)
            d = result["doubler"]["contested"]
            t = result["taker"]
            st = result["state"]
            label = (f"{st['away_on_roll']}a/{st['away_opponent']}a " if score else "") + \
                    f"videau {st['cube']} {st['owner'].lower()}"
            print(f"  {label:<28} contesté {d['n']:>7}  accord {d['agreement'] * 100:6.2f} %  "
                  f"perte moy. {d['mean_loss']:.6f}  pire {d['worst_loss']:.4f}   "
                  f"prise : n {t.get('n', 0):>6} accord "
                  f"{t.get('agreement', float('nan')) * 100:6.2f} %  perte moy. "
                  f"{t.get('mean_loss', float('nan')):.6f}  x* médian "
                  f"{result['implied_x_taken']['median']}", flush=True)
            for column, title in (("head", "   tête"), ("puretd", "   PureTD")):
                if result[column] is None:
                    continue
                hd = result[column]["doubler"]["contested"]
                ht = result[column]["taker"]
                print(f"  {title:<28} contesté {hd['n']:>7}  accord {hd['agreement'] * 100:6.2f} %  "
                      f"perte moy. {hd['mean_loss']:.6f}  pire {hd['worst_loss']:.4f}   "
                      f"prise : n {ht.get('n', 0):>6} accord "
                      f"{ht.get('agreement', float('nan')) * 100:6.2f} %  perte moy. "
                      f"{ht.get('mean_loss', float('nan')):.6f}  pire "
                      f"{ht.get('worst_loss', float('nan')):.4f}", flush=True)
        report["scores"][text] = block

    report["seconds"] = time.time() - started
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=1))
        print(f"\nécrit dans {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
