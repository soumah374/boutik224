# Rapport QA BE-063 – backend

**Date :** 2026-12-30
**Commit examiné :** 78c5641 (base ed3aaa3)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 2 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| File, décisions, contestations, `dispute_open` | 351d339 | 1098053 | oui |
| Pas de décision sur son propre avis ou passage | 78c5641 | 1098053 (déjà implémenté) | non (test ajouté après, MINEUR 1) |

Preuve d'échec initiale présente et cohérente : **absente du handoff**. Reproduite à 351d339 : `ImportError: cannot import name 'ModerationAction'` (échec à la collecte).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/backoffice apps/trust --cov=…` | 289 réussis ; backoffice et trust : lignes non couvertes marginales. Le seuil global de 90 % n'est pas mesurable sur ce sous-ensemble (suite complète lancée par l'appelant) |
| Lint / format | `ruff check`, `ruff format --check` | OK |
| Typage | `mypy .` | OK (523 fichiers) |
| Sécurité | `bandit -r apps config -x "*/tests/*"` | aucun constat (avertissements `nosec` préexistants) ; `pip-audit` non lancé |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular --validate`, diff | identique à `openapi/schema.yml` ; aucun schéma ni énumération publié modifié ou retiré (ajouts seulement) ; voir MAJEUR 2 |
| Client généré | `openapi-typescript` 7.13.0, diff | identique |
| Mutations manuelles (9) | backoffice + `test_reviews.py` | 7 tuées, 2 survivantes (MINEUR 2) ; `mutmut` non lancé |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Le modérateur traite la file | `test_the_queue_*`, `test_hiding_then_restoring_a_review`, `test_suspending_then_reinstating`, `test_deciding_a_dispute` | oui (sauf MAJEUR 1) |
| Chaque action est tracée avec son motif | `test_every_decision_is_traced`, `test_a_refused_transition_leaves_no_trace` | oui |
| Accès refusé à un client | `test_only_the_team_can_moderate` | oui |
| Notification à l'auteur | `test_each_decision_tells_the_right_person`, `test_the_author_is_told_once_with_the_reason` | **non** (BLOQUANT 1) |

## 4. Problèmes

### [BLOQUANT 1] L'auteur n'est jamais prévenu : le consommateur n'est pas enregistré
- **Où :** `backend/apps/backoffice/apps.py:4` (pas de `ready()`) ; `backend/apps/backoffice/events.py:27`.
- **Observé :** aucun code de production n'importe `apps.backoffice.events`. Après `django.setup()` et le démarrage Celery, `handlers_for("moderation.action_taken") == []` (témoin `transaction.cancelled` : 1 handler). `dispatch_event` sur l'événement d'une suspension crée **0** notification. L'événement est consommé par personne et le message est perdu. Aucune des 8 notifications annoncées ne part.
- **Attendu :** `ready()` importe `.events`, comme dans `apps/trust/apps.py`.
- **Pourquoi les tests sont verts :** `tests/test_moderation.py:7` importe `events` et `deliver()` appelle le handler directement. Ajouter un test qui passe par `dispatch_event` (ou `handlers_for`) sans importer le module.
- **Reproduire :** `python -c "import django; django.setup(); from apps.core.events import handlers_for; print(handlers_for('moderation.action_taken'))"` → `[]`. Avec `ready()` ajouté sur une copie, le même dispatch crée 1 notification.

### [MAJEUR 1] Erreur 500 sur la file avec un curseur inutilisable
- **Où :** `backend/apps/backoffice/api/views.py:50` (tri sur l'annotation `first_report_id`) ; `backend/apps/core/pagination.py:48`.
- **Observé :** `GET /api/v1/backoffice/moderation/reports/?cursor=cD1hYmM=` (`p=abc`) → 500, `FieldDoesNotExist: Report has no field named 'first_report_id'`. `actions/` et `disputes/` renvoient 404.
- **Attendu :** 404 `not_found` (contrat de `DefaultCursorPagination` : « jamais une 500 »).
- **Piste :** corriger `_cursor_is_usable` pour les tris sur annotation, avec un test. Réservé à l'équipe, donc pas bloquant.

### [MAJEUR 2] `dispute_open` absent du contrat d'API
- **Où :** `backend/apps/trust/api/review_views.py:83`.
- **Observé :** la réponse 409 de `POST /reviews/` documente `review_exists`, `review_window_closed`, `shop_unavailable` ; `grep -c dispute_open openapi/schema.yml` → 0.
- **Attendu :** code documenté, schéma et client régénérés, pour que le frontend le gère.

### [MINEUR 1] Handoff sans preuve ROUGE ; commit `test:` 78c5641 après le `feat:`
Ce commit ajoute un test d'un comportement déjà livré et modifie aussi `views.py` et `report_services.py` (typage).

### [MINEUR 2] Conditions de droits non testées
`services.py:44` : retirer `user.is_staff` ou `user.is_active` de `is_moderator` laisse les 69 tests verts. Le comportement réel est correct (modérateur sans `is_staff` : 403). Ajouter les deux cas.

### [MINEUR 3] « Sans objet » incohérent quand le contenu n'est plus en ligne
- `keep` sur un avis d'une vitrine suspendue clôt en `dismissed`, pas `obsolete` (contraire au handoff §2 ; `report_services.py`, `keep_review`).
- `keep` sur une annonce ou vitrine temporairement hors ligne (vitrine suspendue, compte désactivé) clôt en `obsolete` ; les signaleurs ne peuvent plus resignaler après la remise en ligne. À confirmer comme voulu.

### [MINEUR 4] `suspend` et `keep` simultanés : les deux réussissent
8 essais sur 8 : 201 et 201, deux traces contraires. Les signalements peuvent finir `dismissed` alors que le contenu est suspendu. État sérialisable (comme `keep` puis `suspend`), sans perte de trace.

### [MINEUR 5] Annonce boostée suspendue puis rétablie
Elle revient `published` avec `boosted_until` et `boost_commune` conservés ; le temps de boost restant est perdu. À traiter avec BE-048.

## Vérifié sans défaut
- Droits : client, commerçant, `is_staff` sans rôle, modérateur sans `is_staff` : 403 ; non connecté : 401 ; compte désactivé refusé (403 avec authentification forcée).
- Ni signaleur, ni client, ni numéro dans les réponses ; numéros masqués dans les motifs et explications libres ; événement sans donnée personnelle.
- Atomicité (mutations tuées) ; deux décisions simultanées sur une contestation : 200 et 409.
- Aucun interblocage sur 8 essais de chaque : décision contre suppression de compte (annonce, vitrine, avis, contestation) et suspension contre signalement.
- Contestation et avis simultanés : jamais d'avis créé après la contestation ; liste des passages : 3 requêtes pour 3 comme pour 6 passages.
- Identifiants énormes : 404 ; note avec octet nul, trop longue, champ en trop : 400 ; vitrine effacée ou client supprimé : la file des contestations répond.

## Non vérifié
- Suite complète et seuil de couverture global (à la charge de l'appelant).
- `pip-audit` (réseau), `schemathesis` (API non démarrée), `mutmut`.
- Typage, lint et tests frontend (seul le client généré a été comparé) ; envoi réel push ou SMS.
- `docs/specs/` absent : diagrammes d'états et de séquence non comparés.

## 5. Tâches de suivi proposées
- MINEUR 3 à 5 (le 5 avec BE-048).
- Test transversal : tout module `apps/*/events.py` est bien enregistré au démarrage.

## Contre-revue

**Date :** 2026-12-30
**Commit examiné :** cacfc7f (depuis 78c5641)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 2

### Constats du premier passage
| Constat | État | Preuve |
|---------|------|--------|
| BLOQUANT 1, auteur jamais prévenu | **levé** | `dispatch_event` dans un processus qui n'importe pas `events` : 4 décisions, 4 notifications, aucune en double après une seconde livraison ; `notification.requested` a son consommateur. Retirer l'import de `ready()` fait échouer 3 tests, dont le nouveau test en processus neuf |
| MAJEUR 1, 500 sur la file | **levé** | curseurs inutilisables sur les trois listes : 200 ou 404, aucune 500 ; pages suivantes et précédente de la file correctes ; `-k "cursor or pagin"` sur tout `apps` : 111 réussis |
| MAJEUR 2, `dispute_open` hors contrat | **levé** | schéma identique à une régénération, client identique, code présent |
| MINEUR 1, preuve ROUGE | clos (documenté, handoff §5) | rouge des corrections reproduit à cc52699 : 5 échecs, 43 réussites, comme annoncé ; `test:` avant `fix:` |
| MINEUR 2, droits non testés | **levé** | mutations `is_staff` et `is_active` désormais tuées |
| MINEUR 3, « sans objet » | **levé** | réservé au contenu disparu (mutation tuée). Une annonce archivée non supprimée est « rejetée », conforme au handoff |
| MINEUR 4, `suspend` et `keep` simultanés | retiré | lecture partagée : `keep` puis `suspend` égale l'exécution en série ; dans l'autre ordre `keep` reçoit 409 (testé, 6 passages stables) |
| MINEUR 5, boost perdu | **ouvert**, reporté à BE-048 | inchangé |

### Nouveau constat
- **[MINEUR]** `backend/apps/backoffice/tests/factories.py:11` : `ModerationActionFactory` n'est utilisée par aucun test. À utiliser ou retirer.

### Régressions recherchées
- `pytest apps/core apps/backoffice` : 2765 réussis, 2 ignorés ; le registre des consommateurs est bien restauré après les tests qui le vident.
- `ruff check`, `ruff format --check`, `mypy`, `makemigrations --check` : sans erreur.

### Non vérifié
- Suite complète et seuil de couverture de 90 % : lancés par l'appelant ; le verdict suppose qu'ils sont verts.
- `bandit` non relancé sur cette tête, `pip-audit`, `schemathesis`, `mutmut` ; typage, lint et tests frontend ; envoi réel push ou SMS.
