# Rapport QA BE-001-a – backend

**Date :** 2026-12-22
**Commit examiné :** 26f9963 (branche `fix/BE-001-a-demarrage-prod`, 4 commits : 9acddbb docs, 47e2f9b test, a4eccf1 feat, 26f9963 docs)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Clés (longueur, entropie, dev/test, doublons), proxy, hôtes, DEBUG, `.env.example` | 47e2f9b (`test_production_startup.py`, `prod_env.py`) | a4eccf1 (`prod_checks.py`, `prod.py`, `base.py`, `.env.example`, conftest, 2 tests adaptés) | oui |

Preuve d'échec initiale présente et cohérente : **oui**. Reproduite : checkout de 47e2f9b dans un worktree jetable, `pytest apps/core/tests/test_production_startup.py` donne `73 failed, 30 passed`, comme annoncé. Le commit test ne touche que les deux fichiers de test ; aucun fichier de production n'y est modifié.

Mutation (à la main, sur `prod_checks.py`, 10 mutants, suite `test_production_startup.py`) : 6 tués (plafond du proxy 5 vers 6, suppression de `*`, suppression du contrôle de doublons, des marqueurs, de `PUBLISHED_KEYS`, de la validation dans `base.py`). 4 survivants, voir M1 et M2 : longueur minimale -1, seuil de caractères distincts 10 vers 6, `DJANGO_SECRET_KEY` 50 vers 32, `DJANGO_ALLOWED_HOSTS` vide accepté.

