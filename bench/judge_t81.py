#!/usr/bin/env python3
"""T81 — le juge : B0, B et la voie classique sur les 6 000 décisions de T39.

Protocole fixé d'avance : `docs/mesures/2026-12-05-T81-tete-videau.md`.

Trois phases, chacune mise en cache et reprenable :

1. **Entrées** (`inputs.json`) : pour chaque position du corpus de T39
   (`compare_cube.build_corpus(2000, 1000)`), au 1-ply et au 2-ply, les cinq
   probabilités du tronc gelé, leur volatilité sur les 21 jets, et la décision
   classique (Janowski aux `x` de T34, Jacoby) sur cette même distribution.
2. **Arbitrage** (`arbitrage.jsonl`) : chaque décision où deux décideurs au
   moins divergent, à l'un ou l'autre ply, plus les 394 décisions déjà
   disputées de T39 (pour réévaluer T39 au passage). L'arbitre est la table
   exacte dans son domaine, sinon les deux colonnes de rollout : la nôtre est
   reprise de T39 aux mêmes graines quand elle existe, et celle de gnubg est
   toujours refaite avec le script corrigé le 2026-12-05.
3. **Verdict** (`verdict.json`) : taux d'erreur arbitré par décideur et par
   ply, McNemar contre la voie classique, écart B0 → B, et les deux défauts
   nommés de la voie classique.

Usage :
    python bench/judge_t81.py inputs --workers 16
    python bench/judge_t81.py arbitrate --heads build/t81-heads/*.npz --workers 16
    python bench/judge_t81.py verdict --heads build/t81-heads/*.npz
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "bench"))

import arbitrate_cube as ac  # noqa: E402
from compare_cube import build_corpus  # noqa: E402

from gammonnet import codec  # noqa: E402
from gammonnet.cube import CubeAction, CubeOwner, decide  # noqa: E402
from gammonnet.infer import Evaluation, Network  # noqa: E402
from gammonnet.rollout import RolloutConfig, rollout  # noqa: E402
from gammonnet.search import SearchConfig, probs_by_roll  # noqa: E402
from gammonnet.t81_head import CubeHead, features  # noqa: E402

OUT = ROOT / "build" / "t81-judge"
MODEL = ROOT / "models" / "cubeless_prob5_768_768_256_256_256.bin"
PRUNE = ROOT / "models" / "prune_32.bin"
T39 = ROOT / "docs" / "mesures" / "t39-arbitrage-money.json"
PLIES = (1, 2)
OWNERS = (CubeOwner.CENTRED, CubeOwner.OWNED)
DOUBLES = {CubeAction.DOUBLE_TAKE.name, CubeAction.DOUBLE_PASS.name}
#: Graine de notre colonne pour une décision que T39 n'a pas arbitrée : à part
#: de celles de T39 (20260811 + indice < 400), et fixée par l'indice de la
#: décision dans le corpus.
NEW_SEED = 20261205


def x3():
    """Les trois `x` de T34, dans l'ordre de `CubeOwner`."""
    results = json.loads(ac.EFFICIENCY_FILE.read_text())["results"]
    return tuple(results[k]["x"] for k in ("centered", "owned", "opponent"))


def has_contact(position) -> bool:
    """Contact : un pion blanc encore au-delà d'un pion noir. Blanc rentre vers
    l'indice 0, Noir vers l'indice 23 ; la barre compte comme contact."""
    if position.bar[0] or position.bar[1]:
        return True
    white = [i for i, n in enumerate(position.points) if n > 0]
    black = [i for i, n in enumerate(position.points) if n < 0]
    return bool(white and black and max(white) > min(black))


# ── Phase 1 : les entrées ────────────────────────────────────────────


