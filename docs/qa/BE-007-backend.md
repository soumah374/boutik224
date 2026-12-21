# Rapport QA BE-007 – backend

**Date :** 2026-12-21 (revue rétroactive, BE-007 déjà dans main)
**Commit examiné :** comportement sur 29cc209 ; discipline TDD sur les commits d'origine 30b744a, ed9580f, 65441c7, ce61acc, 9da2676, 0f0dd38, 2f93e1c, 45fa385, 472cfea, dacc2d6, af7a3fd, cadc095 (handoff 8589883). Aucun défaut ci-dessous n'a été corrigé depuis : le code concerné est inchangé sur 29cc209.
**VERDICT : APPROUVÉ** (avec 3 MAJEUR à traiter en suivi)
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Masquage téléphones/jetons, JSON, X-Request-ID, Celery | 65441c7, ce61acc | 0f0dd38 | oui |
| Sondes live/ready (BD, Redis, bus, délais) | ed9580f | 2f93e1c | oui |
| /metrics et accès par réseau | 9da2676 | 45fa385 | oui |
| Mots de passe d'URL, journal d'accès | 472cfea | dacc2d6 | oui |
| Tag OpenAPI v1 inchangé, `deprecated` | af7a3fd | cadc095 | oui |

Preuve d'échec initiale présente et cohérente : oui (84 failed / 4 passed ; limite reconnue par le handoff : les tests qui patchent `apps.core.services.Connection` échouaient par `AttributeError`, pas par assertion). Les tests ont été retouchés après coup dans les commits feat (SimpleNamespace non hachable, test de délai) : la modification du test de délai resserre l'assertion (`< 1.0` devient `< 0.5`), rien n'est affaibli. Pas de `skip`/`xfail`. Mutation mentale : retirer le filtre d'un handler, le `deadline` des contrôles ou le test `REMOTE_ADDR` fait échouer des tests dédiés. `mutmut` non lancé (mémoire Docker limitée).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests BE-007 + couverture | `pytest --create-db apps/core/tests/test_{health_probes,log_redaction,request_id,metrics,health,openapi}.py --cov=apps.core` | 110 passed ; log_filters 94 %, metrics 92 %, middleware 100 %, request_context 100 %, celery_signals 100 %, services 77 % (hors sondes : outbox) |
| Suite complète / `make check` | `make check` | NON ABOUTI : `mypy .` tué (code 137, mémoire) ; suite complète non exécutée |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 247 fichiers formatés (étapes de `make check`) |
| Typage | `mypy apps/core config` | Success, 68 fichiers (périmètre réduit faute de mémoire) |
| Sécurité | `bandit -r apps config -q` | NON FIABLE : résumé « High: 1216 », invocation différente de celle du Makefile, non analysée. À relancer via `make check` |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --file /tmp/s.yml` | généré sans erreur (seul gis.W001 GDAL) ; la comparaison avec openapi/schema.yml n'a pas été faite (chemin du schéma introuvable dans le conteneur) |
| pip-audit, schemathesis | – | non exécutés |

Remarque : une première exécution parallèle de deux `pytest --create-db` a donné 13 erreurs de base de test ; après relance séquentielle, tout passe (artefact de concurrence de ma revue).

Pannes réelles (pile boutik-qa007, `docker compose stop`) :
| Scénario | /health/ready/ | /health/live/ | /api/v1/health/ |
|----------|----------------|---------------|-----------------|
| BD arrêtée | 503 en 0,34 s `{"database":"error","redis":"ok","broker":"ok"}` | 200 en 0,007 s | 503 en 0,08 s |
| Redis arrêté | 503 en 2,18 s `{"database":"ok","redis":"error","broker":"error"}` (le bus est Redis) | 200 en 0,016 s | non testé |
| Redémarrage | 200 | – | – |
Délais bornés (≈ HEALTH_CHECK_TIMEOUT = 2 s), logs de panne sans URL ni mot de passe (seul le nom de classe d'exception).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| /health/ready échoue (503) si BD en panne | test_health_probes.py::test_ready_503_when_database_is_down ; panne réelle vérifiée | oui |
| Idem Redis et bus | test_ready_503_when_redis_is_down / _broker_is_down, `..._real_broker_as_error` | oui |
| /health/live indépendant des dépendances | test_health_probes.py (live 200 avec BD/Redis/bus KO) ; vérifié en réel | oui |
| Aucun téléphone en clair dans les logs | test_log_redaction.py (13 formats, extra, args, traceback, e2e) ; vérifié par sondes | partiel, voir M1, M2 |
| Logs JSON avec identifiant de requête | test_request_id.py ; sortie réelle JSON avec `request_id` | oui |
| Jetons masqués | test_log_redaction.py (Bearer, JWT, clés, URL) ; sondes | oui, avec limites MINEUR |
| /metrics expose des compteurs | test_metrics.py | oui |
| /metrics restreint par réseau | test_metrics.py ; sondes : XFF, X-Real-IP, Forwarded, `::ffff:127.0.0.1` => 403 ; `/metrics/` => 404 | oui |

## 4. Problèmes
### [MAJEUR] M1 – Numéros encodés en URL non masqués (fuite via `django.request`)
- **Où :** `backend/apps/core/log_filters.py:25-31` (aucune décodage URL avant masquage)
- **Observé :** `redact_text("%2B224621234567")` et `"+224%20621%2023%2045%2067"` restent en clair. Fuite réelle observée : un 4xx/5xx sur `GET /api/v1/health/?phone=%2B224621234567` journalise (logger `django.request`) le champ `"request": "<WSGIRequest: GET '/api/v1/health/?phone=%2B224621234567'>"` avec le numéro intact. La chaîne de requête n'est pas journalisée par le journal d'accès, mais elle l'est ici via l'extra `request`.
- **Attendu :** masquage aussi des formes percent-encodées, ou chaîne de requête retirée des logs.
- **Gravité :** MAJEUR et non BLOQUANT parce qu'aucune vue de l'API ne lit de téléphone en query string (`grep query_params|request.GET` vide hors tests) ; le critère « aucun numéro en clair » serait pourtant violé dès qu'un client en envoie un. À corriger avant ouverture de tout endpoint de recherche par numéro.
- **Reproduire :** `Client().get("/api/v1/health/?phone=%2B224621234567")` avec la config LOGGING réelle, lire la sortie du handler console.

### [MAJEUR] M2 – Logs Celery via `get_task_logger` contournent le masquage
- **Où :** `backend/config/settings/base.py:289-290` (`CELERY_WORKER_HIJACK_ROOT_LOGGER = False` seul) ; handoff §7 affirme que les workers gardent la config JSON.
- **Observé :** worker réel (pile qa007), tâche factice : `logging.getLogger("qa.task").info("sms to +224621234567 token=abc123")` sort masqué en JSON, mais `get_task_logger(...).info("task logger 621 23 45 67 Bearer abc.def")` sort au format texte Celery, sans masquage ni `request_id` : `[... INFO/ForkPoolWorker-1] qa.leak[...]: task logger 621 23 45 67 Bearer abc.def`. Les erreurs de tâche (`celery.app.trace`) et la ligne `received` sont, elles, bien masquées en JSON.
- **Attendu :** tout logger de tâche passe par `redact` + `json`, ou une règle/test interdit `get_task_logger` et vérifie le worker.
- **Gravité :** latent (aucun `get_task_logger` en production aujourd'hui, `grep` vide), mais c'est l'idiome documenté de Celery.
- **Reproduire :** `celery -A config worker -l INFO` avec une tâche qui appelle `celery.utils.log.get_task_logger("x").info("621 23 45 67")`.

### [MAJEUR] M3 – Vérification d'ensemble impossible dans la pile limitée (suivi)
- **Où :** `make check`, étape `mypy .` (code 137, OOM) ; `bandit` non concluant.
- **Observé :** impossible d'établir avec cette pile un résultat vert pour la suite complète ni pour bandit. Ce n'est pas un défaut de code prouvé, mais le verdict ne couvre que le périmètre de BE-007.
- **Attendu :** relancer `make check` complet sur une machine disposant de mémoire (ou en CI) et joindre le résultat.

### [MINEUR] m1 – Formes de numéros non masquées
- **Où :** `log_filters.py:27-31`
- **Observé (formes testées, texte libre) :** `224 621 234 567` (groupes 3-3-3), `621.234.567`, `6 21 23 45 67`, `0621234567`, chiffres arabes-indiens, `+224_621234567`, `+224621234567890` (13 chiffres) restent en clair ; `\u200b+224…` masqué mais le caractère reste. Les formes `+224 621 234 567`, `621234567x` (masqué avec faux positif) et `+224/621234567` donnent un masque partiel pour la dernière (`+224/[PHONE]`).
- **Attendu :** documenter ou couvrir ; le handoff §8 ne mentionne pas ces formes.

### [MINEUR] m2 – Codes OTP et mots de passe en texte libre
- **Observé :** `"otp code is 123456 for user"`, `"password is hunter2"`, `extra={"code": "123456"}` ne sont pas masqués (seul `otp=`/`otp:` ou clé `otp*` l'est). `"secret hello world"` n'est masqué que sur le premier mot (limite connue du handoff). Les modules OTP à venir devront ne jamais journaliser le code, ou utiliser la clé `otp`.

### [MINEUR] m3 – `request_id` perdu dans certains logs
- **Observé :** logs de `django.request` (`"request_id": "-"` alors que le journal d'accès de la même requête porte l'identifiant), de `django.server` et des threads de `check_readiness` (contextvars non copiés dans le `ThreadPoolExecutor`). La corrélation est donc dégradée pour les erreurs 5xx.
- **Où :** `backend/apps/core/services.py` (soumission des contrôles sans `contextvars.copy_context()`), ordre du middleware `RequestIdMiddleware` par rapport aux logs `django.request` émis dans le gestionnaire de réponse.

### [MINEUR] m4 – Readiness 2 s quand Redis tombe, et /metrics en dev
- **Observé :** Redis arrêté, ready répond en 2,18 s (limite voulue), mais le bus et Redis sont le même service : l'erreur `broker` double `redis`. En dev (`dev.py:9`) /metrics est joignable depuis l'hôte (réseaux autorisés élargis) ; sans conséquence en prod (défaut boucle locale, `prod.py:20-23`).

Contrôles réalisés sans défaut : X-Request-ID de 65 caractères, avec saut de ligne, JSON, accents, numéro de téléphone ou saut de ligne final : remplacé par un UUID (64 caractères valides acceptés). Jetons : JWT, Bearer, Basic, Token, en-tête `Authorization`, `Cookie`, mots de passe d'URL de connexion (`redis://:[REDACTED]@redis`) masqués ; traceback, `exc_info`, `extra` imbriqué, args, bytes, listes masqués. Métriques : labels limités à `view`, `method`, `status` (valeurs `<unnamed view>`, `health`, `metrics`…), aucun numéro dans le corps après requêtes sur `/api/v1/zzz/+224621234567/` (le chemin n'entre pas dans les labels) : cardinalité maîtrisée.

## 5. Tâches de suivi proposées
- M1 : décoder l'URL avant masquage ou masquer la chaîne de requête dans les logs ; test e2e avec `django.request`.
- M2 : attacher `RedactionFilter` + formateur JSON aux loggers Celery (signal `after_setup_task_logger`/`after_setup_logger`) et ajouter un test ou une règle interdisant le contournement.
- M3 : exécuter `make check` complet en CI ou sur machine à mémoire suffisante ; archiver mypy, bandit, schéma.
- m1-m4 : compléter les formes de numéros, copier le contexte dans les threads de readiness, clarifier la doc du masquage OTP.

## 6. Non vérifiable
- docs/specs/ absent : Architecture §6 non consultée, la conformité aux exigences d'observabilité (rétention, format, seuils d'alerte) n'est pas vérifiée.
- `mutmut`, schemathesis, pip-audit, suite complète, bandit conforme au Makefile, comparaison du schéma OpenAPI : non exécutés (voir §2).
- `/metrics` multi-processus gunicorn et blocage à l'ingress : hors périmètre de l'environnement local ; propagation Celery du `request_id` en conditions réelles non testée de bout en bout (le worker de ma revue n'a pas reçu d'identifiant de requête).
