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

---

## Seconde revue – conditions de sécurité

**Date :** 2026-12-23
**Commit examiné :** d6183b8 (`git diff 7203cfd..HEAD`, verdict sur toute la branche)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 4

La fusion reste soumise à l'acceptation explicite du risque du handoff §7 par le responsable du projet ; la QA ne la donne pas.

### TDD
`0a373a8` (rouge) précède les `fix`. Rejoué : `22 failed, 34 passed`, comme au handoff. Test modifié après le rouge (`test_regular_renewals_...`, rotations décalées de 120 s) : la modification évite précisément le cas du MAJEUR 1 ci-dessous.

### Résultats observés
Conteneurs `qa013b-api/db/redis` dédiés, worktree monté en lecture seule, `CELERY_BROKER_URL=memory://`.

| Vérification | Résultat |
|---|---|
| Tests + couverture | 1er passage : 2098 passed, 1 failed, 98,39 %. L'échec (`test_cost_stays_linear_on_long_input`, test de durée de `apps/core`, hors branche) passe isolé (66 passed). Second passage complet : 2099 passed, 98,39 % |
| Concurrence x8 | 8/8 (4 tests) |
| ruff, format, mypy (345 fichiers), bandit, pip-audit | OK (1 exception existante) |
| Migrations, schéma OpenAPI | No changes detected ; à jour |
| 0009 et 0010 | colonnes avec défaut ou NULL ; aller, retour, aller OK ; tests `accounts` de la base `24173fe` sur le nouveau schéma : 605 passed |
| Réglage au démarrage | 0, 60, ` 30 ` acceptés ; 61, 120, -1 `ImproperlyConfigured` ; `abc`, `1.5`, vide `ValueError` |
| `docker compose config` | variable transmise à `api`, `worker`, `beat` (absente ou vide : 60 ; 0 : 0 ; 30 : 30) |
| Access d'un rejeu | `iat` = instant du rejeu, `exp - iat` = 900 = `access_expires_in` ; refresh identique à celui de la rotation |
| Compteurs, multi-processus | deux processus (2 et 3 rejeux, 1 détection chacun) puis `/metrics` dans un troisième : 5 et 2 |
| Publication différée | 3000 séquences aléatoires de 60 renouvellements : aucun changement à l'instant d'un renouvellement, aucun recul, aucune valeur future ou non arrondie ; bornes 3659/3660 s au passage de minuit correctes |
| Autres usages de `last_seen_at` | aucun : pas d'admin `Device`, pas de purge, tri par `-id` |
| Client TypeScript (généré hors dépôt, openapi-typescript 7.13.0) | seuls des commentaires changent |

**Mutations** (copie, tests ciblés), détectées : arrondi, marge de 60 s, `>=`, heure de clôture, replis, ordre et absence de publication, connexion, `SEEN_FIELDS`, rotation et rejeu sans date, sérialiseur, chaque compteur (absent, double, mal placé), plafond, `iat` recopié, variable retirée de compose. Survivantes : « publier avec l'horloge réelle » et « rejeu sans `record_activity` » (équivalentes sous les contraintes actuelles), « la révocation modifie `last_seen_at` » (règle non spécifiée), expiration de l'access rejoué (MINEUR 3).

Le MINEUR 1 de la première revue était une erreur d'analyse de ma part : `set_iat()` était sans effet. Le retrait est correct. Les MINEUR 2 (compteur) et 3 (compose) sont traités ; l'alerte reste à faire.

### [MAJEUR] 1. La date d'activité peut rester figée sans limite
- **Où :** `backend/apps/accounts/models.py:291-300` ; affirmations fausses dans `backend/apps/accounts/api/views.py:337-340`, `openapi/schema.yml` (`/auth/devices/`), `docs/handoffs/BE-013-b.md` §5 (« 1 min à 1 h 1 min de retard ») et §7 (« une heure de retard de plus »).
- **Observé :** un renouvellement dans la première minute de chaque heure fait que l'heure précédente n'est jamais publiée. Par l'API : connexion à 08 h, puis un renouvellement à `hh:00:30` pendant 48 h ; `last_seen_at` affiche `2030-01-01T08:00:00Z` alors que la base dit `2030-01-03T09:00:30Z`. Même effet avec toute période de renouvellement d'au plus 60 s, ou de 600 ou 900 s en phase avec le début d'heure.
- **Attendu :** retard borné, comme annoncé, sans révéler l'instant d'une rotation.
- **Reproduction :** `login` à `09:59:59 - 2 h`, puis `for h in range(48): freeze_time(10:00:30 + h heures) ; refresh(...)`, puis `GET /auth/devices/`.
- **Portée :** un détenteur du jeton peut le faire volontairement (un renouvellement par heure). Un client ordinaire (access de 900 s) peut rester quelques heures dans cette phase s'il est utilisé en continu ; estimation, non mesurée. La valeur se rattrape dès que l'activité cesse ou sort de la première minute. Aucune fuite de rotation, valeur exacte intacte : c'est pourquoi ce n'est pas classé bloquant.
- **Piste :** une colonne de plus (heure en attente de publication), comme le handoff l'évoque ; à défaut, corriger contrat et handoff pour dire que le retard n'est pas borné.

### [MINEUR] 2. Appareil actif au moment de la migration : date de création affichée
`models.py:295`. Avec `last_seen_published_at` NULL et une activité dans l'heure en cours, la liste affiche l'heure de création (40 jours plus tôt dans l'essai) au lieu d'une activité récente, jusqu'à la clôture de l'heure (plus longtemps dans le cas du MAJEUR 1). Transitoire, sans fuite.

### [MINEUR] 3. Expiration de l'access rejoué non testée
`tokens.py:88-96`. Calculer `exp` de l'access depuis l'instant de la rotation laisse les tests verts. Comportement actuel correct ; ajouter `exp - iat == access_expires_in` au test de l'`iat`.

### [MINEUR] 4. Commits intermédiaires non verts
`b2e4ba5` : 196 échecs sur `apps/accounts`. `71f5477` : `ImportError`, l'application ne démarre pas. Tête et `329f789` verts (664 passed). Déclaré. Fusionner en « squash », sinon `git bisect` et un retour à ces commits sont inutilisables.

### [MINEUR] 5. Client frontend à régénérer
`frontend/src/api/generated/schema.d.ts` est en retard sur le schéma (déjà depuis le premier lot, 120 s au lieu de 60) : `npm run api:check` échouera. À régénérer (`npm run api:generate`) juste après la fusion du backend, dans un commit `chore` de la branche frontend qui reprend `main`, avant la nouvelle tentative de refresh.

### Non vérifiés
`docs/specs/` (diagrammes) absent ; `api:check`, tests et build frontend non lancés (pas de `node_modules` dans le worktree) ; schemathesis ; deux versions réellement en parallèle ; décalage d'horloge entre serveurs ; durée de l'`ALTER TABLE` en volume ; règles d'alerte (inexistantes) ; `mutmut`.

### Tâches de suivi
Corriger ou documenter le retard non borné ; test de l'`exp` ; alerte sur les deux compteurs ; régénération du client.
