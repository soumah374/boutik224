# Rapport QA BE-013-a – backend

**Date :** 2026-12-22
**Commit examiné :** 09e7a1c (tests 45feddc), branche `fix/BE-013-a-codes-401-contrat`, comparée à `origin/main` (7390e56)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Codes 401 unifiés, exemples OpenAPI | 45feddc | 09e7a1c | oui |

Rejeu RED (copie jetable du commit 45feddc, code de `main`) : **12 failed, 55 passed**, liste identique à celle du handoff (5 tests `test_auth_error_codes`, 2 `test_logout_devices_api`, 4 `test_openapi_auth_errors`, `test_openapi::test_committed_schema_is_up_to_date`). Preuve cohérente : oui.

Tests modifiés :
- `test_logout_devices_api.py` : `token_not_valid` -> `invalid_token` et l'ensemble toléré `{not_authenticated, token_not_valid}` est remplacé par un code exact selon le cas. Justifié et plus strict, rien n'est affaibli.
- Dans le commit fix (09e7a1c), `test_auth_error_codes.py` et `test_openapi_auth_errors.py` ont été retouchés (voir M-mineur 1).

## 2. Résultats automatiques (Docker, image qa021c-api, PostGIS)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov --cov-report=term-missing` | 1515 passed, 3 failed (préexistants, voir §4) ; couverture 98,18 % (seuil 90) ; authentication.py 96 %, schema_hooks.py 95 % |
| Lint / format | `ruff check .` / `ruff format --check .` | OK / 307 fichiers formatés |
| Typage | `mypy .` | Aucune erreur (307 fichiers) |
| Sécurité | `bandit -r .` | code retour 0 |
| Migrations | `makemigrations --check --dry-run` (settings test) | No changes detected |
| Contrat OpenAPI | `test_committed_schema_is_up_to_date` | vert sur la branche (rouge sur `main`) |

## 3. Couverture des critères d'acceptation
| Critère | Test | OK |
|---------|------|----|
| En-tête absent / non Bearer -> `not_authenticated` | `test_missing_header_is_not_authenticated`, `test_non_bearer_scheme_is_not_authenticated` | oui |
| Expiré, révoqué, forgé, autre clé, refresh en access -> `invalid_token`, message neutre identique | tests `*_is_invalid_token`, `test_all_refused_tokens_share_the_same_body` | oui |
| Compte inactif, appareil révoqué | probe QA (voir ci-dessous) ; appareil révoqué couvert par logout ; compte inactif couvert par les tests BE-013 | oui |
| Opérations protégées documentent les deux 401 | `test_every_protected_operation_documents_both_401_codes` | oui (voir M2) |
| `token_not_valid` absent du schéma | `test_schema_never_mentions_token_not_valid` | oui |
| Exemples des appareils plats, curseurs plausibles | `test_devices_examples_are_flat_pages_with_coherent_cursors`, `test_paginated_component_examples_are_clean` | oui |
| Constantes dupliquées égales | `test_refresh_and_access_share_code_and_message` | oui |

Sonde QA (test jetable, supprimé) : jeton expiré, forgé, signature altérée, `alg:none`, 100 000 caractères, refresh en access, compte inactif, appareil révoqué renvoient tous 401 avec **exactement le même corps** `{"code":"invalid_token","message":"Session invalide ou expirée. Reconnectez-vous.","details":{}}` et le même en-tête `WWW-Authenticate: Bearer realm="api"` (aucune cause divulguée). Absent / `Token abc` -> `not_authenticated`.

Constantes dupliquées : le test compare `errors.InvalidTokenError.code/message` aux constantes d'`authentication.py` (import tardif dans le test, donc sans cycle) ; si l'une dérive, il échoue. Robuste. Il ne vérifie pas que `/auth/refresh/` émet bien ce code, mais les tests de refresh de BE-013 le font.

Schéma : diff `openapi/schema.yml` vs `main` entièrement expliqué (31 opérations des deux côtés, aucune ajoutée ni retirée) : 401 enrichi (description + 2 exemples) sur chaque opération protégée ; exemples des appareils (`AppareilCourant`, `AppareilRévoqué`, plats) ; composant `PaginatedDeviceList` (exemples `next`/`previous`) ; 429 ajouté sur `GET /media/{media_id}/` et `POST /media/{media_id}/complete/` : écart préexistant réel (`test_committed_schema_is_up_to_date` rouge sur `main`, vérifié). Opérations réellement publiques (`/auth/otp/`, `/auth/refresh/`, `/auth/verify/`, `/health/`, `/ref/*`, `GET /shops/{id}/`) : inchangées.

