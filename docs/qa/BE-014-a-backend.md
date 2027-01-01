# Rapport QA BE-014-a – backend

**Date :** 2027-01-01
**Commit examiné :** `72a0ebb` (code backend de la tâche : `4c45fa9..cebe60d`)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 3 · MINEUR : 6

Le parcours tient sur les réponses, le temps, la prise de compte, le chiffrement et l'envoi. Le rejet porte sur un point : le quota e-mail par IP n'est compté que si le numéro visé a une adresse, ce qui permet de le déduire.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Normalisation, masquage, logs | `c6e6155` | `fa59009` | oui |
| Fournisseur d'e-mails, réglages | `eac36d7` | `de67420` | oui |
| Gestion de l'adresse | `fb9b7ab` | `b6461d4` | oui |
| Connexion par e-mail | `1fc86eb` | `8ea2a24` | oui |
| Suppression, rotation, migrations | `1292f16` | `a535e1c` | oui |
| Panne SMS sans fuite | `ab4e2e0` | `8cee304` | oui |
| Pannes, messages illisibles, courses | `a798d1a` | (code antérieur) | non (MINEUR 5) |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée sur les commits de test : `fb9b7ab` 40 échecs ; `1fc86eb` 27 échecs, 21 réussites ; `1292f16` 3 et 8 ; `ab4e2e0` 2 échecs. Chiffres identiques à la passation.

Tests modifiés après le rouge : retouches de typage et de style, et l'aide `relay()`. Le test remplacé (`test_sms_failure_still_discards_an_unbound_code`, `ab4e2e0`) attendait un traitement différent selon que le compte a une adresse : son remplacement est **justifié**, ce n'est pas un affaiblissement.

## 2. Résultats automatiques

| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | `suite.sh be014a` (8 parties) | 7603 collectés, 7601 passés, 2 ignorés, 0 échec ; couverture 99 % |
| Lint / format | `ruff check`, `ruff format --check` | verts (681 fichiers) |
| Typage | `mypy .` | vert |
| Sécurité | `bandit` | vert. `pip-audit` et `npm audit` non lancés (appel externe) |
| Migrations | `makemigrations --check` ; aller, retour à 0013, aller sur PostgreSQL | verts ; voir MAJEUR 2 |
| Contrat OpenAPI | `check_openapi_schema.sh` ; client régénéré hors worktree | schéma à jour ; client identique ; changements additifs |
| schemathesis, Playwright, bundle | | non lancés |

### Essais indépendants (sondes hors worktree)

