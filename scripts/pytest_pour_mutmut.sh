#!/usr/bin/env bash
# mutmut 2 ne compte un mutant comme TUÉ que si les tests rendent exactement le code 1
# (mutmut/__init__.py : `return returncode != 1`). Un mutant qui fait planter l'import
# rend le code 2 (erreur de collecte) et serait compté SURVIVANT. On ramène tout échec à 1.
.venv/bin/python -B -m pytest -x -q -p no:cacheprovider "$@" && exit 0
exit 1
