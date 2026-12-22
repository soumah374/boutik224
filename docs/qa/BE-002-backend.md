# Rapport QA BE-002 – backend (Outillage qualité et tests)

**Date :** 2026-12-21
**Commit examiné :** 1a31384 (revue rétroactive : BE-002 a été réalisée en partie sous SETUP-01, complétée par le Makefile (9c4a0ff, PR #6) et la CI (BE-008))
**VERDICT : REJETÉ**
BLOQUANT : 2 · MAJEUR : 3 · MINEUR : 7

Périmètre : écart entre l'état du dépôt et le bloc BE-002 de la liste des tâches backend. La revue SETUP-01 n'est pas refaite. Les résultats déjà établis sur ce même commit par la revue BE-008 (880 tests, couverture 98,44 %, ruff, mypy, bandit, pip-audit, migrations et schéma OK ; `ci_selftest.sh` OK) sont repris sans relance, sauf ceux que j'ai aussi exécutés ci-dessous.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Outillage (pytest, ruff, mypy, bandit) | livré sous SETUP-01 (revue SETUP-01 non refaite) | idem | non applicable |
| Makefile (test, lint, typecheck) | aucun (chore) | 9c4a0ff `chore: ajoute un Makefile` | non applicable (pas de test possible) |
| Test volontairement faux (chaîne de tests) | aucun commit dédié à BE-002 ; équivalent livré par BE-008 (`backend/scripts/ci_selftest.sh`) | BE-008 | hors tâche |
| Factory par module | absent | absent | NON : jamais écrit |

Il n'existe pas de handoff BE-002 propre (le suivi renvoie à `docs/handoffs/SETUP-01.md`, qui parle de « 11 apps » alors que `backend/apps/` contient 12 dossiers d'apps : accounts, ambassadors, backoffice, campaigns, core, listings, loyalty, payments, referentials, search, shops, trust). Pas de preuve d'échec initiale propre à BE-002.

## 2. Résultats automatiques
Pile isolée (db, redis, api ; `COMPOSE_PROJECT_NAME=boutik-qa002`), code monté depuis le worktree.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests (critère littéral) | `make test` | 880 passed, 2 warnings (45,8 s) ; `make test-fresh` : 880 passed (48,6 s) |
| Lint (critère littéral) | `make lint` | « All checks passed! », code 0 |
| Typage (critère littéral) | `make typecheck` | « Success: no issues found in 247 source files » (une note `annotation-unchecked` dans `apps/core/tests/test_request_id.py:89`) |
| Seuil de couverture par défaut | `make cov ARGS="--cov-fail-under=99.9 -q"` | 880 passed, couverture 98,44 %, échec « Required test coverage of 99.9% not reached » : le seuil n'agit que s'il est passé en argument ; aucun `fail_under` n'est configuré |
| Cibles de `make check` | `make -n check` | lint, format-check, typecheck, bandit, migrations, schéma, puis `pytest` nu : ni `--cov`, ni seuil, ni pip-audit |
| Bandit, effet de `[tool.bandit]` | `bandit -r apps -q` puis `bandit -r apps -q -c pyproject.toml` | 1240 résultats sans `-c` (tests inclus), 0 avec `-c` : la section est valide mais inutilisée par le Makefile et `ci_checks.sh`, qui excluent les tests par `-x` ; commande réelle `bandit -q -r apps config -x "*/tests/*"` : code 0 |
| Garde-fou réseau | test jetable (`requests.get` vers `127.0.0.1:9` fermé et `example.invalid`, sans `responses`) | 2 passed : une vraie tentative de connexion (`ConnectionError`) et une vraie résolution DNS sont faites, rien ne les bloque. Test et dossier supprimés, `git status` propre |
| Création des objets de test | `grep` | 71 `objects.create`/`create_user(` dans `apps/*/tests` ; helpers locaux (`make_pro`, `make_refs` dans `apps/shops/tests/helpers.py`, `make_log` dans `apps/core/tests/test_sms_dispatch.py:164`) ; aucune classe `factory.Factory` |
| Données reprises de BE-008 (non relancées) | — | couverture 98,44 %, ruff format, pip-audit, migrations, schéma OK ; `ci_selftest.sh` OK |
| Contrat OpenAPI / Bundle / Playwright | — | hors périmètre BE-002 |

Décompte vérifié : 9 `noqa` (hors migrations), 6 `type: ignore`, 2 `pragma: no cover`, aucun `skip`/`xfail` de test.

## 3. Couverture des critères d'acceptation
| Critère | Test / preuve | OK |
|---------|---------------|----|
| Description : pytest, pytest-django, factory_boy, pytest-cov, freezegun, responses | `backend/pyproject.toml:25-38` ; uv.lock (pytest 9.2.0, pytest-django 4.14.0, pytest-cov 7.1.0, factory-boy 3.3.3, freezegun 1.5.5, responses 0.26.3) ; factory_boy déclaré mais jamais importé | partiel |
| Description : ruff, mypy (django-stubs), bandit | `pyproject.toml` ; ruff 0.17.8, mypy 2.4.1, django-stubs 6.1.3, DRF stubs 3.18.2, bandit 1.9.4 ; plugins `mypy_django_plugin` et `mypy_drf_plugin` actifs | oui (mypy peu strict, M3) |
| Description : hooks pre-commit | aucun `.pre-commit-config.yaml` (worktree), `core.hooksPath` non défini (worktree et dépôt principal), `.git/hooks` ne contient que des `.sample`, `pre-commit` absent de pyproject et uv.lock, aucune cible make | NON |
| Description : commandes make test, lint, typecheck | `Makefile:73`, `82`, `92` | oui |
| Critère : make test, make lint, make typecheck passent | exécutés ci-dessus | oui |
| Critère : seuil de couverture 90 % configuré | configuré uniquement dans `backend/scripts/ci_checks.sh:29` et le job `tests` de `.github/workflows/backend.yml` (`COVERAGE_MIN: "90"`) ; absent de `pyproject.toml` (`[tool.coverage.run]` seul, lignes 48-50) et de `make test`/`cov`/`check` | partiel (M1) |
| Test : un test volontairement faux échoue puis passe | `ci_selftest.sh` (BE-008) : OK, mais non lancé par la CI ni par make | oui, hors tâche (m1) |
| Test : une factory par module | aucune | NON |

## 4. Problèmes

### [BLOQUANT] B1 – Aucun hook pre-commit
- **Où :** racine du dépôt (fichier attendu `.pre-commit-config.yaml`) ; `backend/pyproject.toml:25-38` ; `Makefile`
- **Observé :** aucune configuration, aucun hook installé, aucune dépendance, aucune cible make, aucune mention dans CLAUDE.md.
- **Attendu :** la description de BE-002 exige des hooks pre-commit (au minimum ruff, ruff format, mypy, bandit) et un moyen de les installer. Un livrable explicite de la tâche est absent. Sans lui, le contrôle local avant commit repose sur la discipline individuelle.
- **Reproduire :** `find . -name ".pre-commit*" -not -path "./.git/*"` (vide) ; `git config core.hooksPath` (vide).

### [BLOQUANT] B2 – Aucune factory factory_boy, test « une factory par module » non satisfait
- **Où :** `backend/pyproject.toml:29` (dépendance déclarée), `backend/apps/*/tests/`
- **Observé :** aucune factory dans les 12 apps ; `factory_boy` n'est importé nulle part. Les tests créent leurs données à la main (71 appels `objects.create`/`create_user`, helpers locaux non réutilisables entre apps). Les modèles réels existent pour accounts, shops, referentials et core.
- **Attendu :** une factory par module ayant des modèles, avec son test (le test attendu par la tâche), pour que les tâches suivantes les réutilisent. Je n'exige pas de factory pour les 8 apps dont `models.py` est vide (ambassadors, backoffice, campaigns, listings, loyalty, payments, search, trust), seulement pour accounts, core, referentials, shops.
- **Reproduire :** `grep -rn "import factory" backend --include=*.py` (vide) ; `find backend/apps -iname '*factor*'` (vide).

### [MAJEUR] M1 – Seuil de couverture non appliqué en local ni par `make check`
- **Où :** `backend/pyproject.toml:48` ; `Makefile:73-80` et `101` ; `backend/scripts/ci_checks.sh:29`
- **Observé :** pas de `[tool.coverage.report] fail_under`, pas de `branch = true`. `make test` lance `pytest` sans couverture. `make cov` mesure sans seuil. `make check`, présenté dans CLAUDE.md comme « tout ce qu'exige la définition de terminé », exécute `pytest` nu : il ne mesure pas la couverture et n'exécute pas pip-audit. Seule la CI applique 90 %. Le critère est donc rempli côté CI, mais pas dans la configuration du projet ni dans la commande de référence. Je ne le classe pas BLOQUANT parce que le seuil est effectivement configuré et appliqué en CI (revue BE-008 : 98,44 %).
- **Attendu :** `fail_under = 90` (et `branch = true`) dans pyproject, repris par `make check`, pip-audit ajouté ou la CLAUDE.md corrigée.
- **Reproduire :** `make -n check | tail -1` affiche `pytest` sans option ; `make cov ARGS="--cov-fail-under=99.9 -q"` échoue seulement à cause de l'argument.

### [MAJEUR] M2 – Aucun garde-fou contre les appels réseau réels en test
- **Où :** `backend/conftest.py`, `backend/pyproject.toml:45`, `backend/apps/core/sms_adapters.py`
- **Observé :** ni `pytest-socket` ni équivalent. `responses` n'agit que sous `@responses.activate` (31 usages). Un test sans mock fait une vraie connexion et une vraie résolution DNS (prouvé : 2 tentatives réelles, test jetable supprimé). `apps/accounts/tests/test_otp_sms_failover.py` démarre aussi un vrai `http.server` local. Atténuation : `config/settings/test.py` force `SMS_PROVIDERS = ["memory"]` et un faux Redis.
- **Attendu :** règle de CLAUDE.md « aucun appel réel à un service externe dans les tests » appliquée techniquement (blocage des sockets sauf localhost, ou `responses` en mode strict).
- **Reproduire :** test sans mock appelant `requests.get("http://example.invalid/")` : il tente la résolution DNS au lieu d'échouer sur un blocage.

### [MAJEUR] M3 – mypy loin du mode strict
- **Où :** `backend/pyproject.toml:65-70`
- **Observé :** seulement `strict_optional` et `warn_unused_ignores`. Pas de `disallow_untyped_defs`, `check_untyped_defs`, `warn_return_any`. mypy signale lui-même que des corps de fonctions non typées ne sont pas vérifiés (note `annotation-unchecked`). Le critère « mypy (django-stubs) » est rempli, mais « Success » est peu probant.
- **Attendu :** au moins `check_untyped_defs` ; strict progressif pour le code applicatif.
- **Reproduire :** `make typecheck` (la note apparaît).

### [MINEUR] m1 – `ci_selftest.sh` n'est lancé par aucun job ni cible make
- **Où :** `backend/scripts/ci_selftest.sh`, `.github/workflows/backend.yml`. Le test « volontairement faux » (B4 de ma phase 1) existe et a passé en revue BE-008 : rétrogradé. Reste qu'aucune automatisation ne le rejoue.

### [MINEUR] m2 – `[tool.bandit]` inutilisé
- **Où :** `backend/pyproject.toml:79` ; `Makefile:95-96`, `ci_checks.sh` (`-x "*/tests/*"` sans `-c`). La section est valide (0 résultat avec `-c`) mais doublonne avec `-x`.

### [MINEUR] m3 – `--reuse-db` et bases périmées
- **Où :** `backend/pyproject.toml:45`. Après un changement de migration ou de branche, `make test` peut échouer sur un schéma périmé (déjà rencontré, `docs/handoffs/BE-004.md:40`). Contourné par `make test-fresh`, documenté dans CLAUDE.md. Non reproduit ici (pas de changement de branche).

### [MINEUR] m4 – `noqa` pour des règles non activées
- **Où :** `backend/apps/core/exceptions.py:23` (RUF012), `backend/apps/core/log_filters.py:110` et `backend/apps/accounts/tests/test_otp_sms_failover.py:100` (N802). `select` de ruff (`pyproject.toml:58`) n'inclut ni RUF ni N. Les 6 autres `noqa` sont utiles (F403, F401, E402, E731).

### [MINEUR] m5 – `pragma: no cover` inutile dans un test
- **Où :** `backend/apps/core/tests/test_exceptions.py:24` (fichier déjà dans `omit`). L'autre (`apps/core/exceptions.py:65`) est justifié.

### [MINEUR] m6 – 6 `type: ignore` sans justification écrite
- **Où :** `apps/core/log_filters.py:111`, `apps/core/middleware.py:38`, `apps/accounts/services.py:212` et `:220`, `apps/accounts/authentication.py:45`, `apps/referentials/selectors.py:22`. Tous portent un code d'erreur, `warn_unused_ignores` est actif.

### [MINEUR] m7 – Pas de handoff BE-002 ni de preuve de la tâche
- **Où :** `docs/handoffs/` (SETUP-01 cité à la place), `docs/handoffs/SETUP-01.md` (« 11 apps » au lieu de 12 dossiers). La traçabilité de BE-002 repose sur un handoff d'une autre tâche.

## 5. Tâches de suivi proposées
- **BE-002-a (déjà au suivi) :** hooks pre-commit, factories, seuil de 90 % dans `make check`, blocage réseau. Son existence ne remplit pas les critères de BE-002 : B1 et B2 restent BLOQUANT tant qu'elle n'est pas livrée et revue. Elle doit aussi couvrir M1 (`fail_under` et `branch` dans pyproject, pip-audit ou correction de CLAUDE.md) et M2.
- M3 : activer `check_untyped_defs`, puis un mode strict progressif.
- m1 : lancer `ci_selftest.sh` dans la CI ou via une cible make dédiée.
- m2 à m7 : nettoyage mineur (choisir `-x` ou `-c` pour bandit, retirer les `noqa` et le `pragma` inutiles, commenter les `type: ignore`, rédiger le handoff BE-002).

## Points non vérifiés
- Comportement de `--reuse-db` après un changement de branche (pas de bascule faite).
- Existence réelle des versions du lock sur PyPI (conformes aux plages du pyproject).
- Présence éventuelle de hooks locaux hors dépôt sur la machine du développeur.
- Résultats de pip-audit, ruff format et `ci_selftest.sh` : repris de la revue BE-008, non relancés.