def _inputs(payload):
    chunk, efficiency = payload
    network = Network.load(MODEL)
    prune = Network.load(PRUNE)
    out = []
    for index, position, origin in chunk:
        row = {"index": index, "id": codec.position_id(position), "origin": origin,
               "contact": has_contact(position)}
        for ply in PLIES:
            rolls, weights = probs_by_roll(network, position,
                                           SearchConfig(ply=ply, prune_net=prune, prune_k=12))
            probs = [sum(w * r.as_tuple()[k] for r, w in zip(rolls, weights)) for k in range(5)]
            eq = [r.money_equity for r in rolls]
            mean = sum(w * e for e, w in zip(eq, weights))
            vol = math.sqrt(sum(w * (e - mean) ** 2 for e, w in zip(eq, weights)))
            classical = {}
            for owner in OWNERS:
                d = decide(Evaluation(*probs), owner, efficiency[int(owner)], jacoby=True)
                classical[owner.name] = d.action.name
            row[f"ply{ply}"] = {"probs": probs, "volatility": vol, "classical": classical}
        out.append(row)
    return out


def phase_inputs(args):
    target = OUT / "inputs.json"
    if target.exists():
        print(f"{target} existe déjà — rien à refaire")
        return
    corpus = build_corpus(args.contact, args.bearoff)
    efficiency = x3()
    items = [(i, p, o) for i, (p, o) in enumerate(corpus)]
    chunks = [items[k::args.workers] for k in range(args.workers)]
    started = time.time()
    with Pool(args.workers) as pool:
        rows = sorted((r for batch in pool.map(_inputs, [(c, efficiency) for c in chunks])
                       for r in batch), key=lambda r: r["index"])
    OUT.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"corpus": {"contact": args.contact, "bearoff": args.bearoff},
                                  "efficiency": efficiency, "rows": rows,
                                  "seconds": time.time() - started}))
    print(f"{len(rows)} positions, {time.time() - started:.0f} s → {target}")


# ── Les décideurs ────────────────────────────────────────────────────


def deciders(rows, head_paths):
    """`{(nom, ply): {(index, owner): action}}`."""
    heads = {Path(p).stem: CubeHead.load(p) for p in head_paths}
    table = {}
    for ply in PLIES:
        key = f"ply{ply}"
        table[("classique", ply)] = {(r["index"], o.name): r[key]["classical"][o.name]
                                     for r in rows for o in OWNERS}
        for name, head in heads.items():
            actions = {}
            for r in rows:
                x = features(r[key]["probs"], r[key]["volatility"], head.variant)
                for o in OWNERS:
                    actions[(r["index"], o.name)] = head.decide(x, o)[0].name
            table[(name, ply)] = actions
    return table


# ── Phase 2 : l'arbitrage ────────────────────────────────────────────


