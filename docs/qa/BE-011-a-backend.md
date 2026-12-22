# Rapport QA BE-011-a – backend

**Date :** 2026-12-22
**Commit examiné :** 99812b3 (tête de `fix/BE-011-a-sms-arriere-plan`), commits propres : 349947a, 312ae35, 99812b3 (`git log fix/BE-005-a-bus-evenements..HEAD`)
**VERDICT : APPROUVÉ** (conditionné : l'approbation vaut sous réserve de celle de BE-005-a, dont la branche est la base ; si BE-005-a change à l'issue de sa seconde revue, rebaser et relancer la suite complète avant fusion)
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Envoi SMS en tâche Celery, essais, idempotence, secret, 503 broker, alerte quota, gunicorn | 312ae35 | 99812b3 | oui |

Preuve d'échec initiale présente et cohérente : oui (25 failed, 5 passed, 11 errors ; erreurs `send_otp_sms` absent, `gunicorn.conf.py` absent, métrique absente : cohérentes avec les tests commités).

Mutation manuelle (copie jetable, tests `test_otp_async_sms`, `test_otp_quota_alert`, `test_otp_request_api`, `test_otp_sms_failover`), 5 mutants, 5 tués : suppression du refus définitif non réessayé, `is_current_code` forcé à faux (code remplacé envoyé), retrait de `expires`, retrait du marqueur d'idempotence, retrait du compteur `QUOTA_REACHED`. `mutmut` non lancé (temps) ; remplacé par ces mutations ciblées.

Tests existants modifiés (5) : remplacement légitime de l'exigence « panne fournisseur = 503 » par « 202 puis abandon en arrière-plan » (changement de conception voulu par M2). Les assertions de non-fuite (corps, `SmsLog`, logs, Redis sans code) sont conservées, et même étendues (3 lignes `SmsLog`, une par essai). Aucun skip/xfail.

