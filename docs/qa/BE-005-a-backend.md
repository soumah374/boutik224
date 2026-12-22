# Rapport QA BE-005-a – backend (câblage RabbitMQ/beat/file events, reprise des handlers en échec)

**Historique :** première revue 2026-12-21 (REJETÉ, 2 BLOQUANT / 3 MAJEUR / 5 MINEUR, conservée plus bas) ; seconde revue 2026-12-22.

---

# SECONDE REVUE (2026-12-22)

**Commits examinés :** 2afd8dc (test), cc7d48c (fix), 055ea49 (test), ab7f18e (fix), 30fdf96 (handoff), au-dessus de 84e3f6b. Branche `fix/BE-005-a-bus-evenements`.
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 (nouveaux, suivi) · MINEUR : 5

## S1. Discipline TDD
| Comportement | Commit test | Commit fix | Ordre |
|--------------|-------------|------------|-------|
| B1, B2, M1 à M3, m4 (35 tests) | 2afd8dc | cc7d48c | oui |
| Redélivrance d'un échec définitif | 055ea49 | ab7f18e | oui |

- Rouge rejoué par mes soins : l'arbre de 2afd8dc seul donne `22 failed, 13 passed` (identique au handoff).
- Un test existant modifié dans le commit fix (`test_replay_command_all_ignores_resolved_events` : cible du `mock.patch` déplacée vers `apps.core.services.replay_failed_event`, assertion inchangée) : déclaré au handoff, justifié par le refactoring en `replay_failed_events`.
- Mutations manuelles (copie hors du dépôt, tests de reprise relancés après chaque mutation) : 13 mutants sur 13 tués : `REJECT_ON_WORKER_LOST` désactivé, `>=` en `>` sur le compteur de livraisons perdues, `permissions=["change"]` retiré, filtre de statut retiré de la transition atomique, `mark_failure_final` retiré du rejeu non planifié, comparaison inversée de `release_stale_failures`, saut des échecs définitifs retiré, replanification sur panne retirée, `Reject` retiré, essai consommé par une panne, `resolve_failure` neutralisé, remise à zéro de `lost_deliveries` retirée, isolation de la boucle retirée.

## S2. Résultats automatiques (pile dédiée : PostGIS 16, Redis, image `be002a-api`, worktree monté ; supprimée ensuite)
| Vérification | Résultat |
|--------------|----------|
| `pytest --create-db --cov --cov-report=term-missing` | **934 passed**, couverture **98 %** (2903 lignes, 45 manquantes) ; tasks.py 100 %, config/celery.py 100 %, services.py 99 % (ligne 311), admin.py 97 % (ligne 47) |
| `pytest` relancé avec `--reuse-db` (2 fois, dont une après le seul lot transactionnel) | 934 passed à chaque fois (voir m6) |
| `ruff check .` / `ruff format --check .` | OK / 253 fichiers formatés |
| `mypy .` | Success, 253 fichiers |
| `bandit -q -r apps config -x "*/tests/*"` | aucun problème |
| `makemigrations --check --dry-run` | No changes detected |
| `spectacular --validate --fail-on-warn` puis `git status` | schéma inchangé (aucun endpoint touché) |
| `pip-audit` | non disponible dans l'image |

## S3. Essais réels (RabbitMQ 3.13.7, worker `-Q default,events -c 2`, handlers factices dans une copie hors dépôt, 3 essais max)
| Scénario | Résultat |
|----------|----------|
| B1 : handler qui tue son processus fils (SIGKILL) une fois | message remis en file, handler repris, `FailedEvent` `resolved` (`lost_deliveries=1`), un seul `ProcessedEvent` |
| B1 : handler qui tue toujours son processus | 3 exécutions puis `failed` (`lost_deliveries=3`, `WorkerLost: livraison interrompue`) ; handler sain exécuté une fois, non bloqué ; files vides ensuite |
| B2 : base arrêtée à l'arrivée de 3 événements | worker vivant, journaux « état non enregistré, essai replanifié » ; au retour de la base les 3 événements sont traités (aucun perdu, aucun doublon), files vides |

