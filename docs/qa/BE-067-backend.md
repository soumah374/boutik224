# Rapport QA BE-067 – backend

**Date :** 2026-12-31
**Commit examiné :** 6d18184 (contre-revue). Première revue sur 6077622.
**VERDICT : APPROUVÉ** (contre-revue)
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (n1)

Historique : première revue REJETÉ sur 6077622 (2 BLOQUANT · 2 MAJEUR · 5 MINEUR), conservée ci-dessous ; l'état actuel est dans la section « Contre-revue » en fin de rapport.

## Première revue (6077622)

**VERDICT : REJETÉ** · BLOQUANT : 2 · MAJEUR : 2 · MINEUR : 5

Les quatre décisions produit sont respectées par l'API, et par l'admin Django pour les rôles, la suspension, la suppression et les actions en masse. Les deux points bloquants sont limités et rapides à corriger.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté | Échec rejoué par la QA |
|---|---|---|---|---|
| Suspension, réactivation, effets | f20ef84 | 3b6bddd | oui | 3 erreurs de collecte (`team_services` absent) |
| Recherche d'un compte | f20ef84 | 3b6bddd | oui | 8 échecs |
| Rôles internes, commission propre | f6fe953 | 135f62b | oui | 26 échecs (rôles), erreur de collecte (`OwnRecordError`) |
| Journal unifié | 7082df2 | 023624e | oui | 9 échecs, 8 passés |
| Admin Django | 9e15f83 | 43a6dcb | oui | 15 échecs, 2 passés |
| Révocation des appareils à la nomination d'un ambassadeur | aucun | 3b6bddd / 135f62b | **non (B2)** | aucun test ne l'exerce |

Preuve d'échec initiale présente et cohérente : oui. Aucune assertion affaiblie, aucun test d'une tâche antérieure modifié, aucun `skip` ni `xfail` ajouté.

### Mutations (copie dans le conteneur, jamais dans le worktree)

35 mutations appliquées. Les cinq demandées sont tuées : dernier administrateur, pas sur soi, sa propre commission, motif obligatoire (service, API et admin), déconnexion à la suspension et au changement de rôle interne.

30 tuées, 5 survivantes :

| Survivante | Lecture |
|---|---|
| Retrait de `revoke_devices` dans `make_ambassador` | manque réel (B2), survit aussi à `apps/accounts ambassadors trust shops loyalty` : 2093 passés |
| `_is_administrator` retiré de `UserAdmin.has_add_permission` | équivalente : Django exige aussi le droit de modification à l'ajout |
| `obj.pk == request.user.pk` neutralisé dans `get_readonly_fields` | manque de test (m3) |
| Droits figés d'un compte hors équipe retirés | manque de test (m3) |
| Champs figés d'un compte anonymisé retirés | manque de test (m3) |

## 2. Résultats automatiques

| Vérification | Commande | Résultat |
|---|---|---|
| Tests | `suite.sh be067` (8 parties) | 6889 passés, 2 ignorés, 6891 collectés, aucun échec |
| Couverture | combinée, seuil 90 % | 99 % |
| Lint / format | `ruff check`, `ruff format --check` | rc 0 |
| Typage | `mypy .` | rc 0 |
| Sécurité | `bandit -r apps config -x "*/tests/*"` | rc 0 |
| Audit des dépendances | `pip-audit` | non lancé (service externe) |
| Migrations | `makemigrations --check --dry-run` | `No changes detected` |
| core/0010 | retour à 0009 puis réapplication, `sqlmigrate` | réversible ; table neuve et vide, seul verrou notable : la pose de la clé étrangère vers `accounts_user`, instantanée |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour |
| Compatibilité | comparaison structurée avec origin/main | 7 chemins ajoutés ; seul changement : 409 sur `DELETE /me/` ; aucun chemin ni composant retiré ou modifié |
| Client frontend | `openapi-typescript` 7.13.0 puis `diff` | identique au fichier commité (typage et lint du frontend non lancés) |
| schemathesis | | non lancé (absent du conteneur) |

## 3. Couverture des critères et des décisions

