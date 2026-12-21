# Rapport QA BE-006 – backend

**Date :** 2026-12-21 (revue rétroactive ; tâche déjà fusionnée dans main, merge eb010ee, PR #3)
**Commit examiné :** commits d'origine de feat/BE-006-referentiels (deb8f90, ed34456, 3d0fa94, c9f7009, cebc3bf, 30d547d) pour le TDD ; code actuel de feat/BE-020-vitrine-professionnelle (29cc209) pour le comportement.
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 4

Depuis le merge, le seul changement dans `backend/apps/referentials` est l'ajout de `selectors.active_quartiers()` (utilisé par une tâche ultérieure). Aucun défaut d'origine n'a été corrigé depuis ; les problèmes ci-dessous sont toujours présents.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Listes publiques, fixtures, cache, invalidation, ETag | deb8f90 (+ correctif de tests ed34456) | 3d0fa94 | oui |
| Exemples OpenAPI, schéma | – | c9f7009, cebc3bf | refactor/chore sans comportement nouveau |

Preuve d'échec initiale présente et cohérente : oui. Le handoff (section 3) donne « 2 failed, 48 errors » par assertion dans la fixture `loaded`, ce qui correspond à l'absence de la commande et des routes avant 3d0fa94. Le commit ed34456 modifie deux tests après le ROUGE ; le handoff le justifie (le libellé de remplacement était déjà celui de la fixture, donc le test ne prouvait rien). Correction légitime, non faite pour coller au code.
Mutation mentale : supprimer les signaux fait échouer `test_modifying_a_*_invalidates_*` ; retirer le filtre `is_active` fait échouer les tests d'éléments inactifs. mutmut non lancé (voir section 6).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests de l'app + couverture | `pytest apps/referentials --cov=apps/referentials` | 51 passed ; 99 % (seule la ligne 31 de selectors.py, ajoutée après coup, est non couverte) |
| Suite complète | `pytest --cov --cov-fail-under=90` | 880 passed, couverture 98,44 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | OK ; 247 fichiers déjà formatés |
| Typage | `mypy .` | Success, 247 fichiers |
| Sécurité | `bandit -r apps config -q -x '*/tests/*'` | aucun finding. `pip-audit` absent du conteneur : non exécuté |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis diff avec openapi/schema.yml | valide, schéma identique au fichier commité (SCHEMA_OK) ; 3 chemins /api/v1/ref/* présents |
| API réelle | `curl localhost:8001/api/v1/ref/trades/` | 200, ETag, `Cache-Control: public, max-age=3600`, `Allow: GET, HEAD, OPTIONS` |
| schemathesis | non lancé | hors périmètre de cette revue |
| Bundle / Lighthouse / Playwright | – | sans objet (backend) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| GET communes / categories / trades renvoient les listes | tests/test_api.py (3 listes, ordre, imbrication, arbre, base vide, inactifs masqués) | oui |
| Lecture seule | tests/test_api.py (POST/PUT/PATCH/DELETE -> 405) ; vérifié aussi par moi, y compris avec un jeton invalide (200, ignoré) | oui |
| Réponses mises en cache (nombre de requêtes SQL) | tests/test_cache.py : 2/1/1 requêtes puis 0 ; 304 sans requête ; listes indépendantes | oui |
| Invalidation après modification | tests/test_cache.py (save/delete métier, quartier -> communes seulement, catégorie, ETag change) | oui |
| Chargement des fixtures | tests/test_fixtures.py (effectifs, SRID 4326, emprise, codes uniques, arbre 2 niveaux, rechargement sans doublon) | oui |

Vérifications complémentaires par tests jetables (supprimés) : quartier inactif masqué ; commune inactive absente ; racine inactive masque ses enfants ; enfant inactif masqué ; aucune requête N+1 (2 requêtes pour les communes quelle que soit la taille) ; OPTIONS/HEAD 200 ; paramètres `page`/`limit` ignorés (liste complète).

Centroïdes : ordre lat/lng correct (lat ≈ 9,5 à 9,66 ; lng ≈ -13,60 à -13,72), tous dans l'emprise de Conakry, aucune coordonnée en double, tous les quartiers à moins de 0,06° de leur commune. Le sérialiseur renvoie bien `lat = point.y`, `lng = point.x`.

## 4. Problèmes
### [MAJEUR] Le rechargement des fixtures réactive les éléments désactivés
- **Où :** backend/apps/referentials/management/commands/load_referentials.py:23 (`_base` impose `"is_active": True`), utilisé par `update_or_create` lignes 40-58.
- **Observé :** après désactivation d'un métier (admin), `python manage.py load_referentials` (à rejouer à chaque déploiement selon le handoff) le remet actif et l'expose à nouveau publiquement. Le nom et la position édités en admin sont aussi écrasés (voulu et documenté pour les corrections de données, mais pas pour l'activation).
- **Attendu :** `is_active` ne doit être posé qu'à la création (`create_defaults`/`defaults` conditionnel) ; une désactivation est une décision d'exploitation qui doit survivre au redéploiement. À défaut, documenter et tester explicitement le comportement.
- **Reproduire :** test jetable : `Trade.objects.filter(code="couture").update(is_active=False)`, `call_command("load_referentials")`, GET /api/v1/ref/trades/ -> « couture » présent (constaté).

### [MAJEUR] Données de référence non sourcées et non vérifiables
- **Où :** backend/apps/referentials/data/communes.json, categories.json, trades.json.
- **Observé :** le handoff (section 8) reconnaît des listes de quartiers incomplètes, des rattachements à confirmer (Hafia, Cameroun, Madina, Cosa/Enta) et des catégories/métiers inventés. docs/specs/ est absent : je ne peux comparer ni aux critères exacts de F-100 ni à une liste officielle.
- **Attendu :** validation métier avant mise en production ; liste alignée sur F-100.
- **Reproduire :** `less backend/apps/referentials/data/communes.json`.

### [MINEUR] Cache indisponible : erreur 500 au lieu d'un repli sur la base
- **Où :** backend/apps/referentials/cache.py:20 (`cache.get` non protégé).
- **Observé :** si Redis est injoignable, l'endpoint public lève `ConnectionError` (500) alors que la base est disponible (constaté en simulant l'échec de `cache.get`).
- **Attendu :** journaliser et reconstruire depuis la base.

### [MINEUR] Code mort et non testé
- **Où :** backend/apps/referentials/selectors.py:29-31 (`active_quartiers`, ligne 31 non couverte, ajoutée après BE-006).
- **Attendu :** test ou usage documenté.

### [MINEUR] Invalidation contournée par les écritures en masse
- **Où :** backend/apps/referentials/signals.py:16-22.
- **Observé :** `QuerySet.update()`, `bulk_create`, `bulk_update` ne déclenchent pas les signaux : le cache reste périmé jusqu'au TTL (constaté, limite déjà notée au handoff). Aucun garde-fou ni commande de purge fournie.
- **Attendu :** commande ou doc d'exploitation de purge du cache (clés `ref:v1:*`).

### [MINEUR] Profondeur de l'arbre de catégories non garantie en base
- **Où :** backend/apps/referentials/models.py (Category.clean).
- **Observé :** la limite à deux niveaux n'est vérifiée que par `clean()` (admin/formulaires) ; un `save()` direct crée un petit-fils, silencieusement invisible dans l'API. Le handoff le signale comme choix.
- **Attendu :** contrainte ou validation dans `save()`.

## 5. Tâches de suivi proposées
- Faire respecter `is_active` au rechargement (MAJEUR) avec test dédié.
- Faire valider les données par le métier et les aligner sur F-100 (MAJEUR).
- Repli sur la base si le cache échoue ; commande de purge ; couvrir `active_quartiers`.
- Prévoir `make load-referentials` dans la procédure de déploiement (non automatisé).

## 6. Non vérifié
- Conformité à F-100 et à l'architecture (docs/specs/ absent) ; exactitude géographique réelle des quartiers et appartenances.
- `mutmut`, `pip-audit` (absent du conteneur), schemathesis non exécutés.
- Idempotence de `make load-referentials` sur la base de dev non rejouée (pour ne pas la modifier) ; elle est couverte par tests/test_fixtures.py (rechargement sans doublon, ids conservés) et vérifiée par mon test jetable (rechargement sans erreur).