## S4. Constat par constat de la première revue
| Constat | Statut | Preuve |
|---------|--------|--------|
| B1 perte d'un processus fils | CORRIGÉ | `CELERY_TASK_REJECT_ON_WORKER_LOST = True` + compteur borné ; 6 tests, mutants tués, essai réel |
| B2 panne autour des handlers | CORRIGÉ | replanification du même essai par handler, `Reject(requeue=True)` si rien ne peut être planifié ; 8 tests, essai réel |
| M1 droits de « Rejouer » | CORRIGÉ | `permissions=["change"]` ; test lecture seule / modification ; mutant tué |
| M2 `retrying` bloqué | CORRIGÉ | retour à `failed` si planification impossible, traitement par ligne (commande : code d'erreur ; admin : message), `release_stale_retries` toutes les 10 min ; 5 tests |
| M3 rejeu concurrent | CORRIGÉ | `UPDATE` conditionnel `failed` -> `retrying` ; test à 4 threads sur base réelle + instance périmée ; mutant tué |
| m1 TDD admin | historique, non répété | — |
| m2 `time_limit` / alerte | non traité (assumé au handoff) | suivi |
| m3 payload en clair | non traité | suivi |
| m4 volume et hostname RabbitMQ | CORRIGÉ (configuration ; recréation réelle non essayée) | test de configuration |
| m5 beat CI / double beat | non traité | suivi |

## S5. Points remontés par le développeur de BE-011-a
1. **Tests transactionnels et `--reuse-db` : NON REPRODUIT, classé MINEUR (m6).** Exécutions avec `--reuse-db` après `--create-db`, puis après le seul lot `test_event_retry` + `test_event_durability` + `test_phone_migration` : 934/934, 46/46, 934/934. Raisons structurelles : pytest-django exécute les tests transactionnels en dernier, et aucune migration ne sème de données (seule `accounts/0003` transforme des comptes existants). Le défaut peut apparaître si une exécution est interrompue pendant `test_phone_migration` (la fixture laisse alors la base à `accounts/0002`) ou si un test à threads laisse une connexion ouverte : cause préexistante à BE-005-a. À redemander au développeur : commande et sortie exactes ; recommandation : `make test-fresh` après tout arrêt brutal, ou un `django_db_setup` qui migre vers les feuilles.
2. **Journaux Celery qui exposent les arguments : CONFIRMÉ, MAJEUR (M4).** Ce sont les lignes `celery.worker.strategy` (« received ») et `celery.app.trace` (« succeeded ») qui portent les arguments, via le champ `data` (`extra={'data': ...}`) sérialisé par le formateur JSON ; le texte du message n'en contient pas.

## S6. Problèmes

### [MAJEUR] M4 – Les arguments de toute tâche (donc le payload des événements) sortent dans les journaux
- **Où :** `backend/config/settings/base.py:284-306` (formateur JSON, handler console) ; émetteurs `celery.worker.strategy` et `celery.app.trace` (Celery 5.7).
- **Observé :** worker réel avec le `LOGGING` du projet, `dispatch_event` avec `{"phone": "+224 621 23 45 67", "name": "Mamadou Diallo", "address": "Rue 12 Kaloum", "note": "tel 621234567"}`. Sortie : `"data": {"args": "['…', 'probe.none', {'phone': '[PHONE]', 'name': 'Mamadou Diallo', 'address': 'Rue 12 Kaloum', 'note': 'tel [PHONE]'}]", ...}` sur les deux lignes. Le masquage couvre téléphones et jetons, pas noms ni adresses. Vaut aussi pour les tâches SMS (BE-007) et `run_event_handler` (payload dans les arguments).
- **Attendu :** « aucune donnée personnelle dans les logs » : retirer ou masquer `data["args"]` et `data["kwargs"]` pour ces deux loggers, avec test.
- **Gravité :** MAJEUR et non BLOQUANT : comportement hérité de BE-005/BE-007, la convention de `publish_event` interdit les données personnelles dans les payloads et les téléphones sont masqués. À traiter avant tout événement portant un nom ou une adresse.
- **Reproduire :** `celery.contrib.testing.start_worker` (broker `memory://`) avec `dictConfig(settings.LOGGING)`, puis `dispatch_event.apply_async(...)`.

### [MAJEUR] M5 – Test instable : `test_stored_error_and_logs_hide_phone_numbers`
- **Où :** `backend/apps/core/tests/test_event_retry.py:258` (`assert "621" not in caplog.text`).
- **Observé :** échec constaté 2 fois sur une trentaine d'exécutions, sans changement de code. Cause démontrée : le journal contient l'`event_id` UUID aléatoire ; s'il contient « 621 » (probabilité de l'ordre de 1 à 3 % par exécution), l'assertion échoue. Reproduction déterministe avec `uuid.uuid4` figé sur `00000000-0000-4000-8000-000062100000`.
- **Attendu :** asserter sur le numéro complet (`"621 23 45 67"`, `"621234567"`, `"+224 621"`) ou utiliser un identifiant fixe sans « 621 ».
- **Impact :** échec aléatoire de la CI (présent aussi lors de la première revue).

