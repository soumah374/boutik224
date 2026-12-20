#!/usr/bin/env bash
# Auto-test du pipeline CI (BE-008) : rejoue localement les mêmes contrôles que le workflow
# (via scripts/ci_checks.sh, source unique) et vérifie qu'ils échouent quand ils le doivent.
#   (c) arbre propre            -> toutes les étapes passent
#   (a) test rouge injecté      -> l'étape « tests » sort en code non nul (pour la bonne raison)
#   (b) schema.yml périmé       -> l'étape « schema » sort en code non nul (pour la bonne raison)
# Le script restaure l'arbre (trap) et ne laisse rien derrière lui.
# Usage (depuis backend/) : scripts/ci_selftest.sh
set -uo pipefail

cd "$(dirname "$0")/.."
SCHEMA="${OPENAPI_SCHEMA_FILE:-../openapi/schema.yml}"
RED_TEST="apps/core/tests/test_zz_ci_selftest_red.py"
WORK="$(mktemp -d)"
cp "$SCHEMA" "$WORK/schema.yml.orig"

cleanup() {
  rm -f "$RED_TEST"
  cp "$WORK/schema.yml.orig" "$SCHEMA"
  rm -rf "$WORK"
}
trap cleanup EXIT INT TERM

failures=0
ok() { printf '  OK   %s\n' "$1"; }
ko() { printf '  FAIL %s\n' "$1"; failures=$((failures + 1)); }

# expect_pass <libellé> <étape>
expect_pass() {
  if scripts/ci_checks.sh "$2" >"$WORK/out.log" 2>&1; then
    ok "$1"
  else
    ko "$1 (code $?)"
    tail -n 15 "$WORK/out.log"
  fi
}

# expect_fail <libellé> <étape> <motif attendu dans la sortie>
# Un code 126/127 (script absent ou non exécutable) ne compte jamais comme « échec détecté ».
expect_fail() {
  local rc=0
  scripts/ci_checks.sh "$2" >"$WORK/out.log" 2>&1 || rc=$?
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
  expect_pass "étape $step" "$step"
done

echo "== (a) test rouge injecté : l'étape tests doit échouer =="
cat >"$RED_TEST" <<'PY'
def test_ci_selftest_red():
    assert False, "test volontairement rouge (ci_selftest.sh)"
PY
expect_fail "tests rouge détecté" tests "test_ci_selftest_red|1 failed"
rm -f "$RED_TEST"

echo "== (b) schema.yml périmé : l'étape schema doit échouer =="
printf '\n# périmé volontairement (ci_selftest.sh)\n' >>"$SCHEMA"
sed -i.bak 's/^  title: .*/  title: Titre périmé/' "$SCHEMA" && rm -f "$SCHEMA.bak"
expect_fail "schéma périmé détecté" schema "spectacular .*--file"
cp "$WORK/schema.yml.orig" "$SCHEMA"

echo
if [ "$failures" -eq 0 ]; then
  echo "SELFTEST OK"
else
  echo "SELFTEST KO : $failures assertion(s) en échec"
  exit 1
fi