## 2. Résultats automatiques
Exécutés dans un conteneur de l'image `boutik-be001a`, worktree monté, base PostGIS dédiée (réseau et conteneur propres, supprimés ensuite). Aucun `migrate`.
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-report=term-missing` | 1099 passed, couverture totale 99 % ; `prod_checks.py` absent des lignes non couvertes |
| Lint / format | `ruff check . && ruff format --check .` | propre (255 fichiers) |
| Typage | `mypy .` | Success, 255 fichiers |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` | sans alerte |
| Audit des dépendances | `pip-audit` | non exécuté : absent de l'image (hors périmètre, aucune dépendance modifiée) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis diff | identique à `openapi/schema.yml` ; aucun endpoint touché |
| Bundle / Lighthouse / Playwright | | sans objet (backend) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Clés absentes, courtes, répétitives refusées | `test_prod_refuses_a_missing_secret` (6), `..._a_short_secret`, `..._a_low_entropy_secret` | oui (seuils exacts : voir M1) |
| Clés de dev, de test, publiées refusées | `test_prod_refuses_every_key_published_in_the_repository` (valeurs relues dans `compose.yaml` et `test.py`), `..._development_and_placeholder_markers`, `..._a_published_encryption_key_in_the_list`, `test_real_startup_refuses_development_keys` | oui |
| Clés distinctes entre elles | `test_prod_refuses_two_identical_secrets` (5), `..._equal_to_an_encryption_key`, `..._duplicated_encryption_keys` | oui |
| Messages sans valeur | `test_error_messages_never_contain_the_secret_value`, démarrage réel (stderr) ; relu : les messages ne citent que le nom du réglage | oui |
| `TRUSTED_PROXY_COUNT` obligatoire en prod, 0 à 5 | `test_prod_requires_an_explicit_trusted_proxy_count`, `..._invalid_...` (7 valeurs), `..._reasonable_...` (0, 1, 2, 5), `test_real_startup_requires_the_proxy_count` | oui |
| `TRUSTED_PROXY_COUNT` validé en dev et en test | aucun test direct (le mutant « base non validée » n'est tué que par les tests prod) | partiel (M2) |
| `DEBUG` faux en prod | `test_debug_is_false_in_prod_whatever_the_environment` (6), `test_real_startup_with_prod_settings_has_debug_false` (`django.setup()` en sous-processus) | oui |
| `.env.example` complet | `test_env_example_lists_every_variable_read_by_the_settings` (+ garde-fou du scan, valeurs vides, `DJANGO_SETTINGS_MODULE`, mention « obligatoire ») ; j'ai vérifié par grep qu'aucun `env(...)` hors `base.py`, `prod.py` et `dev.py` n'existe (dev.py ne lit que des variables déjà documentées) | oui |
| `DJANGO_ALLOWED_HOSTS` sans `*` | `test_prod_refuses_wildcard_allowed_hosts` (3) ; le cas vide n'est pas testé | partiel (M2) |

Modifications de tests existants : `conftest.py` (clés de production factices ajoutées à la fixture autouse), `test_metrics.py` et `test_openapi.py` (import via `import_prod`). Diff relu : aucune assertion supprimée ni affaiblie ; les appels `runpy` et `importlib` sont remplacés par un helper qui purge `config.settings.base` du cache, ce qui est plus strict (les anciens tests lisaient les clés de test sans le savoir). Les clés factices de `prod_env.py` ne portent aucun marqueur de dev et sont distinctes.

Constats laissés de côté (section 8 du handoff) : tous attribués ou justifiés. BE-012 M2 est suivi par BE-012-a (le rapport demandait de l'ajouter à BE-001-a ; le changement touche `accounts/services.py`, hors « démarrage sûr », et la décision de produit reste ouverte : justifié). BE-011 M2 vers BE-011-a, BE-010 M2 vers BE-010-a, BE-023 mineur B documenté, SETUP-01 M-1 déjà traité (`API_DOCS_ENABLED = False` en prod, testé). SETUP-01 m-4 : voir m3.

## 4. Problèmes
### [MAJEUR] M1 Seuils de longueur et d'entropie non épinglés par les tests
- **Où :** `backend/config/settings/prod_checks.py:10-12` ; `backend/apps/core/tests/test_production_startup.py:54-62`
- **Observé :** trois mutants survivent : `len(value) < min_length - 1`, `MIN_DISTINCT_CHARS = 6`, `MIN_SECRET_KEY_LENGTH = 32`. Le test « `DJANGO_SECRET_KEY` sous 50 caractères » utilise `"aZ3-kQ9xW" * 4` (36 caractères, 9 caractères distincts) : il est refusé pour entropie, pas pour longueur ; le seuil de 50 n'est donc pas testé. Les clés courtes de 9 caractères et la clé à 2 caractères distincts ne testent aucune limite.
- **Attendu :** tests aux bornes : `DJANGO_SECRET_KEY` de 49 refusée / 50 acceptée, autres clés de 31 refusée / 32 acceptée, clé de 9 caractères distincts refusée / 10 acceptée (clés aléatoires sans marqueur).
- **Reproduire :** dans une copie, `sed -i 's/MIN_SECRET_KEY_LENGTH = 50/MIN_SECRET_KEY_LENGTH = 32/' config/settings/prod_checks.py && pytest apps/core/tests/test_production_startup.py` : 103 passed.
- **Gravité :** MAJEUR (module de sécurité, cas limite non couvert ; le code est correct aujourd'hui).

### [MAJEUR] M2 Hôtes vides et validation hors production non testés
- **Où :** `backend/config/settings/prod_checks.py:98-102` ; `backend/config/settings/base.py` (ligne `TRUSTED_PROXY_COUNT`)
- **Observé :** le mutant « `DJANGO_ALLOWED_HOSTS` vide accepté » survit (le handoff annonce « vide ou `*` » ; seul `*` est testé). Aucun test ne vérifie que `base.py` (dev, test) refuse `TRUSTED_PROXY_COUNT=abc` ou `9`, alors que c'est un critère annoncé (section 6 du handoff).
- **Attendu :** un cas `DJANGO_ALLOWED_HOSTS=""` et `" , "` refusé ; un test d'import de `config.settings.base` avec une valeur invalide (et défaut 0 inchangé).
- **Reproduire :** supprimer `not cleaned or` dans `validate_allowed_hosts`, relancer le fichier de tests : 103 passed.
- **Gravité :** MAJEUR (cas limite non couvert ; comportement correct à la relecture).

### [MINEUR] m1 `config/celery.py` retombe sur les réglages de développement
- **Où :** `backend/config/celery.py:5`, `backend/manage.py`
- **Observé :** sans `DJANGO_SETTINGS_MODULE`, un worker Celery démarre en `dev` (DEBUG vrai, aucun des nouveaux contrôles). `.env.example` présente la variable commentée avec la valeur `config.settings.dev`.
- **Attendu :** documenter que la variable est obligatoire pour tous les processus de production (api, worker, beat), ou la rendre explicite dans le déploiement ; à traiter dans le correctif de déploiement (BE-011-a ou compose de production).

### [MINEUR] m2 Les clés Fernet publiées sont recopiées en dur
- **Où :** `backend/config/settings/prod_checks.py:30-36`
- **Observé :** liste manuelle de 3 clés, protégée par un test qui relit `compose.yaml` et `test.py` (bon garde-fou) ; une clé publiée ailleurs (autre fichier) ne serait pas vue.
- **Attendu :** acceptable ; noter le risque si un compose de production ou un `.env` de démonstration est ajouté.

### [MINEUR] m3 SETUP-01 m-4 sans tâche de suivi
- **Où :** `docs/tasks/backend-status.md`
- **Observé :** `SECURE_HSTS_INCLUDE_SUBDOMAINS` / `PRELOAD`, Dockerfile en root, `gunicorn` sans `--workers`, compose de production distinct, GDAL >= 3.9 (avertissement `gis.W001` constaté dans l'image) ne figurent dans aucune ligne du suivi (le handoff les range sous « autres correctifs »).
- **Attendu :** une tâche de durcissement de déploiement au suivi (peut absorber BE-011 M2).

## 5. Test `test_qr_hardening.py::test_signature_vectors_are_frozen_with_the_test_key`
Constat du développeur **confirmé**. Lancé dans l'image avec `config.settings.test` sans les clés du compose, il échoue (`7.1.R6fm...` attendu, `7.1.CCfD...` obtenu) : 1 failed, 59 passed ; avec l'environnement du compose (clé `dev-only-insecure-shop-qr-signing-key-00`), il passe. Cause : `test.py` utilise `os.environ.setdefault("SHOP_QR_SIGNING_KEY", ...)`, donc une variable déjà présente l'emporte sur la clé de test. **Hors périmètre de BE-001-a** : ni `test.py` ni le fichier de test ne sont modifiés par la branche, le défaut existe sur `main` (BE-023). Il n'a aucun lien avec les nouveaux contrôles de production. Classement : suivi, à corriger dans un correctif de BE-023 (forcer la clé de test dans `test.py` comme pour `PUBLIC_BASE_URL`, ou fixer la clé dans le test). Non compté dans les constats de cette tâche.

## 6. Tâches de suivi proposées
- Ajouter les tests aux bornes et les cas vides (M1, M2) ; tâche courte, peut être faite avec BE-003-a.
- Correctif BE-023 : rendre `test_signature_vectors_are_frozen_with_the_test_key` indépendant de l'environnement.
- Tâche de durcissement de déploiement : `DJANGO_SETTINGS_MODULE` explicite pour worker et beat, HSTS sous-domaines, utilisateur non root, workers gunicorn, compose de production, GDAL (m1, m3).
- Exploitation : `TRUSTED_PROXY_COUNT` devient obligatoire en production ; à communiquer avant tout déploiement.
