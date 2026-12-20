#!/usr/bin/env bash
# Vérifie que openapi/schema.yml est à jour : régénère le schéma (validation stricte, les
# avertissements font échouer) dans un fichier temporaire puis le compare au fichier versionné.
# Source unique : appelé par la CI (scripts/ci_checks.sh schema) et par le self-test.
# Usage (depuis backend/) : scripts/check_openapi_schema.sh
set -euo pipefail

cd "$(dirname "$0")/.."
SCHEMA="${OPENAPI_SCHEMA_FILE:-../openapi/schema.yml}"
GENERATE_CMD="python manage.py spectacular --validate --fail-on-warn --file ../openapi/schema.yml"

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

if ! python manage.py spectacular --validate --fail-on-warn --file "$tmp"; then
  echo "ERREUR : la génération du schéma OpenAPI échoue ou produit des avertissements." >&2
  exit 1
fi

if ! diff -u "$SCHEMA" "$tmp"; then
  cat >&2 <<MSG

ERREUR : openapi/schema.yml n'est pas à jour par rapport au code.
Régénérez-le puis commitez-le (depuis backend/) :
  $GENERATE_CMD
MSG
  exit 1
fi

echo "openapi/schema.yml est à jour."
