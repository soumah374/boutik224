# Rapport QA BE-062-a – backend

**Date :** 2026-12-31
**Commit examiné :** dedf87e (base `origin/main`), point 1 « API » de la fiche seulement
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

Les points 2 et 3 (affichage public, formulaire) restent à faire : la règle de la fiche n'est pas encore visible de l'utilisateur.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| `trade_details` dans la réponse vitrine | 18ffe26 | 7065422 | oui |
| Quartier et commune désactivés (comportement existant) | 29801e9 | aucun | sans objet, prouvé par mutation |
| Liste des champs publics | 2d0cd4e | 7065422 | non (voir M-1) |

Preuve d'échec initiale présente et cohérente : oui. Rejouée (tests de 18ffe26 contre `serializers.py` et `views.py` de `origin/main`) : 11 échecs, 1 succès.

Mutations rejouées sur une copie (`/tmp/mut`, base `mut`), résultats identiques à la passation : M1 6, M2 8, M3 6, M4 2, M5 2, M6 1, M7 4, M8 1. Ajoutées par la QA, toutes détectées : PATCH sérialisé sur l'objet préchargé avant écriture (2 échecs), préchargement `trades` retiré du sélecteur (2), métier détenu non gardable (1), tout métier désactivé reprenable (2). `mutmut` non lancé : le module n'est pas critique au sens du rôle QA.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `suite.sh be062a` (8 parties) | 6619 passés, 2 ignorés, 6621 collectés ; 99 % |
| Lint / format | `ruff check`, `ruff format --check` | OK |
| Typage | `mypy .` | OK |
| Sécurité | `bandit -r apps config` ; `scripts/ci_checks.sh audit` | OK ; aucune vulnérabilité connue (1 ignorée, documentée) |
| Migrations | `makemigrations --check --dry-run` | OK |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour |
| schemathesis | non lancé | pas d'API démarrée pour ce worktree |
| Client généré | `openapi-typescript` vers `/tmp`, puis `diff` | identique |
| Frontend (client régénéré) | `tsc --noEmit`, `eslint`, `prettier --check`, `vitest run` | OK ; 1487/1488 (voir M-3) ; `client.test.ts` seul : 66/66 trois fois |
| Bundle / Lighthouse / Playwright | non lancés | aucun écran modifié ; à la revue du front |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre (`test_trade_details.py`) | OK |
|---------|--------------------|----|
| Libellé et état de chaque métier détenu, public et propriétaire | `public_shop_names_every_trade`, `owner_reads_the_same_details`, `shop_without_trade` | oui |
| Ajout compatible, `trades` inchangé, même ordre | `assert_details` (tous les tests de lecture) | oui |
| Sans N+1 (3 requêtes, 1 ou 5 métiers) | `same_queries_whatever_its_trades` | oui |
| Pas de préchargement périmé après écriture | `creating_and_updating_answer`, `removed_deactivated_trade_leaves` | oui |
| Écriture refusée | `details_cannot_be_written`, `details_are_refused_at_creation`, `sending_the_answer_back_as_is` | oui |
| Métier désactivé gardable, puis non reprenable | `backoffice/tests/test_referential_deactivation.py` (`a_shop_keeps_a_deactivated_trade_but_cannot_take_it_again`, `another_shop_cannot_take_a_deactivated_trade`) | oui |
| Changement du back-office visible à la lecture suivante | `back_office_change_shows_on_the_next_read` | oui |
| Réponse d'activation | aucun (voir M-2) ; test exploratoire QA vert | partiel |

Vérifications complémentaires :
- **Compatibilité :** le diff de `openapi/schema.yml` n'ajoute que `ShopTrade`, la propriété `trade_details` et l'exemple.
- **Fuite de données :** seuls `code`, `name` et `is_active` du référentiel sortent (ni synonymes ni identifiant). La visibilité est inchangée : vitrine suspendue, 404 au public sans métier dans la réponse (test exploratoire).
- **Endpoints :** `ShopSerializer` n'est utilisé que par `shops/api/views.py` (création, `mine`, détail, PATCH, activation). Les écritures relisent la vitrine par `_fresh`.
- **Test `test_audience.py` :** ajout légitime. La liste fige volontairement les champs publics ; y inscrire un champ voulu et non personnel est la procédure attendue, l'assertion reste stricte.
- **Passation §5 :** exacte. La recherche, les annonces et les ambassadeurs rendent des codes seuls ; `frontend/src` n'appelle aucune de ces routes ; `ArtisanCard` ne sert qu'à la démonstration et au guide de style.

## 4. Problèmes
### [MINEUR] M-1 : le commit feat laisse un test existant rouge
- **Où :** `backend/apps/shops/tests/test_audience.py:72`, commit 7065422
- **Observé :** la liste des champs publics est complétée après le feat (2d0cd4e) ; à 7065422, ce test échoue (déduit du diff et de la passation §4).
- **Attendu :** mise à jour dans le commit de test précédant le feat.
- **Reproduire :** `git checkout 7065422 && pytest apps/shops/tests/test_audience.py -k public_fields`

### [MINEUR] M-2 : réponse d'activation non couverte pour `trade_details`
- **Où :** `backend/apps/shops/tests/test_trade_details.py` ; endpoint `POST /shops/{id}/activate/`
- **Observé :** la passation §5 annonce le champ sur l'activation, sans test. Le comportement est correct (test exploratoire avec un métier désactivé).
- **Attendu :** une assertion `assert_details` sur la réponse d'activation.
- **Reproduire :** `grep -n activate apps/shops/tests/test_trade_details.py` (aucun résultat)

### [MINEUR] M-3 : test frontend instable, sans lien avec la tâche
- **Où :** `frontend/src/api/client.test.ts:921`
- **Observé :** un échec dans la suite complète (`['R0','R0']` reçu, `['R0','R0','R0']` attendu) ; 66/66 trois fois sur le fichier seul. `client.ts` et son test sont identiques à `origin/main`.
- **Attendu :** résultat stable sous charge.
- **Reproduire :** `npx vitest run` (dans `frontend/`), de façon intermittente.

## 5. Tâches de suivi proposées
- Ajouter l'assertion d'activation (M-2), possible sur cette branche.
- Stabiliser `client.test.ts` (M-3).
- Écrans (frontend) : suivre la passation §6 ; `shopMocks.ts` n'a pas encore `trade_details`. Déployer l'API avant le front.
- Hors périmètre, lu dans le code et non reproduit : `validate_trades` lit les métiers détenus avant le verrou de `update_shop` (antérieur à cette tâche) ; deux PATCH simultanés du même propriétaire pourraient remettre un métier désactivé qu'il vient de retirer.
