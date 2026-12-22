#!/usr/bin/env bash
# Détection des changements pour la CI backend (BE-008-a). Écrit sur stdout, une par ligne :
#   backend=<true|false>   jobs lourds (lint, typage, tests, bandit, migrations, openapi, scripts)
#   audit=<true|false>     pip-audit
#   selftest=<true|false>  auto-test du pipeline (ci_selftest.sh)
# Usage (depuis la racine du dépôt) : scripts/ci_changes.sh <événement> [<sha base> <sha tête>]
# Sur pull_request, compare base...tête (tous les chemins touchés, y compris l'ancien chemin
# d'un fichier renommé et les fichiers supprimés). En cas d'erreur, sort en code non nul SANS
# rien écrire sur stdout : l'agrégateur traite alors la détection comme un échec.
set -euo pipefail

event="${1:-}"
base="${2:-}"
head="${3:-}"

emit() { printf 'backend=%s\naudit=%s\nselftest=%s\n' "$1" "$2" "$3"; }

case "$event" in
  push) emit true true false; exit 0 ;;
  schedule) emit false true true; exit 0 ;;
  workflow_dispatch) emit true true true; exit 0 ;;
  pull_request) ;;
  *) echo "ci_changes: événement non géré : '$event'" >&2; exit 2 ;;
esac

if [ -z "$base" ] || [ -z "$head" ]; then
  echo "ci_changes: sha de base et de tête requis pour pull_request" >&2
  exit 2
fi
for sha in "$base" "$head"; do
  if ! git rev-parse --verify --quiet "$sha^{commit}" >/dev/null; then
    echo "ci_changes: commit introuvable (historique incomplet ?) : $sha" >&2
    exit 2
  fi
done

# Liste complète, sans détection de renommage (ancien ET nouveau chemin), séparée par NUL.
changed="$(git diff --name-only --no-renames -z "$base...$head" | tr '\0' '\n')"

backend=false
selftest=false
while IFS= read -r path; do
  case "$path" in
    backend/scripts/* | backend/ci/* | .github/workflows/backend.yml | .github/actions/setup-backend/*)
      backend=true
      selftest=true
      ;;
    backend/* | openapi/*) backend=true ;;
  esac
done <<<"$changed"

echo "ci_changes: backend=$backend selftest=$selftest" >&2
emit "$backend" "$backend" "$selftest"
