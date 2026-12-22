# Rapport QA BE-002-b – backend

**Date :** 2026-12-22
**Commit examiné :** 0e3b24f (6 commits depuis `origin/main`, 7390e56)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Factories `listings` | 7c24e28 | 7c24e28 (les factories sont du code de test) | Sans objet, voir m4 |
| Démarrage en settings de production | test déjà sur `main`, environnement corrigé par 1b20f75 | aucun code de production | oui |
| `.env.example` complet | test déjà sur `main` | 33c0de1 (documentation) | oui |
| Schéma OpenAPI à jour | test déjà sur `main` | 0d6834c (schéma généré) | oui |
| Audit des dépendances | contrôle CI rouge sur `main` | a9fa18c (exception) | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur une extraction de `origin/main` :
`4 failed, 1500 passed`, avec les quatre tests attendus (`test_every_app_with_models_has_a_factories_module[listings]`,
`test_committed_schema_is_up_to_date`, `test_real_startup_with_prod_settings_has_debug_false`,
`test_env_example_lists_every_variable_read_by_the_settings`). Elle concorde avec l'exécution CI 51048295540.

## 2. Résultats automatiques
Conteneur jetable de l'image `backend-api` montant la branche, PostGIS et Redis dédiés (sauf pip-audit : sur la machine).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov --cov-fail-under=90` | `1506 passed`, 98,17 % |
| Lint / format | `ruff check .`, `ruff format --check .` | `All checks passed!`, 307 fichiers formatés |
| Typage | `mypy .` | `Success: no issues found in 307 source files` |
| Sécurité (bandit) | `bandit -r apps config -x "*/tests/*" -q` | code 0 (avertissements `nosec` préexistants) |
| Sécurité (audit) | `scripts/ci_checks.sh audit` | `No known vulnerabilities found, 1 ignored` |
| Audit sans l'exception | `pip-audit` 2.10.1 sur `uv export` | 1 seule vulnérabilité : pillow 13.0.0, CVE-2026-137940 |
| Migrations | `makemigrations --check --dry-run` | `No changes detected` |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh`, puis `spectacular` et `diff` | à jour, fichier identique |
| Outillage | `backend/scripts/check_tooling.sh` | code 0 |
| CI de la PR #33 | exécution 51130717228 sur 0e3b24f | succès, 8 contrôles |
| schemathesis, Lighthouse, Playwright | – | non lancés (aucun code de production modifié, pas de frontend) |

## 3. Couverture des critères d'acceptation
| Critère | Test ou contrôle qui le couvre | OK |
|---------|--------------------------------|----|
| Les contrôles de `scripts/ci_checks.sh` passent | tableau ci-dessus et CI de la PR | oui |
| Aucun test supprimé, ignoré ou assoupli | `git diff origin/main..HEAD` : sur les tests, uniquement des ajouts | oui |
| Aucun code de production modifié | diff limité à `.env.example`, tests, `ci/`, `openapi/`, `docs/` | oui |

### Vérifications détaillées
- **429 des endpoints médias** : test exploratoire temporaire avec un quota de 1 requête par minute. `GET /api/v1/media/{id}/`
  et `POST /api/v1/media/{id}/complete/` répondent 200 puis 429 `rate_limited` avec `Retry-After`.
  Le diff du schéma contient ces deux réponses et rien d'autre.
- **Environnement S3 factice** : les tests en processus recevaient déjà une configuration S3 par la fixture
  `_production_s3_env` de `backend/conftest.py`. Sur `main`, aucun test de refus n'était donc vert faute de S3 ; seul le
  démarrage en sous-processus (`boot_prod`) l'était privé. Vérifié aussi sur la branche : pour chaque variable absente et
  chaque clé publiée, le message de l'`ImproperlyConfigured` cite la variable visée.
- **`.env.example`** : défauts 120, 300 et 20 h conformes à `config/settings/base.py` ; explications conformes à
  `apps/core/throttling.py` et à la reprise des médias (`apps/listings/services.py`).
- **Factories** : `ReadyMediaFactory` passe par `transition_to` (PENDING, UPLOADED, READY) ; un `status=` imposé
  incompatible est refusé par la machine d'états. Même convention que les factories de `shops`.
- **Pillow** : l'avis GHSA-rr9w-vmjp-9cg9 (gravité moyenne, publié le 2026-12-22) vise la division et le modulo entiers
  d'`ImageMath`, versions `<= 13.0.0`, sans version corrigée ; 13.0.0 est la dernière version sur PyPI. Dans
  l'environnement installé, seul `PIL/ImageMath.py` cite `ImageMath`. `imaging.process` exécuté sur JPEG, PNG
  (RGBA, I;16, P, LA), WebP et CMYK ne charge pas `PIL.ImageMath` ; un TIFF en mode `I` est refusé (`invalid_image`).
  La justification est exacte.
- **Mutations** (sur une copie) : factory sans la transition READY, statut forcé, propriétaire non vérifié, S3 retiré de
  `prod_env.py`, validation des clés retirée, contrôle S3 de production retiré, 429 retiré du hook, variable retirée de
  `.env.example` : chacune fait échouer au moins un test. `mutmut` sans objet (aucun code de production modifié).

## 4. Problèmes

### [MINEUR] m1 – L'exception Pillow n'expire pas et sa condition n'est pas gardée
- **Où :** `backend/ci/pip-audit-ignore.txt:5`
- **Observé :** l'identifiant reste ignoré après la publication d'un correctif et après le 2027-01-31 ; aucun test ne
  refuse l'introduction d'`ImageMath`, sur laquelle repose la justification.
- **Attendu :** une échéance ou une garde vérifiée automatiquement.
- **Reproduire :** `scripts/ci_checks.sh audit` ne lit que le premier mot de chaque ligne ; l'échéance est un commentaire.

### [MINEUR] m2 – Configuration S3 factice définie à trois endroits
- **Où :** `backend/apps/core/tests/prod_env.py:37-41`, `backend/conftest.py` (`_production_s3_env`),
  `backend/apps/listings/tests/test_s3_settings.py:9-16`
- **Observé :** la fixture automatique masque les oublis de `PROD_ENV` dans les tests en processus, ce qui a permis à
  l'écart d'apparaître avec BE-021.
- **Attendu :** une seule source (`PROD_ENV`).
- **Reproduire :** retirer les variables `S3_*` de `PROD_ENV` : seul le démarrage en sous-processus échoue.

### [MINEUR] m3 – Régénération d'un client frontend qui n'existe pas encore
- **Où :** `docs/handoffs/BE-002-b.md` section 5, et plan de test de la PR #33
- **Observé :** « Le client frontend est à régénérer » ; le dépôt ne contient aucun dossier `frontend/`.
- **Attendu :** mention que le client sera généré à partir de ce schéma lors de la première tâche frontend.
- **Reproduire :** `git ls-tree --name-only origin/main`

### [MINEUR] m4 – Pas de commit ROUGE distinct pour les factories
- **Où :** commit 7c24e28
- **Observé :** test et factories dans le même commit ; le ROUGE propre aux nouveaux tests est une erreur d'import.
- **Attendu :** trace séparée. Sans conséquence ici : le test de `main` sur la présence des factories échouait, et les
  mutations montrent que les nouveaux tests vérifient bien un comportement.
- **Reproduire :** `git show --stat 7c24e28`

## 5. Tâches de suivi proposées
- Protéger `main` avec le contrôle requis `backend-ci-ok` (l'API GitHub indique `protected: false`). Au préalable,
  fusionner BE-008-a : sa branche `fix/BE-008-a-ci-toutes-pr` n'est pas dans `main` alors que la tâche est « Terminé »,
  et `.github/workflows/backend.yml` filtre toujours par chemins.
- Réexaminer l'exception Pillow avant le 2027-01-31 (m1).
- Unifier l'environnement factice de production des tests (m2).
