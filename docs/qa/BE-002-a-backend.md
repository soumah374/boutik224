# Rapport QA BE-002-a – backend

**Date :** 2026-12-22
**Commit examiné :** 5031618 (branche `fix/BE-002-a-outillage-qualite`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 (reporté de BE-002, M3) · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Garde-fou réseau | 2b3eed3 | 71a291f | oui |
| Factories core/accounts/referentials/shops | 2b3eed3 | bde672e | oui |
| Seuil de couverture 90 % + branches | 2b3eed3 (test_coverage_config) | 2e27bfd | oui |
| Hooks pre-commit, `make check` via `cov` | 2b3eed3 (check_tooling.sh) | 12b6563 | oui |
| Vecteur QR indépendant de l'environnement | (test existant corrigé) | 5cc3088 | sans objet, voir §4 |

Preuve d'échec initiale présente et cohérente : oui (KeyError sur `fail_under`, ModuleNotFoundError sur `network_guard`/`factories`, FAIL du script d'outillage). Les tests ne sont pas modifiés après coup pour coller au code (seul `test_trade_factory`, propre à la tâche, a été corrigé).

## 2. Résultats automatiques (conteneur dédié, projet compose `qa002a`, image be002a-api)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov` | 1029 passed, 99,6 s ; couverture 98,09 % (branches), seuil 90 % atteint |
| Lint / format | `ruff check .` / `ruff format --check .` | OK / 263 fichiers conformes |
| Typage | `mypy .` | aucune erreur (264 fichiers) |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` | 0 constat ; pip-audit non lancé (réseau) |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` + diff | identique à `openapi/schema.yml` |
| Outillage | `backend/scripts/check_tooling.sh` | 10/10 OK |
| pre-commit (étape commit) | `uvx pre-commit run --all-files` | tous « Passed » (ruff, format, yaml, toml, merge, gros fichiers, clé privée, EOF, espaces, gitleaks), aucun fichier modifié |
| pre-commit (étape push) | non exécuté : appelle `make typecheck`/`make security` du compose principal ; l'équivalent a été lancé directement (mypy, bandit OK) | — |
| QR avec une autre clé d'environnement | `SHOP_QR_SIGNING_KEY=autre... pytest apps/shops/tests/test_qr_hardening.py` | 60 passed |

## 3. Couverture des constats visés
| Constat | Vérification | OK |
|---------|--------------|----|
| B1 hooks pre-commit/push, gitleaks | `.pre-commit-config.yaml` (commit : ruff, format, hygiène, detect-private-key, gitleaks ; push : mypy, bandit), exécution réelle verte, `make precommit-run` | oui |
| B2 factories | 4 apps à modèles couvertes ; `test_every_app_with_models_has_a_factories_module` paramétré sur les apps ayant des modèles (échouera pour les futures apps) | oui |
| M1 seuil | `fail_under = 90`, `branch = true`, `make check` = `... cov tooling-check` ; test pyproject + script | oui |
| M2 réseau | fixture autouse, sondes manuelles ci-dessous | oui, avec réserves mineures |
| M3 mypy `check_untyped_defs` | non traité, justifié (45 erreurs, zones d'autres tâches) | reporté |
| m2–m6 | non traités, justifiés (zone BE-003-a, sans risque) | acceptable |

Sondes du garde-fou (test exploratoire temporaire, supprimé) : `requests`, `urllib`, `asyncio.open_connection` vers IP publique, `create_connection` par nom, connect TCP/UDP IPv4 public, IPv6 public, IPv4 mappé IPv6 (`::ffff:8.8.8.8`) : tous bloqués ; DB/Redis du compose, boucle locale, `responses`, sockets Unix : autorisés. Aucun blocage abusif des réseaux privés ; 100.64/10 (CGNAT) est refusé, cohérent.

## 4. Autres points vérifiés
- `test_signature_vectors_are_frozen_with_the_test_key` : mêmes vecteurs figés qu'avant, seule la clé est posée via `settings` ; pas d'affaiblissement (le format reste verrouillé) et le test passe avec une autre clé d'environnement. Commit dédié sans changement de production.
- CLAUDE.md : ligne « Commandes utiles » exacte (seuil 90 %, hooks, garde-fou, factories). Le contenu de `make check` correspond au Makefile.
- Aucun changement de code de production, d'API ni de schéma.

## 5. Problèmes
### [MAJEUR] Typage des fonctions non annotées toujours désactivé (M3 de BE-002)
- **Où :** `backend/pyproject.toml` (section mypy) ; justification dans le handoff §3.
- **Observé :** `check_untyped_defs` non activé ; reporté (45 erreurs, 16 fichiers).
- **Attendu :** tâche de suivi dédiée, planifiée, pour activer la vérification.
- **Gravité :** MAJEUR hérité, non bloquant pour BE-002-a (hors périmètre annoncé, justifié).

### [MINEUR] Garde-fou : `sendto` UDP et `gethostbyname*` non interceptés
- **Où :** `backend/apps/core/tests/network_guard.py:80-87`.
- **Observé :** `socket.socket(AF_INET, SOCK_DGRAM).sendto(b"x", ("8.8.8.8", 53))` et `socket.gethostbyname("example.com")` passent ; seuls `getaddrinfo`, `connect`, `connect_ex` sont patchés.
- **Attendu :** aussi `sendto`/`gethostbyname(_ex)`. Impact faible : requests, urllib3, httpx, boto, psycopg et asyncio passent par `getaddrinfo`/`connect`.

### [MINEUR] Plage liaison locale 169.254.0.0/16 autorisée
- **Où :** `network_guard.py:55` (`is_link_local`). Le endpoint de métadonnées cloud (169.254.169.254) est donc joignable ; négligeable en test, à resserrer si besoin.

### [MINEUR] Hooks non imposés
- Le `pre-commit install` reste à l'initiative du développeur (choix documenté) ; la CI doit rejouer `ci_checks.sh`. Les hooks de push exigent Docker (`make typecheck`) ou `LOCAL=1`.

### [MINEUR] pip-audit absent de `make check`
- Justifié dans le handoff (réseau) et couvert par la CI ; à rappeler dans la tâche CI.

### [MINEUR] Cible `ci-selftest` hors CI
- Le test rouge volontaire n'est pas exécuté automatiquement ; à brancher en CI (BE-008).

## 6. Tâches de suivi proposées
- Activer `check_untyped_defs` (M3) dans une tâche dédiée.
- Regrouper m2–m6 avec BE-003-a.
- Compléter le garde-fou (`sendto`, `gethostbyname`) lors d'une prochaine tâche d'outillage.
- Exécuter `ci-selftest` et `pip-audit` en CI.
