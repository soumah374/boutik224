#!/usr/bin/env bash
# Auto-test du pipeline CI (BE-008) : rejoue localement les mêmes contrôles que le workflow
# (via scripts/ci_checks.sh, source unique) et vérifie qu'ils échouent quand ils le doivent.
#   (c) arbre propre            -> toutes les étapes passent
#   (a) test rouge injecté      -> l'étape « tests » sort en code non nul (pour la bonne raison)
#   (b) schema.yml périmé       -> l'étape « schema » sort en code non nul (pour la bonne raison)
#   (d) tests en parties        -> le contrôle passe sur des parties complètes et échoue sur une
#                                  partie rouge, absente, sans mesure ou un total différent
# En CI, CI_SELFTEST_TESTS=delegated : la suite entière n'est pas rejouée ici, les jobs « tests »
# (en parties) et « coverage » du même run le font (BE-078). En local, rien ne change.
# Le script restaure l'arbre (trap) et ne laisse rien derrière lui.
# Usage (depuis backend/) : scripts/ci_selftest.sh
set -uo pipefail

cd "$(dirname "$0")/.."
SCHEMA="${OPENAPI_SCHEMA_FILE:-../openapi/schema.yml}"
RED_TEST="apps/core/tests/test_zz_ci_selftest_red.py"
WORK="$(mktemp -d)"
cp "$SCHEMA" "$WORK/schema.yml.orig"
# Les échecs provoqués ici ne doivent pas apparaître dans le résumé du run.
unset GITHUB_STEP_SUMMARY BOUTIK_TEST_SHARD

cleanup() {
  rm -f "$RED_TEST"
  cp "$WORK/schema.yml.orig" "$SCHEMA"
  rm -rf "$WORK"
}
trap cleanup EXIT INT TERM

failures=0
ok() { printf '  OK   %s\n' "$1"; }
ko() { printf '  FAIL %s\n' "$1"; failures=$((failures + 1)); }

# expect_pass <libellé> <étape> [arguments]
expect_pass() {
  if scripts/ci_checks.sh "$2" "${@:3}" >"$WORK/out.log" 2>&1; then
    ok "$1"
  else
    ko "$1 (code $?)"
    tail -n 15 "$WORK/out.log"
  fi
}

# expect_fail <libellé> <étape> <motif attendu dans la sortie> [arguments]
# Un code 126/127 (script absent ou non exécutable) ne compte jamais comme « échec détecté ».
expect_fail() {
  local rc=0
  scripts/ci_checks.sh "$2" "${@:4}" >"$WORK/out.log" 2>&1 || rc=$?
  if [ "$rc" -eq 0 ] || [ "$rc" -ge 126 ]; then
    ko "$1 (code $rc, un échec propre était attendu)"
    tail -n 5 "$WORK/out.log"
  elif ! grep -Eq -- "$3" "$WORK/out.log"; then
    ko "$1 (code $rc mais motif « $3 » absent de la sortie)"
    tail -n 5 "$WORK/out.log"
  else
    ok "$1 (code $rc)"
  fi
}

echo "== (c) arbre propre : toutes les étapes passent =="
for step in lint typecheck tests bandit audit migrations schema; do
  if [ "$step" = tests ] && [ "${CI_SELFTEST_TESTS:-}" = delegated ]; then
    echo "  --   étape tests : exécutée par les jobs « tests » et « coverage » de ce run"
    continue
  fi
  expect_pass "étape $step" "$step"
done

echo "== (a) test rouge injecté : l'étape tests doit échouer =="
cat >"$RED_TEST" <<'PY'
def test_ci_selftest_red():
    assert False, "test volontairement rouge (ci_selftest.sh)"
PY
if [ "${CI_SELFTEST_TESTS:-}" = delegated ]; then
  BOUTIK_TEST_SHARD=1/1 BOUTIK_TEST_SHARD_DIR="$WORK/red" \
    expect_fail "tests rouge détecté" tests-shard "test_ci_selftest_red|1 failed" "$RED_TEST"
  # L'étape « tests » (locale, `ci_checks.sh all`) doit rester capable de rougir. Seuil à 0 : seul
  # le test en échec peut la faire échouer.
  COVERAGE_MIN=0 \
    expect_fail "étape tests rouge détectée" tests "test_ci_selftest_red|1 failed" "$RED_TEST"
else
  expect_fail "tests rouge détecté" tests "test_ci_selftest_red|1 failed"
fi
rm -f "$RED_TEST"

echo "== (b) schema.yml périmé : l'étape schema doit échouer =="
printf '\n# périmé volontairement (ci_selftest.sh)\n' >>"$SCHEMA"
sed -i.bak 's/^  title: .*/  title: Titre périmé/' "$SCHEMA" && rm -f "$SCHEMA.bak"
expect_fail "schéma périmé détecté" schema "spectacular .*--file"
cp "$WORK/schema.yml.orig" "$SCHEMA"

echo "== (d) tests en parties : le contrôle du total et de la couverture =="
# Petit périmètre réel (ci/tests) : c'est la mécanique qui est vérifiée, pas la couverture.
export BOUTIK_TEST_SHARD_DIR="$WORK/parts" COVERAGE_MIN=0
for k in 1 2; do
  BOUTIK_TEST_SHARD="$k/2" expect_pass "partie $k/2" tests-shard ci/tests
done
expect_pass "parties complètes acceptées" tests-combine ci/tests
cp -R "$WORK/parts" "$WORK/parts.orig"

restore_parts() { rm -rf "$WORK/parts"; cp -R "$WORK/parts.orig" "$WORK/parts"; }

rm -f "$WORK/parts/coverage.2"
expect_fail "mesure de couverture absente détectée" tests-combine "mesure de couverture absente" ci/tests
restore_parts
printf 'illisible' >"$WORK/parts/coverage.2"
expect_fail "mesure de couverture illisible détectée" tests-combine "mesure de couverture illisible" ci/tests
restore_parts
rm -f "$WORK/parts/manifest-2.json"
expect_fail "partie manquante détectée" tests-combine "partie 2/2 : manifeste absent" ci/tests
restore_parts
expect_fail "total différent détecté" tests-combine "exécuté\(s\) pour [0-9]+ collecté" \
  ci/tests apps/core/tests/test_openapi.py
restore_parts
COVERAGE_MIN=100 expect_fail "seuil de couverture appliqué au total" tests-combine \
  "less than fail-under" ci/tests

echo
if [ "$failures" -eq 0 ]; then
  echo "SELFTEST OK"
else
  echo "SELFTEST KO : $failures assertion(s) en échec"
  exit 1
fi
