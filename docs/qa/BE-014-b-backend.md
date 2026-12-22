# Rapport QA BE-014-b – backend

## Seconde revue (code assemblé dans `main`)

**Date :** 2026-12-22
**Commit examiné :** c48ee23 (`origin/main`), après une première passe sur f0cbea3
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 8

Décisions de l'utilisateur vérifiées : quota de 20 par heure et par membre ; traces conservées
12 mois ; démarrage sans fournisseur SMS sur choix explicite, désactivé par défaut.

### Constats de la première revue
| Constat | Statut |
|---------|--------|
| M1 numéro en clair dans le motif | Partiellement corrigé : toutes les formes citées sont masquées ; reste un cas (M1 ci-dessous) |
| M2 test « POST uniquement » | **Retiré : faux positif de ma part.** La mutation employée gardait la condition `request.method == "POST"` et ne changeait pas le comportement. Une mutation complète (liaison et condition) est détectée |
| m1 générations simultanées | Corrigé (réservation de 60 s) |
| m2 double clic | Corrigé avec JavaScript ; sans JavaScript, le serveur ne génère qu'un code |
| m3 renvoi tardif | Corrigé (identifiant signé et daté) |
| m4 refus par le rôle seul | Corrigé (mutation détectée) |
| m5 numéro dans l'URL de recherche | Inchangé, évalué par le développeur |
| m6 un code admin vérifie le numéro | Inchangé, conforme à l'exigence |
| m7 fonction trop longue | Corrigé |