| Critère ou décision | Test ou sonde | OK |
|---|---|---|
| Un compte suspendu ne peut plus se connecter | `test_suspension.py`, `test_suspension_concurrency.py` | oui |
| Toute action d'administration est journalisée | `backoffice/tests/test_journal.py`, `test_admin_guards.py` | oui (commandes et shell exclus, dit en passation §9) |
| D1 modérateurs sur le public, admin seul sur l'équipe, motif, journal | `test_suspension.py`, mutations | oui |
| D2 sa propre commission ou son code | `test_team_own_records.py` | oui pour les actions directes ; contournement par le barème (M1) |
| D3 pas sur soi, dernier admin, concurrence | `test_team_roles.py`, `test_suspension_concurrency.py` | oui |
| D3 changement de rôle = appareils déconnectés | `test_every_role_change_revokes_the_devices` | code oui, test incomplet (B2) |
| D4 message à la connexion seulement, sans SMS, motif caché | `test_suspension.py` | oui |
| Énumération : état révélé seulement après un code juste | `test_an_unproven_caller_learns_nothing_about_a_suspension`, lecture de `verify_otp` | oui |
| Session déjà ouverte : jetons d'accès et de rafraîchissement | `test_suspension.py` | oui |
| Session déjà ouverte : admin Django | sonde QA | **non après réactivation (B1)** |
| Vitrine, annonces, boosts, événements rejoués | `test_suspension_effects.py`, lecture du balayage et de `start` | oui |
| Journal sans numéro, non modifiable, pagination à instants égaux, droits, sans N+1 | `test_journal.py`, sondes | oui (immuabilité applicative seulement) |
| Recherche : numéro masqué, hors URL et logs, quota | `test_account_lookup.py`, sonde des logs | oui |

Sondes sans défaut : numéros sous cinq formats masqués dans le motif ; motif de 501 caractères ou blanc refusé ; curseurs extrêmes (années 1 et 9999, rang de 40 chiffres, non ASCII) et filtres hostiles sans 500 ; identifiants énormes en 404 ou 400 ; numéro recherché absent des logs.

## 4. Problèmes

### [BLOQUANT] B1. La session de l'admin Django revit après réactivation ou nouvelle nomination

- **Où :** `backend/apps/accounts/team_services.py:110` (`suspend_account`), `:141` (`reactivate_account`), `:209` (`_change_role`). Aucune session Django n'est détruite et `User` ne redéfinit pas `get_session_auth_hash`.
- **Observé :** un membre connecté à `/admin/` est suspendu (302). Après réactivation, le même cookie redonne 200 sur l'accueil et sur `accounts/user/add/`. Même résultat après retrait de l'équipe puis nouvelle nomination. La durée du cookie est celle par défaut (14 jours).
- **Attendu :** « les anciennes sessions restent mortes » (docstring de `reactivate_account`, description du contrat, plan de test §2) et aucune règle contournable par une session déjà ouverte. Cas concret : compte d'administrateur volé, suspendu, puis rendu à son titulaire ; l'intrus retrouve tous les droits.
- **Portée :** pendant la suspension ou le retrait, la session ne donne rien. Le défaut est la résurrection. Une rétrogradation administrateur vers modérateur garde aussi la session, mais les droits sont relus en base.
- **Reproduire :** dans `apps/accounts/tests/`, avec les aides de `test_admin_guards.py` :
  ```python
  victim, actor = team_user(), team_user()
  client = logged(victim)
  team_services.suspend_account(actor, victim.pk, reason="x")
  team_services.reactivate_account(actor, victim.pk, reason="y")
  assert client.get(reverse("admin:index")).status_code == 302  # obtenu : 200
  ```
- **Piste :** faire entrer dans `get_session_auth_hash` un compteur incrémenté à la suspension et au changement de rôle (cela vaut aussi pour le retrait), ou supprimer les sessions du compte. À couvrir par un test d'abord.

### [BLOQUANT] B2. La déconnexion à la nomination d'un ambassadeur n'a aucun test

- **Où :** `backend/apps/accounts/services.py:838-854` (`make_ambassador`, ligne `revoke_devices`).
- **Observé :** comportement nouveau, voulu par la décision 3 et annoncé en passation §6 et §10.1. Sans la ligne, les 2093 tests de `accounts`, `ambassadors`, `trust`, `shops` et `loyalty` passent.
- **Attendu :** un test écrit en échec qui exige la révocation à la nomination (API refusée, rafraîchissement refusé), et l'absence de révocation quand le compte est déjà ambassadeur.
- **Reproduire :** supprimer la ligne dans une copie, puis `pytest apps/accounts apps/ambassadors`.
- Le code actuel est correct à la lecture : seul le test manque.

