"""La décision de videau EXACTE en fin de course, en money et au score.

Une programmation dynamique sur les paires de bearoffs « tout dans le jan »,
d'au plus `chequers` pions par camp (issue #42, marche 1). Elle rend, pour
chaque paire et chaque état du videau, la valeur exacte du joueur au trait :
en points par unité de videau en money, en chance de gagner le match (MWC) au
score.

## Pourquoi c'est exact, et sous quelle hypothèse

Rien n'y est modélisé. Ni Janowski ni `x` : chaque nœud avant le jet compare
« ne pas doubler », « doubler, pris » et « doubler, passé », et l'adversaire
répond au mieux. Les coups sont choisis **au mieux pour l'état du videau du
nœud**, et non par une table cubeless : le videau ne change pas pendant le
jeu de pions, donc le meilleur coup cubeful se lit sur les successeurs déjà
calculés, sans surcoût. Il n'y a donc **aucune hypothèse de jeu de pions**.

Le domaine est sans gammon : un camp qui n'a plus que `chequers ≤ 14` pions,
tous dans son jan, a déjà sorti au moins un pion. Toute partie se gagne donc
par un point simple multiplié par le videau.

Le score n'entre que par les **terminaux** : gagner `k` points vaut
`MatchState.after(k)`, lu dans la table d'équité de match active
(`gn_met_after`, Crawford compris). Une partie finit toujours par des points
gagnés, donc la DP d'un score ne consulte aucun autre score que par la table.

## L'ordre de calcul

Chaque coup retire des pips au joueur qui le joue. La valeur d'une paire ne
dépend donc que de paires dont la somme des pips est strictement plus petite :
on calcule par somme de pips croissante, toutes les paires d'un même niveau
ensemble (NumPy), et pour tous les états du videau à la fois.

## Les deux valeurs par état

- `roll[s]` : la valeur **sans doubler à ce tour** (le joueur jette les dés) ;
- `value[s]` : la valeur avec l'option de doubler à ce tour, l'adversaire
  prenant ou passant au mieux. C'est elle que voit l'adversaire après le coup.

En money, la table bilatérale de GNU Backgammon stocke la première (convention
« option du tour courant exclue », fixée par la sonde de T39). Le banc le
vérifie plutôt que de le supposer.

Ce module ne nomme et ne connaît aucun appelant : une paire de positions et un
score entrent, des valeurs sortent.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from .met import MatchState
from .rules import BLACK, NUM_POINTS, WHITE, Position

POINTS = 6

#: Les 21 jets distincts et leur poids sur 36.
ROLLS = tuple((d1, d2) for d1 in range(1, 7) for d2 in range(d1, 7))
ROLL_WEIGHTS = np.array([1.0 if d1 == d2 else 2.0 for d1, d2 in ROLLS]) / 36.0

CENTRED, OWNED, OPPONENT = 0, 1, 2


def pips(side: tuple[int, ...]) -> int:
    return sum((i + 1) * n for i, n in enumerate(side))


def white_position(mover: tuple[int, ...], opponent: tuple[int, ...]) -> Position:
    """La paire, blancs au trait. `side[i]` = pions sur le point `i + 1`."""
    points = [0] * NUM_POINTS
    for i, n in enumerate(mover):
        points[i] += n
    for i, n in enumerate(opponent):
        points[NUM_POINTS - 1 - i] -= n
    return Position(points=tuple(points), bar=(0, 0),
                    off=(15 - sum(mover), 15 - sum(opponent)), turn=WHITE)


@dataclass(frozen=True)
class Sides:
    """Toutes les répartitions de 0 à `chequers` pions sur les six points du jan,
    et, pour chacune et chaque jet, les répartitions que le moteur de règles du
    dépôt autorise à atteindre."""

    chequers: int

    @cached_property
    def all(self) -> list[tuple[int, ...]]:
        found = [s for s in itertools.product(range(self.chequers + 1), repeat=POINTS)
                 if sum(s) <= self.chequers]
        # L'ordre ne compte pas pour la DP ; il est fixé pour la reproductibilité.
        return sorted(found, key=lambda s: (pips(s), s))

    @cached_property
    def index(self) -> dict[tuple[int, ...], int]:
        return {s: i for i, s in enumerate(self.all)}

    @cached_property
    def pip(self) -> np.ndarray:
        return np.array([pips(s) for s in self.all], dtype=np.int64)

    @cached_property
    def empty(self) -> int:
        return self.index[(0,) * POINTS]

    @cached_property
    def successors(self) -> np.ndarray:
        """`succ[side, roll, j]`, complété par -1. Les coups viennent de
        `Position.legal_plays` — le générateur du dépôt, pas une réécriture :
        un bearoff mal généré ici fausserait tout en silence."""
        # Un adversaire fixe et hors d'atteinte : un pion sur son point 1.
        far = (1, 0, 0, 0, 0, 0)
        table: list[list[list[int]]] = []
        width = 1
        for side in self.all:
            per_roll = []
            for d1, d2 in ROLLS:
                if sum(side) == 0:
                    per_roll.append([])
                    continue
                reached = set()
                for play in white_position(side, far).legal_plays(d1, d2):
                    result = play.result
                    own = tuple(max(result.points[i], 0) for i in range(POINTS))
                    if any(result.points[i] > 0 for i in range(POINTS, NUM_POINTS)):
                        raise AssertionError("un pion a quitté le jan en reculant")
                    reached.add(self.index[own])
                if not reached:
                    # Aucun coup légal : impossible en bearoff pur, tout dé joue.
                    raise AssertionError(f"aucun coup pour {side} avec {d1}-{d2}")
                per_roll.append(sorted(reached))
                width = max(width, len(reached))
            table.append(per_roll)
        out = np.full((len(self.all), len(ROLLS), width), -1, dtype=np.int64)
        for s, per_roll in enumerate(table):
            for r, reached in enumerate(per_roll):
                out[s, r, :len(reached)] = reached
        return out


# ── Les états du videau ─────────────────────────────────────────────

@dataclass(frozen=True)
class CubeState:
    """Du point de vue du joueur au trait. En money, `away_*` valent 0 et
    `cube` vaut 1 : les valeurs y sont par unité de videau."""

    away_on_roll: int
    away_opponent: int
    cube: int
    owner: int
    crawford: bool = False

    @property
    def money(self) -> bool:
        return self.away_on_roll == 0

    def mirrored(self) -> "CubeState":
        owner = {CENTRED: CENTRED, OWNED: OPPONENT, OPPONENT: OWNED}[self.owner]
        return CubeState(self.away_opponent, self.away_on_roll, self.cube, owner,
                         self.crawford)

    @property
    def can_double(self) -> bool:
        if self.owner == OPPONENT or self.crawford:
            return False
        if self.money:
            return True
        # Au-delà, tout gain et toute perte décident du match : redoubler ne
        # change plus rien, et la chaîne des états reste finie.
        return self.cube < max(self.away_on_roll, self.away_opponent)

    def doubled(self) -> "CubeState":
        """Après « doubler, pris » : l'adversaire possède le videau doublé.
        En money, l'état reste par unité : c'est le facteur 2 qui porte l'enjeu."""
        cube = self.cube if self.money else 2 * self.cube
        return CubeState(self.away_on_roll, self.away_opponent, cube, OPPONENT,
                         self.crawford)

    def match(self) -> MatchState:
        return MatchState(self.away_on_roll, self.away_opponent, self.cube,
                          self.crawford)

    def win(self) -> float:
        """La valeur d'un gain simple du joueur au trait, à l'enjeu courant —
        aussi celle d'un double passé."""
        return 1.0 if self.money else self.match().after(self.cube, True)

    def flip(self, value):
        """La valeur vue par l'autre camp : `−v` en money, `1 − v` au score."""
        return -value if self.money else 1.0 - value


