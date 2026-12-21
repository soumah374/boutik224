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
	test test-fresh cov lint format format-check typecheck security schema check

help: ## Liste les cibles disponibles
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

## --- Environnement Docker ---------------------------------------------------------------

up: ## Démarre la pile (db, redis, rabbitmq, api, worker, beat) en arrière-plan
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

migrations-check: ## Échoue s'il manque une migration
	$(RUN) python manage.py makemigrations --check --dry-run

superuser: ## Crée un super-utilisateur
	$(COMPOSE) exec $(SERVICE) python manage.py createsuperuser

load-referentials: ## Charge les référentiels (communes, quartiers, catégories, métiers)
	$(RUN) python manage.py load_referentials

## --- Qualité ----------------------------------------------------------------------------

test: ## Lance pytest (ARGS="..." pour filtrer)
	$(RUN) pytest $(ARGS)

test-fresh: ## Lance pytest en recréant la base de test (après un changement de branche)
	$(RUN) pytest --create-db $(ARGS)

cov: ## Lance pytest avec la couverture
	$(RUN) pytest --cov --cov-report=term-missing $(ARGS)

lint: ## ruff check
	$(RUN) ruff check .

format: ## Formate le code avec ruff
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

format-check: ## Vérifie le formatage sans modifier
	$(RUN) ruff format --check .

typecheck: ## mypy
	$(RUN) mypy .

security: ## bandit (hors tests)
	$(RUN) bandit -q -r apps config -x "*/tests/*"

schema: ## Régénère openapi/schema.yml (validé, échoue sur avertissement)
	$(RUN) python manage.py spectacular --validate --fail-on-warn --file ../openapi/schema.yml

check: lint format-check typecheck security migrations-check schema test ## Tout ce qu'exige la définition de « terminé »