### [MINEUR] m6 – Fragilité de `--reuse-db` après interruption (S5.1) ; cause préexistante.
### [MINEUR] m7 – La replanification sur panne est illimitée (délai plafonné à 300 s) : une erreur permanente hors du handler (bug dans `record_handler_failure`) boucle indéfiniment sans alerte.
### [MINEUR] m8 – Une ligne `FailedEvent` peut apparaître puis passer à `resolved` après un simple redémarrage du worker (messages réservés marqués « redélivrés ») et consommer des essais de `lost_deliveries` ; documenté au handoff.
### [MINEUR] m9 – `release_stale_retries` rend rejouable une reprise inactive depuis 1 h, sans alerte ; aucun `time_limit` ni supervision de `FailedEvent.status=failed` (reliquat m2 et m3 de la première revue).
### [MINEUR] m10 – Recréation du conteneur RabbitMQ (volume) non essayée en réel.

## S7. Tâches de suivi proposées
- M4 : masquer `args`/`kwargs` des journaux Celery (test avec worker en mémoire).
- M5 : stabiliser l'assertion.
- m2/m7/m9 : métrique ou alerte sur `FailedEvent.status=failed` et sur les replanifications ; `time_limit` des handlers.
- m6 : consigne ou fixture de recréation de base après interruption.

## S8. Points non vérifiés
`pip-audit`, `mutmut` (mutations manuelles à la place), schemathesis (aucun endpoint modifié), recréation du conteneur RabbitMQ, deux beats simultanés, charge.

---

# PREMIÈRE REVUE (2026-12-21, archivée) — REJETÉ

**Date :** 2026-12-21
**Commits examinés :** 22d705a (test), 23df984 (feat), 543e992 (test), c0ca1f0 (fix), 84e3f6b (handoff) ; base origin/main 2e062dc. Branche `fix/BE-005-a-bus-evenements`.
**VERDICT : REJETÉ**
BLOQUANT : 2 · MAJEUR : 3 · MINEUR : 5

