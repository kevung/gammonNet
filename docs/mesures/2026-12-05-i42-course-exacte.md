# Issue #42, marches 1 et 2 — le videau exact de fin de course, au score

**Date** : 2026-12-05 · **Machine** : bureau (16 cœurs) · **Branche** : `mesure/i42-course-exacte`
**Commande** :

```bash
python bench/race_cube_exact.py --chequers 6 \
    --scores money,3:5,2:2,2:4,5:5,7:7,1:3 --workers 13 \
    --out docs/mesures/i42-course-exacte-6.json
```

Durée : 549 s en tout. Les données brutes sont dans [`i42-course-exacte-6.json`](i42-course-exacte-6.json).

> **Ce que mesure cette fiche** : le **modèle de videau** du moteur (Janowski, `x` de T34 :
> centré 0,688, possédé 0,566, adverse 0,687), alimenté par la distribution **exacte**. Le
> réseau n'intervient pas. Le domaine couvre les bearoffs « tout dans le jan » d'au plus
> 6 pions par camp, soit 36 pips au plus : quelques jets avant la fin. **Ce n'est pas la course
> à 15 pions**, et rien ici ne s'y extrapole.

## 1. L'instrument : une vérité au score, sans variance

`python/gammonnet/race_cube_exact.py` est une programmation dynamique sur les 851 929 paires
jouables. Elle ne contient ni Janowski, ni `x`, ni hypothèse de jeu de pions :

- les coups sont choisis au mieux pour l'état du videau du nœud ;
- à chaque nœud avant le jet, le joueur au trait compare ne pas doubler, doubler-pris et
  doubler-passé, et l'adversaire répond au mieux ;
- les terminaux viennent de `gn_met_after` (Kazaross-XG2, Crawford compris). C'est la seule
  porte d'entrée du score.

Le domaine est sans gammon : un camp réduit à 6 pions a déjà sorti au moins un pion.

**Contrôle de justesse, mesuré avant toute comparaison.** En money, sur 20 000 paires tirées
(graine 20261205), la DP rend les quatre colonnes de `gnubg_ts6x11.bd`.

| Colonne | Écart maximal | Écart RMS |
|---|---|---|
| cubeless | 1,2·10⁻⁴ | 4,9·10⁻⁵ |
| possédé | 1,2·10⁻⁴ | 3,9·10⁻⁵ |
| centré | 1,2·10⁻⁴ | 3,7·10⁻⁵ |
| adverse | 1,2·10⁻⁴ | 4,6·10⁻⁵ |

L'écart maximal vaut 3,9 pas de quantification de la table (16 bits sur [−1 ; 1]). Le
contrôle confirme la convention des équités stockées : elles valent « sans doubler à ce
tour », comme T39 l'avait établi.

Ancres tenues sans être imposées (`tests/test_race_cube_exact.py`) :
- à 1-away/1-away, la valeur est exactement P(gain) ;
- au Crawford, la valeur est exactement la MWC cubeless ;
- la valeur avec option est au moins celle sans option ;
- l'ordre possédé ≥ centré ≥ adverse tient.

## 2. Le modèle contre la vérité

Les définitions :

- **perte du doubleur** : `max(ND, min(DT, DP))` moins la branche que son verdict choisit ;
- **perte du preneur** : comptée sur les paires où le double exact a lieu (DT ou DP). Le
  preneur juge comme le fait `cubeful.py`, à `x` adverse ;
- **contesté** : le verdict exact ou celui du modèle n'est pas « pas de double ».

Les pertes sont en MWC au score, et en points par unité de videau en money. « Erreurs »
compte les décisions de perte strictement positive. Les colonnes d'accord comptent aussi
des différences d'étiquette sans coût (par exemple DT contre DP quand la prise est
indifférente). **C'est la perte qui juge, pas l'accord.**

| Score | État | Contesté | Erreurs doubleur | Perte moy. | Pire | Erreurs preneur | Perte moy. | Pire |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| money | centré | 490 816 | 48 288 | 0,00603 | 0,378 | 23 064 | 0,00240 | 0,146 |
| money | possédé | 469 673 | 19 670 | 0,00171 | 0,352 | 23 064 | 0,00251 | 0,146 |
| 3a/5a | centré | 478 755 | 55 271 | 0,00103 | 0,047 | 39 920 | 0,00072 | 0,025 |
| 3a/5a | possédé à 2 | 375 989 | 37 241 | 0,00108 | 0,056 | 17 264 | 0,00034 | 0,013 |
| 5a/3a | centré | 464 522 | 89 556 | 0,00065 | 0,036 | 20 761 | 0,00016 | 0,008 |
| 5a/3a | possédé à 2 | 600 115 | 14 964 | 0,00017 | 0,048 | 0 | 0 | 0 |
| 2a/2a | centré | 642 772 | 52 435 | 0,00117 | 0,068 | 0 | 0 | 0 |
| 2a/4a | centré | 402 340 | 49 588 | 0,00218 | 0,078 | 33 377 | 0,00135 | 0,061 |
| 4a/2a | centré | 435 833 | 54 569 | 0,00030 | 0,050 | 0 | 0 | 0 |
| 5a/5a | centré | 474 997 | 57 474 | 0,00065 | 0,030 | 28 961 | 0,00028 | 0,013 |
| 5a/5a | possédé à 2 | 496 327 | 18 462 | 0,00026 | 0,059 | 18 265 | 0,00027 | 0,022 |
| 5a/5a | possédé à 4 | 486 202 | 18 352 | 0,00013 | 0,046 | 0 | 0 | 0 |
| 7a/7a | centré | 490 202 | 66 949 | 0,00035 | 0,024 | 21 763 | 0,00015 | 0,009 |
| 7a/7a | possédé à 2 | 470 085 | 49 127 | 0,00039 | 0,051 | 30 447 | 0,00060 | 0,024 |
| 7a/7a | possédé à 4 | 514 699 | 43 677 | 0,00016 | 0,057 | 0 | 0 | 0 |

