#!/usr/bin/env bash
# Agrégateur du contrôle requis « backend-ci-ok » (BE-008-a).
# Usage : scripts/ci_aggregate.sh <résultat detect> <nom>:<attendu true|false>:<résultat> ...
# Règles :
#   - la détection doit être « success » (sinon rouge : on ne sait pas ce qu'il fallait lancer) ;
#   - un job attendu (true) doit être « success » : skipped, cancelled, failure -> rouge ;
#   - un job non attendu (false) peut être « skipped » (sauté volontairement) ou « success » ;
#     failure ou cancelled -> rouge ; toute autre valeur -> rouge.
set -euo pipefail

detect="${1:-}"
shift || true
rc=0

echo "detect: $detect"
if [ "$detect" != "success" ]; then
  echo "ERREUR : la détection des changements n'a pas réussi ($detect)" >&2
  rc=1
fi

for item in "$@"; do
  IFS=: read -r name expected result <<<"$item"
  case "$expected:$result" in
    true:success) echo "OK    $name : success" ;;
    false:skipped) echo "OK    $name : sauté volontairement (rien à contrôler)" ;;
    false:success) echo "OK    $name : success (non requis)" ;;
    *)
      echo "ERREUR $name : résultat '$result' (attendu : $expected)" >&2
      rc=1
      ;;
  esac
done

exit "$rc"