Non vérifié : voir section 7.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat/fix | Ordre respecté |
|--------------|-------------|-----------------|----------------|
| Reprise, épuisement, délai, isolation, rejeu service/commande, masquage, compose, files, import | 22d705a | 23df984 | oui |
| Exchange propre à chaque file, import limité à `apps.*` | 543e992 | c0ca1f0 | oui |
| Action d'admin « Rejouer », interdiction de suppression, signal d'import du worker | — | 23df984 | NON : tests ajoutés dans le commit feat (non déclaré au handoff, qui ne mentionne que le déplacement d'une assertion de `retry_delay`) |

Preuve d'échec initiale : cohérente avec 22d705a (non rejouée). Pas de `skip`/`xfail`.

Mutations manuelles (annulées ensuite ; 13 tests de reprise et de configuration) : tous tués.
- délai constant au lieu d'exponentiel : tué ;
- `attempt <= MAX` au lieu de `<` : tué ;
- `resolve_failure` supprimé : tué ;
- `mark_failure_final` neutralisé : tué ;
- rejeu autorisé quel que soit le statut : tué ;
- masquage de l'erreur retiré : tué.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov` (pile boutik-be005a) | 909 passed, couverture 98 % (config/celery.py 100 %) ; voir réserve section 7 |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 252 fichiers formatés |
| Typage | `mypy .` | Success, 252 fichiers |
| Sécurité | `bandit -q -r apps config -x "*/tests/*"` | aucun problème |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Migration 0004 réversible | `migrate core 0003` puis `migrate core` | OK dans les deux sens |
| OpenAPI | `spectacular --validate --fail-on-warn` vs `openapi/schema.yml` | identique |
| pip-audit | — | non disponible dans l'image |
| Compatibilité BE-023 | lecture de `../be023` sans le modifier | BE-023 n'ajoute qu'une migration `shops/0002_shop_qr` : aucun conflit avec `core/0004` |

## 3. Essai réel (RabbitMQ 3.13.7, worker `-Q default,events`, beat, handlers factices retirés ensuite)
| Scénario | Résultat |
|----------|----------|
| Événement avec un handler réussi et un handler qui échoue | réussi exécuté une fois et jamais rejoué ; échec relancé après 5, 10, 20, 41 s ; `FailedEvent` `failed`, 5 essais, erreur masquée (`[PHONE]`) : conforme |
| Import des handlers au démarrage du worker | journal « Handlers d'événements importés » : conforme |
| Files `default` et `events` durables, exchange et clé propres | conforme |
| `/health/ready` | 200 avec RabbitMQ, 503 `broker: error` sans lui : conforme |
| Arrêt brutal (SIGKILL) du processus principal du worker pendant un handler | message redélivré, handler ré-exécuté une seule fois (effet de bord possible deux fois, inhérent) : conforme |
| Arrêt brutal (SIGKILL) d'un processus fils du pool pendant un handler | **événement perdu en silence** (voir B1) |
| Base de données indisponible à la réception de l'événement | **événement perdu en silence** (voir B2) |
| Redémarrage de RabbitMQ pendant des reprises planifiées | reprises poursuivies jusqu'à l'échec définitif (redémarrage bref ; durabilité sur recréation du conteneur non vérifiée) |

## 4. Couverture des critères
| Critère | Test / essai | OK |
|---------|--------------|----|
| M1 RabbitMQ, beat, `-Q default,events`, readiness | `test_event_runtime_config.py`, essai réel | oui |
| M1 pytest et CI sans broker | `CELERY_TASK_ALWAYS_EAGER`, CI inchangée | oui |
| M2 délai croissant, essais bornés | `test_retries_are_scheduled_with_an_increasing_capped_delay`, `test_attempts_are_bounded_...`, essai réel | oui |
| M2 conservé, consultable, rejouable | tests service, commande, admin ; essai réel | oui (réserves M1, M2) |
| M2 un échec n'empêche pas les autres | `test_one_failing_handler_does_not_block_the_other` | oui |
| M2 un handler réussi n'est pas rejoué | test dédié, essai réel | oui |
| M2 « jamais perdu en silence » | — | **NON** (B1, B2) |
| Imports des handlers garantis dans le worker | tests + essai réel | oui |

## 5. Problèmes

### [BLOQUANT] B1 – La perte d'un processus fils du worker fait disparaître l'événement
- **Où :** `backend/config/settings/base.py:237` (`CELERY_TASK_ACKS_LATE = True` sans `CELERY_TASK_REJECT_ON_WORKER_LOST`), `backend/apps/core/tasks.py:68-89`.
- **Observé :** si un processus fils du pool est tué pendant un handler (cas courant : dépassement mémoire du conteneur), Celery journalise `WorkerLostError`, acquitte le message et ne le redistribue pas. Aucune ligne `FailedEvent`, aucune ré-exécution. Après l'essai : files vides, aucune trace de l'événement alors que `published_at` est posé. À l'inverse, la mort du processus principal est bien rattrapée par la redélivrance (`acks_late`). Le handoff teste uniquement ce second cas (`SystemExit` en unitaire).
- **Attendu :** critère M2, « conservé, consultable, rejouable », jamais perdu en silence : activer `task_reject_on_worker_lost` (l'idempotence `ProcessedEvent` rend la redélivrance sûre) ou enregistrer l'échec ; et un test d'intégration.
- **Reproduire :** pile boutik-be005a, handler qui dort 40 s, tuer le processus fils avec SIGKILL pendant l'exécution, puis consulter `core_failedevent` et `rabbitmqctl list_queues`.

### [BLOQUANT] B2 – Une erreur d'infrastructure autour de la boucle des handlers perd l'événement (relève de M2, pas de M3)
- **Où :** `backend/apps/core/tasks.py:42-58` (`record_handler_failure` appelé dans le `except` sans protection), `:81-88` (boucle de `dispatch_event`) ; `backend/apps/core/services.py:219-222`.
- **Observé :** avec la base arrêtée, `dispatch_event` lève `OperationalError`, la tâche échoue, le message est acquitté, aucun handler n'est exécuté, aucune ligne `FailedEvent` n'est écrite (impossible sans base) et l'outbox est déjà `published_at` : événement perdu sans trace récupérable. Même mécanisme si `record_handler_failure` lui-même échoue : les handlers suivants de la boucle sautent. Le handoff range ce cas dans M3 ; il relève de M2 (« jamais perdu en silence », reprise après échec) : une indisponibilité transitoire de la base est précisément la panne que la reprise doit absorber, et elle fait perdre tous les événements en vol. M3 (plafond du relais, purge) n'y change rien.
- **Attendu :** reprise de `dispatch_event` sur erreur d'infrastructure (réessai Celery avec délai, ou rejet avec remise en file) tant que les `FailedEvent` ne peuvent être écrits ; boucle isolée aussi contre l'échec de l'enregistrement.
- **Reproduire :** arrêter la base de la pile, envoyer `dispatch_event` dans la file `events`, constater la file vide, l'absence de handler exécuté et de `FailedEvent`.

### [MAJEUR] M1 – L'action « Rejouer » est accessible à un compte staff en simple lecture
- **Où :** `backend/apps/core/admin.py:51-61`.
- **Observé :** l'action n'a pas `allowed_permissions`. Un staff avec la seule permission `view_failedevent` peut lancer le rejeu (essai réel : statut passé de `failed` à `retrying`, rejeu planifié). Les tests n'utilisent qu'un superutilisateur.
- **Attendu :** `@admin.action(permissions=["change"])` avec une méthode `has_change_permission` adaptée, plus un test avec un compte en lecture seule.

### [MAJEUR] M2 – `retrying` peut rester bloqué indéfiniment, sans reprise ni rejeu possible
- **Où :** `backend/apps/core/services.py:226-232` (`replay_failed_event` passe le statut à `retrying` avant `apply_async`), `backend/apps/core/management/commands/replay_failed_events.py:25-27`, `backend/apps/core/admin.py:57-60`.
- **Observé :** si le broker est indisponible lors du rejeu, `apply_async` lève après le changement de statut : la ligne reste `retrying` (essai réel : `OperationalError`, statut `retrying`), n'est plus rejouable (seul `failed` l'est) et aucun mécanisme ne la reprend. L'admin renvoie une erreur 500, la commande s'interrompt au premier échec. Dans la base de dev de la pile du développeur, une ligne `retrying` avec 8 essais datait déjà d'un essai précédent.
- **Attendu :** statut remis à `failed` en cas d'échec de planification (comme dans `_schedule_next_attempt`), traitement par ligne dans la commande et l'admin, et si possible rattrapage des `retrying` trop anciens.

### [MAJEUR] M3 – Rejeu concurrent non protégé
- **Où :** `backend/apps/core/services.py:226-232`.
- **Observé (lecture du code, essai non fait) :** le contrôle du statut puis l'écriture ne sont ni verrouillés ni atomiques ; deux rejeux simultanés planifient deux chaînes d'essais. L'idempotence `ProcessedEvent` empêche le double traitement réussi, mais pas les doubles tentatives ni un compteur `attempts` faussé.
- **Attendu :** transition atomique (`UPDATE ... WHERE status='failed'`) et test de concurrence.

### [MINEUR] m1 – Tests admin et signal du worker écrits dans le commit feat (TDD non respecté sur ce point), non déclaré dans le handoff.
### [MINEUR] m2 – Aucun délai maximal d'exécution de handler (`time_limit`) ni alerte sur `FailedEvent.status=failed` ; un handler bloqué occupe un processus du pool sans trace.
### [MINEUR] m3 – Le payload est affiché en clair dans l'admin et stocké dans `FailedEvent` : la règle « aucune donnée personnelle » repose sur la convention de `publish_event`, sans contrôle. Le masquage de `last_error` ne couvre que les motifs de `redact_text`.
### [MINEUR] m4 – Pas de volume ni de nom d'hôte fixe pour RabbitMQ dans compose : les messages durables risquent de ne pas survivre à une recréation du conteneur (dev uniquement ; non vérifié). Identifiants `boutik/boutik` et ports exposés signalés comme non sûrs dans compose et `.env.example` : acceptable en dev.
### [MINEUR] m5 – `CELERY_BROKER_URL` du CI reste en `redis://` (valeur non utilisée) ; deux beats lancés par erreur dupliqueraient le relais (sans danger grâce à `skip_locked`) et le rafraîchissement SMS : non testé, consigne « un seul beat » déjà dans le handoff.

## 6. Tâches de suivi proposées
- Corriger B1 et B2 (rejet sur perte de worker, reprise de `dispatch_event` sur erreur d'infrastructure, protection de l'écriture de `FailedEvent`) avec tests d'intégration (essai broker réel en option).
- Permissions de l'action d'admin ; statut `failed` si la planification du rejeu échoue ; rejeu atomique (M1 à M3).
- Limites de temps des handlers, alerte sur les échecs, volume et hostname RabbitMQ de dev.

## 7. Points non vérifiés
- Interférence : vers 14 h 19-14 h 20, un autre agent a lancé des commandes sur ma pile (script partagé). Le run « 909 passed » et les contrôles ruff, mypy, bandit, migrations et schéma sont antérieurs à cette alerte sans que je puisse l'exclure ; ils n'ont pas été refaits (base supprimée en fin de revue). Les essais réels, les mutations, les contrôles d'admin et de migration ont été faits après, avec un script privé.
- Durabilité des messages sur recréation du conteneur RabbitMQ, `consumer_timeout`, préfetch avec des délais plus longs que 300 s.
- `pip-audit`, `mutmut`, schemathesis (aucun endpoint modifié).
- Rejeu concurrent (lecture du code seulement) ; deux beats ; app avec module `handlers` cassé (couvert par test unitaire, non essayé en réel).
- État des conteneurs `backend-*` : avant `backend-worker-1` (e4d60fe4c161, démarré peu avant ma revue), `backend-api-1`, `backend-redis-1`, `backend-db-1`, après : mêmes identifiants, aucun redémarrage durant ma revue.
