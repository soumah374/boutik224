# Boutik224 – commandes de développement.
# `make` ou `make help` liste les cibles.
#
# Par défaut, les commandes backend s'exécutent dans le conteneur `api` de backend/compose.yaml
# (dépendances installées, base PostGIS du compose). Pour les lancer sur la machine avec uv :
#   make test LOCAL=1

COMPOSE := docker compose -f backend/compose.yaml
SERVICE ?= api

ifdef LOCAL
RUN := cd backend && uv run
else
RUN := $(COMPOSE) exec -T $(SERVICE)
endif

# Arguments supplémentaires passés à pytest, ex. : make test ARGS="apps/core -k outbox"
ARGS ?=

.DEFAULT_GOAL := help
.PHONY: help up down restart build logs ps shell dbshell \
	migrate makemigrations migrations-check superuser load-referentials \
	test test-fresh cov lint tooling-check precommit-run ci-selftest format format-check typecheck security \
	audit ci-scripts-test schema check front-check

help: ## Liste les cibles disponibles
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

## --- Environnement Docker ---------------------------------------------------------------

up: ## Démarre la pile (db, redis, rabbitmq, api, workers, beat) en arrière-plan
	$(COMPOSE) up -d

down: ## Arrête la pile
	$(COMPOSE) down

restart: ## Redémarre l'API, le worker et beat
	$(COMPOSE) restart api worker beat

build: ## Reconstruit les images (après un changement de dépendances)
	$(COMPOSE) build

logs: ## Suit les logs de tous les services (LOGS=worker pour un seul)
	$(COMPOSE) logs -f $(LOGS)

ps: ## État des conteneurs
	$(COMPOSE) ps

shell: ## Shell Django dans le conteneur
	$(COMPOSE) exec $(SERVICE) python manage.py shell

dbshell: ## Console psql
	$(COMPOSE) exec db psql -U boutik -d boutik224

## --- Base de données --------------------------------------------------------------------

migrate: ## Applique les migrations
	$(RUN) python manage.py migrate

makemigrations: ## Crée les migrations
	$(RUN) python manage.py makemigrations

migrations-check: ## Échoue s'il manque une migration (scripts/ci_checks.sh)
	$(RUN) scripts/ci_checks.sh migrations

superuser: ## Crée un super-utilisateur
	$(COMPOSE) exec $(SERVICE) python manage.py createsuperuser

load-referentials: ## Charge les référentiels (communes, quartiers, catégories, métiers)
	$(RUN) python manage.py load_referentials

## --- Qualité ----------------------------------------------------------------------------

test: ## Lance pytest (ARGS="..." pour filtrer)
	$(RUN) pytest $(ARGS)

test-fresh: ## Lance pytest en recréant la base de test (après un changement de branche)
	$(RUN) pytest --create-db $(ARGS)

cov: ## Lance pytest avec la couverture ; échoue sous le seuil de pyproject.toml (fail_under = 90)
	$(RUN) pytest --cov $(ARGS)

lint: ## ruff check + format --check (scripts/ci_checks.sh, identique à la CI)
	$(RUN) scripts/ci_checks.sh lint

format: ## Formate le code avec ruff
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

format-check: ## Vérifie le formatage sans modifier
	$(RUN) ruff format --check .

typecheck: ## mypy (scripts/ci_checks.sh)
	$(RUN) scripts/ci_checks.sh typecheck

security: ## bandit (hors tests) (scripts/ci_checks.sh)
	$(RUN) scripts/ci_checks.sh bandit

audit: ## pip-audit sur uv.lock (réseau requis ; échoue explicitement hors ligne)
	$(RUN) scripts/ci_checks.sh audit

ci-scripts-test: ## Teste les scripts de la CI (détection, agrégateur) ; sur la machine (bash + git)
	backend/scripts/tests/test_ci_scripts.sh

schema: ## Régénère openapi/schema.yml (validé, échoue sur avertissement)
	$(RUN) python manage.py spectacular --validate --fail-on-warn --file ../openapi/schema.yml

tooling-check: ## Vérifie les hooks pre-commit et la présence de la couverture dans `make check` (sur l'hôte)
	backend/scripts/check_tooling.sh

precommit-run: ## Lance les hooks pre-commit sur tout le dépôt (nécessite `pre-commit`, voir .pre-commit-config.yaml)
	pre-commit run --all-files --hook-stage pre-commit
	pre-commit run --all-files --hook-stage pre-push

ci-selftest: ## Vérifie que la chaîne de contrôles échoue quand elle le doit (test rouge, schéma périmé)
	cd backend && scripts/ci_selftest.sh

check: lint typecheck security audit migrations-check schema cov tooling-check ci-scripts-test ## Tout ce qu'exige la définition de « terminé »

# Frontend : s'exécute sur l'hôte (Node >= 20.9), indépendamment du conteneur `api`. Volontairement
# hors de `check` (qui cible le backend) ; à lancer en plus pour une tâche qui touche frontend/.
front-check: ## Frontend : client API à jour, lint, typage, tests (cd frontend && npm ci au préalable)
	cd frontend && npm run api:check && npm run lint && npm run typecheck && npm run test:cov
