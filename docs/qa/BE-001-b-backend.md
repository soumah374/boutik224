# Rapport QA BE-001-b – backend

**Date :** 2026-12-22
**Commit examiné :** b062344 (branche `fix/BE-001-b-bornes-demarrage-prod`, périmètre `fix/BE-001-a-demarrage-prod..HEAD` : 211029f, e3beb33, 6bdb0d0, b062344)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit fix | Ordre respecté |
|--------------|-------------|------------|----------------|
| M1 : bornes exactes des clés (49/50, 31/32, 9/10 distincts), Fernet | 211029f | aucun (code de BE-001-a déjà correct) | oui, cas particulier justifié par mutation |
| M2 : `DJANGO_ALLOWED_HOSTS` vide, `TRUSTED_PROXY_COUNT` invalide dans `base.py` | 211029f | aucun (idem) | idem |
| m1 : Celery sans `DJANGO_SETTINGS_MODULE` | e3beb33 | 6bdb0d0 | oui |

Preuve d'échec initiale présente et cohérente : oui.
- m1 : j'ai extrait e3beb33 seul et lancé `test_celery_settings.py` : 2 failed, 3 passed. `assert 0 != 0` (le worker démarre avec une clé de dev) et `'config.settings.dev' == 'config.settings.prod'`. Identique au handoff.
- M1/M2 (verts d'emblée) : preuve par mutation, refaite par moi (section 2).

## 2. Mutation (copie jetable hors dépôt, suite `test_production_startup.py`, 143 cas)
| Mutant | Résultat (relancé par la QA) |
|--------|------------------------------|
| longueur : `< min_length - 1` | 7 failed, tué |
| longueur : `<= min_length` | 8 failed, tué |
| `MIN_DISTINCT_CHARS` 10 -> 6 | 6 failed, tué |
| distincts : `<= MIN_DISTINCT_CHARS` | 5 failed, tué |
| `MIN_SECRET_KEY_LENGTH` 50 -> 32 | 2 failed, tué |
| `MIN_KEY_LENGTH` 32 -> 31 | 5 failed, tué |
| `MIN_KEY_LENGTH` 32 -> 33 | 11 failed, tué |
| hôtes : suppression de `not cleaned or` | 4 failed, tué |
| `0 <= count` -> `-1 <= count` | 2 failed, tué |
| `MAX_TRUSTED_PROXY_COUNT` 5 -> 6 | 2 failed, tué |
| `MAX_TRUSTED_PROXY_COUNT` 5 -> 4 | 2 failed, tué |
| `setdefault(..., "config.settings.dev")` (m1) | 2 failed (e3beb33), tué |

12 mutants sur 12 tués, dont les 3 de ma revue précédente. Les 143 cas passent sur le code non muté.

## 3. Résultats automatiques
Image `boutik-be001a`, worktree monté, PostGIS et Redis dédiés (réseau propre, supprimés ensuite), aucun `migrate`.
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov` | 1144 passed, couverture 99 % (3019 lignes, 42 manquantes ; `config/*` 100 %) |
| Lint / format | `ruff check .` ; `ruff format --check .` | propres (256 fichiers formatés) |
| Typage | `mypy .` | aucune erreur (256 fichiers) |
| Sécurité | `bandit -r .` | aucun constat |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` + diff | identique à `openapi/schema.yml` |

Le test QR `test_signature_vectors_are_frozen_with_the_test_key` passe avec `SHOP_QR_SIGNING_KEY` du compose (hors périmètre, corrigé par BE-002-a).

## 4. Couverture des critères
| Constat d'origine | Test | OK |
|-------------------|------|----|
| M1 seuils aux bornes (5 clés, Fernet, 50 vs 32, distincts) | `test_prod_refuses_a_key_one_character_below_its_minimum`, `..._accepts_a_key_exactly_at_its_minimum`, `test_prod_django_secret_key_boundary_is_50_not_32`, entrées Fernet, `..._nine_distinct_...`/`..._ten_distinct_...` | oui |
| M2 hôtes vides | `test_prod_refuses_empty_allowed_hosts` (`""`, `" "`, `" , "`, `",,"`), `..._a_missing_allowed_hosts` | oui |
| M2 proxy invalide hors prod | `test_base_refuses_an_invalid_trusted_proxy_count_outside_production` (6 valeurs), `..._accepts_...` (0, 3, 5), `..._defaults_to_zero` | oui |
| m1 Celery | `test_celery_settings.py` (5 tests : refus d'un environnement de dev, démarrage prod valide, module par défaut, variable explicite respectée, compose) | oui |

## 5. Analyse de m1 (`config/celery.py` -> prod par défaut)
- Compose de dev : le worker partage `*api-env`, qui fixe `config.settings.dev` (vérifié, testé). Aucun service beat dans le compose.
- Pytest (`pyproject.toml`), CI (`.github/workflows/backend.yml`, `scripts/ci_checks.sh`) : fixent `config.settings.test`. Le Makefile n'appelle pas Celery. `manage.py` reste en dev (outil de développement). La suite complète passe.
- Dockerfile : `CMD gunicorn config.wsgi`, aucune variable fixée ; un worker déployé à partir de l'image sans variable passe en prod (voulu).
- Risque d'exploitation : tout worker ou beat lancé hors compose sans la variable (poste de dev en local, déploiement existant) échoue désormais au démarrage avec `ImproperlyConfigured` si les clés et `TRUSTED_PROXY_COUNT` de production manquent. Échec fermé, documenté dans `.env.example` et le handoff. À annoncer dans les notes de déploiement.
- `DJANGO_SETTINGS_MODULE=` (vide) : `setdefault` ne remplace pas ; Django échoue (fermé). Acceptable.

## 6. Retouche ruff dans b062344
`test_base_accepts_a_valid_trusted_proxy_count` : paramètre `expected` renommé `count`, assertion réécrite `count == base.TRUSTED_PROXY_COUNT` (même comparaison, mêmes 3 cas, même appel). Rien d'affaibli. Elle est dans un commit `docs(...)` au lieu d'un commit de test (voir m1).

## 7. Problèmes
### [MINEUR] m1 – Retouche de test glissée dans un commit `docs`
- **Où :** commit b062344, `backend/apps/core/tests/test_production_startup.py:384-387`
- **Observé :** modification d'un test dans un commit `docs(tasks)`.
- **Attendu :** un commit `test(...)` ou `style(...)` distinct (Conventional Commits).

### [MINEUR] m2 – Test du compose fragile
- **Où :** `backend/apps/core/tests/test_celery_settings.py:67-68`
- **Observé :** `compose.read_text().split("worker:")[1]` et une chaîne exacte ; casse si le YAML est reformaté, ou si un autre texte contient « worker: ».
- **Attendu :** analyser le YAML (`yaml.safe_load`) et vérifier l'environnement résolu du service `worker`.

### [MINEUR] m3 – Pas de beat ni de note d'annonce du changement de défaut
- **Où :** `backend/compose.yaml`, `docs/handoffs/BE-001-b.md`
- **Observé :** le changement de défaut de Celery est documenté dans `.env.example`, mais aucune note de déploiement ni service beat de dev ne couvre le démarrage de beat.
- **Attendu :** reprise dans la tâche de durcissement du déploiement (compose de production, beat avec variable explicite), déjà proposée en suivi de BE-001-a.

## 8. Tâches de suivi proposées
- Test du compose par analyse YAML (m2).
- Inclure `DJANGO_SETTINGS_MODULE` explicite pour worker et beat dans la tâche de durcissement du déploiement, avec note de migration pour les déploiements existants (m3).
