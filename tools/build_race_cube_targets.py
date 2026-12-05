#!/usr/bin/env python3
"""Issue #42 — les cibles exactes de la tête de videau de course, une par score.

Pour chaque score demandé, la DP de `gammonnet.race_cube_exact` est résolue,
et chaque état du videau est écrit dans `build/i42-targets/<score>.npz` :

- `y[s]` : la valeur « sans doubler à ce tour », **normalisée**
  (`race_cube_head.normalise`), float32, `NaN` hors des paires jouables ;
- `context[s]` : le contexte de la tête pour cet état ;
- `states[s]` : `(away_on_roll, away_opponent, cube, owner, crawford)`.

Une DP couvre les deux camps au trait : `3:5` écrit aussi les états vus de
5-away. Les scores se lancent en parallèle, un processus par score.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from gammonnet import race_cube_exact as rc  # noqa: E402
from gammonnet import race_cube_head as head  # noqa: E402
from gammonnet.met import table_name  # noqa: E402

OUT = ROOT / "build" / "i42-targets"


def default_scores(max_away: int) -> list[str]:
    scores = ["money"]
    scores += [f"{a}:{b}" for a in range(1, max_away + 1) for b in range(a, max_away + 1)]
    scores += [f"1:{b}c" for b in range(2, max_away + 1)]
    return scores


def states_for(label: str):
    if label == "money":
        return rc.money_states()
    crawford = label.endswith("c")
    a, b = (int(v) for v in label.rstrip("c").split(":"))
    return rc.match_states(a, b, crawford)


def build(payload) -> str:
    label, chequers, out_dir = payload
    path = Path(out_dir) / f"{label.replace(':', '-')}.npz"
    if path.exists():
        return f"{label}: déjà là"
    started = time.time()
    sides = rc.Sides(chequers)
    states = states_for(label)
    exact = rc.solve(sides, states)
    pip = sides.pip
    playable = (pip[:, None] > 0) & (pip[None, :] > 0)
    y = np.full((len(states), len(sides.all), len(sides.all)), np.nan, dtype=np.float32)
    for i, s in enumerate(states):
        y[i][playable] = head.normalise(s, exact.roll[s][playable])
    np.savez(path.with_suffix(".tmp.npz"),
             y=y,
             context=np.stack([head.context(s) for s in states]),
             states=np.array([(s.away_on_roll, s.away_opponent, s.cube, s.owner,
                               int(s.crawford)) for s in states], dtype=np.int32),
             win=exact.win.astype(np.float32),
             chequers=np.int32(chequers), met=np.array(table_name()))
    path.with_suffix(".tmp.npz").rename(path)
    return f"{label}: {len(states)} états en {time.time() - started:.0f} s"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--chequers", type=int, default=6)
    parser.add_argument("--max-away", type=int, default=7)
    parser.add_argument("--scores", default="", help="liste explicite ; défaut : la grille")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    scores = ([s.strip() for s in args.scores.split(",") if s.strip()]
              or default_scores(args.max_away))
    print(f"{len(scores)} scores, ≤ {args.chequers} pions, table {table_name()}", flush=True)
    payloads = [(s, args.chequers, str(out_dir)) for s in scores]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for line in pool.map(build, payloads):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
