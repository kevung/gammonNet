"""T81 — la tête de videau à tronc gelé, B0 et B : passe avant, décision, format.

**Objet de mesure, pas le moteur.** Aucun module de production ne l'importe
(`tests/test_t81_head.py` le vérifie) : ni `cubeful`, ni le C, ni l'artefact
WebAssembly. Protocole : `docs/mesures/2026-12-05-T81-tete-videau.md`.

La tête lit les cinq probabilités du tronc gelé, au ply où on la consulte, et
pour B leur volatilité sur les 21 jets. Elle rend trois valeurs money par
unité de videau, le joueur au trait **ne doublant pas à ce tour** :
`ND_centré`, `ND_possédé`, `E_adverse`. La décision se lit par la règle §4 :
`DT = 2 × E_adverse`, `DP = 1`.

Jacoby est dans les étiquettes : ces valeurs sont celles d'une partie money
**avec** la règle de Jacoby. Une tête n'a pas de réglage Jacoby à l'exécution.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .cube import CubeAction, CubeOwner, verdict

OUTPUTS = ("nd_centred", "nd_owned", "e_opponent")
VARIANTS = {"B0": 5, "B": 6}


def features(probs, volatility: float | None, variant: str) -> np.ndarray:
    """Les entrées d'une tête : les cinq probabilités, plus la volatilité pour B."""
    x = list(probs)
    if variant == "B":
        if volatility is None:
            raise ValueError("B lit la volatilité : la consulter au 1-ply ou plus")
        x.append(volatility)
    elif variant != "B0":
        raise ValueError(f"variante inconnue : {variant}")
    return np.asarray(x, dtype=np.float32)


@dataclass
class CubeHead:
    variant: str
    layers: list            # [(W (in, out), b)], ReLU entre, sortie linéaire

    @property
    def macs(self) -> int:
        return int(sum(w.size for w, _ in self.layers))

    def values(self, x: np.ndarray) -> np.ndarray:
        """`(N, 3)` : ND centré, ND possédé, E adverse."""
        h = np.atleast_2d(np.asarray(x, dtype=np.float32))
        if h.shape[1] != VARIANTS[self.variant]:
            raise ValueError(f"{self.variant} lit {VARIANTS[self.variant]} entrées, "
                             f"pas {h.shape[1]} — refusé")
        for i, (w, b) in enumerate(self.layers):
            h = h @ w + b
            if i + 1 < len(self.layers):
                h = np.maximum(h, 0.0)
        return h

    def decide(self, x, owner: CubeOwner) -> tuple[CubeAction, float, float]:
        """`(action, ND, DT)` pour l'état `owner` (centré ou possédé)."""
        nd_c, nd_o, e_opp = (float(v) for v in self.values(x)[0])
        if owner == CubeOwner.CENTRED:
            nd = nd_c
        elif owner == CubeOwner.OWNED:
            nd = nd_o
        else:
            raise ValueError("l'adversaire possède le videau : pas de décision")
        dt = 2.0 * e_opp
        return verdict(nd, dt, 1.0), nd, dt

    # ── Le format : un .npz et sa provenance à côté ────────────────────

    def save(self, path: str | Path, provenance: dict) -> None:
        arrays = {"variant": np.array(self.variant)}
        for i, (w, b) in enumerate(self.layers):
            arrays[f"w{i}"], arrays[f"b{i}"] = w, b
        np.savez(path, **arrays)
        Path(str(path) + ".provenance.json").write_text(
            json.dumps(provenance, indent=1, ensure_ascii=False))

    @classmethod
    def load(cls, path: str | Path) -> "CubeHead":
        data = np.load(path)
        n = sum(1 for k in data.files if k.startswith("w"))
        return cls(str(data["variant"]),
                   [(data[f"w{i}"].astype(np.float32), data[f"b{i}"].astype(np.float32))
                    for i in range(n)])