def money_states() -> list[CubeState]:
    return [CubeState(0, 0, 1, owner) for owner in (CENTRED, OWNED, OPPONENT)]


def match_states(away_a: int, away_b: int, crawford: bool = False) -> list[CubeState]:
    """Les états atteignables depuis le videau centré, les deux camps au trait."""
    if crawford and min(away_a, away_b) != 1:
        raise ValueError("Crawford suppose un joueur à 1-away")
    start = CubeState(away_a, away_b, 1, CENTRED, crawford)
    seen = {start}
    todo = [start]
    while todo:
        state = todo.pop()
        nexts = [state.mirrored()]
        if state.can_double:
            nexts.append(state.doubled())
        for nxt in nexts:
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return sorted(seen, key=lambda s: (s.away_on_roll, s.cube, s.owner))


# ── La programmation dynamique ──────────────────────────────────────

@dataclass
class ExactRace:
    """Les tables exactes d'un domaine et d'un score. Indexées
    `[état][camp au trait, camp adverse]`."""

    sides: Sides
    states: list[CubeState]
    roll: dict[CubeState, np.ndarray]
    value: dict[CubeState, np.ndarray]
    #: P(gain) cubeless au jeu qui la maximise — l'entrée exacte du modèle.
    win: np.ndarray

    def pair(self, mover: tuple[int, ...], opponent: tuple[int, ...]) -> tuple[int, int]:
        return self.sides.index[mover], self.sides.index[opponent]


