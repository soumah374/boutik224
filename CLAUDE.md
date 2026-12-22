# Boutik224 – règles du projet

Plateforme d'annonces, de valorisation des métiers (savoir-faire) et de fidélisation client pour les petits commerces et artisans de Guinée. Documents de référence dans `docs/` : cahier des charges, dossier d'architecture, diagrammes UML.

## Dépôt
```
backend/          API Django (monolithe modulaire, apps dans backend/apps/)
frontend/         Back-office + PWA React/TypeScript
openapi/schema.yml  Contrat d'API (source de vérité, généré par le backend)
docs/
  specs/          Cahier des charges, architecture, UML
  handoffs/       Notes de passation des développeurs (une par tâche)
  qa/             Rapports de l'agent QA
.claude/agents/   Agents : backend-django, frontend-react, qa
```

## Agents et circuit d'une tâche
1. **backend-django** : TDD (tests qui échouent d'abord) → implémentation → `openapi/schema.yml` → handoff `docs/handoffs/<ID>.md`.
2. **qa** : revue du backend → `docs/qa/<ID>-backend.md`. Si REJETÉ, retour à l'étape 1 avec le rapport.
3. **frontend-react** : génère le client depuis le schéma → TDD → intégration → handoff `docs/handoffs/<ID>-front.md`.
4. **qa** : revue du frontend → `docs/qa/<ID>-front.md`. Si REJETÉ, retour à l'étape 3.
5. Merge uniquement avec deux verdicts APPROUVÉ.

La commande `/feature <ID> <description>` enchaîne ces étapes.

## Conventions
- Identifiants de tâches : références du cahier des charges (F-01, F-20, F-60…), éventuellement suffixées (F-60a).
- Branches : `feat/<ID>-<slug>`, `fix/<ID>-<slug>`.
- Commits : Conventional Commits en français ; pour chaque comportement, `test(...)` avant `feat(...)`.
- Langue : code et noms techniques en anglais ; textes de l'interface, docs et messages de commit en français.
- Montants en GNF, entiers. Dates en UTC en base, affichées en heure de Conakry (UTC+0).
- Aucun secret dans le dépôt (variables d'environnement, Vault en production).
- Aucun appel réel à un service externe dans les tests (SMS, Orange Money, MTN MoMo, WhatsApp, FCM).

## Définition de « terminé » commune
Tests écrits d'abord et verts, lint et typage sans erreur, contrat OpenAPI à jour, handoff rempli, verdict QA APPROUVÉ.

## Commandes utiles
Makefile à la racine (`make help`) : exécute les commandes backend dans le conteneur `api` (`LOCAL=1` pour uv en local). `make check` lance tout ce qu'exige la définition de « terminé » ; `make test-fresh` après un changement de branche. `make check` applique le seuil de couverture de 90 % (`fail_under` dans `backend/pyproject.toml`) et vérifie l'outillage (`make tooling-check`). Hooks pre-commit (`.pre-commit-config.yaml`) : `uv tool install pre-commit` puis `pre-commit install --hook-type pre-commit --hook-type pre-push` (à votre initiative) ; `make precommit-run` les lance sur tout le dépôt. Les tests bloquent toute sortie réseau externe (`apps/core/tests/network_guard.py`) et fournissent des factories par app (`apps/<app>/tests/factories.py`).
Backend : `cd backend && pytest`, `ruff check .`, `mypy .`, `python manage.py spectacular --file ../openapi/schema.yml`
Frontend : `cd frontend && npm test`, `npm run api:generate`, `npm run lint`, `npm run typecheck`, `npx playwright test`
