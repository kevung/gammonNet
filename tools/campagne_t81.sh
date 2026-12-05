#!/usr/bin/env bash
# T81 — l'enchaînement, une fois les étiquettes faites. Chaque étape est
# reprenable : relancer le script reprend où il s'est arrêté.
#
# 1. attendre le manifeste des étiquettes (build/t81-nd/manifeste.json) ;
# 2. entraîner B0 et B, trois graines chacune (protocole écrit d'avance) ;
# 3. les entrées du juge, si elles manquent ;
# 4. l'arbitrage des décisions disputées, puis le verdict.
set -u
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-$HOME/venv-gammonnet/bin/python}
LOG=build/t81-campagne.log
say() { echo "[$(date '+%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

say "═══ T81 — campagne ═══"
while [ ! -f build/t81-nd/manifeste.json ]; do sleep 300; done
say "étiquettes : $(cat build/t81-nd/labels.part-*.jsonl | wc -l) lignes"

mkdir -p build/t81-heads
for variant in B0 B; do
  for seed in 1 2 3; do
    out=build/t81-heads/$(echo $variant | tr A-Z a-z)-s$seed.npz
    [ -f "$out" ] && continue
    say "entraînement $variant graine $seed"
    $PY tools/train_t81_head.py --variant $variant --seed $seed --out "$out" >> "$LOG" 2>&1 \
      || { say "⚠ entraînement $variant/$seed : échec"; exit 1; }
  done
done

if [ ! -f build/t81-judge/inputs.json ]; then
  say "entrées du juge"
  $PY bench/judge_t81.py inputs --workers 16 >> "$LOG" 2>&1 || { say "⚠ entrées : échec"; exit 1; }
fi

say "arbitrage"
$PY bench/judge_t81.py arbitrate --heads build/t81-heads/*.npz --workers 16 >> "$LOG" 2>&1 \
  || { say "⚠ arbitrage : échec"; exit 1; }
say "verdict"
$PY bench/judge_t81.py verdict --heads build/t81-heads/*.npz >> "$LOG" 2>&1
say "T39 réévalué : colonne gnubg refaite"
$PY bench/rearbitrate_t39_gnubg.py --workers 16 >> "$LOG" 2>&1 || say "⚠ T39 réévalué : échec"
say "═══ T81 — fin ═══"
