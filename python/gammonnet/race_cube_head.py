"""La tête de videau de course au score — contexte, passe avant, format.

Issue #42. Elle remplace, dans le domaine des bearoffs « tout dans le jan »,
le modèle de Janowski par une fonction apprise de la table exacte
(`race_cube_exact`). La conception est écrite et justifiée dans
`docs/mesures/2026-12-05-i42-tete-course-score.md` ; en bref :

- un **tronc aveugle au score** (ADR-0002) : code appris par disposition et
  caractéristiques de chaque camp (`bearoff_net.side_features`), jusqu'à un
  goulot ;
- une **tête** qui lit le goulot et le **contexte** du videau, et rend la
  valeur « sans doubler à ce tour », normalisée.

## La normalisation, et pourquoi la table d'équité n'entre pas dans les poids

À l'enjeu courant `c`, vu du joueur au trait, soient `lo` et `hi` les MWC
d'une perte et d'un gain simples de `c` points. L'application affine
`v ↦ 2 (v − lo) / (hi − lo) − 1` envoie la money (par unité de videau) et
tous les scores sur une même échelle, et elle commute avec le jeu : une
programmation dynamique n'emploie que des espérances, des max et des min, que
l'affine positive respecte, et le changement de camp `v ↦ 1 − v` y devient
`y ↦ −y`. La valeur normalisée ne dépend donc du score que par les gains et
pertes **normalisés** aux enjeux supérieurs : c'est le contexte.

Ce contexte se calcule à l'exécution depuis la table active
(`MatchState.after`). Les poids ne contiennent aucune valeur de table : en
changer ne demande pas de réentraîner. En money le contexte vaut exactement
±2, ±4, ±8.

Hors du domaine (plus de `CHEQUERS` pions, un pion hors du jan, un gammon
possible), la tête **refuse** : elle n'a jamais vu ces positions.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from .race_cube_exact import CENTRED, OPPONENT, OWNED, CubeState

#: Les enjeux supérieurs dont le contexte porte les gains et pertes, en
#: multiples de l'enjeu courant.
STAKES = (2, 4, 8)
CONTEXT = 2 * len(STAKES) + 3 + 1

MAGIC = b"GNRCHD01"


def anchors(state: CubeState) -> tuple[float, float]:
    """`(lo, hi)` : perdre et gagner `c` points, en MWC ; ±1 en money."""
    if state.money:
        return -1.0, 1.0
    match = state.match()
    return match.after(state.cube, False), match.after(state.cube, True)


def normalise(state: CubeState, value):
    lo, hi = anchors(state)
    return 2.0 * (value - lo) / (hi - lo) - 1.0


def denormalise(state: CubeState, y):
    lo, hi = anchors(state)
    return lo + (y + 1.0) * (hi - lo) / 2.0


def doubled_link(state: CubeState) -> tuple[float, float]:
    """`(α, β)` tels que, dans l'échelle de `state`, la branche « doublé, pris »
    vaille `α · y_d + β`, `y_d` étant la valeur normalisée de l'état doublé.
    En money, `(2, 0)` : l'enjeu double et l'échelle est par unité."""
    if state.money:
        return 2.0, 0.0
    lo_d, hi_d = anchors(state.doubled())
    lo_s, hi_s = anchors(state)
    alpha = (hi_d - lo_d) / (hi_s - lo_s)
    return alpha, 2.0 * (lo_d - lo_s) / (hi_s - lo_s) + alpha - 1.0


def context(state: CubeState) -> np.ndarray:
    """Les `CONTEXT` nombres par lesquels le score et le videau entrent."""
    out = np.zeros(CONTEXT, dtype=np.float32)
    for i, k in enumerate(STAKES):
        if state.money:
            win, lose = float(k), -float(k)
        else:
            match = state.match()
            win = normalise(state, match.after(k * state.cube, True))
            lose = normalise(state, match.after(k * state.cube, False))
        out[2 * i] = win
        out[2 * i + 1] = lose
    base = 2 * len(STAKES)
    out[base + {CENTRED: 0, OWNED: 1, OPPONENT: 2}[state.owner]] = 1.0
    out[base + 3] = 1.0 if state.crawford else 0.0
    return out


class RaceCubeHead:
    """La passe avant, en NumPy. `trunk` et `head` sont des listes de couches
    `(W, b)` avec `W` de forme `(entrées, sorties)` ; ReLU entre les couches,
    y compris en sortie du tronc (le goulot), sortie de la tête linéaire."""

    def __init__(self, embedding: np.ndarray, trunk, head):
        self.embedding = np.asarray(embedding, dtype=np.float32)
        self.trunk = [(np.asarray(w, np.float32), np.asarray(b, np.float32)) for w, b in trunk]
        self.head = [(np.asarray(w, np.float32), np.asarray(b, np.float32)) for w, b in head]

    @property
    def macs(self) -> dict:
        return {"trunk": int(sum(w.size for w, _ in self.trunk)),
                "head": int(sum(w.size for w, _ in self.head))}

    @property
    def parameters(self) -> int:
        return int(self.embedding.size + sum(w.size + b.size for w, b in self.trunk + self.head))

    def bottleneck(self, side_inputs_mine: np.ndarray, side_inputs_theirs: np.ndarray) -> np.ndarray:
        """`side_inputs_*` : caractéristiques ⊕ code de chaque camp, `(N, w)`."""
        x = np.concatenate([side_inputs_mine, side_inputs_theirs], axis=1)
        for w, b in self.trunk:
            x = np.maximum(x @ w + b, 0.0)
        return x

    def value(self, bottleneck: np.ndarray, ctx: np.ndarray) -> np.ndarray:
        """Valeur normalisée, `(N,)`. `ctx` : `(CONTEXT,)` ou `(N, CONTEXT)`."""
        ctx = np.broadcast_to(np.asarray(ctx, np.float32),
                              (bottleneck.shape[0], CONTEXT))
        x = np.concatenate([bottleneck, ctx], axis=1)
        for i, (w, b) in enumerate(self.head):
            x = x @ w + b
            if i + 1 < len(self.head):
                x = np.maximum(x, 0.0)
        return x[:, 0]

    # ── Le format ────────────────────────────────────────────────────

    def save(self, path: str | Path) -> None:
        with open(path, "wb") as f:
            f.write(MAGIC)
            f.write(struct.pack("<4i", CONTEXT, *self.embedding.shape,
                                len(self.trunk)))
            f.write(struct.pack("<i", len(self.head)))
            for w, _ in self.trunk + self.head:
                f.write(struct.pack("<2i", *w.shape))
            f.write(self.embedding.astype("<f4").tobytes())
            for w, b in self.trunk + self.head:
                f.write(w.astype("<f4").tobytes())
                f.write(b.astype("<f4").tobytes())

    @classmethod
    def load(cls, path: str | Path) -> "RaceCubeHead":
        data = Path(path).read_bytes()
        if data[:8] != MAGIC:
            raise ValueError(f"{path} n'est pas une tête de videau de course")
        context_size, rows, width, n_trunk = struct.unpack_from("<4i", data, 8)
        if context_size != CONTEXT:
            raise ValueError(f"contexte de {context_size} entrées, ce build en lit {CONTEXT}")
        (n_head,) = struct.unpack_from("<i", data, 24)
        offset = 28
        shapes = []
        for _ in range(n_trunk + n_head):
            shapes.append(struct.unpack_from("<2i", data, offset))
            offset += 8

        def take(count):
            nonlocal offset
            out = np.frombuffer(data, dtype="<f4", count=count, offset=offset)
            offset += 4 * count
            return out

        embedding = take(rows * width).reshape(rows, width)
        layers = []
        for n_in, n_out in shapes:
            w = take(n_in * n_out).reshape(n_in, n_out)
            b = take(n_out)
            layers.append((w, b))
        if offset != len(data):
            raise ValueError(f"{path} : {len(data) - offset} octets en trop")
        return cls(embedding, layers[:n_trunk], layers[n_trunk:])
