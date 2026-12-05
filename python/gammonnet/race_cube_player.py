"""Le joueur exploratoire de l'issue #42 : la tête de videau de course au score.

**Ce module n'est pas le moteur.** Il ne modifie ni `cubeful.GammonNetCubePlayer`,
ni le C, ni l'artefact WebAssembly : aucun module de production ne l'importe,
et `tests/test_race_cube_player.py` le vérifie. Un appel qui ne le nomme pas
obtient exactement le moteur d'avant.

`RaceHeadCubePlayer` est un `GammonNetCubePlayer` dont les deux questions de
videau passent par la tête distillée **dans son domaine seulement**, c'est-à-dire
quand toutes les conditions suivantes sont réunies :

- c'est un match (en money, la table bilatérale exacte du moteur répond déjà, et
  elle est exacte là où la tête ne l'est pas) ;
- chaque camp a au plus `CHEQUERS` pions, tous dans son jan, aucun à la barre,
  ce qui exclut tout gammon ;
- les deux joueurs sont à au plus `max_away` points, et l'état du videau est
  l'un de ceux que la DP d'entraînement a parcourus.

Hors de ce domaine, la décision est rendue par le moteur d'avant, inchangé :
le domaine se teste, il ne s'approxime pas.

Les pions restent ceux du moteur. Seules les deux questions de videau changent.

La tête n'est pas versionnée (`.gitignore` : les poids entraînés ne le sont pas).
Elle est **refusée** si son empreinte n'est pas celle que sa provenance
versionnée annonce : un autre fichier sous le même nom serait un autre réseau,
auquel les mesures ne s'appliquent pas.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import race_cube_exact as rc
from . import race_cube_head as rh
from .cube import CubeOwner, verdict
from .cubeful import _DOUBLES, GammonNetCubePlayer
from .rules import BLACK, NUM_POINTS, WHITE

_ROOT = Path(__file__).resolve().parents[2]

#: Le domaine d'entraînement de la tête (fiche de l'issue #42).
CHEQUERS = 6
HEAD = "build/i42-heads/race_head_v5.bin"
PROVENANCE = "models/race_cube_head_i42_v5.provenance.json"


def mover_sides(position) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
    """`(au trait, adversaire)`, chacun dans sa propre orientation (`side[i]` =
    pions sur le point à `i + 1` pips de la sortie), ou `None` hors domaine."""
    if position.bar[WHITE] or position.bar[BLACK] or position.is_over():
        return None
    white = [0] * rc.POINTS
    black = [0] * rc.POINTS
    for i, n in enumerate(position.points):
        if n > 0:
            if i >= rc.POINTS:
                return None
            white[i] += n
        elif n < 0:
            j = NUM_POINTS - 1 - i
            if j >= rc.POINTS:
                return None
            black[j] -= n
    if sum(white) > CHEQUERS or sum(black) > CHEQUERS:
        return None
    if position.turn == WHITE:
        return tuple(white), tuple(black)
    return tuple(black), tuple(white)


@dataclass
class RaceHeadCubePlayer(GammonNetCubePlayer):
    """`GammonNetCubePlayer`, plus la tête de videau de course dans son domaine."""

    head: str = HEAD
    provenance: str = PROVENANCE
    max_away: int = 7

    #: Combien de décisions la tête a rendues, et combien sont revenues au
    #: moteur d'avant. Un compteur, pas une mesure : il dit seulement si un
    #: tête-à-tête a exercé la tête.
    calls: dict = field(default_factory=lambda: {"head": 0, "engine": 0}, compare=False)

    _head: object = field(default=None, repr=False, compare=False)
    _inputs: object = field(default=None, repr=False, compare=False)
    _sides: object = field(default=None, repr=False, compare=False)
    _states: dict = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self):
        super().__post_init__()
        if not self.name.endswith("-racehead"):
            self.name += "-racehead"

    def __getstate__(self):
        state = super().__getstate__()
        state.update(_head=None, _inputs=None, _sides=None, _states={})
        return state

    # ── La tête ──────────────────────────────────────────────────────

    def _load_head(self):
        if self._head is not None:
            return self._head
        from .bearoff_net import side_features

        path = Path(self.head)
        path = path if path.is_absolute() else _ROOT / path
        meta = Path(self.provenance)
        meta = meta if meta.is_absolute() else _ROOT / meta
        if not path.exists():
            raise FileNotFoundError(f"tête de videau absente : {path}")
        expected = json.loads(meta.read_text())["sha256"]
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"{path} : empreinte {actual[:16]}…, la provenance "
                             f"{meta.name} annonce {expected[:16]}… — refusé")
        net = rh.RaceCubeHead.load(path)
        sides = rc.Sides(CHEQUERS)
        if net.embedding.shape[0] != len(sides.all):
            raise ValueError(f"tête entraînée sur {net.embedding.shape[0]} camps, "
                             f"le domaine en a {len(sides.all)} — refusé")
        self._inputs = np.concatenate(
            [side_features(np.array(sides.all, dtype=np.int16)), net.embedding],
            axis=1).astype(np.float32)
        self._sides = sides
        self._head = net
        return net

    def _state(self, cube, owner, match) -> rc.CubeState | None:
        """L'état du videau vu du joueur au trait, s'il est dans le domaine."""
        if match is None:
            return None
        a, b = match.away_on_roll, match.away_opponent
        if not (1 <= a <= self.max_away and 1 <= b <= self.max_away):
            return None
        state = rc.CubeState(a, b, cube, int(owner), bool(match.crawford))
        key = (min(a, b), max(a, b), state.crawford)
        if key not in self._states:
            self._states[key] = set(rc.match_states(*key))
        return state if state in self._states[key] else None

    def _values(self, position, state):
        """`(ND, DT, DP)` en MWC, vus du joueur au trait, ou `None` hors domaine."""
        sides = mover_sides(position)
        if sides is None:
            return None
        net = self._load_head()
        index = self._sides.index
        z = net.bottleneck(self._inputs[[index[sides[0]]]], self._inputs[[index[sides[1]]]])
        doubled = state.doubled()
        nd = float(rh.denormalise(state, net.value(z, rh.context(state))[0]))
        dt = float(rh.denormalise(doubled, net.value(z, rh.context(doubled))[0]))
        return nd, dt, state.win()

    # ── Le videau ────────────────────────────────────────────────────

    def wants_double(self, position, cube, owner, match=None):
        state = self._state(cube, owner, match)
        values = self._values(position, state) if state is not None else None
        if values is None:
            self.calls["engine"] += 1
            return super().wants_double(position, cube, owner, match)
        self.calls["head"] += 1
        if not state.can_double:
            return False
        return verdict(*values) in _DOUBLES

    def accepts_double(self, position, cube, owner, match=None):
        # `position.turn` est le DOUBLEUR et `match` sa vue, au videau courant
        # (`CubefulPlayer`). On prend si « doublé, pris » vaut moins, pour lui,
        # que la partie concédée.
        state = self._state(cube, owner, match)
        values = self._values(position, state) if state is not None else None
        if values is None:
            self.calls["engine"] += 1
            return super().accepts_double(position, cube, owner, match)
        self.calls["head"] += 1
        _, dt, dp = values
        return dt < dp


__all__ = ["RaceHeadCubePlayer", "mover_sides", "CubeOwner"]
