# Rapport QA BE-004 – backend (Contrat OpenAPI)

**Date :** 2026-12-21
**Commit examiné :** comportement sur `29cc209` (worktree détaché) ; TDD jugé sur les commits d'origine `ccd4964` et `ada9bcf` (tests), `a60a106` (feat), `b4e022e` (handoff).
**Revue :** rétroactive (BE-004 déjà fusionnée via PR #1, merge `d97fb22`).
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 4

Non vérifiable : `docs/specs/` n'existe pas (convention du format d'erreur et séquences non comparées au cahier des charges). schemathesis non lancé (pas d'API exposée sur la pile isolée, seulement `exec`). `pip-audit` non lancé. `mutmut` non lancé (mutations mentales et lecture du code). Le contrôle « jeton invalide sur `GET /shops/{id}/` » n'a pas abouti (sortie perdue) : non vérifié.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Composant `ErrorResponse` aligné sur `error_payload()` | ccd4964 | a60a106 | oui |
| 401/403 référencent `ErrorResponse` (opérations protégées seulement) | ccd4964 | a60a106 | oui |
| Docs/schéma 404 avec settings prod, 200 en dev, drapeau base/dev | ccd4964, ada9bcf | a60a106 | oui |
| Schéma sans avertissement ; schéma versionné == généré | ccd4964 | (déjà vert, garde-fou, annoncé dans le handoff) | oui |

Preuve d'échec initiale présente et cohérente : oui. Le handoff donne 8 échecs sur 12 (KeyError `ErrorResponse`, ModuleNotFoundError du hook, `assert True is False`) et signale honnêtement que le premier jet échouait par `AttributeError` (corrigé en assertion dans `ada9bcf`, avant le feat). Deux tests passaient dès le départ et sont déclarés comme garde-fous. Non rejoué : l'état rouge n'existe que sur `ccd4964`/`ada9bcf`.

Mutation mentale / constatée : retirer le hook de `POSTPROCESSING_HOOKS` fait échouer 2 tests ; passer `API_DOCS_ENABLED=True` dans prod fait échouer `prod_docs_flag is False` ; changer un champ de `error_payload` fait échouer la comparaison des propriétés. En revanche, aucun test n'exige que les opérations réelles du schéma référencent `ErrorResponse` (voir M-1).

## 2. Résultats automatiques (pile `boutik-qa004`, commit 29cc209)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests BE-004 + couverture | `pytest --create-db apps/core/tests/test_openapi.py --cov=apps/core/api` | 12 passed ; `schema_hooks.py` 100 % |
| Suite complète | `make check` | NON ABOUTI : `mypy .` tué (code 137, OOM, machine saturée par les autres agents) avant les tests. Suite complète non rejouée ; pas de défaut attribuable |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 247 fichiers formatés |
| Typage | `mypy apps/core config` | OK (68 fichiers) ; `mypy .` complet non terminé (OOM) |
| Sécurité | `bandit -r . -q -c pyproject.toml` | aucun résultat (code 0) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Schéma valide, sans avertissement | `manage.py spectacular --validate --fail-on-warn` | OK (seul avertissement : `gis.W001` GDAL, sans rapport) |
| Schéma versionné à jour | génération puis `diff` avec `openapi/schema.yml` | IDENTIQUE |
| Docs inaccessibles en prod (vrais settings) | `DJANGO_SETTINGS_MODULE=config.settings.prod` + client Django, SSL redirect désactivé pour le test | `/api/schema/`, `/api/schema`, `/api/schema/?format=json`, `/api/docs/`, `/api/docs`, `/api/redoc/` : 404 ; `/api/v1/health/` : 200 ; `API_DOCS_ENABLED=False` |
| Contrat / schemathesis | non lancé | voir plus haut |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| `spectacular` produit un schéma valide, sans avertissement | `test_schema_generates_without_warning_and_is_valid` (`--validate --fail-on-warn`) | oui |
| Composant d'erreur commun déclaré | `test_schema_declares_common_error_component`, `test_error_component_matches_handler_payload` | oui |
| Composant référencé par les opérations protégées | `test_secured_operations_reference_error_component` (sur dict factice seulement) | partiel (M-1) |
| Schéma exporté dans `openapi/schema.yml` à jour | `test_committed_schema_is_up_to_date` ; diff réel identique ; CI `scripts/check_openapi_schema.sh` | oui |
| Swagger UI désactivé en prod, `/api/docs` 404 | `test_docs_return_404_with_prod_settings` (4 URL) ; vérifié aussi hors test avec `config.settings.prod` | oui |
| Docs actives en dev | `test_docs_available_with_dev_settings`, `test_dev_settings_enable_docs_and_base_disables_by_default` | oui |

Suivi de SETUP-01 M-1 (schéma et docs publics en prod) : CORRIGÉ. Le drapeau est faux par défaut (base) et en prod, non surchargeable par variable d'environnement, et couvre aussi `/api/schema/` et `/api/redoc/`. Constaté sur les vrais settings prod (404 sur toutes les routes).

Cohérence schéma / réalité (état actuel, 22 opérations) : toutes les opérations protégées déclarent 401 et 403 avec `ErrorResponse` ; toutes les erreurs documentées des endpoints `auth`, `me` et `shops` référencent `ErrorResponse` (y compris les endpoints ajoutés depuis par BE-010 à BE-020). Exceptions voulues : `health` (503 renvoie `Health`) et les `ref/*` (200/304, publics). Constaté en exécution : une requête sans jeton renvoie 401 `not_authenticated`, un jeton invalide 401 `token_not_valid`, tous au format `{code, message, details}`. Exemples : aucun numéro ni jeton réel ; seuls `+224 622 12 34 56` (numéro d'exemple du cahier des charges), des JWT tronqués `eyJhbGciOiJIUzI1NiIs...` et `api.example.org`.

## 4. Problèmes
### [MAJEUR] M-1 Aucun test ne vérifie que les endpoints réels référencent `ErrorResponse`
- **Où :** `backend/apps/core/tests/test_openapi.py:68-83`
- **Observé :** le test du hook s'exécute sur un dictionnaire factice. Aucun test ne parcourt le schéma généré pour exiger 401/403 -> `ErrorResponse` sur les opérations protégées, ni que chaque réponse 4xx documentée référence `ErrorResponse`. Si un nouvel endpoint déclare une erreur avec un autre corps (ex. `OpenApiResponse(description=...)` sans schéma, ou un serializer ad hoc), la CI reste verte. Constaté vrai aujourd'hui, mais non protégé.
- **Attendu :** un test sur le schéma généré (fixture `schema`) : pour chaque opération hors `security: [{}]`, 401 et 403 présents avec `$ref` `ErrorResponse` ; pour toute réponse 4xx, `$ref` `ErrorResponse`.
- **Reproduire :** dans une vue, déclarer `responses={400: OpenApiResponse(description="x")}` : les 12 tests restent verts.

### [MINEUR] m-1 Le test « prod » charge `config.settings.prod` avec l'environnement du conteneur
- **Où :** `test_openapi.py:30-39`
- **Observé :** `prod_docs_flag` importe réellement `config.settings.prod`, mais ce module exige `SMS_PROVIDERS` et les variables `SMS_*` ; le test dépend donc de l'environnement ambiant (il passe ici et en CI). Il ne vérifie pas non plus que l'URLconf n'expose rien d'autre (le prod réel n'est pas rejoué de bout en bout dans les tests).
- **Attendu :** fixer explicitement les variables nécessaires dans la fixture (`monkeypatch.setenv`).

### [MINEUR] m-2 Erreurs 5xx et 304 non documentées / `shops/{id}` sans 401
- **Où :** `openapi/schema.yml`, `GET /api/v1/shops/{shop_id}/` (`security: [bearerAuth, {}]`)
- **Observé :** l'opération mixte est traitée comme publique par le hook (`{} in security`) : un jeton présent mais invalide peut renvoyer 401, non documenté. Aucun 500 `ErrorResponse` n'est déclaré nulle part. Comportement du 401 sur cette opération non vérifié par moi.
- **Attendu :** documenter 401 (jeton invalide) sur les opérations à authentification optionnelle ; décider si un 500 générique est déclaré.

### [MINEUR] m-3 Handoff : affirmation devenue fausse
- **Où :** `docs/handoffs/BE-004.md`, « Points d'attention »
- **Observé :** « aucun endpoint existant ne référence `ErrorResponse` » : plus vrai depuis BE-010+ (59 références). Aucun impact.

### [MINEUR] m-4 `compose.yaml` modifié localement mentionné
- **Où :** handoff BE-004, dernière ligne
- **Observé :** modification locale non commitée évoquée mais hors périmètre ; aucune trace dans le commit `a60a106` (périmètre propre). Rien à faire sauf confirmer qu'elle n'a pas été perdue.

## 5. Tâches de suivi proposées
- Ajouter le test de contrat sur le schéma généré (M-1).
- Rendre la fixture prod autonome (m-1).
- Documenter 401 sur `GET /shops/{id}/` après vérification, et trancher la déclaration d'un 500 (m-2).
- Lancer schemathesis contre une API démarrée dans la CI (non vérifié ici).