def _arbitrate(payload):
    items, efficiency, trials, our_trials, out_dir = payload
    global OUT
    OUT = Path(out_dir)
    ac.GNUBG = "/usr/bin/gnubg" if not Path(ac.GNUBG).exists() else ac.GNUBG
    ac.use_shared(ac.DATABASE)
    native = ac.NativeBearoff(ac.DATABASE)
    network = Network.load(MODEL)
    out = []
    for item in items:
        position = codec.position_from_id(item["id"], 0)
        owner = CubeOwner[item["owner"]]
        row = dict(item)
        exact = native.equities(position)
        if exact is not None:
            e_nd = exact.owned if owner == CubeOwner.OWNED else exact.centered
            row["arbiter"] = "exact"
            row["exact"] = {"verdict": ac.verdict(e_nd, 2.0 * exact.opponent_owns).name,
                            "e_nd": e_nd, "e_dt": 2.0 * exact.opponent_owns}
            out.append(row)
            continue
        row["arbiter"] = "rollouts"
        if item.get("t39_our_column") is None:
            ours = {}
            for branch, branch_owner, scale in (("nd", owner, 1.0),
                                                ("dt", CubeOwner.OPPONENT, 2.0)):
                policy = SearchConfig(ply=0, use_cube=True, cube_owner=int(branch_owner),
                                      cube_x=0.6)
                config = RolloutConfig(trials=our_trials, truncate=11, seed=item["seed"],
                                       policy=policy, use_cube=True,
                                       cube_owner=int(branch_owner), cube_x=efficiency,
                                       jacoby=True, cube_defer_first=True)
                result = rollout(network, position, config)
                ours[f"e_{branch}"] = scale * result.equity
                ours[f"se_{branch}"] = scale * result.standard_error
            ours["verdict"], ours["resolved"] = ac.resolved_verdict(
                ours["e_nd"], ours["se_nd"], ours["e_dt"], ours["se_dt"])
            row["our_column"] = ours
        else:
            row["our_column"] = item["t39_our_column"]
        theirs = ac.gnubg_rollout_branches(item["id"], owner, trials, item["seed"])
        theirs["verdict"], theirs["resolved"] = ac.resolved_verdict(
            theirs["e_nd"], theirs["se_nd"], theirs["e_dt"], theirs["se_dt"])
        row["gnubg_column"] = theirs
        row.pop("t39_our_column", None)
        out.append(row)
        with open(OUT / "arbitrage.jsonl", "a") as handle:
            handle.write(json.dumps(row) + "\n")
    native.close()
    ac.disable_shared()
    return [r for r in out if r["arbiter"] == "exact"]


def phase_arbitrate(args):
    data = json.loads((OUT / "inputs.json").read_text())
    rows = data["rows"]
    by_id = {r["id"]: r for r in rows}
    table = deciders(rows, args.heads)

    wanted = {}
    for r in rows:
        for o in OWNERS:
            key = (r["index"], o.name)
            if len({actions[key] for actions in table.values()}) > 1:
                wanted[(r["id"], o.name)] = r["index"]
    t39 = json.loads(T39.read_text())["rows"]
    t39_index = {(row["id"], row["owner"]): (k, row) for k, row in enumerate(t39)}
    for (pid, owner) in t39_index:
        if pid in by_id:
            wanted.setdefault((pid, owner), by_id[pid]["index"])

    done = set()
    path = OUT / "arbitrage.jsonl"
    if path.exists():
        done = {(json.loads(l)["id"], json.loads(l)["owner"]) for l in path.open()}
    exact_path = OUT / "arbitrage-exact.json"
    exact_done = json.loads(exact_path.read_text()) if exact_path.exists() else []
    done |= {(r["id"], r["owner"]) for r in exact_done}

    items = []
    for (pid, owner), index in sorted(wanted.items(), key=lambda kv: kv[1]):
        if (pid, owner) in done:
            continue
        hit = t39_index.get((pid, owner))
        items.append({
            "id": pid, "owner": owner, "index": index,
            "origin": by_id[pid]["origin"], "contact": by_id[pid]["contact"],
            "seed": (ac.ROLLOUT_SEED + hit[0]) if hit else (NEW_SEED + 2 * index
                                                             + (owner == "OWNED")),
            "t39": hit is not None,
            "t39_our_column": hit[1].get("our_column") if hit else None,
        })
    print(f"{len(wanted)} décisions à arbitrer, {len(done)} déjà faites, "
          f"{len(items)} lancées ({sum(i['t39'] for i in items)} reprises de T39)", flush=True)
    if not items:
        return
    efficiency = tuple(data["efficiency"])
    batches = [items[k::args.workers] for k in range(args.workers)]
    with Pool(args.workers) as pool:
        exact = [r for b in pool.map(_arbitrate, [(b, efficiency, args.trials, args.our_trials,
                                                   str(OUT)) for b in batches]) for r in b]
    exact_path.write_text(json.dumps(exact_done + exact))


# ── Phase 3 : le verdict ─────────────────────────────────────────────


