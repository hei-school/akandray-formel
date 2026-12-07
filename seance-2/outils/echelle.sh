#!/usr/bin/env bash
# Même code (decision_sync.py), quatre suites qui couvrent toutes 100 % des lignes :
# couverture puis score de mutation pour chaque niveau d'assertions.
# Usage (depuis akandray-formel/) : seance-2/outils/echelle.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH=src HYPOTHESIS_PROFILE=rapide
CIBLE=src/akandray/core/decision_sync.py
TESTS=seance-2/demo/test_echelle_assertions.py
mkdir -p seance-2/resultats
for n in 0 1 2 3; do
  couv=$(NIVEAU=$n .venv/bin/python seance-2/outils/couverture.py --cible $CIBLE -- $TESTS 2>&1 | grep -E '^TOTAL' | awk '{print $4" "$5}')
  rm -f .mutmut-cache
  .venv/bin/python -m mutmut run --paths-to-mutate "$CIBLE" --tests-dir seance-2 \
     --runner "env NIVEAU=$n seance-2/outils/pytest_pour_mutmut.sh $TESTS" \
     > "seance-2/resultats/mutation-niveau-$n.log" 2>&1
  .venv/bin/python -m mutmut results > "seance-2/resultats/mutation-niveau-$n.txt" 2>&1
  ligne=$(tr '\r' '\n' < "seance-2/resultats/mutation-niveau-$n.log" | grep -oE '[0-9]+/[0-9]+ .*' | tail -1)
  echo "niveau $n : couverture $couv   mutation $ligne"
  for i in $(.venv/bin/python -m mutmut results 2>/dev/null | sed -n '/Survived/,$p' | grep -v -e '^----' -e Survived | grep -oE '[0-9]+(-[0-9]+)?' | while IFS=- read a b; do seq $a ${b:-$a}; done); do
    .venv/bin/python -m mutmut show $i 2>/dev/null | grep -E '^\+[^+]' | sed "s/^/    survivant $i : /"
  done > "seance-2/resultats/survivants-niveau-$n.txt"
done
rm -f .mutmut-cache
