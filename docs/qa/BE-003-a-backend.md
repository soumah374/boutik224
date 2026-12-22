# Rapport QA BE-003-a – backend

**Date :** 2026-12-22
**Commit examiné :** 69ebbd0 (branche `fix/BE-003-a-conventions-api`, base main 80fe317)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit fix | Ordre respecté |
|--------------|-------------|------------|----------------|
| Limitation par défaut, 404/500/400 JSON, 429 unique, parse_error, details imbriqués, 429 OpenAPI, pagination, préfixe | b0b5a2e | 1cc26d1 | oui |
| `PermissionDenied` Django -> 403, exception inattendue -> `None`, 400 hors `/api/` inchangé | 1cc26d1 (même commit que le code) | 1cc26d1 | non (voir m-1) |

Preuve d'échec initiale présente et cohérente : oui (15 échecs listés, cohérents avec les tests du commit b0b5a2e ; les tests de pagination, de préfixe et de structure imbriquée passent d'emblée, ce que le handoff explique : ils verrouillent un comportement déjà correct). Aucun test existant modifié ou affaibli par le commit fix (ajouts uniquement).

Mutation (copie jetable hors dépôt) : clé anonyme sans IP -> 2 tests échouent ; Redis fail-closed -> `test_redis_outage_*` échoue ; message `parse_error` modifié -> échoue ; message du 500 modifié -> aucun test n'échoue (voir m-2).

## 2. Résultats automatiques
Exécutés dans un conteneur `boutik-be023-api`, worktree monté, base PostGIS dédiée.
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-fail-under=90` | 1035 passés, 1 échec hors périmètre (section 4) ; couverture 98,65 % |
| Lint / format | `ruff check . ; ruff format --check .` | OK (258 fichiers) |
| Typage | `mypy .` | OK (258 fichiers) |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` | aucun constat ; `pip-audit` absent de l'image, non exécuté |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular --validate` puis diff avec `openapi/schema.yml` | identique ; 28 opérations / 28 réponses 429 ; ajouts seulement (aucune suppression) |
| schemathesis | non lancé (API non démarrée) | - |

## 3. Couverture des constats
| Constat | Test qui le couvre | OK |
|---------|--------------------|----|
| B-1 limitation par défaut | `test_throttling.py` (IP, XFF avec/sans proxy de confiance, par compte indépendant de l'IP, quotas séparés, réinitialisation de fenêtre, sondes exemptées, panne Redis fail-open, vues OTP/verify/refresh à `throttle_classes == []`) | oui |
| B-2 404/500 HTML | `test_error_handlers.py` (404 sous `/api/`, 500 sans fuite + trace journalisée, 400 hôte, comportement inchangé hors `/api/`) | oui |
| M-1 `Throttled` natif / deux codes | `test_exceptions.py::test_native_throttled_*` | oui |
| M-2 détails imbriqués, `parse_error` | `test_nested_serializer_errors_*`, `test_api_exception_with_dict_detail_*`, `test_parse_error_message_is_french_*` | oui |
| M-3 pagination | `test_pagination.py` (défaut 20, plafond 100, `limit` invalide, curseur invalide -> 404, `previous`, parcours complet) | oui |
| M-4 préfixe `/api/v1` | `test_api_prefix.py` | oui |
| m-1, m-3, m-4, m-5 | assertions sur nombre d'éléments ; `MappingProxyType` ; branche testée ; docstring | oui |
| 429 dans le contrat | `test_openapi.py` + schéma régénéré identique | oui |
| Non-régression OTP/verify/refresh, liens courts | suite complète verte (tests de quotas OTP et de liens courts inchangés) | oui |
| m-2, m-6 | laissés de côté, justifiés (BE-004 ; historique git) | accepté |

## 4. Échec `test_signature_vectors_are_frozen_with_the_test_key`
Hors périmètre de BE-003-a (aucun fichier de `apps/shops` modifié ; échec identique sur main), mais l'hypothèse de départ est **inversée** :
- `config/settings/test.py` utilise bien `os.environ.setdefault("SHOP_QR_SIGNING_KEY", "test-only-shop-qr-signing-key-0123456789-qr")` et `compose.yaml` injecte `dev-only-insecure-shop-qr-signing-key-00` dans le conteneur `api`.
- Les vecteurs figés du test (`7.1.R6fmb...`) correspondent à la **clé de dev** : avec `-e SHOP_QR_SIGNING_KEY=dev-only-insecure-shop-qr-signing-key-00`, les 60 tests de `test_qr_hardening.py` passent. Sans variable (clé de `test.py`), le test échoue : obtenu `7.1.CCfDwrjbZ0UsAeGt7-H3Pg`.
- Conséquence : le test passe dans le conteneur compose du développeur de BE-023 et échoue partout ailleurs (CI, image nue, machine locale). Le défaut est dans le test (vecteurs calculés avec la mauvaise clé, nom du test trompeur), pas dans la configuration.
Suivi proposé sur BE-023 (voir section 6) : recalculer les vecteurs avec la clé de `test.py` et forcer cette clé dans le test (`settings.SHOP_QR_SIGNING_KEY = ...`) pour qu'il ne dépende plus de l'environnement.

## 5. Problèmes
### [MINEUR] m-1 – Tests ajoutés dans le commit de code
- **Où :** commit 1cc26d1, `test_exceptions.py` (403 Django, exception inattendue) et `test_error_handlers.py` (400 hors `/api/`).
- **Observé :** trois tests écrits avec le code, sans échec préalable documenté.
- **Attendu :** `test(...)` avant `fix(...)`. Les comportements sont néanmoins testés et les mutations échouent (sauf m-2).

### [MINEUR] m-2 – Message du 500 non verrouillé
- **Où :** `apps/core/tests/test_error_handlers.py` (test du 500).
- **Observé :** le test vérifie code, forme et absence de fuite, pas le texte ; changer le message ne casse aucun test.
- **Attendu :** assertion sur `message == "Erreur interne du serveur."`.

### [MINEUR] m-3 – Cas limites de `Throttled.wait` et d'ordre
- **Où :** `apps/core/exceptions.py` (`int(wait)` : une attente de 0,5 s donne `retry_after: 0`) ; `apps/core/api/schema_hooks.py:66` non couvert.
- **Observé :** arrondi par défaut ; en DRF les permissions (401/403) passent avant la limitation, donc les requêtes anonymes rejetées en 401 ne comptent pas dans le quota par IP (le quota OTP propre couvre l'authentification).
- **Attendu :** arrondi supérieur (`math.ceil`) ; décision documentée sur l'ordre.

## 6. Tâches de suivi proposées
- BE-023 : figer les vecteurs de signature avec la clé de `test.py` et ne plus dépendre de l'environnement (voir section 4).
- Ajouter `API_THROTTLE_ANON_PER_MINUTE`, `API_THROTTLE_USER_PER_MINUTE` à `backend/.env.example` (à la fusion avec BE-001-a) et exiger `TRUSTED_PROXY_COUNT` en production (BE-001-a).
- Frontend : gérer le 429 (`Retry-After`) sur toute route.
- Lancer `pip-audit`, `schemathesis` et `mutmut` (non disponibles dans cet environnement).
