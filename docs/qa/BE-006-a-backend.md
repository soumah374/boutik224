# Rapport QA BE-006-a – backend

**Date :** 2026-12-21
**Commit examiné :** 68300b0 (base origin/main b4865db)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Rechargement sans réactivation (4 modèles), création active, parent inactif non exposé | 5806abc | c21d91d | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée avec l'ancienne commande : 6 échecs, 1 réussite. Les 4 tests par modèle échouent sur `assert True is False` (is_active), les 2 tests API sur le parent réexposé.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov` | 887 passés, couverture 98 % (seuil 90 %) |
| Lint / format | `ruff check .` / `ruff format --check .` | OK / 248 fichiers déjà formatés |
| Typage | `mypy .` | OK, 248 fichiers |
| Sécurité | `bandit -r . -q` | aucune alerte |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular` puis diff avec `openapi/schema.yml` | identique ; aucun fichier de contrat modifié |
| schemathesis, pip-audit | non lancés (aucun changement de contrat ni de dépendance) | n/a |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| is_active jamais modifié (4 modèles), autres champs resynchronisés | `test_reload_keeps_deactivated_item_inactive[commune,quartier,category,trade]` | oui |
| Nouvel élément créé actif | `test_reload_creates_missing_items_active` | oui |
| Nouveau quartier sous commune inactive non exposé | `test_new_quartier_under_inactive_commune_is_not_exposed` | oui |
| Nouvelle sous-catégorie sous racine inactive non exposée | `test_new_subcategory_under_inactive_root_is_not_exposed` | oui |
| Rejouable, atomique, cache invalidé | `@transaction.atomic` inchangé ; vérifié par scénarios jetables (ci-dessous) | oui |
| Aucun changement de contrat ni de migration | diff (3 fichiers : commande, test, handoff) | oui |

Scénarios exploratoires jetables, tous verts puis supprimés :
- Éléments désactivés à chaque niveau (quartier, commune, racine, sous-catégorie, métier), deux rechargements : effectifs inchangés et tous restent inactifs. Commune réactivée à la main : son quartier désactivé reste inactif et absent de l'API.
- Quartier inactif déplacé vers une autre commune et renommé dans le fichier : reste inactif, nom et parent resynchronisés, pas de doublon.
- `trades.json` invalide : aucune écriture partielle (rollback), la modification faite sur une commune est conservée.
- Élément supprimé puis rechargé : recréé, visible dans l'API (cache invalidé).

Mutations manuelles, toutes annulées (`git checkout`) :
| Mutation | Résultat |
|----------|----------|
| `is_active: True` remis dans `defaults` | tué (8 échecs) |
| `create_defaults` sans `is_active` | survit : mutant équivalent, le champ a `default=True` (models.py:16) |
| `create_defaults` sans les champs | tué (59 erreurs) |

## 4. Problèmes
### [MINEUR] `is_active: True` redondant dans create_defaults
- **Où :** backend/apps/referentials/management/commands/load_referentials.py:36
- **Observé :** la valeur explicite est équivalente au défaut du modèle ; aucun test ne la distingue.
- **Attendu :** acceptable, car elle documente l'intention. Aucune action requise.

## 5. Tâches de suivi proposées
- Aucune pour BE-006-a. Les points hors périmètre signalés dans le handoff (repli Redis, `active_quartiers`, invalidation après `update()`, profondeur des catégories) restent à planifier séparément.

## Non vérifié
schemathesis, pip-audit, mutmut complet (mutations faites à la main), test de concurrence de deux exécutions simultanées de la commande.
