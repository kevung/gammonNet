# T81 — la tête de videau à tronc gelé : B0 contre B

**Statut** : protocole et critère écrits **avant** l'entraînement et avant la mesure, le
2026-12-05. Les résultats s'ajoutent en dessous ; ce qui précède la ligne « Résultats » ne change
pas.

**Rien de ceci n'entre dans le moteur de production.** Les têtes sont des objets de mesure : elles
ne sont branchées ni dans `cubeful.GammonNetCubePlayer`, ni dans le C, ni dans l'artefact
WebAssembly (même règle que le joueur exploratoire de l'issue #42).

## La question

**Le videau se réduit-il aux cinq probabilités ?** Deux têtes sur le tronc `prob5` gelé
(`cubeless_prob5_768_768_256_256_256`), en money avec Jacoby :

- **B0** : les cinq probabilités → les trois valeurs « sans doubler à ce tour » ;
- **B** : les cinq probabilités et la **volatilité** → les mêmes trois valeurs.

La volatilité est l'écart-type, sur les 21 jets, de l'équité cubeless du backup 1-ply
(`search.probs_by_roll`). C'est l'auxiliaire de dispersion de T71, calculé exactement plutôt
qu'appris. B ne coûte donc rien de plus que B0 au 1-ply.

Les trois sorties, par unité de videau :
- `ND_centré` ;
- `ND_possédé` ;
- `E_adverse`, d'où `DT = 2 × E_adverse`, avec `DP = 1`.

La décision se lit par la règle §4 (`cube.verdict`) sur ces valeurs, exactement comme la tête de
l'issue #42.

**Le témoin** est la voie classique : Janowski aux `x` de T34 (0,688 / 0,566 / 0,687), sur la
même distribution au même ply.

## Les étiquettes — volume mesuré, pas extrapolé

`tools/build_labels_t81.py`, corrigé le 2026-12-05 (`cube_defer_first`, voir le commit). Pour
chaque position :
- trois rollouts cubeful aux mêmes dés, 1 296 essais tronqués à 11 plis ;
- videau vivant au-delà de la racine.

Positions tirées par auto-jeu du tronc, une sur 11 parmi celles qui offrent au moins deux coups,
graine 20260903.

**Coût mesuré** (pilote de 16 étiquettes, cette machine, 16 processus sur 8 cœurs) :
187 s·cœur par étiquette. **Volume retenu : 5 000 étiquettes**, environ 260 h·cœur. Le manifeste
de la production en porte le coût réel. L'erreur standard d'une étiquette est d'environ 0,02 à
0,03 (pilote).

**Biais nommé, partagé par toutes les colonnes.** Au-delà de la racine, le videau des plis
suivants est joué par le modèle classique (Janowski aux `x` de T34), et l'horizon de 11 plis est
valué par lui. Les têtes apprennent donc « la valeur sous la politique de videau classique ».
C'est la réserve structurelle de T39, et elle **favorise le témoin**, pas les têtes.

## L'entraînement, fixé d'avance

- **Architecture** : MLP `entrées → 64 → 64 → 3`, ReLU, sortie linéaire. B0 a 5 entrées, B en
  a 6. Rien d'autre ne change entre les deux : l'écart B0 → B ne mesure que la volatilité.
- **Deux étages**, comme T78 et l'issue #42 :
  1. régression (MSE) ;
  2. affinage par décision : charnière sur le signe des trois marges, pondérée par ce que le
     verdict inverse coûterait selon l'étiquette, avec la régression comme ancre. Les trois marges
     sont `ND_centré − min(DT, 1)`, `ND_possédé − min(DT, 1)` et `DT − 1`.
- **Validation** : 10 % des positions, tirées par graine, servent à **lire** l'erreur de
  régression face au plancher de bruit des étiquettes (moyenne des `se²`). Elles ne servent à
  aucun choix.
- **Trois graines** par tête. Le juge est appliqué aux trois et les trois sont publiées. On ne
  retient pas la meilleure.

## Le juge : le corpus de T39, aux mêmes graines

Le corpus est celui de T39, reconstruit par `compare_cube.build_corpus(2000, 1000)` : 2 000
positions de contact et 1 000 de bearoff, chacune sous les états centré et possédé, soit
**6 000 décisions**.

Les trois décideurs (classique, B0, B) lisent la même distribution 1-ply, ply des étiquettes.
Seules les décisions où **au moins deux décideurs divergent** sont arbitrées : là où les trois
s'accordent, leur coût est le même pour tous.

**L'arbitre**, dans l'ordre de T39 :
1. **la table bilatérale exacte**, dans son domaine ;
2. sinon, **deux colonnes de rollout** :
   - la nôtre : 3 888 essais tronqués à 11 plis, `defer_first`, graine `20260811 + indice` ;
   - celle de gnubg : 1 296 essais, cubeful, 0-ply, exécuté comme oracle de mesure, sans rien en
     importer.

  Une décision n'a de **verdict** que si les deux colonnes sont résolues aux quatre coins
  (±1,96 se) **et** s'accordent. Pour les lignes de T39 déjà arbitrées, **notre colonne** est reprise telle quelle,
  aux mêmes graines.

  **Amendement du 2026-12-05, avant tout entraînement et toute mesure.** La colonne gnubg de T39
  roulait la mauvaise position une fois sur deux (`2026-12-05-T39-colonne-gnubg-defaut.md`). Elle
  est donc **refaite** avec le script corrigé, sur toutes les décisions arbitrées, et elle n'est
  jamais reprise de T39.

**Le taux d'erreur arbitré** d'un décideur est le nombre de décisions à verdict où son action
s'écarte du verdict **à coût non nul**. Une paire « trop bon » / « double, passe » à équité égale
n'est pas une erreur. On ne présente jamais une colonne seule.

**Amendement du 2026-12-05, avant tout entraînement et toute mesure : le corpus.** La moitié
contact du corpus de T39 a été tirée par auto-jeu de `cubeless_prob5_512_512_256_128`. C'était
alors le réseau par défaut, épinglé à l'amont `b2750df`. Ce commit n'existe plus, l'amont ayant
réécrit son historique le 2026-12-02, et le poids n'a jamais été versionné ici. **Cette moitié ne
se reconstruit donc pas.**

Le juge garde la même recette :
- 2 000 positions de contact par auto-jeu, graine 20260807 ;
- 1 000 positions de bearoff, graine 20260808, qui se reconstruisent à l'identique.

L'auto-jeu y est généré par le réseau par défaut d'aujourd'hui, qui est aussi le tronc gelé des
têtes. Sur les 394 décisions disputées de T39, 75 se retrouvent dans ce corpus.

« Mêmes graines » vaut pour la recette, pas pour les positions de contact. Le corpus reste fixe et
indépendant des étiquettes, qui viennent d'un autre auto-jeu (graine 20260903). La réévaluation de
T39 lui-même, sur ses 394 identifiants de position, se fait à part
(`2026-12-05-T39-colonne-gnubg-defaut.md`).

## Le critère, et la porte de sortie

1. **B améliore la voie classique** si son taux d'erreur arbitré est plus bas, et si l'écart
   tient au test de McNemar sur les décisions discordantes (p < 0,05, bilatéral). Il doit tenir
   pour **au moins deux graines sur trois**.
2. **Survie sous recherche** (protocole T36) : le même juge, les décideurs lisant cette fois la
   distribution **2-ply**, avec la volatilité recalculée au 2-ply. Un avantage 1-ply qui s'annule
   au 2-ply ne compte pas.
3. **Porte de sortie** : si 1 **ou** 2 échoue, l'axe « videau appris » se referme ici, comme la
   fiche le prévoit. T82 ne s'ouvre pas.

Sont publiés **quel que soit le sens** :
- l'écart B0 → B, c'est-à-dire ce que vaut la volatilité au-delà des cinq probabilités ;
- les deux défauts nommés de la voie classique, examinés à part : la sur-double des fenêtres
  fines de contact, et la sous-double de course hors domaine ;
- le coût d'inférence de la tête, **mesuré** au banc (évaluations par seconde) et compté en
  MACs.
