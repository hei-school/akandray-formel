#!/usr/bin/env bash
# Vérification complète d'Akandray. Chaque étape affiche OK / ÉCHEC ; le code de sortie
# est non nul si une étape échoue. Les étapes « attendu : échec » vérifient que les
# outils DÉTECTENT les bogues réintroduits (sinon une vérification pourrait être vide).
#
#   scripts/verify.sh            # tout ce qui ne demande pas Docker
#   scripts/verify.sh --complet  # + base (pgTAP), LocalStack (e2e), traces, fuzzing
set -uo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
DAFNY=.tools/dafny/dafny
TLC="java -XX:+UseParallelGC -cp $PWD/.tools/tla2tools.jar tlc2.TLC -workers auto -deadlock"
export PYTHONPATH=src
echecs=0
etape () { local nom="$1"; shift; printf '%-62s' "$nom"; if out=$("$@" 2>&1); then echo "OK"; else echo "ÉCHEC"; echo "$out" | tail -15; echecs=$((echecs+1)); fi; }
doit_echouer () { local nom="$1"; shift; printf '%-62s' "$nom"; if out=$("$@" 2>&1); then echo "ÉCHEC (non détecté)"; echecs=$((echecs+1)); else echo "OK (détecté)"; fi; }
tlc () { (cd models/tla && $TLC -config "VolaSync_$1.cfg" VolaSync.tla > "../../.construction/tlc-$1.log" 2>&1; r=$?; rm -f VolaSync_TTrace_*.tla; grep -q "No error has been found" "../../.construction/tlc-$1.log" && [ $r -eq 0 ]); }
tlc_viole () { (cd models/tla && $TLC -config "VolaSync_$1.cfg" VolaSync.tla > "../../.construction/tlc-$1.log" 2>&1; rm -f VolaSync_TTrace_*.tla; grep -q "$2 is violated" "../../.construction/tlc-$1.log"); }
mkdir -p .construction

echo "== Partie I : module de calcul"
etape "Dafny : preuves F1 F2 F3 F4 F5 (63 obligations)"          $DAFNY verify --allow-warnings=false --warn-contradictory-assumptions core/dafny/Akandray.dfy
doit_echouer "Dafny : une spécification vide de sens est signalée"  $DAFNY verify --warn-contradictory-assumptions core/dafny/vacuite/SpecVide.dfy
etape "Extraction Dafny -> Python à jour"                          sh -c "$DAFNY translate py --no-verify --include-runtime --output .construction/akandray core/dafny/Akandray.dfy >/dev/null && diff -q .construction/akandray-py/Akandray.py src/akandray/generated/akandray-py/Akandray.py"
etape "Tests de propriétés et exemples (Hypothesis)"            $PY -m pytest -q tests/unit tests/libres
if [ -n "${CHROME:-}" ] || [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ] || command -v google-chrome chromium >/dev/null; then
  etape "UI/UX : chaque page ouverte aux largeurs de téléphone"   $PY -m pytest -q tests/navigateur
else
  echo "UI/UX : affichage sur téléphone                              NON EXÉCUTÉ (Chrome absent)"
fi
etape "Audit des dépendances DÉPLOYÉES (pip-audit, Lambdas)"     .venv/bin/pip-audit --progress-spinner off -r requirements-lambda.txt

echo "== Partie II : conception et règles d'accès"
etape "TLC : sûreté F5 F7 F16, 2 Lambdas concurrentes + pannes"   tlc corrige_surete
etape "TLC : vivacité F6 et « argent jamais perdu »"            tlc corrige
etape "TLC : le double crédit (bogue réintroduit) est trouvé"   tlc_viole double_credit PasDeDoubleCredit
etape "TLC : crédit au second déclarant (bogue réintroduit)"    tlc_viole sans_ordre Correspondance
etape "TLC : F7 forte fausse, limite connue de l'API Vola"       tlc_viole sans_payeur CorrespondanceForte
etape "Cedar : production ≡ référence ≡ φ (exhaustion)"         $PY models/cedar/equivalence.py
doit_echouer "Cedar : un élargissement de droit est rejeté"     $PY models/cedar/equivalence.py models/cedar/elargissement_exemple.cedar
if command -v proverif >/dev/null; then
  etape "ProVerif : F7 forte, si Vola donnait le payeur"       sh -c "proverif models/proverif/declaration_corrige.pv | grep -q 'is true'"
  etape "ProVerif : attaque trouvée sur la version vulnérable"  sh -c "proverif models/proverif/declaration_vulnerable.pv | grep -q 'is false'"
else
  echo "ProVerif                                                      NON EXÉCUTÉ (proverif absent du PATH)"
fi

if [ "${1:-}" = "--complet" ]; then
  echo "== Système complet (Docker, LocalStack 4.14.0 sans compte)"
  etape "Base : pgTAP (F12, F13, contraintes, falsification admin)" scripts/test_db.sh
  etape "Bout en bout sur LocalStack (scénario complet + attaques)" $PY -m pytest -q tests/e2e
  etape "Traces : formules évaluées sur la base réelle"          $PY scripts/verifier_traces.py
  etape "Intégration : concurrence réelle sur PostgreSQL+PgBouncer" $PY -m pytest -q tests/integration
  etape "Fuzzing Atheris du lecteur Vola"                         scripts/fuzz.sh 50000
fi
echo
[ $echecs -eq 0 ] && echo "Tout est vérifié." || echo "$echecs étape(s) en échec."
exit $echecs
