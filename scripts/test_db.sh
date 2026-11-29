#!/usr/bin/env bash
# Tests pgTAP (F12 immutabilité, F13 chaîne, contraintes F1/F3/F5/F14/F15, falsification par l'administrateur).
set -uo pipefail
cd "$(dirname "$0")/../infra"
echec=0
for f in ../db/tests/*.sql; do
  sortie=$(docker compose exec -T postgres psql -U postgres -d akandray -At -f - < "$f" 2>&1)
  ok=$(grep -cE '^ok ' <<<"$sortie"); ko=$(grep -E '^not ok|# Looks like|ERROR' <<<"$sortie")
  echo "$(basename "$f") : $ok ok"
  if [ -n "$ko" ]; then echo "$ko"; echec=1; fi
done
exit $echec
