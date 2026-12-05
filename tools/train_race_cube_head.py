#!/usr/bin/env python3
"""Issue #42 — entraîner la tête de videau de course au score.

La conception et le critère de succès sont écrits AVANT ce script, dans
`docs/mesures/2026-12-05-i42-tete-course-score.md`. Ce script les applique et
n'en décide rien.

Deux étages, comme T80 :

1. **Régression** de la valeur normalisée « sans doubler à ce tour », sur tous
   les états de tous les scores d'entraînement ;
2. **Affinage par décision** : une charnière sur le signe de la marge du
   doubleur (`ND − min(DT, DP)`) et de celle du preneur (`DT − DP`), chacune
   pondérée par ce que le verdict inverse coûterait, avec la régression en
   ancre. Une erreur commune aux deux branches ne change aucun verdict ; seule
   leur différence le fait, et c'est elle que l'étage vise.

Dans l'échelle normalisée de l'état courant, `DP = +1` exactement, et `DT` est
l'image affine de la valeur de l'état doublé : `y_s = α · y_d + β`, `α`, `β`
calculés depuis les ancres des deux états (en money, `α = 2`, `β = 0`).

Les scores retenus (`--holdout`) ne sont jamais chargés.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from gammonnet import race_cube_exact as rc  # noqa: E402
from gammonnet import race_cube_head as head  # noqa: E402
from gammonnet.bearoff_net import SIDE_FEATURES, side_features  # noqa: E402

TARGETS = ROOT / "build" / "i42-targets"


def score_of(path: Path) -> frozenset:
    """`3-5.npz` → {3, 5} ; la money et le Crawford gardent leur étiquette."""
    stem = path.stem
    if stem == "money" or stem.endswith("c"):
        return frozenset([stem])
    a, b = stem.split("-")
    return frozenset([int(a), int(b)])


def parse_holdout(text: str) -> set:
    out = set()
    for item in text.split(","):
        item = item.strip()
        if item:
            a, b = item.split(":")
            out.add(frozenset([int(a), int(b)]))
    return out


def load_blocks(target_dir: Path, holdout: set):
    """Un bloc = un état d'un score : sa matrice de cibles, son contexte, et
    le lien affine vers son état doublé."""
    ys, contexts, links, names = [], [], [], []
    chequers = None
    for path in sorted(target_dir.glob("*.npz")):
        if path.name.endswith(".tmp.npz") or score_of(path) in holdout:
            continue
        data = np.load(path)
        chequers = int(data["chequers"]) if chequers is None else chequers
        if int(data["chequers"]) != chequers:
            raise SystemExit(f"{path} : domaine différent")
        states = [rc.CubeState(int(a), int(b), int(c), int(o), bool(cr))
                  for a, b, c, o, cr in data["states"]]
        base = len(ys)
        index = {s: base + i for i, s in enumerate(states)}
        for i, s in enumerate(states):
            ys.append(data["y"][i])
            contexts.append(data["context"][i])
            names.append(f"{path.stem}/{s.away_on_roll}-{s.away_opponent}-c{s.cube}-o{s.owner}"
                         + ("-cr" if s.crawford else ""))
            if s.can_double:
                alpha, beta = head.doubled_link(s)
                links.append((index[s.doubled()], alpha, beta))
            else:
                links.append((-1, 0.0, 0.0))
    return chequers, np.stack(ys), np.stack(contexts), links, names


class Model:
    def __init__(self, layouts: int, features, embedding: int, trunk: list[int],
                 hidden: list[int], device):
        import torch
        import torch.nn as nn
        self.features = features
        self.embedding = nn.Embedding(layouts, embedding).to(device)
        nn.init.normal_(self.embedding.weight, std=0.1)
        sizes = [2 * (SIDE_FEATURES + embedding)] + trunk
        layers = []
        for a, b in zip(sizes[:-1], sizes[1:]):
            layers += [nn.Linear(a, b), nn.ReLU()]
        self.trunk = nn.Sequential(*layers).to(device)
        sizes = [trunk[-1] + head.CONTEXT] + hidden + [1]
        layers = []
        for k, (a, b) in enumerate(zip(sizes[:-1], sizes[1:])):
            layers.append(nn.Linear(a, b))
            if k + 2 < len(sizes):
                layers.append(nn.ReLU())
        self.head = nn.Sequential(*layers).to(device)

    def parameters(self):
        import itertools
        return itertools.chain(self.embedding.parameters(), self.trunk.parameters(),
                               self.head.parameters())

    def bottleneck(self, i, j):
        import torch
        side = lambda k: torch.cat([self.features[k], self.embedding(k)], dim=1)  # noqa: E731
        return self.trunk(torch.cat([side(i), side(j)], dim=1))

    def value(self, z, ctx):
        import torch
        return self.head(torch.cat([z, ctx], dim=1))[:, 0]

    def export(self) -> head.RaceCubeHead:
        import torch.nn as nn
        dump = lambda seq: [(m.weight.detach().cpu().numpy().T.copy(),  # noqa: E731
                             m.bias.detach().cpu().numpy().copy())
                            for m in seq if isinstance(m, nn.Linear)]
        return head.RaceCubeHead(self.embedding.weight.detach().cpu().numpy(),
                                 dump(self.trunk), dump(self.head))


def main() -> int:
    import torch

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--targets", default=str(TARGETS))
    parser.add_argument("--holdout", default="3:5,4:6")
    parser.add_argument("--embedding", type=int, default=16)
    parser.add_argument("--trunk", default="256,128,32")
    parser.add_argument("--hidden", default="64,64")
    parser.add_argument("--steps", type=int, default=40000)
    parser.add_argument("--decision-steps", type=int, default=12000)
    parser.add_argument("--blocks", type=int, default=64, help="états par lot")
    parser.add_argument("--pairs", type=int, default=128, help="paires par état et par lot")
    parser.add_argument("--lr", type=float, default=3e-3)
    parser.add_argument("--decision-lr", type=float, default=3e-4)
    parser.add_argument("--margin", type=float, default=0.002)
    parser.add_argument("--anchor", type=float, default=1.0)
    parser.add_argument("--mine-rounds", type=int, default=0,
                        help="tours de fouille des décisions mal tranchées, après l'étage de décision")
    parser.add_argument("--mine-steps", type=int, default=6000)
    parser.add_argument("--mine-keep", type=int, default=200000)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--report", type=int, default=1000)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    device = torch.device(args.device)
    holdout = parse_holdout(args.holdout)

    chequers, ys, contexts, links, names = load_blocks(Path(args.targets), holdout)
    sides = rc.Sides(chequers)
    n = len(sides.all)
    print(f"{len(names)} états d'entraînement, ≤ {chequers} pions, {n} camps, "
          f"retenus : {sorted(tuple(sorted(h)) for h in holdout)}, appareil {device}",
          flush=True)

    Y = torch.from_numpy(ys).to(device)                       # (B, n, n), NaN hors jeu
    C = torch.from_numpy(contexts).to(device)                 # (B, CONTEXT)
    link = torch.tensor([l[0] for l in links], device=device)
    alpha = torch.tensor([l[1] for l in links], device=device, dtype=torch.float32)
    beta = torch.tensor([l[2] for l in links], device=device, dtype=torch.float32)
    doublers = torch.nonzero(link >= 0)[:, 0]
    features = torch.from_numpy(
        side_features(np.array(sides.all, dtype=np.int16))).to(device)

    model = Model(n, features, args.embedding, [int(v) for v in args.trunk.split(",")],
                  [int(v) for v in args.hidden.split(",")], device)
    blocks_total = Y.shape[0]

    def sample(pool):
        b = pool[torch.randint(len(pool), (args.blocks,), device=device)]
        b = b.repeat_interleave(args.pairs)
        # L'indice 0 est le camp vide (tri par pips) : jamais au trait ni en face.
        i = torch.randint(1, n, (b.shape[0],), device=device)
        j = torch.randint(1, n, (b.shape[0],), device=device)
        return b, i, j

    every = torch.arange(blocks_total, device=device)
    started = time.time()

    def margins(z, b, i, j):
        """Marges du doubleur et du preneur, prédites et exactes, échelle de `b`."""
        d = link[b]
        pred = model.value(z, C[b])
        pred_dt = alpha[b] * model.value(z, C[d]) + beta[b]
        exact = Y[b, i, j]
        exact_dt = alpha[b] * Y[d, i, j] + beta[b]
        return (pred - torch.clamp(pred_dt, max=1.0), exact - torch.clamp(exact_dt, max=1.0),
                pred_dt - 1.0, exact_dt - 1.0)

    def scan(keep):
        """Toutes les décisions d'entraînement : celles que la tête tranche du
        mauvais côté, rangées par ce que l'erreur coûte. On garde les `keep` pires."""
        grid_i, grid_j = torch.meshgrid(torch.arange(1, n, device=device),
                                        torch.arange(1, n, device=device), indexing="ij")
        grid_i, grid_j = grid_i.reshape(-1), grid_j.reshape(-1)
        found_cost, found_b, found_k = [], [], []
        with torch.no_grad():
            z_all = torch.cat([model.bottleneck(grid_i[k:k + 65536], grid_j[k:k + 65536])
                               for k in range(0, len(grid_i), 65536)])
            for b0 in doublers.tolist():
                for k in range(0, len(grid_i), 262144):
                    i, j = grid_i[k:k + 262144], grid_j[k:k + 262144]
                    b = torch.full_like(i, b0)
                    pm, em, pt, et = margins(z_all[k:k + 262144], b, i, j)
                    cost = (em.abs() * (torch.sign(pm) != torch.sign(em))
                            + et.abs() * (torch.sign(pt) != torch.sign(et)))
                    hit = torch.nonzero(cost > 0)[:, 0]
                    found_cost.append(cost[hit])
                    found_b.append(b[hit])
                    found_k.append(hit + k)
        cost = torch.cat(found_cost)
        order = torch.argsort(cost, descending=True)[:keep]
        k = torch.cat(found_k)[order]
        return (torch.cat(found_b)[order], grid_i[k], grid_j[k],
                int(len(cost)), float(cost.sum()))

    def run(stage, steps, lr, decision, mined=None):
        opt = torch.optim.AdamW(model.parameters(), lr=lr)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps,
                                                    pct_start=0.05)
        acc = np.zeros(3)
        for step in range(1, steps + 1):
            b, i, j = sample(doublers if decision else every)
            if mined is not None:
                half = b.shape[0] // 2
                pick = torch.randint(len(mined[0]), (half,), device=device)
                b, i, j = (torch.cat([mined[0][pick], b[half:]]),
                           torch.cat([mined[1][pick], i[half:]]),
                           torch.cat([mined[2][pick], j[half:]]))
            z = model.bottleneck(i, j)
            pred = model.value(z, C[b])
            exact = Y[b, i, j]
            mse = torch.nn.functional.mse_loss(pred, exact)
            hinge = torch.zeros((), device=device)
            if decision:
                d = link[b]
                pred_dt = alpha[b] * model.value(z, C[d]) + beta[b]
                exact_dt = alpha[b] * Y[d, i, j] + beta[b]
                exact_m = exact - torch.clamp(exact_dt, max=1.0)
                pred_m = pred - torch.clamp(pred_dt, max=1.0)
                hinge = (exact_m.abs() * torch.relu(args.margin - torch.sign(exact_m) * pred_m)).mean()
                exact_t = exact_dt - 1.0
                pred_t = pred_dt - 1.0
                hinge = hinge + (exact_t.abs() * torch.relu(
                    args.margin - torch.sign(exact_t) * pred_t)).mean()
                mse = mse + torch.nn.functional.mse_loss(pred_dt, exact_dt)
                loss = hinge + args.anchor * mse
            else:
                loss = mse
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
            acc += [float(mse), float(hinge), 1]
            if step % args.report == 0 or step == steps:
                print(f"  {stage:<11}{step:>7}/{steps}  mse {acc[0] / acc[2]:.3e}  "
                      f"charnière {acc[1] / acc[2]:.3e}  {(time.time() - started) / 60:.1f} min",
                      flush=True)
                acc[:] = 0

    run("régression", args.steps, args.lr, False)
    if args.decision_steps:
        run("décision", args.decision_steps, args.decision_lr, True)
    for round_ in range(1, args.mine_rounds + 1):
        mb, mi, mj, wrong, total = scan(args.mine_keep)
        print(f"  fouille {round_} : {wrong} décisions du mauvais côté, coût total "
              f"{total:.3f} (échelle normalisée), {len(mb)} gardées", flush=True)
        run(f"fouille {round_}", args.mine_steps, args.decision_lr, True, (mb, mi, mj))
    if args.mine_rounds:
        _, _, _, wrong, total = scan(1)
        print(f"  après fouille : {wrong} décisions du mauvais côté, coût total {total:.3f}",
              flush=True)

    net = model.export()
    net.save(args.out)
    meta = {"issue": 42, "chequers": chequers, "holdout": args.holdout,
            "train_states": names, "macs": net.macs, "parameters": net.parameters,
            "args": vars(args), "minutes": (time.time() - started) / 60}
    Path(args.out + ".provenance.json").write_text(json.dumps(meta, indent=1))
    print(f"écrit {args.out} — MACs {net.macs}, paramètres {net.parameters}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
