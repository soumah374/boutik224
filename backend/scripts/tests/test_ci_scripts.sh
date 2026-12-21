#!/usr/bin/env bash
# Tests de ci_changes.sh (détection) et ci_aggregate.sh (agrégateur) - BE-008-a.
# Aucun effet sur le dépôt : chaque cas travaille dans un dépôt git temporaire.
# Usage : backend/scripts/tests/test_ci_scripts.sh   (prérequis : bash, git)
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CHANGES="$HERE/../ci_changes.sh"
AGG="$HERE/../ci_aggregate.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
fails=0
total=0

check() { # <libellé> <attendu> <obtenu>
  total=$((total + 1))
  if [ "$2" = "$3" ]; then printf '  OK   %s\n' "$1"; else
    printf '  FAIL %s\n       attendu : %s\n       obtenu  : %s\n' "$1" "$2" "$3"
    fails=$((fails + 1))
  fi
}

new_repo() { # crée $TMP/repo avec un commit de base ; remplit $BASE
  rm -rf "$TMP/repo"
  git init -q -b main "$TMP/repo"
  cd "$TMP/repo" || exit 1
  git config user.email t@example.invalid
  git config user.name t
  mkdir -p backend/apps backend/scripts backend/ci openapi docs .github/workflows .github/actions/setup-backend frontend
  for f in backend/apps/a.py backend/scripts/s.sh backend/ci/i.txt openapi/schema.yml docs/d.md \
    .github/workflows/backend.yml .github/workflows/other.yml .github/actions/setup-backend/action.yml \
    frontend/f.ts README.md; do echo "$f" >"$f"; done
  git add -A && git commit -q -m base
  BASE="$(git rev-parse HEAD)"
  git checkout -q -b pr
}

commit_all() { git add -A && git commit -q -m change; HEADSHA="$(git rev-parse HEAD)"; }

detect() { # sortie compacte « backend/audit/selftest » pour la PR courante
  "$CHANGES" pull_request "$BASE" "$HEADSHA" 2>/dev/null | tr '\n' ' ' | sed 's/ $//'
}

echo "== détection (pull_request) =="
new_repo; echo x >>docs/d.md; echo x >>README.md; echo x >>frontend/f.ts; commit_all
check "docs et frontend seuls : rien à contrôler" "backend=false audit=false selftest=false" "$(detect)"

new_repo; echo x >>backend/apps/a.py; commit_all
check "backend seul" "backend=true audit=true selftest=false" "$(detect)"

new_repo; echo x >>openapi/schema.yml; commit_all
check "openapi seul" "backend=true audit=true selftest=false" "$(detect)"

new_repo; echo x >>.github/workflows/backend.yml; commit_all
check "workflow backend seul (lance aussi l'auto-test)" "backend=true audit=true selftest=true" "$(detect)"

new_repo; echo x >>.github/workflows/other.yml; commit_all
check "autre workflow : rien à contrôler" "backend=false audit=false selftest=false" "$(detect)"

new_repo; echo x >>.github/actions/setup-backend/action.yml; commit_all
check "action composite (lance aussi l'auto-test)" "backend=true audit=true selftest=true" "$(detect)"

new_repo; echo x >>backend/scripts/s.sh; commit_all
check "scripts backend (auto-test)" "backend=true audit=true selftest=true" "$(detect)"

new_repo; echo x >>backend/ci/i.txt; commit_all
check "ci/pip-audit-ignore (auto-test)" "backend=true audit=true selftest=true" "$(detect)"

new_repo; echo x >>docs/d.md; echo x >>backend/apps/a.py; commit_all
check "mélange docs + backend" "backend=true audit=true selftest=false" "$(detect)"

new_repo; git mv backend/apps/a.py docs/a.py; commit_all
check "fichier renommé de backend vers docs (ancien chemin compté)" "backend=true audit=true selftest=false" "$(detect)"

new_repo; git mv docs/d.md backend/d.md; commit_all
check "fichier renommé de docs vers backend" "backend=true audit=true selftest=false" "$(detect)"

new_repo; git mv docs/d.md README2.md; commit_all
check "renommage hors backend" "backend=false audit=false selftest=false" "$(detect)"

new_repo; git rm -q openapi/schema.yml; commit_all
check "suppression d'un fichier openapi" "backend=true audit=true selftest=false" "$(detect)"

new_repo; git rm -q docs/d.md; commit_all
check "suppression d'un fichier docs" "backend=false audit=false selftest=false" "$(detect)"

