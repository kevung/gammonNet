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

---

## Les résultats — mesure, le 2026-12-05

**Ce qui est mesuré.** Toutes les paires jouables du domaine (≤ 6 pions par camp dans le jan,
924 camps, 851 929 paires par état), sans échantillonnage : il n'y a pas d'intervalle de
confiance à donner, la seule variance est celle de l'entraînement, traitée par une seconde
graine. Juge : la DP exacte (`race_cube_exact.py`), contrôlée en money contre la table
bilatérale de gnubg (écart max 1,19·10⁻⁴ sur 20 000 paires). Verdict :
`tools/race_cube_head_verdict.py`, qui applique le critère ci-dessus et rien d'autre. Rapports
bruts : `i42-tete-v1.json` … `i42-tete-v5b.json`.

### Le chemin, une chose changée à la fois

| Réseau | Ce qui change | Goulot | Tête | Échecs au critère | Pire cas money | Pire cas, scores retenus |
|---|---|---|---|---|---|---|
| v1 | la recette écrite | 32 | 64-64 | 6 | 0,081 | 0,0128 |
| v2 | étage de décision ×4 (48 000 pas) | 32 | 64-64 | 6 | 0,074 | 0,0128 |
| v3 | **queue** : fouille des décisions mal tranchées (3 tours) | 32 | 64-64 | 4 | 0,066 | 0,0133 |
| v4 | **capacité** : tête doublée | 32 | 128-128 | 1 | 0,056 | 0,0090 |
| v5 | **capacité** : goulot doublé | 64 | 128-128 | **0** | 0,049 | 0,0099 |
| v5b | v5, autre graine (20261206) | 64 | 128-128 | **0** | 0,030 | 0,0085 |

Lecture par la règle de diagnostic. Dès v1, les moyennes passaient partout, sur les scores
retenus comme sur les autres. Le contexte généralise donc : la ligne 1 de la règle ne s'est
jamais appliquée. Seul le pire cas échouait. C'est **la queue**, et sa recette (étage de
décision) était déjà en place. L'allonger (v2) n'a rien rendu. La fouille (v3) a réduit le
nombre d'erreurs au-dessus du seuil sans faire passer le pire cas.

