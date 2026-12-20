# Rapport QA SETUP-01 – backend

**Date :** 2026-12-20
**Commit examiné :** e7776c5 (branche `feat/SETUP-01-socle-backend`, base `ad3ebf8`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 9

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Modèle utilisateur | f515a7e (+ conftest.py) | 7a592e6 | oui |
| Format d'erreur / DomainError | 18ae115 | 7032608 | oui |
| Outbox transactionnelle | 097eda2 | 099e3f5 | oui |
| Santé base + Redis | 6d1dcc8 | e96c3b2 | oui |
| Pagination curseur | 7c6d8a3 | e76b12b | oui |

Vérifications faites :
- Chaque commit `test(...)` ne contient que des fichiers de test (plus `conftest.py` pour le premier). Aucun code de production n'y figure.
- Les 5 commits de test sont groupés avant les 4 commits feat. Cela respecte "test avant feat" pour chaque comportement. Ce n'est pas un cycle rouge-vert par comportement.
- Le commit `chore` 304f58d contient l'échafaudage de production : réglages, 11 apps vides, `EXCEPTION_HANDLER` et `DEFAULT_PAGINATION_CLASS` qui pointent vers des modules encore absents, Docker, outillage. Il précède les tests. C'est acceptable pour un socle, mais c'est la raison de l'échec global.
- Reproduit avec des `git worktree` temporaires et l'image `backend-api` :
  - à f515a7e puis à 7c6d8a3 (tests seuls), `pytest` échoue avec `ImproperlyConfigured: AUTH_USER_MODEL refers to model 'accounts.User' that has not been installed`, identique au handoff ;
  - à 7a592e6 (modèle utilisateur seul), 3 erreurs de collecte : `core.pagination` introuvable pour `DEFAULT_PAGINATION_CLASS`, plus échecs exceptions et outbox ;
  - à 099e3f5 (outbox ajoutée), il reste 1 erreur de collecte : `core/tests/test_pagination.py`.
  Cela confirme la séquence décrite dans le handoff : l'échec est global puis se résorbe un module à la fois.
- Un échec global à l'import est une preuve ROUGE de faible qualité, car il masque les comportements individuels. Je l'accepte ici : le socle ne peut pas démarrer sans `accounts.User`, et la décroissance des échecs module par module est démontrée. Pour les tâches F-xx, un ROUGE par test (échec d'assertion) sera exigé.
- Réécriture d'historique : la branche n'est pas partagée et le résultat est cohérent. Aucune anomalie constatée.
- Reformatage ruff de `test_pagination.py` (5eb53f6) : retour à la ligne seul, assertion identique, sans changement de sens. Il est déclaré dans le message du commit et dans le handoff. OK.
- Essai de mutation, manuel (mutmut non installé, périmètre réduit) : 9 mutants injectés dans une copie hors dépôt.
  - 8 tués : suppression du contrôle `in_atomic_block`, `max_page_size` 1000, `all` remplacé par `any` pour la santé, tri du sélecteur inversé, filtre `processed_at` inversé, code `validation_error` modifié, tri de pagination inversé, `set_password` remplacé.
  - 1 survivant : suppression du contrôle `is_superuser` dans `create_superuser` (voir M-7).

Preuve d'échec initiale présente et cohérente : oui (globale, acceptée pour SETUP-01).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `docker compose run --rm api pytest --create-db --cov --cov-fail-under=90` | 27 passés ; 90,07 % (seuil 90 atteint, marge de 0,07 point). Les 28 lignes manquantes sont les `urls.py` vides. `core` et `accounts` sont à 100 %. |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 153 fichiers formatés |
| Typage | `mypy .` | OK, 153 fichiers |
| Sécurité | `bandit -r . -q -c pyproject.toml` ; `pip-audit` (export uv sans dev) | Aucun problème ; aucune vulnérabilité connue |
| Migrations | `makemigrations --check --dry-run` | Aucun changement |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn`, comparé à `openapi/schema.yml` | Identique, valide. Chemin à la racine du dépôt : OK. Schemathesis non exécuté : l'outil n'est pas dans les dépendances et il n'y a qu'un seul endpoint. |
| Prod | `manage.py check --deploy` (settings.prod) | 4 avertissements : gis.W001, W005, W009 (clé de test courte, sans objet), W021 |
| Exécution réelle | `docker compose up -d`, `curl :8001/api/v1/health/` | 200 `{"status":"ok","checks":{...}}`. POST renvoie 405 au format `{code,message,details}`. |
| Bundle / Lighthouse / Playwright | – | Sans objet (backend) |

Environnement : seuls `db`, `redis` et `api` du projet `backend` ont été lancés. `docker compose down` exécuté sans `-v`. Le volume `backend_pgdata` est conservé. Aucun conteneur d'un autre projet n'a été touché. Les worktrees temporaires ont été supprimés.

## 3. Couverture des critères d'acceptation
| Critère | Test / preuve | OK |
|---------|---------------|----|
| 1. Django 5 / DRF, Python 3.12, réglages base/dev/test/prod par variables d'environnement, `.env.example` sans secret | Revue des fichiers `config/settings/*`. `.env.example` ne contient que `change-me` et des identifiants de dev locaux. Aucun `.env` suivi par git. | oui |
| 2. 11 apps et structure imposée | Revue : toutes les apps ont models, services, selectors, tasks, events, api/{serializers,views,urls}, tests. Django les charge. | oui (voir m-5) |
| 3. Utilisateur personnalisé minimal et migration | `accounts/tests/test_user_model.py` ; `makemigrations --check` propre | oui |
| 4a. Gestionnaire d'erreurs `{code,message,details}` et DomainError | `core/tests/test_exceptions.py` (domaine, validation dict et liste, 401/403/404) | oui |
| 4b. Outbox dans la même transaction, annulée avec elle | `test_outbox.py` : rollback réel (`transaction=True`), commit, refus hors transaction, sélecteur. Mutations tuées. | oui |
| 4c. Pagination par curseur par défaut | `test_pagination.py` : classe par défaut, parcours de 3 pages, plafond de 100 | oui |
| 4d. `/api/v1/health/` base et Redis | `test_health.py` : 200, public, 503 Redis, 503 base, aucun message interne exposé | oui |
| 5. simplejwt, spectacular, Celery (autodiscovery), cache Redis | Réglages présents. Le schéma se génère et le cache Redis est exercé par la santé. Aucun test dédié pour JWT ni Celery (voir m-6). | oui, sans test dédié |
| 6. Outillage dans `pyproject.toml` (uv) | `uv.lock` présent ; ruff, mypy, bandit et pytest s'exécutent | oui |
| 7. Schéma à `openapi/schema.yml` | Régénéré, diff vide | oui |
| 8. `.gitignore` racine | Contient `.DS_Store`, `qa_scratch/`, `.env`, `.venv/`, caches. `.qodo/` ajouté, non demandé, sans risque, mais à justifier. | oui |
| 9. TDD avec preuve ROUGE | Voir section 1 | oui (réserve) |

Sécurité de base :
- Prod : `DJANGO_SECRET_KEY` et `DJANGO_ALLOWED_HOSTS` sans valeur par défaut, `DEBUG=False`, SSL redirect, cookies sécurisés, HSTS, nosniff.
- Test : la clé factice n'est dans les réglages de test que via `setdefault`.
- Dev : la clé de repli `dev-only-insecure-key` n'existe que dans `compose.yaml`.
- JWT : accès 15 min, refresh 30 jours avec rotation, clé de signature = `SECRET_KEY` (défaut simplejwt).
- Santé : réponse minimale (`ok` / `error` par dépendance), pas de version ni d'hôte, 503 sans détail d'exception (testé).
- Logs : aucune donnée personnelle. Les traces de santé n'incluent que l'exception technique.

## 4. Problèmes
Aucun BLOQUANT.

### [MAJEUR] M-1 Documentation et schéma d'API publics en production
- **Où :** `backend/config/urls.py:8-9`
- **Observé :** `/api/schema/` et `/api/docs/` répondent 200 sans authentification, sans condition sur l'environnement (`curl :8001/api/schema/` renvoie 200).
- **Attendu :** schéma et Swagger limités au dev, ou protégés, en `prod`, pour ne pas exposer la surface d'attaque.
- **Reproduire :** `curl -i localhost:8001/api/schema/`

### [MAJEUR] M-2 Rotation du refresh JWT sans liste noire
- **Où :** `backend/config/settings/base.py`, `SIMPLE_JWT`
- **Observé :** `ROTATE_REFRESH_TOKENS=True` mais `rest_framework_simplejwt.token_blacklist` n'est pas installé et `BLACKLIST_AFTER_ROTATION` n'est pas défini. Les anciens refresh restent valides 30 jours (aucun mécanisme de révocation).
- **Attendu :** à traiter dans la tâche d'authentification OTP (F-xx) : liste noire, ou rotation sans réemploi, plus test.
- **Reproduire :** revue de code (aucune route JWT n'est encore exposée, donc pas exploitable aujourd'hui).

### [MAJEUR] M-3 404/500 hors DRF renvoient du HTML
- **Où :** `backend/config/urls.py` (pas de `handler404` / `handler500`)
- **Observé :** `GET /nope` renvoie 404 `text/html` de 2,6 Ko. En prod, le 500 est aussi du HTML.
- **Attendu :** `{code,message,details}` JSON pour toute URL sous `/api/`. Point ouvert déclaré, hors critères de SETUP-01 : non bloquant, à planifier avant la première tâche qui expose des routes (le frontend ne pourra pas parser ces erreurs).
- **Reproduire :** `curl -i localhost:8001/api/v1/inexistant`

### MINEUR
- **m-1 Outbox sans relais Celery** (déclaré). Hors périmètre, car aucun consommateur n'existe. À inscrire dans la première tâche qui publie un événement. Le relais doit être idempotent, avec `attempts` et reprise.
- **m-2 `gis.W001`** (déclaré, GDAL 3.6 < 3.9). À traiter avant d'accepter des fichiers géographiques utilisateur. `gdal-bin` de bookworm est limité à 3.6 : prévoir une image de base plus récente ou le dépôt gdal.
- **m-3 `username` provisoire.** Cela fait partie du périmètre "minimal". La tâche OTP doit migrer vers le téléphone (chiffré, sans énumération).
- **m-4 Réglages prod incomplets :** `SECURE_HSTS_INCLUDE_SUBDOMAINS` et `SECURE_HSTS_PRELOAD` absents (W005/W021). Le Dockerfile tourne en root. `compose.yaml` lance `runserver` (usage dev seulement : OK, mais il faut un compose prod distinct).
- **m-5 `config/urls.py` ne monte que `core.api.urls`.** Les 10 autres `api/urls.py` sont vides et non inclus. Chaque tâche devra les inclure ; à documenter.
- **m-6 Pas de test pour Celery (`autodiscover`) ni JWT.** Un test de fumée (`celery_app.conf`, `JWTAuthentication` actif) aurait verrouillé le critère 5.
- **m-7 Mutant survivant :** `accounts/models.py:41` (`create_superuser` refuse `is_superuser=False`) n'est testé par aucun test. Le handoff annonce pourtant ce comportement (cas 3 : refus si `is_staff=False` seulement). Ajouter un cas.
- **m-8 Couverture à 90,07 % :** marge de 0,07 point, tirée vers le bas par des `urls.py` vides. Retirer ces lignes (`urlpatterns = []` omis) ou les exclure du calcul pour éviter qu'un nouveau fichier fasse tomber le seuil. `.qodo/` dans `.gitignore` : non demandé, inoffensif, à mentionner dans le message de commit. Dans `exceptions.py`, 405 et 429 ne sont pas testés directement.
- **m-9 `logger.exception` dans la santé** (`core/services.py:15,27`) : les traces de la base peuvent contenir l'hôte et la base de la connexion (pas le mot de passe). Journaliser seulement le type d'exception ; non critique car l'endpoint est interne.

## 5. Tâches de suivi proposées
1. SETUP-02 (ou première tâche F-xx exposant des routes) : handlers JSON `404/500` sous `/api/` (M-3) ; schéma et docs réservés au dev (M-1).
2. Tâche authentification OTP (F-xx) : liste noire des refresh (M-2) ; migration du `User` vers le téléphone ; relais outbox idempotent (m-1) avec test de fumée Celery/JWT (m-6).
3. Durcissement prod : HSTS, utilisateur non root, compose prod, GDAL >= 3.9 (m-2, m-4).
4. Test supplémentaire sur `is_superuser`, seuil de couverture robuste, log de santé réduit (m-7, m-8, m-9).