## 4. Problèmes
### [MAJEUR] M1 – En-tête `Authorization: Bearer` mal formé : code `error` et `details` imbriqués
- **Où :** `backend/apps/accounts/authentication.py` (classe `DeviceJWTAuthentication`, pas de surcharge de `get_raw_token`)
- **Observé :** `Authorization: Bearer` (sans jeton) ou `Bearer a b c` -> 401 `{"code":"error","message":"Informations d'authentification incorrectes.","details":{"detail":"Authorization header must contain two space-delimited values","code":"bad_authorization_header"}}`. Code non documenté, message différent, détail interne exposé.
- **Attendu :** `invalid_token` avec le message neutre (ou `not_authenticated`), jamais `error`. Le déclencheur de refresh du frontend (`not_authenticated` / `invalid_token`) ne reconnaît pas ce cas.
- **Reproduire :** `curl -H 'Authorization: Bearer' http://localhost:8000/api/v1/auth/devices/`. Comportement probablement identique sur `main` (non régression) mais incohérent avec l'objectif « tout jeton refusé = invalid_token ».

### [MAJEUR] M2 – 401 Bearer documentés sur deux routes publiques `/q/{token}/` et `/s/{code}/`
- **Où :** `backend/apps/core/api/schema_hooks.py:86-107` (`_is_public` ne teste que `security: [{}]`) ; `openapi/schema.yml` opérations `shops_qr_link` et `shops_short_link`.
- **Observé :** ces vues sont `AllowAny` sans authentification (`backend/apps/shops/api/qr_views.py:144-145`) mais le schéma leur déclare 401/403 ; le correctif y ajoute désormais la description « tenter `POST /auth/refresh/` » et les deux exemples `not_authenticated`/`invalid_token`. Faux : elles ne répondent jamais 401. Le test de schéma ne les détecte pas (même définition de « protégé »).
- **Attendu :** pas de 401/403 sur des routes publiques ; `_is_public` doit aussi reconnaître l'absence d'authentification.
- **Reproduire :** `grep -n "shops_short_link" -A40 openapi/schema.yml | grep 401`.

### [MINEUR] m1 – Tests retouchés dans le commit fix
`test_auth_error_codes.py` (retrait de `"expir"` de `CAUSES`, justifié car le message contient « expirée ») et `test_openapi_auth_errors.py` (test des appareils réécrit pour les nouveaux noms d'exemples) ont été modifiés dans 09e7a1c ; le test d'égalité des constantes a été ajouté dans ce même commit sans phase rouge. Sans effet d'affaiblissement constaté, mais l'ordre test-puis-code n'est pas strict pour ces trois points.

### [MINEUR] m2 – Écart de temps de réponse
Un jeton à signature valide mais révoqué ou de compte inactif coûte une requête SQL (~12-17 ms) contre ~0,7 ms pour un jeton mal signé (mesure dans Docker émulé). Seul un détenteur d'un jeton signé le perçoit ; hérité de BE-013 (choix assumé, vérification à chaque requête). Pas d'action requise.

### [MINEUR] m3 – Aucun test dédié aux comptes inactifs ou à l'appareil révoqué hors logout dans les nouveaux tests
Couverts ailleurs (BE-013) mais pas avec l'assertion du corps exact. À ajouter à `test_all_refused_tokens_share_the_same_body`.

### Échecs préexistants sur `origin/main` (hors tâche, `main` est rouge)
Vérifiés sur une copie propre de `origin/main` : 4 échecs (3 ci-dessous + `test_committed_schema_is_up_to_date`, résorbé par cette branche).
1. `test_every_app_with_models_has_a_factories_module[listings]` : `apps/listings/tests/factories.py` absent de `main`. **Vraie anomalie à corriger hors de cette tâche.**
2. `test_real_startup_with_prod_settings_has_debug_false` : **régression réelle, pas l'environnement.** `boot_prod()` (`apps/core/tests/prod_env.py`) n'injecte que `PROD_ENV`, qui ne contient plus les variables S3 exigées par `prod.py` depuis BE-021 (`ImproperlyConfigured: Set the S3_BUCKET`). Il manque `S3_*` et `MEDIA_PUBLIC_BASE_URL` dans `PROD_ENV`.
3. `test_env_example_lists_every_variable_read_by_the_settings` : `backend/.env.example` ne documente pas `API_THROTTLE_ANON_PER_MINUTE`, `API_THROTTLE_USER_PER_MINUTE`, `MEDIA_RETRY_WINDOW_HOURS`. Vraie anomalie.

## 5. Tâches de suivi proposées
- Corriger M1 (surcharge de `get_raw_token` ou capture dans `authenticate`) avec test.
- Corriger M2 (`_is_public` + test des routes `/q/` et `/s/`) et régénérer le schéma.
- Corriger `main` : `PROD_ENV` (variables S3/média), `.env.example` (3 variables), `apps/listings/tests/factories.py`.
- Frontend : appliquer l'impact décrit dans le handoff (déclencheur de refresh `not_authenticated` / `invalid_token`).
