#!/usr/bin/env bash
# Même mesure que scripts/mutation.sh (tests libres vs tests dérivés des formules, même code),
# mais avec pytest_pour_mutmut.sh : un mutant qui fait planter l'import est compté TUÉ.
# Usage (depuis akandray-formel/) : seance-2/outils/mutation_libres_formules.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH=src HYPOTHESIS_PROFILE=rapide
CIBLES="src/akandray/core/vola.py,src/akandray/core/decision_sync.py"
mkdir -p seance-2/resultats
mesurer () {
  rm -f .mutmut-cache
  .venv/bin/python -m mutmut run --paths-to-mutate "$CIBLES" --tests-dir tests \
     --runner "seance-2/outils/pytest_pour_mutmut.sh $2" > "seance-2/resultats/mutation-$1.log" 2>&1
  .venv/bin/python -m mutmut results > "seance-2/resultats/mutation-$1.txt" 2>&1
  echo "$1 : $(tr '\r' '\n' < "seance-2/resultats/mutation-$1.log" | grep -oE '[0-9]+/[0-9]+ .*' | tail -1)"
}
mesurer libres   "tests/libres/test_exemples_libres.py"
mesurer formules "tests/unit/test_vola.py tests/unit/test_decision_sync.py"
rm -f .mutmut-cache
git status --short src   # doit être vide : mutmut restaure le code après chaque mutant