## 2. Résultats automatiques
Environnement : conteneur de l'image `be002a-api`, worktree monté, base PostGIS dédiée (supprimée ensuite).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov --cov-fail-under=90` | 977 passed, 1 failed ; l'échec (`test_openapi::test_committed_schema_is_up_to_date`) venait de mon montage (seul `backend/` monté, `openapi/` absent) ; relancé avec le dépôt entier : 12 passed. Soit 978 passed. Couverture 98,54 % ; `gunicorn.conf.py` 100 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 258 fichiers formatés |
| Typage | `mypy .` | Success, 258 fichiers (une note d'information `annotation-unchecked` dans un test) |
| Sécurité | `bandit -c pyproject.toml -r .` | aucun problème. `pip-audit` non lancé (réseau/hors périmètre du diff : aucune dépendance modifiée) |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` avec `openapi/schema.yml` | identique ; seules les descriptions 202/503 changent (diff relu) |
| Bundle / Lighthouse / Playwright | — | sans objet (backend) |

Vérifications supplémentaires avec un vrai worker Celery (broker `memory://`, `start_worker`, fournisseur en échec permanent) : 202 immédiat ; exactement 3 essais (backoff 0,2 s puis 0,4 s en réglage de test) ; `expires` conservé sur les messages de réessai ; code supprimé à l'échec final ; les logs `celery.worker.strategy` et `celery.app.trace` affichent uniquement l'identifiant et le jeton Fernet (`gAAAA...`) : ni numéro ni code en clair dans l'ensemble des logs capturés. Broker injoignable (connexion refusée) : 503 `otp_unavailable` en 0,3 s, aucune clé `otp:code:*` restante.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| M2 : réponse indépendante du fournisseur | `test_request_returns_202_without_calling_the_provider` | oui |
| M2 : message expirant avec le code, sans secret en clair | `test_published_message_goes_to_default_queue_and_expires_with_the_code`, `test_published_message_contains_neither_code_nor_phone`, `test_redis_holds_no_clear_code_or_phone_after_delivery`, `test_worker_logs_hold_no_code_or_phone` | oui |
| M2 : essais bornés, backoff, refus définitif | `test_attempts_follow_the_setting`, `test_retry_delay_grows_and_is_configurable`, `test_permanent_refusal_is_not_retried` | oui |
| M2 : code remplacé/expiré jamais envoyé ; idempotence | `test_message_for_a_replaced_code_is_not_sent`, `..._expired_...`, `test_same_message_delivered_twice_sends_one_sms`, `test_redelivery_is_bounded` | oui |
| M2 : broker indisponible = 503, code supprimé | `test_broker_down_is_503_discards_the_code_and_sends_nothing` (+ variantes quota, Redis HS) | oui |
| M2 : gunicorn réglable | `test_gunicorn_config.py` (défauts, variables, repli, valeurs invalides, Dockerfile) | oui, voir m1/m2 |
| M3 : métrique + log sans numéro ni IP | `test_otp_quota_alert.py` (4 portées, étiquettes, log structuré) | oui côté API, voir M-1 |

## 4. Problèmes
### [MAJEUR] M-1 : les métriques ne sont pas fiables avec plusieurs workers gunicorn, dont l'alerte de quota
- **Où :** `backend/gunicorn.conf.py:26` (workers = 3 par défaut, contre 1 avant), `backend/config/urls.py:11`
- **Observé :** aucun mode multiprocess de `prometheus_client` n'est configuré (`PROMETHEUS_MULTIPROC_DIR` absent). Chaque processus a ses compteurs ; `/metrics` répond avec ceux d'un processus au hasard, les compteurs semblent reculer. Passer le défaut de 1 à 3 workers dégrade ainsi toutes les métriques existantes et l'alerte `boutik_quota_reached_total` que ce correctif ajoute. Le handoff le signale (§10) mais ne le traite pas ; le log `quota_reached` reste le repli fiable.
- **Attendu :** soit mode multiprocess activé avec `/metrics` agrégé, soit défaut à 1 worker tant que ce n'est pas fait.
- **Reproduire :** lancer l'API avec `GUNICORN_WORKERS=3`, provoquer des 429 puis `curl /metrics` plusieurs fois : la valeur varie.

### [MAJEUR] M-2 : `boutik_otp_sms_failed_total` n'est exposée par aucun processus
- **Où :** `backend/apps/accounts/metrics.py:12`, incrémentée dans `services.abandon_otp_sms` (processus du worker Celery)
- **Observé :** le worker (`compose.yaml:83`) n'a ni serveur HTTP de métriques ni `start_http_server`. Comme la réponse est désormais 202 même si le SMS n'arrive jamais, la seule trace d'une panne fournisseur est le log `otp_sms_failed` ; la métrique censée l'alerter n'est jamais scrutée. Le handoff ne le mentionne pas.
- **Attendu :** exposer les métriques du worker (port dédié ou multiprocess) ou ne pas présenter ce compteur comme un signal d'alerte ; alerter sur le log en attendant.
- **Reproduire :** `grep -rn start_http_server backend --include=*.py` : aucun résultat hors tests.

### [MINEUR] m1 : `GUNICORN_WORKERS="²"` fait planter le démarrage
- **Où :** `backend/gunicorn.conf.py:20` : `str.isdigit()` accepte les chiffres exposants, `int("²")` lève `ValueError`. Reproduit : `GUNICORN_WORKERS='²' python gunicorn.conf.py`. Attendu : valeur ignorée (défaut). Utiliser `isdecimal()` ou un `try/except`.
### [MINEUR] m2 : pas de plafond sur les valeurs gunicorn
- `GUNICORN_WORKERS=99999999` est accepté tel quel. Un plafond raisonnable éviterait une erreur de saisie fatale.
### [MINEUR] m3 : jeton chiffré conservé dans le broker au-delà de la vie du code
- Le message expire côté tâche (`expires`) mais reste en file tant qu'aucun worker ne le consomme (pas de TTL de message RabbitMQ) ; le jeton Fernet ne porte pas de TTL vérifié (`decrypt(..., ttl=...)`). Risque résiduel faible (numéro et code chiffrés), à mentionner dans le suivi sécurité.
### [MINEUR] m4 : `.env.example` non mis à jour, pas de runbook d'alerte
- Variables `OTP_SMS_*` et `GUNICORN_*` documentées dans le handoff seulement (reporté à après BE-001-a, assumé). Aucun essai avec un vrai RabbitMQ ni un vrai fournisseur (inexistants) ; publication bornée vérifiée seulement sur connexion refusée.

Contrôles sans défaut : jeton Fernet dans broker/Redis/logs (y compris `celery.app.trace`) ; pas de réessai sur refus définitif ; redélivrance bornée ; 503 broker avec code supprimé ; étiquettes et log `quota_reached` sans numéro ni IP ; changement de comportement frontend (panne fournisseur : 202 puis aucun SMS, « Renvoyer le code ») documenté au handoff §5.

## 5. Tâches de suivi proposées
- Activer le mode multiprocess de `prometheus_client` pour l'API et exposer les métriques du worker (M-1, M-2), ou plafonner à 1 worker en attendant.
- Durcir le parsing de `gunicorn.conf.py` (m1, m2).
- Ajouter les variables à `.env.example` après fusion de BE-001-a ; essai de bout en bout sur la pile compose (RabbitMQ + worker) avec MinIO/fournisseur simulé.
- Côté frontend : prévoir l'état « code non reçu » après un 202 (déjà signalé).
