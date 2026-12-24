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

---

## Troisième revue – dernière connexion au lieu de l'activité

**Date :** 2026-12-23
**Commit examiné :** 6380e1f (`git diff 5dd8d31..HEAD`, verdict sur toute la branche)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 2

La fusion reste soumise à l'acceptation explicite du risque du handoff §7 par le responsable du projet. Le handoff la présente bien comme non acquise ; la QA ne la donne pas.

### Défauts de la seconde revue
- **MAJEUR 1 (date figée) : disparu.** La publication différée est supprimée, sans reste dans le code, le contrat ni les migrations.
- **Fuite de la première minute de l'heure : disparue.** La date exposée ne dépend que de la connexion par code ou de la création.
- MINEUR 2 (heure de création pendant l'heure en cours) : sans objet, remplacé par le repli documenté sur `created_at`. MINEUR 3 (`exp` de l'access rejoué) : traité, la mutation est détectée.

### TDD
`11eb7aa` (rouge) précède `698bf98`. Rejoué sur une extraction de `11eb7aa` : `31 failed, 78 passed`, comme au handoff. `test_device_last_seen.py` est supprimé et remplacé parce que la règle change (condition de sécurité de la spécification) ; aucun affaiblissement constaté.

### Résultats observés
Conteneurs `qa013b-api/db/redis` et réseau `qa013b-net` dédiés (retirés ensuite), worktree monté en lecture seule, `CELERY_BROKER_URL=memory://`.

| Vérification | Résultat |
|---|---|
| Tests + couverture | 2114 passed, 98,36 % |
| Concurrence x8 | 8/8 (4 tests) |
| ruff, format, mypy (345 fichiers), bandit, pip-audit | OK (1 exception existante) |
| Migrations, schéma OpenAPI | No changes detected ; à jour |
| 0009 et 0010 | `ADD COLUMN` avec défaut ou NULL ; 0008, 0010, 0009, 0010 : aller et retour OK |
| Ancien code (`24173fe`) sur nouveau schéma | tests `accounts` : 605 passed |
| Ancienne migration 0010 | présente sur aucune branche distante ; aucun autre 0009/0010 d'`accounts` dans les références connues |

**Essais exploratoires** (temporaires, 15 passed) :
- 12 séquences aléatoires de rotations et rejeux sur deux appareils, jusqu'à 25 jours simulés, dont des instants dans la première minute d'une heure : corps et en-têtes (hors `X-Request-ID`) identiques.
- Reconnexion d'un appareil révoqué avec un code relayé par le personnel : date écrite, l'autre appareil inchangé.
- Déconnexion et réutilisation détectée : aucune date écrite.
- Ligne sans `last_login_at` : création affichée.

`verify_otp` (puis `_register_device`) est le seul chemin de connexion présent sur la branche.

**Contrat :** `last_login_at` ajouté et requis, `last_seen_at` conservé et `deprecated`. Aucun champ retiré ni retypé ; son sens change, ce qui est documenté et demandé par la condition de sécurité.

**Mutations** (copie, tests ciblés), détectées : la rotation écrit la date (19 échecs), le rejeu l'écrit (19), repli sur l'activité (1), date non enregistrée (21), date de la première connexion conservée (3), reconnexion sur appareil révoqué sans date (1), champ obsolète branché ailleurs (36), dépréciation retirée (1), `exp` de l'access rejoué daté de la rotation (1). Survivante : voir MINEUR 1. `mutmut` non lancé.

### [MAJEUR] 1. L'écran actuel affichera la date de connexion comme « Dernière activité »
- **Où :** `frontend/src/features/profile/DevicesSection.tsx:25` et `frontend/src/i18n/fr.json:92` (identiques sur `origin/main`).
- **Observé :** l'écran lit `last_seen_at` sous le libellé « Dernière activité : {date} ». Après la fusion du backend, cette valeur est la dernière connexion par code.
- **Attendu :** libellé « Dernière connexion » avec `last_login_at`.
- **Scénario :** un voleur renouvelle chaque jour la session d'un appareil connecté il y a trois semaines ; son propriétaire lit « Dernière activité : il y a trois semaines » et conclut à tort que l'appareil est inutilisé.
- **Portée :** hors du diff backend ; le handoff §6 donne la consigne mais ne dit pas que l'écran existant devient faux entre les deux livraisons. À livrer avec la fusion, avec la régénération du client (`npm run api:generate`, MINEUR 5 de la seconde revue).

### [MINEUR] 1. « La déconnexion n'écrit pas la date » n'est pas testé
- **Où :** `backend/apps/accounts/models.py:294-300` (`revoke`) ; `tests/test_device_last_login.py`.
- **Observé :** ajouter l'écriture de `last_login_at` dans `revoke()` laisse la suite `accounts` entièrement verte (679 passed). Le comportement actuel est correct.
- **Attendu :** une assertion sur `last_login_at` inchangé après déconnexion, révocation depuis un autre appareil et réutilisation détectée.

### [MINEUR] 2. Commits intermédiaires non verts
Constat de la seconde revue, inchangé et déclaré au handoff §8 : fusionner en « squash ».

### Non vérifiés
`docs/specs/` (diagrammes) absent ; `api:check`, tests et build frontend ; schemathesis ; deux versions réellement en parallèle et retour arrière applicatif ; décalage d'horloge entre serveurs ; durée des `ALTER TABLE` en volume ; règles d'alerte (inexistantes).

### Tâches de suivi
Libellé et champ de la liste des appareils côté frontend ; test de la déconnexion ; alerte sur les deux compteurs.

---

## Quatrième revue – intégration avec `main`