### [MAJEUR] M1. Un administrateur ambassadeur peut fixer le montant de sa propre commission par le barème

- **Où :** `backend/apps/ambassadors/services.py:329` (`create_commission_rate`), sans contrôle sur l'auteur ni sur la date d'effet.
- **Observé :** il ajoute un barème, y compris daté du passé. Ses commissions à venir prennent ce montant à leur création (`_settle_commission`, `_amount_at`), sans autre administrateur ; ses commissions en attente le prennent quand un autre les chiffre.
- **Attendu :** la décision 2 exige un autre administrateur pour sa propre commission. La passation §9 le signale, mais pas dans les choix à confirmer.
- **À décider :** refuser le barème à un administrateur qui a un profil d'ambassadeur, interdire la date passée, ou accepter le risque.

### [MAJEUR] M2. Les récompenses de fidélité expirent pendant la suspension du professionnel

- **Où :** écart déclaré en passation §7 (aucun code de `loyalty` modifié).
- **Observé :** les clients voient leurs cartes, le professionnel ne peut pas remettre les récompenses, le délai continue de courir.
- **Attendu :** une décision du responsable produit (geler le délai comme pour le boost, ou accepter). Tâche de suivi.

### [MINEUR] m1. L'ajout par l'admin Django nomme un membre sans numéro vérifié

- **Où :** `backend/apps/accounts/admin.py:246-253`.
- **Observé :** l'ajout avec le rôle `admin` répond 302 et crée un administrateur non vérifié, alors que `set_team_role` l'exige (`account_not_eligible`). L'action est journalisée.

### [MINEUR] m2. Superutilisateur : règle différente entre l'API et l'admin Django

- **Où :** `backend/apps/accounts/team_services.py:91-105` contre `admin.py:224-227`.
- **Observé :** par l'API, un administrateur ordinaire suspend un superutilisateur (200) ou le rétrograde, ce qui lui retire `is_superuser` sans moyen de le rendre par l'interface. L'admin Django le refuse.

### [MINEUR] m3. Trois gardes de l'admin Django sans test

- **Où :** `backend/apps/accounts/admin.py:200-213`.
- **Observé :** le code est correct, mais les mutations survivent. Sur son propre compte, `test_nobody_edits_his_own_role_activity_or_rights` envoie les groupes avec un changement de rôle, que le service annule : un envoi des seuls groupes n'est pas testé. Même chose pour les droits d'un compte hors équipe et les champs d'un compte anonymisé.
- **Attendu :** un cas « groupes seuls sur soi », un hors équipe, un anonymisé (numéro non réinscriptible).

### [MINEUR] m4. Passation §3 incomplète

- **Où :** `docs/handoffs/BE-067.md` §3.
- **Observé :** elle cite `verified=True` comme seule modification de test après le rouge. `test_suspension_effects.py` a aussi changé (`event.event_id` devient `event.uid`). Correction légitime.

### [MINEUR] m5. Comportements testés après le code

- **Où :** commits 48065ea, 073664b et 6077622.
- **Observé :** panne Redis à la suspension, réactivation et retrait par l'admin Django, rétrogradation non défaite par les groupes : tests ajoutés après l'implémentation.

## 5. Tâches de suivi proposées

- M1 et M2 après décision.
- m1, m2, m3.
- Surveiller le coût du journal quand le volume grandit (six requêtes triées par date, `django_admin_log` sans index sur `action_time`) ; non mesuré.
- schemathesis et pip-audit à passer avant le pilote (BE-071).

## Contre-revue du 2026-12-31 (6d18184)

Diff jugé : `1235272..6d18184`. HEAD n'a pas bougé pendant la contre-revue.

**VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1

### Résultats automatiques

| Vérification | Résultat |
|---|---|
| Suite complète (`suite.sh be067`) | 6918 passés, 2 ignorés, 6920 collectés, aucun échec |
| Couverture combinée | 99 % |
| `ruff check`, `ruff format --check`, `mypy` (624 fichiers), `bandit` | rc 0 |
| `makemigrations --check` | aucun changement |
| Contrat | à jour ; par rapport à origin/main, ajouts seulement et le 409 de `DELETE /me/` |
| Client frontend régénéré | identique au fichier commité |

