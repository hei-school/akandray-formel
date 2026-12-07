#!/usr/bin/env bash
# Test de mutation (mutmut 2, séance 2) : tests libres vs tests dérivés des formules, sur le même code.
# Score = mutants tués / mutants. Résultats détaillés : .construction/mutation-*.txt
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src HYPOTHESIS_PROFILE=rapide
CIBLES="src/akandray/core/vola.py,src/akandray/core/decision_sync.py"
mkdir -p .construction
mesurer () {
  rm -f .mutmut-cache
  # pytest_pour_mutmut.sh : mutmut 2 ne compte un mutant tué que si le code de sortie vaut 1 ;
  # un mutant qui fait planter l'import (code 2) était compté survivant (trouvé en séance 2).
  .venv/bin/python -m mutmut run --paths-to-mutate "$CIBLES" --tests-dir tests \
     --runner "scripts/pytest_pour_mutmut.sh $2" > ".construction/mutation-$1.log" 2>&1
  .venv/bin/python -m mutmut results > ".construction/mutation-$1.txt" 2>&1
  local ligne; ligne=$(tr '\r' '\n' < ".construction/mutation-$1.log" | grep -oE '[0-9]+/[0-9]+ .*' | tail -1)
  echo "$1 : $ligne   (🎉 tués  ⏰ délai  🤔 suspects  🙁 survivants)"
}
mesurer libres   "tests/libres/test_exemples_libres.py"
mesurer formules "tests/unit/test_vola.py tests/unit/test_decision_sync.py"
rm -f .mutmut-cache
