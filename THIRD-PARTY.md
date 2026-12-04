# Briques tierces

Inventaire des sources utilisées par gammonNet, avec leur licence et **ce qui en est
effectivement utilisé**. Tenu à jour à chaque ajout de dépendance.

> La licence MIT exige que la notice de copyright accompagne *« all copies or substantial
> portions of the Software »*. **Un module WebAssembly servi à un navigateur est une copie
> distribuée** : la notice doit donc vivre aussi dans l'artefact lui-même, pas seulement ici.

## Distribué (embarqué dans les artefacts)

| Brique | Auteur | Licence | Ce qui est utilisé | Source |
|---|---|---|---|---|
| `puretd` | Alex Strehl | MIT (« Copyright (c) 2026 Alex Strehl », relu à `c373141`) | **Les poids** `cubeless_prob5_768_768_256_256_256` (`best_models/experimental/`, commit `c373141`, md5 `9ecbc3ee`), publiés sous le nom `strehl-prob5-768-768-256-256-256`, et `cubeless_prob5_512_512_256_256` (commit `c373141`, md5 `84b2293e`), publiés à côté sous le nom `strehl-prob5-512-512-256-256` — la paternité reste à l'auteur (`BRIEF.md` §8) ; **le moteur de règles** `c_engine/bg_engine.c` et **le moteur d'inférence** `c_inference/nn_eval.c`, compilés dans l'artefact, à l'épingle `7184e2f`. Le fichier `third_party_opponents/gnubg/gnubg_bench/benchpool.patch` de l'amont est sous GPL-3.0-or-later : il n'entre dans rien | [dépôt](https://github.com/alexstrehl/puretd), sources au commit `7184e2f`, poids au commit `c373141` |
| Table d'équité de match Kazaross-XG2 | Neil Kazaross | œuvre de N. Kazaross, avec attribution | La table, compilée dans l'artefact (`src/gn_met_table.h`) et exportée dans `data/met_kazaross_xg2.json` (#24) | `Kazaross-XG2.xml` (GNU Backgammon, rendu faisant autorité) |
| `strehl-prune-32` | poids produits par ce dépôt, **distillés de** `strehl-prob5-...` (Strehl, MIT) | MIT | Le réseau d'élagage, qui trie les coups candidats | `tools/train_prune.py`, provenance dans `models/prune_32.provenance.json` |

> **La notice voyage avec l'artefact.** `tools/package_artifact.py` écrit un fichier `NOTICE`
> dans le répertoire publié, et `wasm/notice.js` la place en tête du module WebAssembly. Les
> deux portent le texte MIT complet d'Alexander Strehl et l'attribution à Neil Kazaross.

## Présent dans le dépôt (`third_party/`, non distribué en l'état)

Les fichiers amont effectivement utilisés sont **versionnés tels quels** sous `third_party/` :
`third_party/puretd/` reprend le sous-ensemble utilisé de l'arbre de `7184e2f` (même
arborescence, `LICENSE` compris), `third_party/puretd-weights/<commit>/` les poids des commits
postérieurs. `third_party/puretd.json` donne pour chaque fichier son commit amont complet, son
chemin amont et son SHA-256 ; `tools/third_party.py` (lancé par `make vendor`) et
`tests/test_third_party.py` refusent tout octet changé et tout fichier non inscrit. Ce sont des
copies conformes : on ne les corrige pas, on les remplace par un nouvel instantané.

| Brique | Auteur | Licence | Commit épinglé | Ce qui en est utilisé |
|---|---|---|---|---|
| [`puretd`](https://github.com/alexstrehl/puretd) | Alexander Strehl | MIT — vérifiée par lecture du fichier `LICENSE` (« Copyright (c) 2026 alexstrehl » à `7184e2f`, « Copyright (c) 2026 Alex Strehl » à `c373141`, avec l'exception GPL-3.0-or-later de `benchpool.patch`, qui n'est ni utilisé ni copié ; relue à `9c9e513` le 2026-11-26 : s'y ajoutent deux fichiers de banc Open Sage sous MPL-2.0 et du code BSD-3-Clause dans `c_api/puretd.c` et `cuda_graph_step.py`, aucun utilisé ni copié), pas par confiance dans le nom du dépôt | `7184e2f` (sources), `c373141` (poids) | **`c_engine/bg_engine.c`, compilé dans `build/libgammonnet.so`** — le moteur de règles, derrière notre `src/gn_rules.h`. Également : les poids `cubeless_prob5_768_768_256_256_256.pt` et `cubeless_prob5_512_512_256_256.pt` (commit `c373141`) comme référence de mesure. À terme dans l'artefact distribué : les poids, et le moteur d'inférence C (`c_inference/nn_eval.c`) |

> **L'amont a réécrit son historique le 2026-12-02.** Le dépôt `puretd` a été recréé (28
> commits, nouveaux identifiants) : `7184e2f` (sources), `c373141` (poids publiés) et `ea604e7`
> (candidat de #39) n'y existent plus, et les poids `c373141` (md5 `9ecbc3ee`, `84b2293e`) n'y
> sont plus du tout. La licence reste MIT (relue au nouveau `8761df7` le 2026-12-04). C'est ce
> qui a fait passer gammonNet d'un clone épinglé à des copies versionnées : le dépôt se
> reconstruit désormais sans l'amont. L'instantané a été tiré du dernier clone d'avant la
> réécriture, et chaque fichier comparé octet par octet à son blob amont
> (`tools/third_party.py --snapshot`).
>
> Seuls les fichiers utilisés sont copiés. L'historique amont complet, qui contient aussi ce que
> l'auteur a retiré « to avoid potential license conflicts » (son implémentation de Janowski,
> ses tables de bearoff), **n'entre pas dans ce dépôt** ; un bundle git en a été archivé hors
> dépôt, à titre de trace, et ne se publie pas.

> **`bg_engine.c` est déjà lié dans notre bibliothèque native.** Dès que celle-ci sera
> distribuée — et un module WebAssembly servi à un navigateur **est** une distribution — la
> notice MIT d'Alexander Strehl devra accompagner l'artefact, et pas seulement ce fichier.
> C'est une condition de livraison de T50, notée ici pour qu'elle ne se découvre pas à ce
> moment-là.

## Prévu

| Brique | Auteur | Licence | Ce qui serait utilisé | Source |
|---|---|---|---|---|
| Modèle de Zadeh | N. Zadeh, *Management Science* 23, 986 (1977) | Publication académique | Repli au-delà de 25 points | — |

## Une œuvre citée, pas une dépendance

| Brique | Auteur | Fondement | Ce qui est embarqué |
|---|---|---|---|
| **Table d'équité de match Kazaross-XG2** | **Neil Kazaross** | Attribution. Œuvre de N. Kazaross, générée par rollouts XG jusqu'à 9 points, GNU Backgammon Supremo jusqu'à 15, étendue à 25 par projection des points de prise. GNU Backgammon n'en est que le véhicule de distribution | La table 25×25 pré-Crawford et les **25** entrées post-Crawford, dans `src/gn_met_table.h` et `data/met_kazaross_xg2.json` |

**La transcription** vient de `Kazaross-XG2.xml`, le rendu que GNU Backgammon charge par défaut —
le rendu faisant autorité, et donc la table contre laquelle toute comparaison future se fait.
Elle a été cross-vérifiée contre une transcription indépendante de la même table, qui la
confirme sur les 625 entrées pré-Crawford. **Cette transcription n'est pas une source et rien
n'en est dérivé** : elle est un témoin, et un témoin plus court que le rendu de référence
(voir l'encadré). Depuis #24, `data/met_kazaross_xg2.json` est **l'export canonique** de la
table — une seule écriture, au lieu d'une retranscription à la main par cible ;
`data/met_kazaross_xg2.sha256` en porte l'empreinte de contrôle.

> **Ce que le contrôle croisé prouve, et ce qu'il ne prouve pas.** Les 625 entrées pré-Crawford
> coïncident à pleine précision — mais la transcription témoin s'arrête à 24 entrées
> post-Crawford là où le XML en porte 25, ce qui est précisément pourquoi c'est le XML qui fait
> foi, et pourquoi l'export canonique existe. Le contrôle croisé vérifie la
> **transcription**, pas la table elle-même. Ce qui vérifie la table, ce sont ses propriétés :
> antisymétrie exacte, diagonale à 0,5, monotonie, dentelure pair/impair du post-Crawford, et un
> point de prise mesuré **dans la table** à **25,20 %** près du money game.

**Au-delà de 25 points**, `BRIEF.md` prévoit un repli sur le modèle de Zadeh (*Management Science*
23, 986, 1977). **Il n'est pas implémenté** : les matchs de plus de 25 points ne se jouent pas, et
un chemin de code non éprouvé serait un passif plutôt qu'une fonctionnalité. Ces états sont
**refusés**, jamais extrapolés.

## Consulté, non embarqué

Ces briques ne sont **pas** distribuées avec nos artefacts. Elles figurent ici parce qu'elles ont
pesé sur la conception, et qu'une dette intellectuelle se cite même quand aucune ligne n'est
reprise.

| Brique | Auteur | Licence | Ce qu'on lui doit |
|---|---|---|---|
| Highway (SIMD) | Google | Apache-2.0 **ou** BSD-3-Clause | **Non utilisé.** Il n'arrivait que par transitivité, via une piste écartée. S'il devenait nécessaire, il sera pris à la source comme dépendance nommée, avec ses obligations propres — fichier `NOTICE` et marquage des fichiers modifiés |

> **Aucun réseau portant une clause non commerciale n'est utilisé** : une telle clause est
> incompatible avec l'engagement de licence de ce dépôt.

## Outillage (non distribué)

| Brique | Licence | Rôle |
|---|---|---|
| GNU Backgammon (`gnubg-nn`) | GPL-3 | **Oracle de mesure uniquement.** Jamais une source de code ni de poids. Sa sortie n'est pas couverte par sa licence — cf. [GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#WhatCaseIsOutputGPL) |
| `bgsage` (Open Sage) | MPL-2.0 — **code, poids et base de fin de partie**, vérifiée le 2026-09-07 par lecture du dépôt et de son README (« everything in the repository, including the trained model weights in `models/` … you are free to use them in a commercial product ») | **Oracle de mesure uniquement, phase 9.** Installé par `pip` dans l'environnement de mesure, jamais dans un artefact. Rien n'en est copié ; aucun de ses fichiers n'est redistribué ; il n'est pas non plus employé comme professeur d'entraînement. Exécuter un programme n'est pas le distribuer — MPL-2.0 ne restreint pas l'exécution, et son copyleft porte sur les fichiers modifiés qu'on **distribue** |
| PyTorch, NumPy | BSD-3-Clause | Entraînement et mesure |
| Emscripten | MIT / NCSA | Compilation WebAssembly |

## Une distinction qui compte

**Un dépôt et les modèles qu'il publie n'ont pas forcément la même licence.** Le nom du dépôt ne
renseigne pas sur la licence des poids : un dépôt MIT peut publier des réseaux sous clause non
commerciale. C'est pourquoi chaque brique de ce tableau est vérifiée par lecture de sa licence,
poids et code séparément, et pourquoi le seul réseau embarqué ici est celui dont la licence a été
lue — celui d'Alexander Strehl.
