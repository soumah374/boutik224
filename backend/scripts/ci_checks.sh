#!/usr/bin/env bash
# Contrôles de la CI backend (BE-008) : source unique, appelée par
# .github/workflows/backend.yml et par scripts/ci_selftest.sh.
# Usage (depuis n'importe où) : scripts/ci_checks.sh <lint|typecheck|tests|bandit|audit|migrations|schema|all>
# Tests en parties (BE-078, CI) :
#   BOUTIK_TEST_SHARD=2/4 scripts/ci_checks.sh tests-shard    une partie de la suite
#   scripts/ci_checks.sh tests-combine                        total recoupé, couverture combinée
# Les arguments supplémentaires de ces deux étapes vont à pytest. Dossier des résultats :
# BOUTIK_TEST_SHARD_DIR (shard-results/ par défaut).
# Prérequis : dépendances installées (uv sync --frozen), PostGIS et Redis joignables
# (DATABASE_URL, REDIS_URL), bibliothèques GDAL/GEOS. Aucun secret réel, aucun appel externe
# (sauf `audit`, qui interroge la base de vulnérabilités PyPI).
set -euo pipefail

cd "$(dirname "$0")/.."

export DJANGO_SETTINGS_MODULE=config.settings.test
export DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY:-ci-only-secret-key-not-for-production}"

COVERAGE_MIN="${COVERAGE_MIN:-90}"
PIP_AUDIT_VERSION="2.10.1"
PIP_AUDIT_IGNORE_FILE="ci/pip-audit-ignore.txt"

step_lint() {
  ruff check .
  ruff format --check .
}

step_typecheck() {
  mypy .
}

step_tests() {
  # Toujours la suite entière, même si la variable de partage traîne dans l'environnement.
  env -u BOUTIK_TEST_SHARD \
    pytest --cov --cov-report=term-missing:skip-covered --cov-fail-under="$COVERAGE_MIN" "$@"
}

SHARD_DIR="${BOUTIK_TEST_SHARD_DIR:-shard-results}"

# Aucun seuil de couverture par partie : il porte sur les mesures combinées (tests-combine).
step_tests_shard() {
  if [ -z "${BOUTIK_TEST_SHARD:-}" ]; then
    echo "ERREUR : BOUTIK_TEST_SHARD est requis (ex. : BOUTIK_TEST_SHARD=1/4)." >&2
    return 2
  fi
  local number="${BOUTIK_TEST_SHARD%%/*}"
  mkdir -p "$SHARD_DIR"
  rm -f "$SHARD_DIR/manifest-$number.json" "$SHARD_DIR/coverage.$number"
  BOUTIK_TEST_SHARD_DIR="$SHARD_DIR" COVERAGE_FILE="$SHARD_DIR/coverage.$number" \
    pytest --cov --cov-report= --cov-fail-under=0 "$@"
}

step_tests_combine() {
  # D'abord : chaque test collecté exécuté une fois, chaque partie et sa mesure présentes.
  python -m ci.shard_check "$SHARD_DIR" -- "$@"
  # `coverage combine` écarte une mesure en erreur et sort quand même en 0 : échec ici.
  local said
  if ! said="$(coverage combine --keep --data-file="$SHARD_DIR/combined" \
    "$SHARD_DIR"/coverage.[0-9]* 2>&1)"; then
    printf '%s\n' "$said" >&2
    return 1
  fi
  printf '%s\n' "$said"
  if grep -qiE "errored|couldn't (use|combine|read)" <<<"$said"; then
    echo "ERREUR : une mesure de couverture n'a pas pu être combinée." >&2
    return 1
  fi
  coverage report --data-file="$SHARD_DIR/combined" --fail-under="$COVERAGE_MIN"
}

step_bandit() {
  # Code applicatif uniquement : les tests utilisent assert légitimement.
  bandit -r apps config ci -x "*/tests/*" -q
}

# pip-audit interroge PyPI : sans réseau, on échoue avec un message clair (jamais un succès).
audit_network_probe() {
  local py url="${PIP_AUDIT_PROBE_URL:-https://pypi.org/simple/}"
  py="$(command -v python3 || command -v python)" || return 1
  "$py" -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=float(sys.argv[2]))' \
    "$url" "${PIP_AUDIT_PROBE_TIMEOUT:-10}" >/dev/null 2>&1
}

step_audit() {
  local reqs ignore_args=() id rc=0
  if ! audit_network_probe; then
    echo "ERREUR : réseau indisponible (PyPI injoignable) : audit NON effectué." >&2
    echo "pip-audit a besoin d'Internet ; ce n'est PAS un succès. Réessayez en ligne." >&2
    return 1
  fi
  reqs="$(mktemp)"
  uv export --frozen --no-hashes --no-emit-project --output-file "$reqs" >/dev/null
  # Exceptions documentées (voir ci/pip-audit-ignore.txt) : une par ligne, « ID  # justification ».
  while read -r id _; do
    case "$id" in "" | \#*) continue ;; esac
    ignore_args+=(--ignore-vuln "$id")
  done <"$PIP_AUDIT_IGNORE_FILE"
  uv tool run "pip-audit==$PIP_AUDIT_VERSION" -r "$reqs" --no-deps --disable-pip \
    --progress-spinner off ${ignore_args[@]+"${ignore_args[@]}"} || rc=$?
  rm -f "$reqs"
  return "$rc"
}

step_migrations() {
  python manage.py makemigrations --check --dry-run
}

step_schema() {
  scripts/check_openapi_schema.sh
}

run_step() {
  echo "::group::$1"
  "step_${1//-/_}" "${@:2}"
  echo "::endgroup::"
}

case "${1:-}" in
  tests | tests-shard | tests-combine) run_step "$@" ;;
  lint | typecheck | bandit | audit | migrations | schema) run_step "$1" ;;
  all)
    for s in lint typecheck tests bandit audit migrations schema; do run_step "$s"; done
    ;;
  *)
    echo "Usage : $0 <lint|typecheck|tests|tests-shard|tests-combine|bandit|audit|migrations|schema|all>" >&2
    exit 2
    ;;
esac
