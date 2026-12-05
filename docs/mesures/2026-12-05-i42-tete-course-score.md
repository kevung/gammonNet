# Issue #42, étape suivante — la tête de videau de course, distillée au score

**Statut** : critère écrit **avant** la mesure, le 2026-12-05. Les résultats s'ajoutent en
dessous ; ce paragraphe ne change pas.

## Ce qu'on cherche

Le modèle de Janowski, à `x` fixe, perd en fin de course 0,0002 à 0,002 de MWC par décision
contestée au score. Son `x` implicite vaut 0,2 à 0,4, contre 0,69
(`2026-12-05-i42-course-exacte.md`). On le **remplace**, au lieu d'en régler le coefficient, par
une tête apprise qui rend directement la valeur de chaque état du videau. C'est la preuve
d'existence de T80 transportée au score.

## L'architecture, fixée avant l'entraînement

- **Tronc aveugle au score** (ADR-0002). Le gabarit est celui de T80 : code appris par
  disposition (16) et caractéristiques de chaque camp, puis 256 → 128 → un goulot de 32.
- **Tête** : `(goulot ⊕ contexte) → 64 → 64 → 1`.
- **Contexte**, vu du joueur au trait, à l'enjeu courant `c` :
  - les MWC d'un gain et d'une perte simples aux enjeux `2c`, `4c` et `8c`, normalisées par
    l'application affine qui envoie la perte et le gain à `c` sur −1 et +1 ;
  - la possession (trois états) et le drapeau Crawford.

  En money ces valeurs valent exactement ±2, ±4, ±8 : la money est un point de l'espace des
  contextes, pas un cas à part.
- **Sortie** : la valeur « sans doubler à ce tour », normalisée de la même façon. La décision
  se lit comme T80 la lit : `ND` est la sortie à l'état courant, `DT` la sortie à l'état doublé
  ramenée en MWC, et `DP` le gain simple à `c`, connu exactement.
- **La table d'équité de match n'entre pas dans les poids.** Elle n'entre que dans le contexte,
  calculé à l'exécution depuis la table active : changer de table ne demande pas de
  réentraînement. Les cibles, elles, sont calculées sous Kazaross-XG2 ; c'est dit, et le
  contrôle « autre table » reste à faire.

## Les données

La table exacte de `race_cube_exact.py`, sur les bearoffs d'au plus 6 pions par camp, est
calculée pour :
- la money ;
- tous les scores non Crawford `{a, b}` avec 1 ≤ a ≤ b ≤ 7, chaque DP couvrant les deux
  camps au trait ;
- les parties de Crawford `{1, b}`, b = 2…7.

Les scores **retenus**, jamais vus à l'entraînement, sont **{3, 5}** (le score de l'issue) et
**{4, 6}**.

## Le critère de succès

Il est mesuré par `bench/race_cube_exact.py`, colonne « tête ». Sur chaque état de décision des
scores retenus où Janowski perd quelque chose :

1. la **perte moyenne du doubleur** est **divisée par au moins 10** par rapport à Janowski aux
   `x` de T34 ;
2. la **perte moyenne du preneur** est **divisée par au moins 10** ;
3. le **pire cas**, doubleur et preneur, passe **sous 0,01 de MWC**.

En money, sur le même domaine : la perte moyenne est divisée par au moins 10 dans les deux
états de possession, et le pire cas passe sous 0,05, le seuil de T80.

Le coût est **compté**, en MACs et en paramètres, tronc et tête séparés.

## La règle de diagnostic, écrite avant le résultat

C'est celle de T80, et une seule chose change à la fois :

| Symptôme | Cause | Ce qu'on change |
|---|---|---|
| Les scores d'entraînement passent, les scores retenus échouent | **le contexte ne généralise pas** | enrichir le contexte, ou densifier la grille des scores |
| Les moyennes passent, le pire cas reste au-dessus de 0,01 | **la queue** | étage d'affinage par décision (charnière sur la marge, pondérée par le coût) |
| Les deux échouent sur les scores d'entraînement | **capacité** | doubler la tête, puis le goulot |
