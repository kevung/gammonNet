# Démarrer

## Ce que contient la release

| Fichier | Ce que c'est |
|---|---|
| `manifest.json` | Les noms de fichiers de cette version — lisez-le plutôt que de les recopier |
| `strehl-prob5-768-768-256-256-256_v1_….bin` | Les poids du réseau, **float32** — 4,1 Mio |
| `…​.bin16` | Les mêmes, **float16** — 2,05 Mio. Préférez celui-ci pour le web |
| `strehl-prune-32_v1_….bin` / `.bin16` | Le **réseau d'élagage** : il trie les coups pour que le grand n'en note qu'une poignée |
| `bearoff_one_sided.bin` | La table **exacte** de fin de partie — 6,9 Mio |
| `gammonnet-simd.mjs` + `.wasm` | Le moteur WebAssembly, version SIMD |
| `gammonnet.mjs` + `.wasm` | Idem, version scalaire, pour les environnements sans SIMD |
| `api/gammonnet.mjs` | L'API JavaScript : la classe `Evaluator` |
| `api/pool.mjs`, `api/worker.mjs` | Le pool de Web Workers |
| `verify/` | Le repère de 2 000 positions et le contrôle de parité |
| `evidence/` | Les mesures brutes derrière chaque chiffre |
| `NOTICE`, `THIRD-PARTY.md`, `LICENSE` | Les licences et attributions |

```{admonition} Pourquoi le nom des poids n'est pas « gammonNet »
:class: note

Les poids viennent du travail d'**Alexander Strehl** (MIT) et portent son nom. **gammonNet** est
le nom de la *configuration* — réseau, recherche, équité de match, fins de partie. Un réseau ne
devient un autre réseau que si ses poids changent ; les rebaptiser reviendrait à s'attribuer ce
qu'on n'a pas produit.
```

## Le plus court chemin

```javascript
import { Evaluator } from "./api/gammonnet.mjs";
import factory from "./gammonnet-simd.mjs";

// L'archive nomme ses propres fichiers : ne figez jamais une version dans
// votre code.
const files = await (await fetch("./manifest.json")).json();

const weights = new Uint8Array(
  await (await fetch("./" + files.network_fp16)).arrayBuffer());
const evaluator = await Evaluator.create(factory, weights);

// Le réseau d'élagage : ×3,65 sur une décision 2-ply dans un navigateur, pour
// une perte d'équité dans le bruit. Facultatif, mais fortement conseillé.
const prune = new Uint8Array(
  await (await fetch("./" + files.prune_fp16)).arrayBuffer());
evaluator.loadPrune(prune, files.prune_k);

const best = evaluator.bestPlay("4HPwATDgc/ABMA", 0, 3, 1,
                                { ply: 2, filterTop: 3, filterInner: 1 });
console.log(best.equity, best.resultId, best.evaluations);
```

`"4HPwATDgc/ABMA"` est un **Position ID** au format de GNU Backgammon : l'encodage standard d'une
position, que tout logiciel de backgammon sait produire. Le `0` qui suit désigne le joueur au
trait.

## Un match entier, sans figer la page

Une décision 2-ply coûte ~2 s dans un navigateur : une centaine de décisions sur le fil qui
dessine, et l'interface est gelée pendant plusieurs minutes. Le pool distribue les décisions à des
Web Workers, **une décision par tâche**, et rend la main entre chacune.

```javascript
import { EvaluatorPool } from "./api/pool.mjs";

// COMBIEN DE WORKERS : surtout pas `navigator.hardwareConcurrency`. Il compte
// des FILS, quand le débit est borné par les cœurs physiques et par la bande
// passante — chaque worker recharge sa propre copie des poids, faute de
// `SharedArrayBuffer` sur un hébergeur statique.
const size = EvaluatorPool.suggestedSize();

const pool = await EvaluatorPool.create(
  size, "./api/worker.mjs", "./gammonnet-simd.mjs", weights,
  { pruneBytes: prune, pruneK: files.prune_k });

const { done, cancel, schedule } = pool.decide(
  decisions,                       // [{ positionId, turn, d1, d2, options }, …]
  { kind: "rankPlays",
    options: Evaluator.level("normal"),
    onProgress: (fait, total) => console.log(`${fait}/${total}`) });

const analyses = await done;       // parallèle à `decisions`, ou `null` si annulé
console.log(schedule.toJSON());    // le relevé d'ordonnancement de CE travail
pool.destroy();
```