| Essai | Résultat |
|---|---|
| Réponses, en-têtes, codes, `Retry-After`, quotas `otp:*` : 5 états de compte × 3 canaux × 7 situations (normal, panne SMS, panne e-mail définitive ou temporaire, deux pannes, canal éteint, quota e-mail à 0), demandes jusqu'au 429, vérifications fausses, identifiant faux, code expiré | identiques (21 cas) |
| Temps de `POST /auth/otp/` (vrai Redis, broker simulé, 400 mesures par cas) | médianes 1,57 à 1,59 ms ; aucun écart entre comptes |
| Codes d'un usage pour un autre, code d'un autre compte, rejeu, code en attente après changement | tous refusés |
| Session volée seule | 3 essais puis code détruit ; `email` répond `email_not_set` |
| Adresse dans la base, Redis, arguments Celery, logs (avec échec temporaire) | absente |
| Rotation (`User.email`, `EmailChange.previous_email`), suppression de compte | conformes |
| Avis rejoué deux fois ; `dispatch_otp` rejoué trois fois | 1 SMS ; 1 SMS et 1 e-mail |
| Faux serveur SMTP local : sans STARTTLS, puis certificat non fiable | envoi refusé, ni identifiants ni code transmis |
| Injection d'en-têtes (destinataire, sujet) | refusée |
| Filtre de logs sur entrées hostiles (jusqu'à 200 000 caractères) | 189 ms au pire |

### Mutations (copie hors worktree, 26, tests e-mail ciblés)

23 tuées. 3 survivantes : oubli des codes en attente après un changement (MAJEUR 3), remboursement des quotas e-mail déjà comptés et marqueur de nouvel essai (MINEUR 1).

## 3. Couverture des critères d'acceptation

| Critère | Test qui le couvre | OK |
|---|---|---|
| 1. Ajouter, vérifier, changer, retirer | `test_email_manage.py` | oui |
| 2. Code d'un canal vérifié, titulaire prévenu | `test_email_manage.py` | oui (MAJEUR 3) |
| 3. Rien ne révèle compte ni adresse | `test_request_is_identical_for_every_account` | **non** (BLOQUANT 1) |
| 4. Mêmes garanties ; boîte non inondable | `test_email_login.py` | partiel (MAJEUR 1) |
| 5. Chiffrement, masquage, rotation | `test_email_address.py`, `test_email_lifecycle.py` | oui |
| 6. Suppression, suspendu, interne | `test_email_lifecycle.py`, `test_email_login.py` | oui |
| 7. Fournisseur, réglages, injection, métriques | `test_mailer.py`, `test_email_settings.py` | oui |
| 8. Contenu du message | `test_email_only_for_a_verified_address` | oui |
| 9. BE-014-b et sessions inchangés | suite complète | oui |
| 10. Migrations sans verrou long, contrat | `test_email_lifecycle.py` | partiel (MAJEUR 2) |

## 4. Problèmes

### [BLOQUANT 1] Le quota e-mail par IP dit si un numéro a une adresse vérifiée

- **Où :** `backend/apps/accounts/email_login.py:111-120`, `backend/apps/accounts/email_quota.py:36-59`
- **Observé :** `email:quota:ip:<ip>` (20 par heure) n'est consommé que si le numéro demandé a un compte éligible avec adresse. L'attaquant voit son propre reste : à la limite, son code arrive par SMS au lieu de l'e-mail.
- **Attendu :** critère 3 et règle décidée : on ne révèle ni l'existence d'un compte, ni celle d'une adresse.
- **Reproduire :** depuis une seule IP, avec des comptes à soi (numéros et adresses à soi) :
  1. à T, une demande `sms` quelconque ouvre la fenêtre OTP par IP (1 h) ;
  2. à T+59 min, 9 confirmations par e-mail et 9 liaisons : 18 e-mails, la fenêtre e-mail commence ;
  3. à T+60 min, la fenêtre OTP repart (pas la fenêtre e-mail) : une demande `channel=email` pour le numéro visé ;
  4. deux demandes `channel=email` pour ses propres numéros.

  Mesuré (temps simulé par `freezegun`, faux Redis) :

  | Victime | Codes de l'attaquant |
  |---|---|
  | sans adresse | 2 par e-mail |
  | avec adresse | 1 par e-mail, 1 **par SMS** |

  La sonde utilisait 11 comptes. Coût : environ une heure d'attente ; un numéro par heure et par IP, davantage en comptant sur plusieurs numéros ou en changeant d'IP.
- **Même cause, à la lecture seulement (non essayé) :** le quota global (1 000 par jour) se consomme de la même façon ; le quota par boîte, quand il refuse, rembourse celui de l'IP, ce qui permettrait de tester si une adresse donnée est celle d'un numéro.
- **Piste :** pour toute demande de connexion `email` ou `both`, compter les quotas IP et global avant de lire le compte, identiquement pour tous, sans les rembourser quand le quota de la boîte refuse. Ajouter le test : l'état des quotas `email:quota:ip` et `global` est le même pour les cinq états de compte.

### [MAJEUR 1] Le quota par boîte se contourne avec les alias

- **Où :** `backend/apps/accounts/email_quota.py:44`, `backend/apps/accounts/email_address.py:49-51`
- **Observé :** `victime+00@…`, `victime+01@…` ont chacun leur quota. Sonde : 18 messages vers la même boîte en un quart d'heure (6 comptes, 2 IP), pour une limite de 10 par jour.
- **Attendu :** critère 4, « ne pas pouvoir inonder la boîte d'un tiers ». L'unicité des comptes peut rester telle quelle ; la **clé de quota** devrait ignorer le suffixe `+…` (et les points pour Gmail).
- Borné par les quotas OTP (20 par numéro et par jour, 10 demandes par heure et par IP) et le plafond global, d'où MAJEUR et non BLOQUANT.

### [MAJEUR 2] Migration 0014 sans `lock_timeout` sur `accounts_user`

- **Où :** `backend/apps/accounts/migrations/0014_user_email.py:11-27`
- **Observé :** avec une transaction d'écriture ouverte, `ALTER TABLE ... ADD COLUMN` attend sans limite ; pendant ce temps un simple `SELECT count(*) FROM accounts_user` échoue au délai de 3 s. Toute l'authentification serait bloquée.
- **Attendu :** critère 10 ; convention déjà suivie par `accounts/0012` : `SET LOCAL lock_timeout = '5s'` dans les deux sens. La clé étrangère de `EmailChange` verrouille aussi la table.
- 0015 (index concurrent), 0016 (`NOT VALID`) et 0017 (validation) sont corrects.

### [MAJEUR 3] Aucun test n'exige l'oubli des codes après un changement d'adresse

- **Où :** `backend/apps/accounts/email_services.py:167,182,197-203`
- **Observé :** en neutralisant `_forget_codes`, les 221 tests ciblés restent verts. Le code actuel est correct (sonde : refusé).
- **Attendu :** un test : un code de confirmation ou de liaison en attente ne vaut plus après un changement ou un retrait.

### [MINEUR 1] Remboursement des quotas e-mail et nouvel essai non testés
`email_quota.py:33-34,57-58,61` : deux mutations survivent.

### [MINEUR 2] Ancienne adresse gardée sans limite si l'avertissement échoue
`email_notices.py:27-40` : après épuisement des reprises, l'adresse chiffrée reste jusqu'à la suppression du compte (constaté après un échec temporaire ; effacement à la suppression vérifié). Prévoir une purge. À l'ajout, le seul avertissement est le SMS : s'il est refusé définitivement, le titulaire n'est pas prévenu.

### [MINEUR 3] Contrôles de production incomplets
`config/settings/prod_checks.py:25,274` accepte `127.0.0.2`, `0.0.0.0` ou `localhost.` ; `base.py:290` ne borne pas `EMAIL_SMTP_TIMEOUT` (0 ou négatif accepté au démarrage).

### [MINEUR 4] Quotas silencieux qu'un tiers peut épuiser
10 envois par jour vers une boîte, 1 000 au total : ensuite repli sur le SMS. Sans effet sur la connexion tant que le SMS fonctionne ; pendant une panne SMS, le titulaire ne reçoit plus rien. Seule la métrique `quota_reached` le signale. Limite avouée dans la passation.

### [MINEUR 5] Tests écrits après le code
`a798d1a` (session fermée en cours de route, compte promu entre deux étapes, pannes). Annoncé dans la passation ; ces tests tuent bien les mutations correspondantes.

### [MINEUR 6] Déploiement mélangé et file partagée
Un ancien worker rejette `dispatch_otp` et `send_account_code`, et traiterait `account.email_changed` sans consommateur (avis perdu, ancienne adresse conservée) : déployer API, workers et beat ensemble. Les envois SMTP passent par la file `default`, partagée avec des tâches périodiques : un serveur lent la retarde.

## 5. Avis sur la confirmation par l'adresse actuelle

Acceptable pour le **retrait**. Déconseillé pour le **changement** : qui a un accès passager à la boîte peut déjà se connecter (avec le numéro), et peut en plus installer sa propre adresse, qui survit à la reprise de la boîte par le titulaire. Celui-ci reçoit un SMS et peut revenir en arrière, mais doit aussi fermer les appareils. Proposition : exiger le SMS pour changer d'adresse. Décision du responsable.

## 6. Non vérifié

- Vrai serveur SMTP, délivrabilité, broker et workers réels, `dev_file` dans la pile compose.
- Ancien code applicatif sur le nouveau schéma (jugé à la lecture : colonnes nulles sans défaut).
- `pip-audit`, `npm audit`, schemathesis, `mutmut` (mutations faites à la main), lint, typage, tests et build du frontend, Playwright, CI.
- Temps de réponse des endpoints `/me/email/` et de la vérification (seul `POST /auth/otp/` a été chronométré).
- `docs/specs/` absent : diagrammes non comparés.

Nettoyage : copies et base `qa_mig` supprimées ; les bases de test `test_*` restent dans le conteneur dédié `be014a-db`. Aucun processus laissé en arrière-plan.

## 7. Tâches de suivi proposées

- Correction BE-014-a : BLOQUANT 1 et les trois MAJEUR.
- Purge des lignes `accounts_emailchange` anciennes.
- BE-074 : points du § 10 de la passation.
