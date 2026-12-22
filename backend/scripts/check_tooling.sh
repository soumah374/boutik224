#!/usr/bin/env bash
# Vérifie l'outillage qualité versionné à la racine (BE-002-a) : hooks pre-commit et cible
# `make check`. Ne dépend ni de Docker ni de pre-commit ; dépend de Python 3 (PyYAML facultatif).
# Usage : backend/scripts/check_tooling.sh   (code 0 = conforme)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
fail=0
ko() { printf '  FAIL %s\n' "$1"; fail=1; }
ok() { printf '  OK   %s\n' "$1"; }

CFG="$ROOT/.pre-commit-config.yaml"
if [ -f "$CFG" ]; then ok ".pre-commit-config.yaml présent"; else ko ".pre-commit-config.yaml absent"; fi
for hook in ruff-check ruff-format mypy bandit gitleaks detect-private-key; do
  if [ -f "$CFG" ] && grep -Eq "^\s*-?\s*id:\s*$hook\s*$" "$CFG"; then ok "hook $hook"; else ko "hook $hook absent"; fi
done

check_line="$(grep -E '^check:' "$ROOT/Makefile" || true)"
case "$check_line" in
  *" cov"* | *" cov "*) ok "make check mesure la couverture (cible cov)" ;;
  *) ko "make check ne passe pas par la cible cov (seuil de couverture)" ;;
esac
case "$check_line" in *" test "* | *" test") ko "make check lance encore « test » sans couverture" ;; *) ok "make check n'utilise plus test nu" ;; esac
grep -Eq '^precommit-run:' "$ROOT/Makefile" && ok "cible make precommit-run" || ko "cible make precommit-run absente"
exit "$fail"
