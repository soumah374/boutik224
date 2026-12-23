# Rapport QA BE-013-b – backend

**Date :** 2026-12-23
**Commit examiné :** cfbbea5 (branche `fix/BE-013-b-delai-grace-refresh`, base `origin/main`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat/fix | Ordre respecté |
|--------------|-------------|-----------------|----------------|
| Délai de grâce (rejeu, bornes, oubli, migration, réglage, contrat) | 647ecfb | 748aa12 | oui |
| Secret des journaux sur le rejeu, correction des tests d'horloge | a5d0154 | 748aa12 | oui |

Preuve d'échec initiale présente et cohérente : **oui**. Rejouée sur une extraction de `647ecfb` : `24 failed, 51 passed`, identique au handoff.

Tests existants modifiés, sans affaiblissement constaté :
- `test_refresh_api.py` : 7 tests passent à un délai de 0, assertions inchangées. La révocation avec délai actif est couverte par `test_refresh_grace.py`.
- `test_refresh_concurrency.py` : la règle change (tous 200, même `jti`) ; l'ancien test est conservé avec le délai 0.
- `test_session_secrecy.py` : ajoute le rejeu et ses jetons aux secrets recherchés.
- `test_refresh_grace.py` (a5d0154) : seule la date de connexion change (T0-10 s vers T0-7200 s).

## 2. Résultats automatiques
Conteneur dédié `qa013b-api` (image `backend-api`, amd64 émulé), extraction de HEAD, PostGIS 16 et Redis dédiés.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov --cov-fail-under=90` | 2079 passed, 98,39 % |
| Concurrence (PostgreSQL réel) | `test_refresh_concurrency.py` x8 | 8/8 verts (4 tests) |
| Lint / format | `ci_checks.sh lint` | OK, 343 fichiers |
| Typage | `ci_checks.sh typecheck` | Success, 343 fichiers |
| Sécurité | `ci_checks.sh bandit`, `audit` | OK ; aucune vulnérabilité, 1 exception existante |
| Migrations | `ci_checks.sh migrations` | No changes detected |
| Contrat OpenAPI | `ci_checks.sh schema` | à jour ; seule la description change |
| schemathesis, front, `make check`, `tooling-check` | non lancés | n/a |

Un premier passage a donné 2 échecs et 4 erreurs dans `apps/core` : `CELERY_BROKER_URL` de développement avait été reprise dans mon conteneur. Sans cette variable, la suite est entièrement verte.

**Migration.** `sqlmigrate` : trois `ADD COLUMN` (`DEFAULT '' NOT NULL` ou `NULL`), sans réécriture de données applicative ; retour arrière par `DROP COLUMN`, rejoué (0009 vers 0008 puis 0009). Ancien code sur nouveau schéma : les tests `apps/accounts` de `origin/main`, avec la migration 0009 ajoutée, donnent 605 passed. Aucun autre `0009` d'`accounts` dans les branches locales et distantes connues.

**Réglage au démarrage** (`manage.py check`) : 0 et 120 acceptés ; -1 et 121 refusés (`ImproperlyConfigured`) ; `abc`, `1.5` et chaîne vide refusés (`ValueError`).

**Journal** : au niveau par défaut (INFO), la ligne JSON `refresh_token_replay_accepted` sort avec `device_pk` et `user_pk`, sans jeton ni numéro.

**Mutations** (copie temporaire, tests `accounts` ciblés) : détectées pour la liaison au `jti` courant, la borne `<=`, la valeur absolue, l'oubli à la révocation, à la reconnexion et à l'anonymisation, le compte inactif au rejeu, la date repoussée, `last_seen_at`, le verrou, la borne 121, l'appel au démarrage, `refresh_expires_in`, le journal et le rejeu désactivé. Survivantes : `access.set_iat()` (voir MINEUR 1) et la garde `not self.previous_refresh_jti` (mutation équivalente). `mutmut` non lancé.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Rejeu dans le délai : 200, non révoqué, `jti` inchangé | `test_replay_within_the_delay_returns_the_current_token` | oui |
| Ni le délai ni l'expiration prolongés (rejeux multiples) | `test_replay_extends_neither_the_window_nor_the_expiry` | oui |
| Jeton plus ancien : révocation | `test_token_older_than_the_previous_one_revokes_even_within_the_delay` | oui |
| Après le délai : 401 et révocation (1, 60, 120 s, à la microseconde) | `..._just_before_the_end_...`, `..._at_the_end_...` | oui |
| Déconnexion, révocation, reconnexion | `test_logout_...`, `test_revocation_...`, `test_relogin_...` | oui |
| Compte inactif ou supprimé | `test_inactive_account_...`, `test_account_deletion_...` | oui |
| Renouvellements simultanés (2 et 8) | `test_concurrent_refreshes_..._all_get_the_same_current_token` | oui |
| Rejeu journalisé à part, sans secret | `test_accepted_replay_is_logged_apart_without_secret`, `test_session_secrecy.py` | oui |
| Contrat et consigne au frontend | `test_contract_documents_the_grace_delay`, handoff §6 | oui |
| Valeur 0 : ancien comportement | `test_zero_disables_...`, `test_without_grace_...`, tests `no_grace` | oui |

## 4. Problèmes
### [MINEUR] 1. L'`iat` de l'access d'un rejeu n'est pas testé
- **Où :** `backend/apps/accounts/tokens.py:88`.
- **Observé :** sans `access.set_iat()`, les 169 tests ciblés passent ; l'access d'un rejeu porterait alors la date de la rotation.
- **Attendu :** une assertion sur l'`iat` de l'access rejoué (instant du rejeu).

### [MINEUR] 2. Aucune métrique sur les rejeux acceptés
- **Où :** `backend/apps/accounts/services.py:615`.
- **Observé :** seule une ligne INFO ; un nombre anormal de rejeux (jeton volé) n'est pas surveillable. Dette déclarée au handoff §7.
- **Attendu :** compteur et alerte en tâche de suivi.

### [MINEUR] 3. Réglage non transmis par `compose.yaml`
- **Où :** `backend/compose.yaml` (bloc `environment`).
- **Observé :** `REFRESH_REUSE_GRACE_SECONDS=0` dans le shell de l'hôte n'atteint pas le conteneur de développement. Même situation que `REFRESH_IP_LIMIT`.
- **Attendu :** à traiter avec les autres réglages optionnels, si l'on veut les surcharger en local.

### [MINEUR] 4. Processus
Plan de test non écrit avant le code (handoff §2) et suivi mis à jour après le code (`e064337`). Déclaré par l'agent.

## 5. Points non vérifiés
- Diagrammes d'états et de séquence : `docs/specs/` absent du worktree et du dossier principal.
- Déploiement progressif réel à deux versions en parallèle : simulé seulement (ancienne suite sur nouveau schéma, écritures de l'ancien code).
- Décalage d'horloge entre serveurs réels ; durée du verrou `ALTER TABLE` sur un volume de production.
- Consigne frontend (45 s) : relue, non testée. Revue de sécurité : menée à part.

## 6. Tâches de suivi proposées
- Test de l'`iat` de l'access rejoué.
- Métrique et alerte sur `refresh_token_replay_accepted`.
- Côté frontend, activer la nouvelle tentative seulement après le déploiement complet du backend.