`cancel()` périme ce qui attend et ce qui est en vol **sans détruire les workers** : leurs poids
restent chargés, et le pool sert la demande suivante immédiatement.

```{admonition} Mesurez sur votre appareil, ne nous croyez pas
:class: tip

`suggestedSize()` est une **règle prudente tirée de trois relevés**, pas une mesure de votre
appareil : la plateforme ne dit pas combien de cœurs physiques elle a, et `hardwareConcurrency`
est plafonné à 4 sur iOS quel que soit le téléphone. `schedule.toJSON()` rend l'oisiveté de
chaque travail — c'est avec elle qu'on tranche, sur la machine qui compte.
```

## Une seule décision, répartie sur plusieurs workers

`decide()` met **une décision par worker** : une analyse isolée (un coup, un videau) reste sur un
seul. `decideSplit()` découpe la décision elle-même en tâches sans état — un jet d'un nœud de
hasard chacune —, les répartit sur tous les workers, et rend **au bit près** ce que l'appel en un
bloc aurait rendu. Les workers n'ont besoin d'aucune mémoire partagée, donc d'aucun en-tête
COOP/COEP.

```javascript
const { done } = pool.decideSplit(
  "move", "4HPwATDgc/ABMA", 0, 3, 1,      // "move", "cube", "policy" ou "position"
  Evaluator.level("normal"));
const best = await done;                 // le même objet que bestPlay, aux mêmes bits
```

Sans pool, les quatre étapes sont exposées par `Evaluator` — `planDecision`, `runTask`, `advance`,
`combineDecision` — et leurs plans, tâches et résultats passent tels quels par `postMessage`.
`evaluatePositionAtPly(positionId, turn, options)` rend en un bloc la valeur d'une position avant
le jet à N-ply (équité et cinq probabilités, passe forcée comprise). Le contrat est
`docs/specs/decision-decomposee-spec.md`. **Le gain de temps n'est pas mesuré** : il dépend du
coût d'un message sur votre appareil.

## Les identifiants de position

gammonNet ne lit **pas** de fichiers de match — c'est une frontière volontaire du projet. Il
consomme des **positions**. Pour analyser un match, faites-le lire par un logiciel qui sait le
faire (GNU Backgammon exporte des Position ID), et passez les positions une par une.

## En natif

La bibliothèque C se construit avec un compilateur et rien d'autre :

```sh
make setup    # environnement, vérification de third_party/
make build    # build/libgammonnet.so
```

L'interface Python (`python/gammonnet/`) enveloppe la bibliothèque par `ctypes` :

```python
from gammonnet.codec import position_from_id
from gammonnet.infer import Network
from gammonnet.rules import WHITE
from gammonnet.search import SearchConfig, search_plays

net = Network.load("models/cubeless_prob5_768_768_256_256_256.bin")
small = Network.load("models/prune_32.bin")
position = position_from_id("4HPwATDgc/ABMA", WHITE)

config = SearchConfig(ply=2, filter=(0, 1, 3), prune_net=small, prune_k=12)
# Filtre en triplet (accepte, extra, seuil) par profondeur — la forme du
# niveau canonique « normal » : à la racine, le meilleur toujours, plus jusqu'à
# 2 autres à moins de 0,04 de lui. search_level("normal").to_config() la rend.
# SearchConfig(ply=2, filter=(0, 1, 1), filter_extra=(0, 0, 2),
#              filter_threshold=(0, 0, 0.04), prune_net=small, prune_k=12)
for candidate in search_plays(net, position, 3, 1, config)[:5]:
    print(candidate.equity, candidate.evaluation.as_tuple())
```
