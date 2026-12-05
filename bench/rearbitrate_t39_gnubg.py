#!/usr/bin/env python3
"""T39, réévalué : la colonne gnubg refaite avec le script corrigé le 2026-12-05.

`docs/mesures/2026-12-05-T39-colonne-gnubg-defaut.md` : la branche ND de la
colonne gnubg roulait la mauvaise position une fois sur deux. Ce programme
refait cette colonne, et elle seule, sur les lignes de T39 arbitrées par
rollouts, avec la même graine par ligne (`20260811 + indice`) et le même
volume (1 296 essais). Notre colonne et le domaine exact ne sont pas touchés.
Puis il recompte ce que T39 comptait : le soutien de chaque colonne, et
l'accord entre elles.

Reprenable : chaque ligne refaite est écrite au fil de l'eau.

Usage :
    python bench/rearbitrate_t39_gnubg.py --workers 16
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "bench"))

import arbitrate_cube as ac  # noqa: E402
from gammonnet.cube import CubeOwner  # noqa: E402

SOURCE = ROOT / "docs" / "mesures" / "t39-arbitrage-money.json"
PARTIAL = ROOT / "build" / "t39-gnubg-corrige.jsonl"
TARGET = ROOT / "docs" / "mesures" / "t39-arbitrage-money-gnubg-corrige.json"


def _redo(payload):
    items, trials = payload
    if not Path(ac.GNUBG).exists():
        ac.GNUBG = "/usr/bin/gnubg"
    for index, row in items:
        theirs = ac.gnubg_rollout_branches(row["id"], CubeOwner[row["owner"]], trials,
                                           ac.ROLLOUT_SEED + index)
        theirs["verdict"], theirs["resolved"] = ac.resolved_verdict(
            theirs["e_nd"], theirs["se_nd"], theirs["e_dt"], theirs["se_dt"])
        with open(PARTIAL, "a") as handle:
            handle.write(json.dumps({"index": index, "gnubg_column": theirs}) + "\n")


def tally(rows, column):
    counts = {"ours": 0, "theirs": 0, "neither": 0, "unresolved": 0}
    for r in rows:
        counts[ac.support(r, column)] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    source = json.loads(SOURCE.read_text())
    trials = source["trials"]
    rolled = [(k, r) for k, r in enumerate(source["rows"]) if r["arbiter"] == "rollouts"]
    done = set()
    if PARTIAL.exists():
        done = {json.loads(line)["index"] for line in PARTIAL.open()}
    todo = [(k, r) for k, r in rolled if k not in done]
    print(f"{len(rolled)} lignes à rollouts, {len(done)} déjà refaites, {len(todo)} lancées",
          flush=True)
    if todo:
        PARTIAL.parent.mkdir(parents=True, exist_ok=True)
        with Pool(args.workers) as pool:
            pool.map(_redo, [(todo[i::args.workers], trials) for i in range(args.workers)])

    redone = {json.loads(line)["index"]: json.loads(line)["gnubg_column"] for line in PARTIAL.open()}
    rows = []
    for k, r in enumerate(source["rows"]):
        r = dict(r)
        if r["arbiter"] == "rollouts":
            r["gnubg_column_t39"] = r["gnubg_column"]
            r["gnubg_column"] = redone[k]
        rows.append(r)
    rolled_rows = [r for r in rows if r["arbiter"] == "rollouts"]
    both = [r for r in rolled_rows if ac.support(r, "our_column") != "unresolved"
            and ac.support(r, "gnubg_column") != "unresolved"]
    report = {
        "task": "T39 — colonne gnubg refaite (script corrigé le 2026-12-05)",
        "source": SOURCE.name, "trials": trials, "rollout_seed": ac.ROLLOUT_SEED,
        "columns": {
            "our_column": tally(rolled_rows, "our_column"),
            "gnubg_column_corrected": tally(rolled_rows, "gnubg_column"),
            "gnubg_column_t39": tally([dict(r, gnubg_column=r["gnubg_column_t39"])
                                       for r in rolled_rows], "gnubg_column"),
            "agreement_between_columns": {
                "n_both_resolved": len(both),
                "same_support": sum(1 for r in both if ac.support(r, "our_column")
                                    == ac.support(r, "gnubg_column"))},
        },
        "nd_gap_mean": {o: sum(r["gnubg_column"]["e_nd"] - r["our_column"]["e_nd"]
                               for r in rolled_rows if r["owner"] == o)
                        / max(1, sum(1 for r in rolled_rows if r["owner"] == o))
                        for o in ("CENTRED", "OWNED")},
        "rows": rows,
    }
    TARGET.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=1,
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
