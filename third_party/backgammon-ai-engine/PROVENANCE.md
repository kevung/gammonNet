# Provenance

Sources compilées dans `libgammonnet.so` et dans le module WebAssembly, copiées telles quelles
(aucune modification) depuis le dépôt d'Alexander Strehl, sous licence MIT (`LICENSE`, ci-contre).

- Dépôt d'origine : `alexstrehl/backgammon-ai-engine`, devenu `alexstrehl/puretd`, dont
  l'historique a été réécrit deux fois ; l'ancien commit épinglé `7184e2f` n'est plus servi.
- Copie prise au commit `b2750df`, conservé dans la branche
  `amont/backgammon-ai-engine-b2750df` de `kevung/gammonNet`.
- Versionnées ici pour que le build ne dépende d'aucun dépôt amont.

| Fichier | md5 |
|---|---|
| `c_engine/bg_engine.c` | `8b61d3b5a9b538a0bad398395e1ac1d8` |
| `c_engine/bg_engine.h` | `90a9b23fd66b7e363a9cba83a08b261b` |
| `c_inference/nn_eval.c` | `3f7cb2f9c8628d50977c970f5bb6d401` |
| `c_inference/nn_eval.h` | `655340472efb7a9ca0e88b68d218e90e` |
