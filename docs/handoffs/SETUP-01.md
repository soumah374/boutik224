# Handoff SETUP-01 – Socle backend Django

**Agent :** backend-django
**Branche :** feat/SETUP-01-socle-backend
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] Projet Django 5.2 / DRF, Python 3.12, configuration par variables d'environnement (`backend/.env.example`), réglages `base / dev / test / prod`
- [x] 12 apps (accounts, ambassadors, backoffice, campaigns, core, listings, loyalty, payments, referentials, search, shops, trust) avec `models, services, selectors, tasks, events, api/{serializers,views,urls}, tests/`
- [x] `accounts.User` personnalisé minimal (champs téléphone/OTP : tâches F-xx)
- [x] `core` : gestionnaire d'erreurs `{"code","message","details"}`, `DomainError`, outbox transactionnelle, pagination curseur par défaut, `/api/v1/health/`
- [x] DRF, simplejwt, drf-spectacular, Celery (autodiscovery), Redis en cache
- [x] Outillage dans `pyproject.toml` (uv) : pytest, factory_boy, cov, freezegun, responses, ruff, mypy, bandit
- [x] `openapi/schema.yml` à la racine du dépôt ; `.gitignore` à la racine

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier de test |
|---|-----|------|-----------------|
| 1 | Nominal : `AUTH_USER_MODEL = accounts.User`, `create_user` hache le mot de passe, non staff | unitaire | accounts/tests/test_user_model.py |
| 2 | `create_user` sans mot de passe : mot de passe inutilisable | unitaire | idem |
| 3 | `create_superuser` : flags staff/superuser ; refus si `is_staff=False` | unitaire | idem |
| 4 | Erreur : `username` vide refusé ; unicité du `username` | unitaire | idem |
| 5 | `DomainError` : code/message/statut/détails au format unique, message personnalisé, détails vides par défaut | API | core/tests/test_exceptions.py |
| 6 | `ValidationError` (dict et liste) normalisée en `validation_error` + `details` | API | idem |
| 7 | 401 / 403 / 404 normalisés (`not_authenticated`, `permission_denied`, `not_found`) | API | idem |
| 8 | Outbox : événement persisté en attente (processed_at nul, attempts 0) | unitaire | core/tests/test_outbox.py |
| 9 | Outbox : annulation de la transaction métier => aucun événement (transaction réelle) | unitaire | idem |
| 10 | Outbox : validation de la transaction => événement présent | unitaire | idem |
| 11 | Sécurité/limite : `enqueue` hors transaction refusé (`OutboxError`) | unitaire | idem |
| 12 | Sélecteur `pending_events` : non traités, plus ancien d'abord | unitaire | idem |
| 13 | Santé : 200 base + Redis OK ; publique (sans jeton) | API | core/tests/test_health.py |
| 14 | Santé : 503 si Redis KO ; 503 si base KO ; aucun message d'erreur interne exposé | API | idem |
| 15 | Pagination : classe par défaut = curseur ; parcours de 3 pages, plus récent d'abord, clés `next/previous/results` | API | core/tests/test_pagination.py |
| 16 | Limite : taille de page plafonnée à 100 | API | idem |

## 3. Preuve de l'échec initial (ROUGE)
Commande : `docker compose run --rm -T api pytest -q` (tests écrits, aucun code de production : le modèle utilisateur manque, donc Django ne démarre même pas, ce qui met en échec toute la suite) :
```
Traceback (most recent call last):
  File ".../django/apps/config.py", line 235, in get_model
    return self.models[model_name.lower()]
KeyError: 'user'
...
  File "/opt/venv/lib/python3.12/site-packages/django/contrib/auth/forms.py", line 20, in <module>
    UserModel = get_user_model()
django.core.exceptions.ImproperlyConfigured: AUTH_USER_MODEL refers to model 'accounts.User' that has not been installed
```
Commits `test(...)` : f515a7e, 18ae115, 097eda2, 6d1dcc8, 7c6d8a3 (avant les `feat(...)`).
Après ajout du seul modèle utilisateur, les tests core échouaient à leur tour (`ImportError: cannot import name 'OutboxEvent' from 'core.models'`, `core.pagination` introuvable) ; ils ont été rendus verts ensuite, un module à la fois.

## 4. Résultat final (VERT)
```
$ pytest -q --cov --cov-fail-under=90
27 passed in 1.57s
Required test coverage of 90% reached. Total coverage: 90.07%
$ ruff check .            -> All checks passed!
$ ruff format --check .   -> 153 files already formatted
$ mypy .                  -> Success: no issues found in 153 source files
$ bandit -r . -q          -> aucun problème
$ makemigrations --check  -> No changes detected
$ spectacular --validate --fail-on-warn -> OK
```
(La couverture « 90 % » est tirée vers le bas par les `urls.py` vides des 10 apps, 1 ligne chacune ; le code `core` et `accounts` est couvert à 100 %.)