def truth(row):
    """`(verdict, e_nd, se_nd)` si la décision en a un, sinon `None`."""
    if row["arbiter"] == "exact":
        return row["exact"]["verdict"], row["exact"]["e_nd"], 0.0
    ours, theirs = row["our_column"], row["gnubg_column"]
    if ours["resolved"] and theirs["resolved"] and ours["verdict"] == theirs["verdict"]:
        return ours["verdict"], ours["e_nd"], ours["se_nd"]
    return None


def wrong(action: str, verdict: str, e_nd: float, se_nd: float) -> bool:
    """Une erreur à coût non nul. Doubler ou non est la première question ; si
    le verdict double, prendre ou passer est la seconde. « Trop bon » contre
    « double, passe » n'est pas une erreur quand ND = 1 aux erreurs près : les
    deux réalisent la même équité (T39, 45 cas sur 70)."""
    if {action, verdict} == {CubeAction.TOO_GOOD.name, CubeAction.DOUBLE_PASS.name}:
        return abs(e_nd - 1.0) > max(1e-9, 1.96 * se_nd)
    if (action in DOUBLES) != (verdict in DOUBLES):
        return True
    return verdict in DOUBLES and action != verdict


def mcnemar(b: int, c: int) -> float:
    """p bilatéral exact, binomiale à 1/2 sur les discordantes."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def phase_verdict(args):
    data = json.loads((OUT / "inputs.json").read_text())
    rows = data["rows"]
    table = deciders(rows, args.heads)
    arbitrated = [json.loads(l) for l in (OUT / "arbitrage.jsonl").open()]
    exact_path = OUT / "arbitrage-exact.json"
    if exact_path.exists():
        arbitrated += json.loads(exact_path.read_text())
    judged = {}
    for row in arbitrated:
        t = truth(row)
        judged[(row["index"], row["owner"])] = (t, row)

    report = {"arbitrated": len(judged),
              "with_verdict": sum(1 for t, _ in judged.values() if t is not None),
              "plies": {}}
    for ply in PLIES:
        errors = {}
        for (name, p), actions in table.items():
            if p != ply:
                continue
            errors[name] = {key for key, (t, _) in judged.items()
                            if t is not None and wrong(actions[key], *t)}
        block = {"errors": {n: len(e) for n, e in errors.items()}, "vs_classical": {}}
        base = errors["classique"]
        for name, errs in errors.items():
            if name == "classique":
                continue
            b, c = len(base - errs), len(errs - base)
            block["vs_classical"][name] = {"classical_only": b, "head_only": c,
                                           "p_mcnemar": mcnemar(b, c)}
        # Les deux défauts nommés de la voie classique.
        cls = table[("classique", ply)]
        over = under = 0
        for key, (t, row) in judged.items():
            if t is None or not wrong(cls[key], *t):
                continue
            if row.get("contact") and cls[key] in DOUBLES and t[0] not in DOUBLES:
                over += 1
            if not row.get("contact") and row["arbiter"] != "exact" \
                    and cls[key] not in DOUBLES and t[0] in DOUBLES:
                under += 1
        block["classical_defects"] = {"contact_over_double": over,
                                      "race_out_of_domain_under_double": under}
        report["plies"][f"ply{ply}"] = block
    target = OUT / "verdict.json"
    target.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps(report, indent=1, ensure_ascii=False))


def main() -> int:
    global OUT
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("phase", choices=("inputs", "arbitrate", "verdict"))
    parser.add_argument("--contact", type=int, default=2000)
    parser.add_argument("--bearoff", type=int, default=1000)
    parser.add_argument("--heads", nargs="*", default=[])
    parser.add_argument("--trials", type=int, default=1296)
    parser.add_argument("--our-trials", type=int, default=3888)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    OUT = Path(args.out)
    OUT.mkdir(parents=True, exist_ok=True)
    {"inputs": phase_inputs, "arbitrate": phase_arbitrate, "verdict": phase_verdict}[args.phase](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