**Date :** 2026-12-24
**Commit examiné :** 390894390286b7878ab1e09deb4ed5f9a5e32c26 (branche `fix/BE-013-b-integration`, `origin/main` b17e75f, PR #46)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 (antérieur, hors diff) · MINEUR : 3

### Fusion
`a572670` (74928fc + b17e75f) : arbre identique à la fusion automatique (`git merge-tree`, `--remerge-diff` vide), donc sans résolution manuelle. `login_with_otp`, les remboursements de quota, la limite par numéro, la rotation et le rejeu sont présents.

Interactions vérifiées par un essai temporaire (vert) : connexion réussie = `last_login_at` écrit et compteurs d'échecs à 0 ; renouvellement et rejeu ne touchent ni la date ni les compteurs ; un blocage 429 ne change ni la session ni la date ; le code admin lève le blocage, écrit la date et fait oublier l'ancien jeton.

### TDD
`6613fb9` (rouge) précède `95ff6ad`. Rejoué : `1 failed, 9 passed`, seul le nouveau test échoue.

### Résultats observés
Conteneurs `qa013bi-*` et réseau dédiés (retirés ensuite), copies `git archive`.

| Vérification | Résultat |
|---|---|
| `ci_checks.sh all` (backend, sur 418fe60 ; backend inchangé ensuite) | code 0 ; **2154 passed** ; couverture 98,35 % ; ruff, mypy (349 fichiers), bandit, pip-audit (1 exception existante), migrations, schéma OK |
| Grâce, concurrence, quota, dernière connexion, compteurs x8 | 104 passed à chaque passage |
| Client régénéré | identique au fichier commité |
| Lint, typage (sur 3908943) | OK |
| Tests frontend (sur 3908943) | 1098/1098, couverture 99,06 %, puis trois autres passages à 1098/1098 (Node 21 en local) |
| Playwright (sur 3908943, `CI=1`) | 164 passed, ports 4173/4174 libres avant et après |
| Bundle (sur 418fe60) | `index` 111 Ko + `schemas` 40 Ko gzip |

**Migrations 0009 et 0010 sur données** (3000 appareils, base créée par `main`) : chaîne linéaire 0008, 0009, 0010 ; aller : empreinte des anciennes colonnes identique, nouvelles colonnes vides ou NULL ; le code de `main` crée et modifie des appareils sur le nouveau schéma ; retour à 0008 puis nouvel aller : empreinte identique. La durée des `ALTER TABLE` en volume n'est pas mesurée.

### Commit `3908943` (test uniquement)
Diagnostic **confirmé**. Avec 1,7 s d'attente avant le retour du réseau et un jeton distinct par session de test :

| `render.tsx` | Exécution | Envois |
|---|---|---|
| ancien | fichier entier | 2 : `refresh-client27` puis `refresh-client29` |
| ancien | test seul | 1 |
| corrigé | fichier entier | 1 |

Les deux envois viennent de deux clients, avec deux stockages : un test précédent laissait une nouvelle tentative de GET en attente. Ce n'est pas un client qui renvoie son jeton. Le correctif n'agit qu'après la fin d'un test et ne masque pas de défaut du produit.

### MAJEUR de la troisième revue
Traité : `DevicesSection.tsx` lit `last_login_at` sous « Dernière connexion ».

### [MAJEUR] 1. Deux onglets peuvent envoyer le même jeton
- **Où :** `frontend/src/api/tokens.ts` (`onStorage` ignore `boutik224.refresh_sent`, `isRefreshSent` lit la mémoire) ; `client.ts` (`refreshOnce`, dédoublonnage par instance). Antérieur à cette branche.
- **Observé (essai temporaire) :** deux clients ouverts sur le même stockage envoient `["R0","R0"]`.
- **Attendu :** un seul renouvellement à la fois entre onglets.
- **Effet :** avec un délai de 60 s, les deux reçoivent 200. Avec 0, le second est une réutilisation : appareil révoqué (déduit du code et des tests serveur, non joué de bout en bout).
- **Conséquence documentaire :** « le client web n'utilise pas encore ce délai » (handoff §7) est vrai pour la reprise après coupure, mais le délai protège déjà ce cas. « Il ne renvoie jamais un jeton déjà envoyé » est inexact entre onglets.

### `docs/tasks/FE-014.md` et `refreshOnce`
Exact pour un seul onglet : sort inconnu, marqueur conservé, session fermée à la demande suivante sans renvoi (seuls 400, 429 et hors ligne laissent le jeton réutilisable). Le critère « y compris entre onglets » couvre le MAJEUR 1 ; il faudrait le nommer comme défaut actuel.

### Fusionner avant FE-014 ?
**Recommandation : oui, en gardant 60 s.** Le client actuel ne régresse pas. Mettre 0 jusqu'à FE-014 supprimerait la fenêtre offerte à un voleur, mais aussi la protection des onglets simultanés. La valeur 0 reste nécessaire pendant un déploiement progressif (handoff §5). Le choix reste au responsable du projet, le risque étant déjà accepté.

### MINEURS
1. `ShopCreatePage.test.tsx:449-451` : le nombre de renouvellements n'est pas revérifié après l'attente ; un second envoi tardif passerait.
2. `src/test/render.tsx` : la nouvelle tentative du GET part toujours dans le test suivant (seul le renouvellement est empêché) ; un test qui compte les GET resterait exposé.
3. Report de la troisième revue : « la déconnexion n'écrit pas `last_login_at` » n'est toujours pas testé.

### Non vérifié
Node 22 en local (couvert par la CI), bout en bout frontend avec le vrai backend, déploiement à deux versions, schemathesis, Lighthouse, `mutmut`, `docs/specs/` absent.
