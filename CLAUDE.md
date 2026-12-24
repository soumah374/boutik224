# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Boutik224 – règles du projet

Plateforme d'annonces, de valorisation des métiers (savoir-faire) et de fidélisation client pour les petits commerces et artisans de Guinée. Le cahier des charges, le dossier d'architecture et les diagrammes UML (`docs/specs/`), cités par les agents et les tâches, ne sont pas dans le dépôt : se fier au bloc de la tâche dans le skill `boutik224-backend-tasks`, aux handoffs et au code, et signaler ce qui manque.

## Dépôt
```
backend/          API Django (monolithe modulaire, apps dans backend/apps/)
frontend/         Back-office + PWA React/TypeScript
openapi/schema.yml  Contrat d'API (source de vérité, généré par le backend)
mobile/           Vide pour l'instant
docs/
  tasks/          Suivi : backend-status.md (statuts BE-xxx) et fiches de tâche détaillées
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
- Identifiants de tâches : `BE-xxx` (backend) et `FE-xxx` (frontend), suffixés pour les correctifs (BE-012-a) ; les F-xx sont les références du cahier des charges.
- Branches : `feat/<ID>-<slug>`, `fix/<ID>-<slug>`.
- Commits : Conventional Commits en français ; pour chaque comportement, `test(...)` avant `feat(...)`.
- Langue : code et noms techniques en anglais ; textes de l'interface, docs et messages de commit en français.
- Montants en GNF, entiers. Dates en UTC en base, affichées en heure de Conakry (UTC+0).
- Aucun secret dans le dépôt (variables d'environnement, Vault en production).
- Aucun appel réel à un service externe dans les tests (SMS, Orange Money, MTN MoMo, WhatsApp, FCM).

## Définition de « terminé » commune
Tests écrits d'abord et verts, lint et typage sans erreur, contrat OpenAPI à jour, handoff rempli, verdict QA APPROUVÉ.

## Commandes
`make help` liste les cibles. Par défaut elles s'exécutent dans le conteneur `api` de `backend/compose.yaml` ; `LOCAL=1` utilise uv sur la machine (GDAL/GEOS, PostGIS et Redis requis).

Backend :
```
make up                                        # pile complète ; API sur http://localhost:8001
make migrate load-referentials                 # base prête à l'emploi
make test ARGS="apps/shops/tests/test_x.py::test_y"   # un seul test (ou ARGS="apps/core -k outbox")
make test-fresh                                # après un changement de branche (--reuse-db par défaut)
make format                                    # ruff format + corrections
make schema                                    # régénère openapi/schema.yml
make check                                     # tout ce qu'exige « terminé », couverture ≥ 90 %
```
Frontend (dans `frontend/`, Node 22, `npm ci` au préalable) :
```
VITE_DEV_API_TARGET=http://localhost:8001 npm run dev   # le proxy vise 8000 par défaut, compose publie 8001
npx vitest run src/features/shop/ShopPage.test.tsx -t "texte"   # un seul test
npx playwright test e2e/login.spec.ts          # construit et sert les ports 4173 et 4174, API simulée
npm run api:generate                           # après tout changement d'openapi/schema.yml
```
`make front-check` (à la racine) : client à jour, lint, typage, tests avec couverture ; Playwright est à lancer en plus.

- CI : `backend.yml` et `frontend.yml` (`.github/workflows/`) répondent sur toute PR par un contrôle unique, `backend-ci-ok` et `frontend-ci-ok`. Vert sur une PR qui ne touche pas à la partie concernée veut dire « rien à contrôler », pas « tests passés ».
- Tous les worktrees partagent le même projet compose (`backend`) : `make test` y exécute le code du checkout qui a lancé la pile. Depuis un autre worktree, utiliser une pile séparée (`docker compose -p <nom>`, autres ports). De même, Playwright réutilise un serveur déjà ouvert sur 4173 ou 4174, même s'il sert un autre checkout.
- Hooks pre-commit (`.pre-commit-config.yaml`) : installation facultative, à l'initiative de l'utilisateur ; `make precommit-run` les lance sur tout le dépôt.

## Architecture backend
- **Modules** : `accounts`, `shops`, `listings` (médias pour l'instant), `referentials` et `core` ont du code ; `search`, `trust`, `loyalty`, `campaigns`, `payments`, `ambassadors` et `backoffice` sont des squelettes. Vues minces, écritures dans `services.py`, lectures dans `selectors.py`. Entre modules, passer par un service ou un événement ; seuls `accounts.User` et `referentials` sont importés directement aujourd'hui.
- **Événements** : `publish_event()` (`core/outbox.py`) écrit dans la transaction métier, avec des identifiants seulement, jamais de donnée personnelle. `beat` relaie vers RabbitMQ, le worker appelle les fonctions `@register_handler` des `events.py`. Livraison au moins une fois, avec reprise des échecs : un handler doit supporter d'être rejoué.
- **Erreurs** : lever une `DomainError` (`core/exceptions.py`) ; le gestionnaire commun produit `{code, message, details}`.
- **Données personnelles** : numéros chiffrés avec une empreinte (`phone_hash`) pour la recherche et l'unicité (`core/crypto.py`) ; ne jamais filtrer sur `phone`. Les logs passent par les filtres de masquage de `core/log_filters.py`.
- **Redis** porte les codes OTP et les quotas (`core/rate_limit.py`). Les SMS partent en arrière-plan, avec bascule entre fournisseurs ; en développement, ils ne sont pas envoyés.
- **Médias** : envoi direct vers S3 par URL présignée (MinIO en développement), puis miniatures par le worker. `uploads/` et `masters/` sont privés, seul `media/` est public.
- **Réglages** : les clés obligatoires n'ont pas de valeur par défaut dans `base.py` ; `prod_checks.py` refuse un démarrage non sûr. Toute nouvelle variable va aussi dans `backend/.env.example`.
- **Tests** : aucune sortie réseau externe (`apps/core/tests/network_guard.py`), faux Redis et faux SMS remis à zéro à chaque test (`conftest.py`), factories dans `apps/<app>/tests/factories.py`.

## Architecture frontend
- **API** : tout passe par le client typé de `src/api/client.ts`, sur le schéma généré (`src/api/generated/`, jamais modifié à la main). Il gère le rafraîchissement unique sur 401, les délais et les nouvelles tentatives des GET ; les erreurs deviennent des `ApiError` (`errors.ts`). Un jeton de rafraîchissement au sort inconnu n'est renvoyé que dans les 35 s après son premier envoi (sept envois au plus, espacés, sous Web Locks ; règle dans `src/api/resend.ts`), et jamais dans le doute (horloge réglée, veille, navigateur sans verrous). Le client suppose un délai de grâce serveur de 60 s, qu'il ne connaît pas : réglé sous 55 s, le serveur peut révoquer l'appareil.
- **Session** : `AppProviders` recrée le cache TanStack Query à chaque changement de session, y compris depuis un autre onglet. L'état qui doit survivre à la navigation vit dans `src/app/services.ts`.
- **Démonstration** : `src/demo/` fournit ce que l'API n'offre pas encore (annonces, avis, badges, fidélité), en développement et avec `npm run build:demo` seulement. Garder la condition `import.meta.env.DEV || MODE === 'demo'` écrite à l'endroit de l'import `lazy`, pour que la production n'embarque rien.
- **Style** : modules CSS et variables de `src/styles/tokens.css` ; un test refuse toute couleur en dur. Thèmes clair et sombre. Textes dans `src/i18n/fr.json`, nom de marque dans `src/config/brand.ts`.
- **Hors ligne** : aucune réponse d'API n'est mise en cache par le service worker ; la copie des vitrines est tenue par `features/shop-public/shopCache.ts`.
- Aucune donnée personnelle dans le stockage du navigateur ; bundle initial sous 200 Ko gzip ; conception d'abord pour 360 px.
