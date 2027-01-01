#!/usr/bin/env bash
# Tests de ci_changes.sh (détection), ci_aggregate.sh (agrégateur) - BE-008-a - et du workflow
# en parties (BE-078).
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

echo "== agrégateur : tests en parties (BE-008, BE-078) =="
parts() { agg success "tests:true:$1" "coverage:true:$2"; }
check "toutes les parties et la couverture vertes" ok "$(parts success success)"
for res in failure cancelled skipped; do
  check "une partie en $res" ko "$(parts $res skipped)"
  check "couverture combinée en $res" ko "$(parts success $res)"
done

echo "== étapes des parties (BE-078) =="
CHECKS="$HERE/../ci_checks.sh"
out="$(env -u BOUTIK_TEST_SHARD "$CHECKS" tests-shard 2>&1)"; rc=$?
check "partie sans BOUTIK_TEST_SHARD : refusée" "yes" \
  "$([ "$rc" -ne 0 ] && grep -q 'BOUTIK_TEST_SHARD' <<<"$out" && echo yes || echo no)"

echo "== mesures de couverture et étape tests (BE-078, revue QA) =="
STUBS="$TMP/stubs"
mkdir -p "$STUBS"
printf '#!/bin/sh\nexit 0\n' >"$STUBS/python"
cat >"$STUBS/coverage" <<'SH'
#!/bin/sh
[ "$1" = combine ] && printf '%s\n' "$COMBINE_SAYS"
exit 0
SH
printf '#!/bin/sh\necho "pytest $*"\nexit 1\n' >"$STUBS/pytest"
chmod +x "$STUBS"/*
combine() { # <ce qu'annonce coverage combine>
  COMBINE_SAYS="$1" BOUTIK_TEST_SHARD_DIR="$TMP/none" PATH="$STUBS:$PATH" \
    "$CHECKS" tests-combine >/dev/null 2>&1 && echo ok || echo ko
}
check "combinaison saine" ok "$(combine 'Combined 4 files')"
check "une mesure en erreur à la combinaison" ko "$(combine 'Combined 3 files, 1 file errored')"
check "avertissement de coverage sur une mesure" ko \
  "$(combine "CoverageWarning: Couldn't use data file 'coverage.2': file is not a database")"
out="$(PATH="$STUBS:$PATH" "$CHECKS" tests apps/un_test.py 2>&1)"; rc=$?
check "étape tests : rouge quand pytest l'est" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
check "étape tests : les arguments vont à pytest" "yes" \
  "$(grep -q 'pytest .*apps/un_test.py' <<<"$out" && echo yes || echo no)"
check "auto-test délégué : l'étape tests est éprouvée sur le test rouge" "yes" \
  "$(grep -qF 'expect_fail "étape tests rouge détectée" tests "test_ci_selftest_red|1 failed" "$RED_TEST"' \
    "$HERE/../ci_selftest.sh" && echo yes || echo no)"

echo "== workflow (BE-078) =="
WF="$HERE/../../../.github/workflows/backend.yml"
job() { awk -v j="  $1:" '$0 == j {on=1; next} /^  [a-z][a-z0-9-]*:$/ {on=0} on' "${2:-$WF}"; }
has() { grep -qF -- "$2" <<<"$(job "$1")" && echo yes || echo no; }
check "quatre parties" "yes" "$(has tests 'shard: [1, 2, 3, 4]')"
check "une partie rouge n'arrête pas les autres" "yes" "$(has tests 'fail-fast: false')"
check "nom de la partie dans le nom du job" "yes" "$(has tests 'name: Tests (partie ${{ matrix.shard }}/${{ strategy.job-total }})')"
check "nombre de parties lu sur la matrice" "yes" \
  "$(has tests 'BOUTIK_TEST_SHARD: ${{ matrix.shard }}/${{ strategy.job-total }}')"
check "PostGIS par partie" "yes" "$(has tests 'image: postgis/postgis:16-3.4')"
check "Redis par partie" "yes" "$(has tests 'image: redis:7-alpine')"
check "marge : limite de 20 minutes par partie" "yes" "$(has tests 'timeout-minutes: 20')"
check "mesures envoyées, absence = échec" "yes" "$(has tests 'if-no-files-found: error')"
check "couverture après les parties" "yes" "$(has coverage 'needs: [detect, tests]')"
# Ligne `run:` entière : un « || true » ajouté rendrait le job vert quoi que dise le contrôle.
runs() { grep -qFx -- "      - run: scripts/ci_checks.sh $2" <<<"$(job "$1" "$3")" && echo yes || echo no; }
check "partie : ligne run exacte" "yes" "$(runs tests tests-shard "$WF")"
check "couverture : contrôle puis combinaison" "yes" "$(runs coverage tests-combine "$WF")"
sed 's/ci_checks\.sh tests-combine$/& || true/' "$WF" >"$TMP/forced.yml"
check "un « || true » sur la combinaison est vu" "no" "$(runs coverage tests-combine "$TMP/forced.yml")"
check "couverture : limite de 15 minutes" "yes" "$(has coverage 'timeout-minutes: 15')"
check "couverture : seuil global inchangé" "yes" "$(has coverage 'COVERAGE_MIN: "90"')"
check "couverture : jamais forcée après une partie rouge" "no" "$(has coverage 'always()')"
for j in tests coverage; do
  check "$j : lancé aussi quand seul l'auto-test est attendu" "yes" \
    "$(has $j "needs.detect.outputs.backend == 'true' || needs.detect.outputs.selftest == 'true'")"
done
# Tout job du workflow doit être attendu par backend-ci-ok et transmis à l'agrégateur.
needs="$(job backend-ci-ok | sed -n 's/^    needs: \[\(.*\)\]$/\1/p' | tr -d ' ' | tr ',' '\n')"
jobs="$(awk '/^jobs:$/ {on=1; next} on && /^  [a-z][a-z0-9-]*:$/ {gsub(/[ :]/, ""); print}' "$WF")"
for j in $jobs; do
  [ "$j" = backend-ci-ok ] && continue
  check "backend-ci-ok attend $j" "yes" "$(grep -qx "$j" <<<"$needs" && echo yes || echo no)"
  check "backend-ci-ok juge le résultat de $j" "yes" "$(has backend-ci-ok "needs.$j.result")"
done
for name in tests coverage; do
  check "$name transmis à l'agrégateur" "yes" "$(has backend-ci-ok "\"$name:\$WANT_TESTS:")"
done
check "toute action externe est épinglée par empreinte" "" \
  "$(grep -E 'uses: [^.]' "$WF" | grep -vE '@[0-9a-f]{40} # v[0-9]' || true)"
check "chaque checkout sans identifiants persistants" \
  "$(grep -c 'uses: actions/checkout@' "$WF")" "$(grep -c 'persist-credentials: false' "$WF")"
check "droits : lecture seule, une seule déclaration" "1 yes" \
  "$(grep -c 'permissions:' "$WF") $(grep -A1 '^permissions:' "$WF" | grep -q 'contents: read' && echo yes || echo no)"
tolerated() { grep -q 'continue-on-error' "$1" && echo yes || echo no; }
check "aucun échec toléré (continue-on-error)" "no" "$(tolerated "$WF")"
sed 's/^    needs: \[detect, tests\]$/&\
    continue-on-error: true/' "$WF" >"$TMP/tolerant.yml"
check "un continue-on-error ajouté est vu" "yes" "$(tolerated "$TMP/tolerant.yml")"
check "aucun secret" "0" "$(grep -c 'secrets\.' "$WF")"

echo "== pip-audit hors ligne =="
CHECKS="$HERE/../ci_checks.sh"
out="$(PIP_AUDIT_PROBE_URL=http://127.0.0.1:9 PIP_AUDIT_PROBE_TIMEOUT=2 "$CHECKS" audit 2>&1)"; rc=$?
check "réseau indisponible : code non nul (jamais un succès)" "1" "$([ "$rc" -ne 0 ] && echo 1 || echo 0)"
check "réseau indisponible : message explicite" "yes" \
  "$(grep -q 'audit NON effectué' <<<"$out" && echo yes || echo no)"

echo
if [ "$fails" -eq 0 ]; then echo "CI SCRIPTS OK ($total cas)"; else echo "CI SCRIPTS KO : $fails/$total en échec"; exit 1; fi
