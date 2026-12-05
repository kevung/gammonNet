#!/usr/bin/env python3
"""T81 — entraîner B0 ou B sur les étiquettes cubeful par rollout.

Le protocole est fixé d'avance dans `docs/mesures/2026-12-05-T81-tete-videau.md` :
MLP `entrées → 64 → 64 → 3`, régression puis affinage par décision, 10 % de
validation pour LIRE l'erreur face au plancher de bruit des étiquettes, trois
graines. Ce programme n'en choisit rien.

Usage :
    python tools/train_t81_head.py --variant B0 --seed 1 --out build/t81-heads/b0-s1.npz
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from gammonnet.t81_head import VARIANTS, CubeHead  # noqa: E402


def load_labels(pattern: str):
    rows = []
    for path in sorted(glob.glob(pattern)):
        for line in open(path):
            row = json.loads(line)
            if row.get("convention") != "defer_first":
                raise SystemExit(f"{path} : étiquette sans `defer_first` — refusée "
                                 f"(la convention d'avant le 2026-12-05 mêle Janowski "
                                 f"à la cible)")
            rows.append(row)
    if not rows:
        raise SystemExit(f"aucune étiquette sous {pattern}")
    probs = np.array([r["probs"] for r in rows], dtype=np.float32)
    vol = np.array([r["volatility"] for r in rows], dtype=np.float32)[:, None]
    y = np.array([[r["e_centred"], r["e_owned"], r["e_opponent"]] for r in rows],
                 dtype=np.float32)
    se = np.array([[r["se_centred"], r["se_owned"], r["se_opponent"]] for r in rows],
                  dtype=np.float32)
    ids = [r["id"] for r in rows]
    return probs, vol, y, se, ids


def margins(v):
    """Les trois marges de décision, sur `(N, 3)` : centré, possédé, preneur."""
    dt = 2.0 * v[:, 2]
    dv = torch.clamp(dt, max=1.0)
    return torch.stack([v[:, 0] - dv, v[:, 1] - dv, dt - 1.0], dim=1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--labels", default=str(ROOT / "build" / "t81-nd" / "labels.part-*.jsonl"))
    parser.add_argument("--variant", choices=sorted(VARIANTS), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--hidden", default="64,64")
    parser.add_argument("--steps", type=int, default=20000)
    parser.add_argument("--decision-steps", type=int, default=5000)
    parser.add_argument("--lr", type=float, default=3e-3)
    parser.add_argument("--decision-lr", type=float, default=3e-4)
    parser.add_argument("--margin", type=float, default=0.005)
    parser.add_argument("--batch", type=int, default=512)
    parser.add_argument("--validation", type=float, default=0.10)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    probs, vol, y, se, ids = load_labels(args.labels)
    x = probs if args.variant == "B0" else np.concatenate([probs, vol], axis=1)

    order = rng.permutation(len(x))
    n_val = int(round(args.validation * len(x)))
    val, train = order[:n_val], order[n_val:]
    X, Y = torch.from_numpy(x), torch.from_numpy(y)

    sizes = [x.shape[1]] + [int(h) for h in args.hidden.split(",")] + [3]
    layers = []
    for a, b in zip(sizes[:-1], sizes[1:]):
        layers += [torch.nn.Linear(a, b), torch.nn.ReLU()]
    model = torch.nn.Sequential(*layers[:-1])

    def run(stage, steps, lr, decision):
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps,
                                                    pct_start=0.05)
        for step in range(1, steps + 1):
            idx = torch.from_numpy(rng.choice(train, size=args.batch))
            pred, target = model(X[idx]), Y[idx]
            loss = torch.nn.functional.mse_loss(pred, target)
            if decision:
                exact, guess = margins(target), margins(pred)
                loss = loss + (exact.abs() * torch.relu(
                    args.margin - torch.sign(exact) * guess)).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
        with torch.no_grad():
            report = {}
            for name, part in (("entraînement", train), ("validation", val)):
                p = model(X[part]).numpy()
                mse = ((p - y[part]) ** 2).mean(axis=0)
                floor = (se[part] ** 2).mean(axis=0)
                agree = (np.sign(margins(torch.from_numpy(p)).numpy())
                         == np.sign(margins(Y[part]).numpy())).mean(axis=0)
                report[name] = {"mse": mse.tolist(), "plancher_se2": floor.tolist(),
                                "accord_signe_marges": agree.tolist()}
            print(f"  {stage:<11} " + "  ".join(
                f"{k} mse {np.mean(v['mse']):.5f} (plancher {np.mean(v['plancher_se2']):.5f}) "
                f"signes {np.round(v['accord_signe_marges'], 3).tolist()}"
                for k, v in report.items()), flush=True)
            return report

    started = time.time()
    print(f"T81 {args.variant} graine {args.seed} : {len(train)} entraînement, "
          f"{len(val)} validation, couches {sizes}", flush=True)
    reports = {"régression": run("régression", args.steps, args.lr, False)}
    if args.decision_steps:
        reports["décision"] = run("décision", args.decision_steps, args.decision_lr, True)

    linear = [m for m in model if isinstance(m, torch.nn.Linear)]
    head = CubeHead(args.variant, [(m.weight.detach().numpy().T.copy(),
                                    m.bias.detach().numpy().copy()) for m in linear])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    head.save(args.out, {
        "task": "T81", "variant": args.variant, "seed": args.seed, "args": vars(args),
        "labels": len(x), "validation_ids": [ids[i] for i in val],
        "macs": head.macs, "reports": reports, "minutes": (time.time() - started) / 60,
    })
    print(f"écrit {args.out} — {head.macs} MACs", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