L'examen des pires cas de v3 a tranché. Ce n'étaient pas des marges mal tranchées mais des
**valeurs fausses** : environ 0,04 par unité en money, sur des positions gaspilleuses (trois
pions sur l'as contre une course de 10 pips). Une charnière ne corrige pas une valeur que le
réseau ne sait pas représenter. Le levier suivant, la **capacité**, a fait passer le critère :
la tête doublée d'abord, puis le goulot.

### Le réseau retenu : v5, la graine par défaut

On retient la graine fixée avant la mesure, pas la meilleure des deux : choisir v5b après avoir
lu ses résultats sur les scores retenus serait sélectionner sur l'ensemble de test. v5b est
citée pour la variance, et elle passe avec plus de marge.

Les colonnes « J → T » donnent la perte moyenne de Janowski (aux `x` de T34) puis celle de la
tête, en MWC (en équité par unité en money).

| Score | État | [rôle] | Doubleur, contesté J → T | ÷ | Preneur J → T | ÷ | Pire cas T |
|---|---|---|---|---|---|---|---|
| money | centré | entraîné | 0,006032 → 0,000011 | 539 | 0,002399 → 0,000003 | 707 | 0,0494 |
| money | possédé | entraîné | 0,001708 → 0,000015 | 111 | 0,002507 → 0,000004 | 707 | 0,0494 |
| 3:5 | 3a/5a v1 centré | **retenu** | 0,001032 → 0,000014 | 75 | 0,000721 → 0,000016 | 46 | 0,0071 |
| 3:5 | 3a/5a v2 possédé | **retenu** | 0,001080 → 0,000006 | 181 | 0,000340 → 0,000001 | 275 | 0,0099 |
| 3:5 | 5a/3a v1 centré | **retenu** | 0,000645 → 0,000010 | 67 | 0,000156 → 0,000001 | 186 | 0,0061 |
| 3:5 | 5a/3a v2 possédé | **retenu** | 0,000171 → 0,000003 | 62 | 0 → 0 | — | 0,0047 |
| 4:6 | 4a/6a v1 centré | **retenu** | 0,000831 → 0,000004 | 231 | 0,000399 → 0,000001 | 586 | 0,0051 |
| 4:6 | 4a/6a v2 possédé | **retenu** | 0,002499 → 0,000004 | 564 | 0,000761 → 0,000002 | 431 | 0,0063 |
| 4:6 | 6a/4a v1 centré | **retenu** | 0,000640 → 0,000008 | 85 | 0,000190 → 0,000002 | 83 | 0,0076 |
| 4:6 | 6a/4a v2 possédé | **retenu** | 0,000122 → 0,000003 | 42 | 0 → 0,000001 | — | 0,0040 |
| 5:5 | v1 centré | entraîné | 0,000645 → 0,000001 | 521 | 0,000282 → 0,000000 | 733 | 0,0027 |

**Le critère est atteint** sur tous les états où il s'applique, et par les deux graines.

**Coût, compté.**
- Tronc : 73 728 MACs, une passe par position.
- Tête : 25 984 MACs par état du videau. Une décision en lit deux, l'état courant et l'état
  doublé.
- Paramètres : 115 201, plaquette de codes comprise.
- Entraînement : 5,6 minutes sur un GPU.
- Empreinte SHA-256 de v5 : `bdaf21ef8977bd7c…` ; de v5b : `363a1eb3871fd107…`. La provenance
  est dans `models/race_cube_head_i42_v5.provenance.json`. Le binaire ne se versionne pas
  (`.gitignore`), comme les autres poids entraînés hors `prune_32`.

### Ce que la mesure ne dit pas

- **Videau mort.** Aux états où doubler ne change plus rien (3a/5a et 4a/6a au videau 4),
  Janowski ne perd rien, par construction. La tête perd en moyenne 2·10⁻⁵, au pire 0,0008. Le
  critère ne s'y applique pas (rien à diviser), mais c'est une perte que l'ancien modèle n'avait
  pas. Elle se supprime à l'exécution, sans réseau : le contexte dit si le videau est mort.
- **Le domaine.** Au plus 6 pions par camp, tous dans le jan, sans gammon, scores jusqu'à
  7 points. Rien ne se transpose à une course à 15 pions ni au contact. C'est l'ancre exacte de
  T82, pas un videau de course général.
- **La table d'équité.** Les cibles sont calculées sous Kazaross-XG2. Le contexte rend la tête
  indépendante de la table *par construction*, mais le contrôle sur une autre table reste à
  faire.
- **Un seul juge.** C'est la vérité exacte de ce domaine : aucun tête-à-tête n'a été joué, et
  aucune force de jeu n'est affirmée.

### PureTD en money, tel quel — mesure annexe

Le réseau `cubeful_money_512_512_256` de PureTD (MIT, `third_party/puretd`, versionné et vérifié
par manifeste) a été interrogé sur le même domaine, à `is_cube_action = 0`. Cette sémantique a
été mesurée avant emploi : à 0, la sortie suit la valeur sans doubler au tour courant ; à 1,
elle suit plutôt la valeur avec l'option. Les décisions sont lues par la même règle §4. Rapport
brut : `i42-tete-v2.json`, colonne `puretd`.

| État (money) | Doubleur, moyenne : Janowski / PureTD | Pire cas | Preneur, moyenne | Pire cas preneur |
|---|---|---|---|---|
| centré | 0,00603 / **0,01816** | 0,378 / 0,444 | 0,00240 / 0,00169 | 0,146 / 0,681 |
| possédé | 0,00171 / 0,00243 | 0,352 / 0,608 | 0,00251 / 0,00175 | 0,146 / 0,588 |

Sur ce domaine, **le videau appris de PureTD fait moins bien que Janowski** pour le doubleur :
trois fois plus de perte au videau centré. Il fait un peu mieux pour le preneur en moyenne,
avec des pires cas bien plus lourds. Il est deux ordres de grandeur derrière la tête distillée.
Pourquoi, ce n'est pas mesuré. **Hypothèse** : un réseau cubeful appris par TD sur des parties
complètes voit rarement ces fins de course. Ce chiffre ne dit rien de son videau en contact. Il dit seulement qu'en fin de course,
sa reprise ne remplacerait pas une ancre exacte.

---

## Le branchement, exploratoire — 2026-12-05

**Ce qui est branché.** `python/gammonnet/race_cube_player.py` définit `RaceHeadCubePlayer`,
une extension de `GammonNetCubePlayer` qui ne le modifie pas. Dans le domaine de la tête, les
deux questions de videau passent par elle. Ce domaine réunit quatre conditions :
- c'est un match ;
- chaque camp a au plus 6 pions, tous dans son jan ;
- les deux joueurs sont à au plus 7 points ;
- l'état du videau a été parcouru par la DP.

Partout ailleurs, le moteur d'avant répond, inchangé. En money, la table bilatérale exacte du
moteur garde la main, puisqu'elle est exacte là où la tête ne l'est pas.

**Ce qui n'est pas touché** : le joueur de production, le C, l'artefact WebAssembly et le
service. Aucun module de production n'importe le joueur exploratoire, et
`tests/test_race_cube_player.py` le vérifie. Le même fichier vérifie trois autres choses :
- dans son domaine, le joueur rend exactement les décisions que la colonne « tête » du banc a
  jugées, quelle que soit la couleur au trait ;
- hors de son domaine, il rend celles du moteur ;
- une tête dont l'empreinte diffère de sa provenance est refusée.

**Exposition, mesurée.** 1 000 paires dupliquées de matchs en 5 points, la tête contre le
moteur, joueurs de pions 0-ply :
- la tête a répondu à **415 des 61 350 questions de videau, soit 0,68 %**, ou 0,21 décision
  par match ;
- l'écart de score cumulé est de −4 matchs sur 1 000 paires, ce qui est du bruit et ne se lit
  pas.

**Ce qu'un tête-à-tête pourrait montrer — hypothèse, non mesurée.**
1. Sur le domaine, la tête retire de l'ordre de 10⁻³ MWC par décision contestée. Ce chiffre
   vient de la mesure exhaustive ci-dessus ; la distribution des positions réellement
   rencontrées n'est pas uniforme.
2. Avec 0,21 décision par match, le gain attendu serait de l'ordre de 10⁻⁴ MWC par match.
3. Pour le sortir du bruit d'un tête-à-tête apparié, il faudrait de l'ordre de 10⁷ paires.

**Un tête-à-tête n'est donc pas l'instrument de cette tête.** Son juge reste la table exacte,
qui a rendu son verdict. Le tête-à-tête deviendra le bon instrument quand une tête couvrira la
course entière, puis le contact (T81–T82) : c'est là que se jouent les décisions de videau.