def _levels(sides: Sides):
    pip = sides.pip
    total = pip[:, None] + pip[None, :]
    nonempty = (pip > 0)
    valid = nonempty[:, None] & nonempty[None, :]
    for level in range(1, int(total.max()) + 1):
        xs, ys = np.nonzero((total == level) & valid)
        if len(xs):
            yield xs, ys


def solve(sides: Sides, states: list[CubeState]) -> ExactRace:
    n = len(sides.all)
    succ = sides.successors
    is_pad = succ < 0
    is_end = succ == sides.empty
    safe = np.where(is_pad, 0, succ)
    weights = ROLL_WEIGHTS[None, :]

    roll = {s: np.full((n, n), np.nan) for s in states}
    value = {s: np.full((n, n), np.nan) for s in states}
    win = np.full((n, n), np.nan)
    win_value = {s: s.win() for s in states}
    for s in states:
        if s.mirrored() not in value:
            raise ValueError(f"état {s} sans son miroir : liste d'états incomplète")
        if s.can_double and s.doubled() not in roll:
            raise ValueError(f"état {s} sans son état doublé")

    for xs, ys in _levels(sides):
        child = safe[xs]                         # (m, rolls, width)
        opp = ys[:, None, None]

        # Cubeless : le joueur maximise sa probabilité de gain.
        w = np.where(is_end[xs], 1.0, 1.0 - win[opp, child])
        w = np.where(is_pad[xs], -np.inf, w)
        win[xs, ys] = (w.max(axis=2) * weights).sum(axis=1)

        for s in states:
            mirror = s.mirrored()
            after = s.flip(value[mirror][opp, child])
            v = np.where(is_end[xs], win_value[s], after)
            v = np.where(is_pad[xs], -np.inf, v)
            roll[s][xs, ys] = (v.max(axis=2) * weights).sum(axis=1)

        for s in states:
            nd = roll[s][xs, ys]
            if not s.can_double:
                value[s][xs, ys] = nd
                continue
            dt = roll[s.doubled()][xs, ys]
            if s.money:
                dt = 2.0 * dt
            dp = win_value[s]
            value[s][xs, ys] = np.maximum(nd, np.minimum(dt, dp))

    return ExactRace(sides=sides, states=states, roll=roll, value=value, win=win)