Les états où le videau est mort pour tous ne perdent rien, comme attendu : 3a/5a à 4, 2a/4a
possédé à 2, après-Crawford 1a/3a et 3a/1a. Ils sont dans le JSON et ne sont pas répétés ici.

**Accord sur le contesté au score : de 76 à 98 %.** À 3a/5a centré, il vaut 80,1 %.

## 3. Le `x` implicite

Le modèle est linéaire en `x` à état fixé. Pour chaque paire où le double exact a lieu, le
`x*` de la branche « doublé, pris » se calcule donc en forme close :
`x* = (v_exact − v(0)) / (v(1) − v(0))`. Le tableau donne la médiane par compte de pips du
preneur.

| Pips du preneur | 0–4 | 5–9 | 10–14 | 15–19 | 20–24 | 25–29 | 30–34 | 35–39 |
|---|---|---|---|---|---|---|---|---|
| money, centré | 0,00 | 0,08 | 0,16 | 0,22 | 0,23 | 0,23 | 0,25 | 0,34 |
| 3a/5a, centré | 0,08 | 0,13 | 0,22 | 0,28 | 0,26 | 0,25 | 0,26 | 0,26 |
| 5a/5a, centré | 0,19 | 0,14 | 0,25 | 0,30 | 0,28 | 0,31 | 0,32 | 0,36 |
| 7a/7a, centré | 0,36 | 0,25 | 0,35 | 0,38 | 0,37 | 0,41 | 0,43 | — |

Les états proches de la mort du videau ont un `v(1) − v(0)` presque nul. Leur `x*` n'a pas de
sens et le JSON les marque (médiane ≈ 1). Ils ne sont pas lus.

## 4. Lecture

1. **Le `x` du moteur est trois fois trop haut sur ce domaine, en money comme au score.**
   Le `x*` médian se situe entre 0,2 et 0,4, contre 0,69. Il monte avec la longueur de la
   course et vaut zéro au dernier jet, ce qui est la définition d'un videau mort. Un `x`
   unique ne peut pas suivre cette dérive, et c'est la cause des pertes du §2.
2. **Le critère de suite écrit dans l'issue avant la mesure est atteint, sur ses deux
   branches.** L'accord contesté au score est sous 95 % (80,1 % à 3a/5a), et `x*` dérive
   avec les pips.
3. **La money ne retrouve pas les 97,5–98,3 % de T34-arbre, et ce n'est pas une
   contradiction.** T34 tirait uniformément sur le nombre de pions jusqu'à 11. Ce domaine
   s'arrête à 6, c'est-à-dire aux positions de dernier jet où T34 situait déjà ses pires
   désaccords. Les deux chiffres ne portent pas sur la même population.
4. **Les pires pertes sont des positions de dernier jet ou presque.** Par exemple, à 3a/5a,
   deux pions contre deux : le modèle ne double pas, le double-pris exact vaut 4,7 % de MWC
   de plus. C'est la combinatoire discrète des dés, qu'aucun modèle continu ne représente.

## 5. Ce qui en découle — décision du 2026-12-05

La marche « calibrer `x` en course » (T75, étapes 2 et 3) **n'est pas engagée**. Décision du
propriétaire du projet : remplacer le modèle de videau par une tête apprise plutôt que d'en
régler le coefficient. La suite, dans l'ordre :

1. **Une tête de videau de course, distillée de cette table au score.** C'est T80 étendu au
   score : les MWC par état du videau sortent directement, sans `x`. Elle est jugée par ce
   banc, sans variance.
2. **Le videau cubeful de PureTD en money, mesuré tel quel**, sans entraînement, contre le
   nôtre. Le but est de savoir s'il y a un gain avant d'en engager le coût.
3. **La tête de videau sur notre tronc** (T81 puis T82, ADR-0002). Elle est ancrée sur cette
   table en course.

Le `x` actuel reste en service hors de ce domaine tant qu'une tête n'a pas été mesurée
meilleure. On ne le retouche pas : on le remplace sur preuve.

## 6. Limites, dites

- Le domaine s'arrête à 6 pions par camp, soit 36 pips. La course à 15 pions en est hors de
  portée, et aucun chiffre de cette fiche ne s'y transporte.
- Sans gammon : la composante gammon du modèle n'est pas jugée ici.
- La vérité au score est relative à la table d'équité de match active (Kazaross-XG2). Elle
  est exacte **sous** cette table, pas dans l'absolu.
- Les populations sont exhaustives et uniformes sur les paires du domaine, pas pondérées
  par leur fréquence en jeu (voir T79 pour ce que cela change).