new_repo; touch "backend/apps/nom avec espace é.py"; commit_all
check "nom de fichier avec espace et accent" "backend=true audit=true selftest=false" "$(detect)"

new_repo; git checkout -q main; echo x >>backend/apps/a.py; git commit -qam "main avance"; git checkout -q pr
echo x >>docs/d.md; commit_all
NEWBASE="$(git rev-parse main)"
check "base avancée : seuls les changements de la PR comptent" "backend=false audit=false selftest=false" \
  "$("$CHANGES" pull_request "$NEWBASE" "$HEADSHA" 2>/dev/null | tr '\n' ' ' | sed 's/ $//')"

echo "== détection : échecs (code non nul, rien sur stdout) =="
new_repo; echo x >>docs/d.md; commit_all
out="$("$CHANGES" pull_request 0000000000000000000000000000000000000001 "$HEADSHA" 2>/dev/null)"; rc=$?
check "sha de base introuvable : code non nul" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
check "sha de base introuvable : stdout vide" "" "$out"
out="$("$CHANGES" pull_request "" "$HEADSHA" 2>/dev/null)"; rc=$?
check "sha vide : code non nul" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
out="$("$CHANGES" pull_request "$BASE" 2>/dev/null)"; rc=$?
check "sha de tête absent : code non nul" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
out="$(cd "$TMP" && "$CHANGES" pull_request "$BASE" "$HEADSHA" 2>/dev/null)"; rc=$?
check "hors dépôt git : code non nul" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
check "hors dépôt git : stdout vide" "" "$out"
out="$("$CHANGES" evenement_inconnu 2>/dev/null)"; rc=$?
check "événement inconnu : code non nul" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"

echo "== détection : autres événements =="
cd "$TMP" || exit 1
ev() { "$CHANGES" "$1" 2>/dev/null | tr '\n' ' ' | sed 's/ $//'; }
check "push sur main : tout sauf l'auto-test" "backend=true audit=true selftest=false" "$(ev push)"
check "schedule : audit et auto-test seulement" "backend=false audit=true selftest=true" "$(ev schedule)"
check "workflow_dispatch : tout" "backend=true audit=true selftest=true" "$(ev workflow_dispatch)"

echo "== agrégateur =="
JOBS_T="lint:true:success tests:true:success audit:true:success"
agg() { "$AGG" "$@" >/dev/null 2>&1 && echo ok || echo ko; }
check "tout attendu et vert" ok "$(agg success $JOBS_T)"
check "tout sauté volontairement" ok "$(agg success lint:false:skipped tests:false:skipped)"
check "audit seul (schedule) : le reste sauté volontairement" ok \
  "$(agg success lint:false:skipped tests:false:skipped audit:true:success selftest:true:success)"
check "job non attendu mais vert" ok "$(agg success lint:false:success)"
for res in failure cancelled skipped; do
  check "job attendu en $res" ko "$(agg success lint:true:success tests:true:$res)"
done
for res in failure cancelled; do
  check "job non attendu en $res" ko "$(agg success lint:false:$res)"
done
for res in failure cancelled skipped ""; do
  check "détection en '$res' (jobs sautés en cascade)" ko "$(agg "$res" lint:false:skipped tests:false:skipped)"
done
check "résultat inconnu" ko "$(agg success lint:true:bizarre)"
check "attendu vide (sortie de détection absente)" ko "$(agg success lint::skipped)"
check "aucun argument" ko "$(agg)"
msg="$("$AGG" success lint:false:skipped 2>&1)"
check "message du saut volontaire" "yes" "$(grep -q 'sauté volontairement' <<<"$msg" && echo yes || echo no)"

echo "== pip-audit hors ligne =="
CHECKS="$HERE/../ci_checks.sh"
out="$(PIP_AUDIT_PROBE_URL=http://127.0.0.1:9 PIP_AUDIT_PROBE_TIMEOUT=2 "$CHECKS" audit 2>&1)"; rc=$?
check "réseau indisponible : code non nul (jamais un succès)" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
check "réseau indisponible : message explicite" "yes" \
  "$(grep -q 'audit NON effectué' <<<"$out" && echo yes || echo no)"

echo
if [ "$fails" -eq 0 ]; then echo "CI SCRIPTS OK ($total cas)"; else echo "CI SCRIPTS KO : $fails/$total en échec"; exit 1; fi
