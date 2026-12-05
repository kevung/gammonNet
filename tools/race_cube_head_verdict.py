#!/usr/bin/env python3
"""Issue #42 — le critère écrit d'avance, appliqué à un rapport du banc.

Lit un JSON de `bench/race_cube_exact.py --head` et applique le critère de
`docs/mesures/2026-12-05-i42-tete-course-score.md`, sans rien y ajouter :

- sur chaque état de décision des scores **retenus** où Janowski perd quelque
  chose, la perte moyenne du doubleur (décisions contestées) et celle du
  preneur sont divisées par au moins 10, et le pire cas, doubleur et preneur,
  passe sous 0,01 de MWC ;
- en money, les deux moyennes sont divisées par au moins 10 et le pire cas
  passe sous 0,05.

« Janowski perd quelque chose » : une perte moyenne au-dessus de 1e-9. En
dessous, c'est le bruit flottant d'une égalité exacte (videau mort), et le
rapport d'une perte nulle n'a pas de sens. Les scores d'entraînement sont
listés pour lecture, ils ne comptent pas dans le verdict.
"""

from __future__ import annotations

import argparse
import json
import sys

ZERO = 1e-9


def judge(report: dict, holdout: set[str]) -> tuple[bool, list[str]]:
    ok = True
    lines = []
    for score, block in report["scores"].items():
        money = score == "money"
        counted = money or score in holdout
        limit = 0.05 if money else 0.01
        for d in block["decisions"]:
            s, h = d["state"], d["head"]
            jd = d["doubler"]["contested"]["mean_loss"]
            jt = d["taker"].get("mean_loss", 0.0)
            hd = h["doubler"]["contested"]["mean_loss"]
            ht = h["taker"].get("mean_loss", 0.0)
            worst = max(h["doubler"]["all"]["worst_loss"], h["taker"].get("worst_loss", 0.0))
            fails = []
            if jd > ZERO and 10 * hd > jd:
                fails.append(f"doubleur ÷{jd / hd:.1f}")
            if jt > ZERO and 10 * ht > jt:
                fails.append(f"preneur ÷{jt / ht:.1f}")
            if worst >= limit:
                fails.append(f"pire {worst:.4f} ≥ {limit}")
            tag = "money" if money else ("retenu" if counted else "entraîné")
            if counted and fails:
                ok = False
            ratio = (lambda j, t: f"÷{j / t:6.0f}" if j > ZERO and t > 0 else "   —   ")
            lines.append(
                f"{score:6} {s['away_on_roll']}/{s['away_opponent']} videau {s['cube']} "
                f"{s['owner'].lower():8} [{tag:8}] doubleur {jd:.6f}→{hd:.6f} {ratio(jd, hd)}  "
                f"preneur {jt:.6f}→{ht:.6f} {ratio(jt, ht)}  pire {worst:.4f}"
                + (("  ÉCHEC : " + ", ".join(fails)) if fails and counted else ""))
    return ok, lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reports", nargs="+")
    parser.add_argument("--holdout", default="3:5,4:6")
    args = parser.parse_args()
    holdout = {s.strip() for s in args.holdout.split(",")}
    every = True
    for path in args.reports:
        ok, lines = judge(json.load(open(path)), holdout)
        every &= ok
        print(f"== {path} : {'PASSE' if ok else 'ÉCHOUE'}")
        print("\n".join(lines))
    return 0 if every else 1


if __name__ == "__main__":
    sys.exit(main())
