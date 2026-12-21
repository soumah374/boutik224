# Rapport QA BE-005 – backend (Outbox, bus d'événements et Celery)

**Date :** 2026-12-21
**Commit examiné :** comportement sur `c5b925f` (branche `feat/BE-020-vitrine-professionnelle`, contient BE-005) et sur le merge d'origine `a290ae9` (worktree temporaire, supprimé) ; TDD jugé sur `bfaed38` (test) et `ba297cc` (feat).
**Revue :** rétroactive (BE-005 déjà fusionnée via PR #2).
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 5

Non vérifiable : `docs/specs/` n'existe pas (Architecture §3.4, diagramme de séquence outbox, convention de nommage des événements non comparés). Pas de RabbitMQ réel, pas d'`mutmut` (mutations manuelles à la place), `pip-audit` absent du conteneur, schemathesis non lancé (aucun endpoint ajouté).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Rollback sans ligne outbox, refus hors transaction | bfaed38 | ba297cc | oui |
| Relais : published_at, FIFO, lot, tentatives, last_error | bfaed38 | ba297cc | oui |
| Consommateur idempotent (event_id, consumer), rollback du handler | bfaed38 | ba297cc | oui |
| CeleryEventPublisher (`test_publishers.py`) | — | ba297cc | NON (test écrit avec le feat, admis par le handoff) |

Preuve d'échec initiale présente et cohérente : oui (ImportError `publish_event` sur 3 fichiers de tests, cohérent avec bfaed38 ; non rejouée car l'état rouge n'existe plus que sur bfaed38 seul, et `test_outbox.py` y a été adapté aux nouveaux noms sans retrait de comportement).

Mutations manuelles (27 tests outbox/relais/idempotence/publisher) :
- tués : suppression de l'idempotence (3 échecs), `attempts += 1`, troncature de `last_error`, garde « hors transaction », `task_id=event_id`, taille de lot ;
- survivants : `skip_locked=True` -> `False` (aucun test de concurrence), `last_error` non remis à vide après succès, nom du consommateur figé dans `dispatch_event` (le test de consommateurs distincts appelle `consume_event` directement, pas la tâche).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture (c5b925f) | `pytest apps/core --cov=apps/core` (conteneur api) | 339 passed ; apps/core 99 % ; outbox/events/publishers/services/tasks 100 % |
| Tests (a290ae9) | idem, conteneur jetable, `--create-db` | 148 passed ; apps/core 98 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 247 fichiers formatés |
| Typage | `mypy .` | Success, 247 fichiers |
| Sécurité | `bandit` sur les 5 fichiers BE-005 | aucun problème ; `pip-audit` : non disponible |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| OpenAPI | `spectacular` vs `openapi/schema.yml` | identique |
| Bundle / Lighthouse / Playwright | — | sans objet |

Remarque : sans `--create-db`, un test lancé sur une base de test réutilisée par une autre branche échoue au flush (FK `shops_shop_trades`) ; ce n'est pas un défaut de BE-005 (cf. `make test-fresh`).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Publié seulement si la transaction est validée | `test_rollback_leaves_no_outbox_row`, `test_nothing_is_published_for_a_rolled_back_transaction`, `test_publish_event_does_not_call_the_broker` | oui |
| Reçu deux fois = traité une fois | `test_idempotent_consumer.py` (même id deux fois, consommateurs distincts, contrainte d'unicité) | oui |
| Relais marque published_at | `test_relay_marks_published_at_and_sends_event` | oui |
| Nouvelle tentative après échec | `test_failed_publication_is_retried_on_next_run`, `test_one_failure_does_not_block_other_events` (côté relais) | oui côté relais ; non côté consommateur (voir M2) |
| Celery + beat, relais périodique | `test_relay_task...`, test de planification beat (configuration seulement) | partiel (voir M1) |
| Table core.outbox | modèle `OutboxEvent` + migration 0002 | oui |

## 4. Problèmes
### [MAJEUR] M1 – Pile d'exécution non câblée : ni beat, ni queue `events`, ni RabbitMQ
- **Où :** `backend/compose.yaml:56` (`celery -A config worker -l info`), `backend/config/settings/base.py:234,243-249`
- **Observé :** aucun service beat ; le worker n'écoute pas la queue `events`. `docker exec backend-worker-1 celery -A config inspect active_queues` ne liste que `default`. Même état sur `a290ae9`. Broker par défaut = Redis, aucune config RabbitMQ. Chaîne relais -> dispatch jamais exécutée hors tests (mode eager). Le handoff le signale mais ne le corrige pas.
- **Attendu :** « Celery + beat », relais périodique vers RabbitMQ : service beat, `-Q default,events` (ou routage), broker documenté pour la prod.
- **Reproduire :** commande ci-dessus.

### [MAJEUR] M2 – Un échec de handler perd l'événement, et un handler en échec bloque les suivants
- **Où :** `backend/apps/core/tasks.py:19-24`
- **Observé :** `dispatch_event` n'a ni `autoretry_for`, ni backoff, ni file d'échecs (`autoretry_for=None`, `acks_late=True`). L'événement est déjà `published_at` ; si le handler lève, la tâche échoue, le message est acquitté et personne ne rejoue. Preuve (test exploratoire) : avec deux handlers, le premier lève, le second n'est pas exécuté pour cette livraison. `consume_event` est rejouable mais rien ne le rejoue.
- **Attendu :** « nouvelle tentative après échec » vraie de bout en bout : retry avec backoff plafonné + dead-letter, et isolation des handlers (une tâche par handler, ou exceptions collectées).
- **Reproduire :** test `qa_scratch` (supprimé) enregistrant 2 handlers dont le premier lève, puis `dispatch_event(uuid, "t.x", {})`.

### [MAJEUR] M3 – Aucun plafond de tentatives, backoff ni purge
- **Où :** `backend/apps/core/services.py:116-144`, modèles `OutboxEvent`/`ProcessedEvent`
- **Observé :** un événement empoisonné est réessayé toutes les 5 s indéfiniment ; les lignes publiées et `ProcessedEvent` croissent sans limite. Dette connue du handoff, sans tâche de suivi ouverte.
- **Attendu :** plafond/backoff (état « failed » à surveiller) et tâche de purge planifiée.

### [MINEUR] m1 – `test_publishers.py` écrit après le code (TDD non respecté sur ce point, admis dans le handoff).
### [MINEUR] m2 – Concurrence du relais non testée (`skip_locked` survit à la mutation) ; test d'intégration broker réel absent (`send_task` simulé).
### [MINEUR] m3 – `dispatch_event` : nom de consommateur non couvert par un test de la tâche (mutation survivante) ; `last_error` remis à vide après succès non testé.
### [MINEUR] m4 – `relay_pending_events` appelle le broker dans la transaction qui verrouille les lignes : latence broker = verrous longs ; livraison « au moins une fois » documentée mais le commit du relais échoué republie (absorbé par l'idempotence).
### [MINEUR] m5 – Aucun handler métier enregistré (`register_handler`) ni import automatique garanti dans le worker : à cadrer avec les premiers consommateurs.

## 5. Tâches de suivi proposées
- Câbler compose : service beat, `-Q default,events`, RabbitMQ (M1).
- Retry/backoff/dead-letter et isolation par handler dans `dispatch_event` (M2).
- Plafond de tentatives, statut d'échec, tâche de purge Outbox/ProcessedEvent (M3).
- Tests : concurrence du relais, tâche `dispatch_event` de bout en bout, intégration RabbitMQ (m2, m3).