## 5. Contrat d'API (backend)
| Méthode | Chemin | Description | Codes de réponse |
|---------|--------|-------------|------------------|
| GET | /api/v1/health/ | État base + Redis, public | 200, 503 |
| GET | /api/schema/ , /api/docs/ | Schéma OpenAPI et Swagger UI (hors versionnement) | 200 |

```json
GET /api/v1/health/ -> 200
{"status": "ok", "checks": {"database": "ok", "redis": "ok"}}
GET /api/v1/health/ -> 503
{"status": "degraded", "checks": {"database": "ok", "redis": "error"}}
```

Format d'erreur unique (toutes les vues DRF) :
```json
{"code": "validation_error", "message": "Données invalides.", "details": {"champ": ["..."]}}
```
Codes du socle : `validation_error` (400), `not_authenticated` (401), `permission_denied` (403), `not_found` (404), `method_not_allowed` (405), `throttled` (429), plus les `code` des sous-classes de `core.exceptions.DomainError`.

Pagination (curseur) : `?limit=` (défaut 20, max 100) ; réponse `{"next": url|null, "previous": url|null, "results": [...]}`. Tri par défaut `-id` ; une vue peut surcharger `ordering`.

## 6. Écrans et parcours (frontend)
Sans objet.

## 7. Demandes au backend (frontend → backend)
Aucune.

## 8. Points d'attention / dette connue
Commandes (depuis `/Users/salam/Documents/dev/BOUTIK224/backend`, tout tourne dans Docker : pas de GDAL/Postgres/Redis sur l'hôte) :
```
cp .env.example .env                      # optionnel ; compose a des valeurs par défaut
docker compose build api                  # une fois (apt GDAL : long sur réseau lent)
docker compose up -d                      # db (hôte :5433), redis (hôte :6380), api (http://localhost:8001), worker
curl localhost:8001/api/v1/health/
docker compose run --rm api python manage.py migrate
docker compose run --rm api pytest                                   # toute la suite
docker compose run --rm api pytest core/tests/test_outbox.py::test_enqueue_outside_transaction_is_refused   # un test
docker compose run --rm api pytest --cov --cov-fail-under=90
docker compose run --rm api sh -c "ruff check . && ruff format --check . && mypy . && bandit -r . -q -c pyproject.toml && python manage.py makemigrations --check"
docker compose run --rm api python manage.py spectacular --file /openapi/schema.yml --validate --fail-on-warn
docker compose down
```
(`/openapi` dans le conteneur = `../openapi` du dépôt.) Dépendances : `uv add <pkg>` / `uv add --dev <pkg>` puis `uv lock` (lance `docker compose build api`). Ports hôte choisis pour éviter les conflits : API 8001, Postgres 5433, Redis 6380 (surchargeables via `API_PORT`, `DB_PORT`, `REDIS_PORT`).

Points d'attention :
- `accounts.User` utilise un `username` provisoire (comptes back-office). La tâche d'authentification par OTP (F-xx) ajoutera téléphone chiffré, consentement marketing, etc. par migration dédiée et pourra remplacer `USERNAME_FIELD`.
- Outbox : le service `core.outbox.enqueue()` et le modèle `OutboxEvent` existent ; **le relais** (tâche Celery qui lit `pending_events()`, publie et marque `processed_at`) reste à écrire avec la première tâche qui en a besoin. Le payload ne doit contenir que des identifiants.
- Les 404/500 hors DRF (URL inexistante) renvoient encore la page HTML de Django ; handler JSON global à prévoir (`handler404/500`).
- Avertissement `gis.W001` : GDAL 3.6 de Debian bookworm (< 3.9), bénin à ce stade, à traiter avant d'accepter des fichiers géographiques utilisateur.
- Celery : broker Redis (db 1) par défaut, `CELERY_RESULT_BACKEND=None` ; passer à RabbitMQ via `CELERY_BROKER_URL`. Aucune tâche encore.
- Tests : base PostGIS et Redis réels (conteneurs), aucun appel externe. `--reuse-db` activé ; ajouter `--create-db` après un changement de migration conflictuel.
- Image Docker : `uv sync --frozen` dans `/opt/venv` (hors volume monté).
- Tests existants modifiés : seulement le retour à la ligne d'une assertion (formatage ruff) dans `core/tests/test_pagination.py`.

## 9. Commits
- chore: ajoute règles du projet, agents, docs et .gitignore (ad3ebf8)
- chore(backend): initialise le socle Django (réglages, 11 apps, Docker, outillage) (304f58d)
- test(accounts) f515a7e ; test(core) 18ae115, 097eda2, 6d1dcc8, 7c6d8a3
- feat(accounts) 7a592e6 ; feat(core) 7032608, 099e3f5, e96c3b2, e76b12b
- refactor(core): formate le code avec ruff (5eb53f6)
- chore(openapi): génère le schéma initial (8221509)
- docs(handoff): ajoute SETUP-01 (voir le dernier commit)