L'explication de `debug_false` dans le handoff est désormais exacte, et la suite ne présente plus
les 4 échecs hérités une fois `main` à jour (1688 réussis sur la fusion d'essai avec ca0ff89).

### Discipline TDD
| Comportement | Commit test | Commit feat |
|--------------|-------------|-------------|
| Purge à 12 mois | 11f3251 (11 failed rejoués) | 16b368c |
| Démarrage et demande de code sans SMS | e69970e (8 failed, 20 passed) | 9f09357 |
| Masquage des numéros | 71f9916 (erreur d'import) | 4582e21 |
| Constats QA | 2bd1182 (erreur d'import) | d452718 |

Ordre respecté. Deux tests existants modifiés, adaptations légitimes :
- message d'un identifiant de soumission invalide (« UUID valide » devenu « formulaire expiré »),
  le champ ayant changé de nature ; les assertions « rien n'est généré » sont conservées ;
- 503 devenu 202 dans `test_failed_sms_does_not_delete_a_code_generated_meanwhile` (envoi en
  arrière-plan) ; le test détecte toujours une suppression aveugle du code.

### Résultats
| Vérification | Résultat |
|--------------|----------|
| f0cbea3, suite complète avec couverture | 1682 réussis, 4 échecs hérités, 98,23 % |
| f0cbea3 fusionné avec ca0ff89 | 1688 réussis |
| f0cbea3 : `ruff check`, `ruff format --check`, `mypy` (314 fichiers), `bandit`, `makemigrations --check` | OK |
| c48ee23, tests ciblés (comptes, SMS, masquage, `.env.example`, démarrage prod, Celery) | 829 réussis |
| c48ee23, suite complète, lint, typage, migrations, schéma | Verts en CI d'après la session principale ; non revérifiés |
| Migrations 0008 et 0007 annulées puis réappliquées avec des données | OK ; 0008 ne modifie que les libellés (aucun SQL), annuler 0007 supprime le journal |
| Mutations sur les correctifs (17 sur f0cbea3, 3 sur c48ee23) | voir n5 ; la mutation GET initiale était équivalente |
| Démarrage avec les réglages de production (18 combinaisons) | conforme |
| `celery` worker, `beat` et RabbitMQ réels | purge planifiée à 03 h 00 et exécutée ; scénario SMS en échec conforme |
| Navigateur (Chromium sans affichage) | script servi, bouton désactivé, un seul envoi |

### Envoi en arrière-plan (assemblage a658c3c, jusque-là non relu)
Vérifié : code admin généré avant le premier envoi, entre deux essais ou pendant l'envoi ;
abandon final (erreur temporaire, définitive ou imprévue) ; redélivrances ; échec de publication.
Dans tous les cas le code admin reste valable et aucun SMS n'est envoyé pour un code déjà remplacé
au moment de l'envoi. Avec un worker réel : un seul appel au fournisseur, réessai classé périmé,
code admin accepté. Sans fournisseur : 503 avant tout stockage, rien en file ; worker et `beat`
démarrent et avertissent. La suppression du doublon `discard_code` / `discard_if_current` et le
quota sous `scope="admin_otp"` sont corrects.

Une demande de SMS faite **après** la génération remplace toujours le code admin (comportement
documenté).

### Autres points demandés
- **Purge :** ligne d'exactement 12 mois conservée ; fins de mois et 29 février corrects ; lots ;
  interruption entre deux lots puis reprise complète ; seul le nombre est journalisé ; seule
  `AdminOtpIssue` est touchée ; 0 ou valeur non numérique refusés au démarrage. `beat` est bien un
  service de `compose.yaml` sur `main` ; aucun déploiement de production n'est décrit dans le dépôt.
- **503 sans fournisseur :** corps et en-têtes identiques avec ou sans compte, temps comparables
  (médianes 1,5 et 1,7 ms), quota par IP actif, quota du numéro non consommé.
- **Réservation de 60 s (Redis réel) :** 25 séries de 6 membres simultanés : un seul succès à
  chaque fois ; expiration réelle vérifiée ; un refus ne prolonge pas la réservation. Le blocage
  d'un numéro par un membre est borné par son quota.
- **Identifiant de soumission :** falsifié, brut, vide, d'un autre sel ou très long : refusé ;
  réutilisé par le même membre ou un autre : refusé. Il n'est pas lié au membre, sans conséquence.
- **Coût des expressions régulières :** linéaire, moins de 0,3 s sur 100 000 caractères.

### [MAJEUR] M1 – Un cas de saisie laisse encore le numéro dans le motif tracé
- **Où :** `backend/apps/core/log_filters.py:70` (début de suite de chiffres).
- **Observé :** certaines saisies collées à une abréviation ne sont pas masquées (déjà le cas avant
  la tâche). Détail transmis hors du rapport.
- **Attendu :** le numéro est masqué quel que soit le caractère qui le précède, avec un test.
- **Gravité :** MAJEUR, non bloquant (champs structurés conformes, saisie contraire à l'aide du
  champ, lecture sous permission).

### [MINEUR]
- **n1** `services.py:385` : la réservation n'est pas libérée si la génération échoue ensuite ; les
  autres membres attendent 60 s.
- **n2** `log_filters.py:59` : nouveaux faux positifs dans les logs (environ 8 % des listes
  d'entiers aléatoires, certaines adresses IPv4 : 0,3 % de l'échantillon). Timestamps, durées,
  montants en GNF, UUID et empreintes : pas de changement.
- **n3** Logs : quelques découpages inhabituels restent visibles (limite déclarée), et un montant de
  neuf chiffres sans devise est masqué.
- **n5** Tests manquants (mutations survivantes) : ramener au dernier jour du mois pour les jours 29
  à 31 ; prolongation de la réservation par le même membre ; appel du contrôle au démarrage ;
  sur c48ee23, suppression limitée à son propre code après un échec de publication
  (`services.py:124`). Le code est correct dans les quatre cas.
- **n6** Une durée de conservation démesurée passe le démarrage et fait échouer la purge chaque nuit.
- **n7** Un SMS déjà en cours d'envoi au moment de la génération arrive avec un code périmé
  (inhérent à l'envoi ; fenêtre égale à la latence du fournisseur).
- **m5, m6** (première revue) restent ouverts.

### Avant mise en service
Aucun retour en arrière nécessaire. Vérifier qu'un processus `beat` unique est déployé (sinon les
traces ne sont pas purgées). Corriger M1 de préférence avant le premier usage réel.

### Non vérifié
`make check` ; suite complète sur c48ee23 ; `mutmut` ; schemathesis ; frontend (revue séparée,
`docs/qa/BE-014-b-front.md`) et parcours navigateur de bout en bout avec lui ; configuration de
production réelle (fichiers statiques, proxy, fournisseurs SMS réels).

---

## Première revue (fe3c4a0)

**Date :** 2026-12-22
**Commit examiné :** fe3c4a0 (branche `feat/BE-014-b-otp-admin`, base 7390e56)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 7

Décisions de l'utilisateur transmises pendant la revue : quota de 20 générations par heure et par
membre (confirmé) ; traces `AdminOtpIssue` conservées 12 mois (purge développée après la revue, son
absence n'est pas un défaut de ce commit).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Origine « admin », suppression limitée à son propre code | d6225e8 | d5470e9 | oui |
| Service de génération tracée, permission, refus | 1ebdf55 | 3e7648d | oui |
| Écran d'administration et journal | 45b51d8 | 09ba72f | oui |
| Lint et typage (sans changement de comportement) | – | d217206 (`refactor`) | oui |
| Pannes Redis (tests de couverture après le code, déclarés) | 6dc50bb | – | accepté |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée sur chaque commit `test` :
6 failed (d6225e8), erreur de collecte `ImportError: AdminOtpRefusedError` (1ebdf55), 23 failed
(45b51d8). Aucun `skip`/`xfail` ajouté. Seul test existant modifié : signature d'un bouchon
(`test_otp_request_api.py`), aucune assertion changée.

## 2. Résultats automatiques
Conteneur jetable (image `backend-api`, `uv sync --frozen`, PostGIS et Redis dédiés), sur une copie
`git archive` de fe3c4a0 et une copie de 7390e56.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture (fe3c4a0) | `pytest --cov --cov-fail-under=90` | 1566 réussis, 4 échecs, 98,25 % |
| Tests (7390e56) | `pytest` | 1500 réussis, les 4 mêmes échecs |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 309 fichiers |
| Typage | `mypy .` | Success, 309 fichiers |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` | code 0 (avertissements `nosec` préexistants) |
| Dépendances | `pip-audit` sur l'export du verrou | 1 vulnérabilité : pillow 13.0.0, CVE-2026-137940, sans version corrigée indiquée ; dépendance non modifiée par la tâche |
| Migrations | `makemigrations --check` ; `0007` → `0006` → `0007` | No changes ; table supprimée puis recréée |
| Contrat OpenAPI | régénération sur les deux commits | identiques entre eux ; écart avec le fichier commité (deux réponses 429 des médias) préexistant sur 7390e56 |
| Outillage | `backend/scripts/check_tooling.sh` | OK |
| Mutations manuelles (18) | tests `-k "admin or otp_request or otp_verify"` | 16 détectées, 2 survivantes (M2, m4) ; `mutmut` non utilisé |

Attribution des 4 échecs à `main` : **confirmée**. `test_env_example_lists_every_variable…` signale
les mêmes trois variables sur les deux commits (`API_THROTTLE_ANON_PER_MINUTE`,
`API_THROTTLE_USER_PER_MINUTE`, `MEDIA_RETRY_WINDOW_HOURS`) : les variables `ADMIN_OTP_*` de la tâche
sont bien documentées. Précision sur le handoff : `…debug_false` ne tient pas au conteneur jetable ;
il échoue encore avec les variables `S3_*` définies, parce que `boot_prod` utilise son propre
environnement, sans `S3_BUCKET`.

## 3. Couverture des critères d'acceptation
Fichiers sous `backend/apps/accounts/tests/`.

| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Endpoint existant, même hash, TTL, contrat inchangé | `test_issues_a_code_stored_like_an_sms_code`, `..._for_a_new_number` ; schéma identique | oui |
| Limite d'essais, usage unique, remplacement | `test_attempt_limit_applies…`, `..._single_use`, `test_a_new_code_replaces…` | oui |
| Aucun SMS | `test_code_is_shown_once…` | oui |
| Permission dédiée (affichage, soumission), `is_staff` insuffisant | `test_staff_without_the_permission_gets_403…`, `test_service_requires_the_dedicated_permission` | oui |
| POST avec CSRF uniquement | `..._without_csrf_token_is_rejected`, `test_get_never_generates_a_code` | oui (test GET faible, M2) |
| Refus staff, superutilisateur, désactivé ; promotion ensuite | `test_refuses_*`, `test_account_promoted_after_generation…` | oui |
| Code nulle part hors réponse du POST, `no-store`, pas de réaffichage | `test_code_is_nowhere_but…`, `test_resubmitting_the_same_form…` | oui |
| Trace persistante, lecture seule, non supprimable | `test_each_generation_is_traced…`, `test_trace_is_read_only` | oui (motif : M1) |
| Quota par membre, indépendant du quota du numéro | `test_quota_per_staff_member`, `test_not_blocked_by_the_phone_request_quota…` | oui |
| Textes en français | `test_form_is_in_french_and_not_cached` | oui |
| Non-régression SMS, codes SMS du staff | `test_staff_can_still_log_in_with_an_sms_code`, suite OTP existante | oui |

### Vérifications exploratoires (tests temporaires, Redis réel pour la concurrence, non commités)
- 20 paires de générations simultanées sur le même numéro : un seul code valide à chaque fois, TTL
  posé, les deux appels réussissent et sont tracés (m1).
- 8 vérifications simultanées d'un même code : 1 succès.
- 30 générations simultanées par un membre : 20 créneaux consommés, 10 `RateLimitedError`.
- Permission par groupe, retrait effectif à la requête suivante ; superutilisateur sans `is_staff` :
  302 vers la connexion ; HEAD, PUT, PATCH, DELETE, OPTIONS : aucune génération.
- Aucune route d'API actuelle n'accorde de droit au staff par JWT (recherche de `is_staff`,
  `IsAdminUser`, `STAFF_ROLES`).
- Migration 0007 : aucune autre `0007` dans les worktrees au moment de la revue ;
  `feat/BE-014-a-otp-email` n'a pas encore de commit. La collision reste possible : la seconde tâche
  fusionnée devra renuméroter ou créer une migration de fusion.

### Purge à 12 mois
Rien ne la gêne : `created_at` est indexé, aucune clé étrangère ne pointe vers `AdminOtpIssue`,
`account_id` n'est pas une clé étrangère, et l'interdiction de suppression est limitée à l'admin.
Vérifié : suppression par l'ORM des lignes de plus de 365 jours, puis suppression possible du membre
(`PROTECT` libéré). La purge devra se faire par l'ORM (tâche planifiée), pas par l'admin.

## 4. Problèmes

### [MAJEUR] M1 – Un numéro écrit « 622 123 456 » reste en clair dans le motif tracé
- **Où :** `backend/apps/accounts/services.py:254` ; motifs de `backend/apps/core/log_filters.py:49`.
- **Observé :** `redact_text` ne masque pas des écritures pourtant acceptées par `normalize_phone` :
  `622 123 456`, `622-123-456`, `622.123.456`, `(622) 12 34 56`, `6 22 12 34 56`,
  `622  12  34  56` (doubles espaces), `62 21 23 456`. Le numéro est enregistré tel quel, affiché
  dans le journal de l'admin, non modifiable.
- **Attendu :** toute écriture d'un numéro guinéen acceptée par l'application est masquée dans le
  motif.
- **Reproduire :** `services.issue_admin_otp(membre, "+224622123456", "Rappelé au 622 123 456")`
  puis lire `AdminOtpIssue.objects.get().reason` → `Rappelé au 622 123 456` (numéro fictif).
- **Gravité :** MAJEUR et non bloquant : les champs structurés sont conformes (empreinte et deux
  chiffres), l'aide du champ demande de ne pas saisir de numéro, la lecture exige une permission.
  La limite vient du masquage commun et touche aussi les logs (préexistant). À corriger avant le
  premier usage réel, avec la purge.
- **Piste :** dans le service, masquer toute suite d'au moins 9 chiffres séparés par des caractères
  courants, avec un test paramétré sur les écritures ci-dessus.

### [MAJEUR] M2 – « POST uniquement » n'est pas réellement protégé par les tests
- **Où :** `backend/apps/accounts/tests/test_admin_otp_admin.py:116` ;
  code concerné `backend/apps/accounts/admin.py:233`.
- **Observé :** en remplaçant `request.POST if request.method == "POST" else None` par
  `request.POST or request.GET or None` et en laissant le reste, les tests ciblés passent (197). Le
  test GET n'envoie pas `submission_id` : le formulaire est invalide de toute façon.
- **Attendu :** un GET portant tous les champs valides, `submission_id` compris, ne génère rien, et
  un test le prouve. Le code actuel est correct.
- **Reproduire :** appliquer la mutation puis
  `pytest apps/accounts/tests -k "admin or otp_request or otp_verify"`.

### [MINEUR] m1 – Deux générations simultanées : le premier code meurt sans avertissement
- **Où :** `backend/apps/accounts/services.py:300`.
- **Observé :** les deux membres voient un code et les deux traces disent « Code généré » ; un seul
  code fonctionne. Conforme au principe « le dernier remplace », mais invisible pour le membre.

### [MINEUR] m2 – Double clic : le code est généré mais jamais vu
- **Où :** `backend/apps/accounts/admin.py:238`.
- **Observé :** le navigateur affiche la réponse du second envoi (avertissement « déjà envoyé ») ;
  la première réponse, qui portait le code, est abandonnée. Il faut régénérer (quota et trace en
  plus). Désactiver le bouton à l'envoi suffirait. Déduit du code, non essayé dans un navigateur.

### [MINEUR] m3 – Au-delà d'une heure, renvoyer le POST génère et affiche un nouveau code
- **Où :** `backend/apps/accounts/services.py:217`.
- **Observé :** après expiration de la clé de soumission (simulée), le même POST répond 200 avec un
  code et ajoute une trace. L'ancien code n'est pas réaffiché.

### [MINEUR] m4 – Refus par rôle seul non testé
- **Où :** `backend/apps/accounts/services.py:239`.
- **Observé :** supprimer `or user.role in User.STAFF_ROLES` ne fait échouer aucun test (le modèle
  impose `is_staff` pour ces rôles ; la clause est une défense contre un `update()` direct).

### [MINEUR] m5 – Recherche du journal par numéro : le numéro passe dans l'URL
- **Où :** `backend/apps/accounts/admin.py:190` (même pratique que `UserAdmin`, ligne 123).
- **Observé :** `?q=<numéro>` reste dans l'historique du navigateur et peut figurer dans les logs
  d'un proxy. Les logs d'accès de l'application n'enregistrent que le chemin.

### [MINEUR] m6 – Un code admin vaut preuve de possession du numéro
- **Où :** `backend/apps/accounts/services.py:163`.
- **Observé :** la connexion par ce code pose `phone_verified_at`, sans distinction avec le SMS, et
  la trace ne dit pas si le code a servi. Conforme à l'exigence (inscription comprise) ; à garder en
  tête pour les fonctions qui s'appuient sur la vérification du numéro (avis, fidélité, BE-083).

### [MINEUR] m7 – `issue_admin_otp` dépasse 50 lignes
- **Où :** `backend/apps/accounts/services.py:243`.

## Limites connues, évaluées
- **Saisie du code impossible à l'écran si `/auth/otp/` échoue :** acceptable pour ce lot backend,
  mais c'est le cas d'usage principal. La fonction n'est pas utilisable en panne SMS tant que la
  tâche frontend n'est pas livrée.
- **Fournisseur SMS exigé en production :** sans incidence sur cette tâche.
- **Annulation du code par une demande SMS d'un tiers :** bornée par les quotas existants.
- **Session ouverte avant une promotion au personnel :** sans effet aujourd'hui (aucune route JWT
  réservée au staff) ; à traiter avec BE-067.
- **Membre pouvant modifier les utilisateurs :** il peut retirer le statut staff d'un compte puis
  générer un code. Ne pas cumuler les deux permissions.

## 5. Tâches de suivi proposées
- Purge des traces de plus de 12 mois (tâche planifiée, avec tests aux bornes).
- Masquage des numéros : M1, dans le motif et dans les logs ; test GET complet (M2), test m4.
- Frontend : accès « J'ai déjà un code » à l'étape du numéro.
- Surveiller la CVE de pillow (hors périmètre de BE-014-b).
- Corriger les 4 tests en échec sur `main` (factories `listings`, schéma OpenAPI, `boot_prod`,
  `.env.example`) : `make check` ne peut pas être vert tant qu'ils échouent.

## Non vérifié
Rendu dans un navigateur et parcours avec le frontend réel ; `make check` tel quel ; `mutmut` ;
schemathesis (contrat inchangé, API non démarrée) ; comportement derrière un proxy de production.
