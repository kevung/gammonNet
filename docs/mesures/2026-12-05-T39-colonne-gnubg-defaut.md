# T39 — la colonne gnubg roulait la mauvaise position une fois sur deux

**Date** : 2026-12-05. **Découvert** en préparant le juge de T81. **Corrigé** :
`bench/arbitrate_cube.py`, `gnubg_rollout_branches`.

## Le défaut

Le script gnubg de la colonne d'arbitrage enchaînait les commandes ainsi :
1. `new game` ;
2. `set board <id>` ;
3. `set turn arbiter` ;
4. le rollout de la branche ND.

`new game` tire un jet d'ouverture **non semé**, et `set board` lit l'identifiant de position
**du point de vue du joueur au trait**. D'où deux défauts dans la branche ND, selon qui gagne
l'ouverture :
- **gnubg gagne l'ouverture** (une fois sur deux) : l'identifiant est lu du côté de gnubg, et
  `set turn arbiter` fait rouler à arbiter **la position miroir**, une autre position que celle
  à arbitrer ;
- **arbiter gagne l'ouverture** : ses dés d'ouverture **restent posés** pendant le rollout.

La branche DT n'était touchée par aucun des deux, parce qu'elle recharge la position après la
branche ND, arbiter déjà au trait.

`bench/compare_oracles.py` documentait déjà cette règle (« L'ORDRE COMPTE, et se tromper ne se
voit pas »), mais le script d'arbitrage ne l'appliquait pas.

## Les preuves, mesurées

- **Dans les données de T39.** Sur les 324 lignes de contact, la branche ND de la colonne gnubg
  est en moyenne **plus basse que la nôtre** : de 0,37 au videau centré et de 0,61 au videau
  possédé. Elle s'en écarte de plus de 0,2 sur 153 lignes (47 %). La branche DT, elle, s'accorde
  avec la nôtre (écart moyen −0,04 à −0,05, une seule ligne au-delà de 0,2).
- **Rejoué** sur `ZgZI2Dg2zuCAJA`, au videau possédé, avec le script de T39 tel quel (72 essais,
  six lancements) : ND vaut +0,72, +0,66, −0,13, −0,28, −0,16, +0,75. La valeur est bimodale et
  dépend du jet d'ouverture. T39 avait enregistré −0,262 ; notre colonne donnait +0,596 ± 0,007.
- **Corrigé** : un vrai changement de tour (`set turn gnubg` puis `set turn arbiter`) purge les
  dés, et `set board` ne vient qu'**ensuite**. Six lancements avec des ouvertures différentes
  (gnubg ou arbiter gagnant) rendent la même valeur au même germe (+0,733). Le plateau affiche
  l'identifiant voulu, arbiter au trait, sans dés.

## Ce que ça touche

- **La colonne gnubg de T39** (`t39-arbitrage-money.json`, `gnubg_column`) : environ la moitié
  de ses branches ND ne mesurent pas la position arbitrée. Toute conclusion qui s'appuie sur
  cette colonne est **suspendue** jusqu'à ce qu'elle soit refaite avec le script corrigé. C'est
  le cas des comptes « soutient nous / soutient gnubg » de la colonne gnubg, de l'accord entre
  colonnes, et de ce qui en a été tiré dans `2026-08-08-T39-fin.md` (le tableau des fenêtres,
  dont la sur-double des fenêtres fines, p = 1,6×10⁻⁴).
- **Notre colonne** (le rollout de `gn_rollout`) n'est **pas** touchée, ni le domaine exact.
- Aucun autre programme du dépôt n'appelle `gnubg_rollout_branches`.

## Ce qui suit

Le juge de T81 refait la colonne gnubg avec le script corrigé, sur toutes les décisions qu'il
arbitre, y compris celles de T39. La réévaluation de T39 lui-même, classique contre gnubg, se
fait avec la même machinerie et s'ajoutera ici.