### État des points

| Point | État | Preuve |
|---|---|---|
| B1 session de l'admin Django | **corrigé** | Sonde rejouée. Par l'API (suspension, retrait, rétrogradation, aller-retour de rôle) et par l'admin Django (suspension, retrait, rétrogradation) : la session de la victime donne 302 et ne revit pas ; l'auteur et un tiers gardent 200. |
| B2 nomination d'un ambassadeur | **corrigé** | Sans `revoke_devices`, `test_naming_an_ambassador_logs_the_account_out` échoue. |
| M1 barème | **corrigé** | Refus au service et dans l'admin Django (403), profil actif ou non ; 3 mutations tuées. |
| M2 récompenses pendant la suspension | hors BE-067 | Tâche BE-042-c, décision du responsable produit. Non compté. |
| m1 ajout d'un membre | **corrigé** | Ajout direct dans l'équipe et nomination avec changement de numéro refusés. `createsuperuser` crée toujours le premier administrateur (essayé sur une base neuve). |
| m2 superutilisateur | **corrigé** | 403 `superuser_required` sur les quatre actions, rien d'écrit ; un superutilisateur agit. |
| m3 gardes sans test | **corrigé** | Les trois anciennes survivantes sont tuées. |
| m4 passation §3 | **corrigé** | |
| m5 tests après le code | clos | Rien à reprendre sur l'historique. |

### Discipline TDD

| Correctif | Commit test | Commit correctif | Échec rejoué |
|---|---|---|---|
| B1 | 44df053 | 755b307 | 8 échecs, 2 passés |
| M1 | 3647a2e | a127195 | 3 échecs, 5 passés |
| m1, m2 | d04ca99 | f1aae05 | 7 échecs, 51 passés |
| B2, m3 (code déjà présent) | b45c87f, fddf47f | sans objet | vérifiés par mutation |

Tests existants modifiés : aucun affaiblissement. `test_creations_are_journalled[admin]` exigeait un comportement désormais refusé, remplacé par un test de refus ; deux tests sur un superutilisateur changent d'auteur, avec les mêmes assertions.

### Mutations

16 mutations : 15 tuées (B2, les trois gardes de m3, l'empreinte de session, les quatre fermetures de session, la garde superutilisateur, les trois gardes du barème, les deux refus de nomination). La survivante est l'équivalente déjà signalée (`has_add_permission` des comptes, doublée par le droit de modification).

### Migration `accounts/0011`

- `ALTER TABLE ... ADD COLUMN session_version integer DEFAULT 0 NOT NULL CHECK (session_version >= 0)` : 37 ms sur 200 000 comptes (verrou exclusif bref, pas de réécriture).
- Retour à 0010 puis réapplication : réussis.
- Ancien code (6077622) sur la base migrée : création et mise à jour d'un compte réussies ; une mise à jour complète conserve `session_version`.
- Déploiement progressif : limite sur les sessions décrite en passation §9, acceptable (personnel seul, 14 jours au plus ; vider `django_session` en cas de retour arrière).

### Limite signalée sur le numéro

La passation §9 dit qu'un numéro changé dans l'admin Django reste « vérifié » et qu'une nomination au second enregistrement passe. **La sonde montre le contraire :** après le changement, `is_phone_verified` est faux (`User.save` le remet à zéro) et la nomination au second enregistrement est refusée. Il n'y a pas de défaut à reporter sur BE-074.

### Nouveau point

#### [MINEUR] n1. La passation décrit une limite qui n'existe pas

- **Où :** `docs/handoffs/BE-067.md` §9, ligne « Changer le numéro d'un compte dans l'admin Django ne remet pas la vérification à zéro ».
- **Attendu :** retirer la ligne. La suivante (les sessions ne sont pas fermées au changement de numéro) reste exacte.
- **Reproduire :** changer le numéro d'un compte vérifié par `admin:accounts_user_change`, puis relire `phone_verified_at` (vide).

### Suivi et contrôles non faits

- `User._get_session_auth_hash` est une méthode privée de Django : la revoir à chaque montée de version (les tests de `test_admin_sessions.py` la couvrent).
- Non faits : `pip-audit` (service externe), `schemathesis` (absent du conteneur), typage, lint et tests du frontend (pas de `node_modules` dans le worktree), bascule réelle entre deux versions en service.

