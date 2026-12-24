# Rapport QA BE-024 – backend

**Date :** 2026-12-24
**Commit examiné :** `42d7fb134b5fd226e8d000a6013099ae1421122e` (branche `feat/BE-024-annonces-cycle-de-vie`, depuis `933454e`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 6

`docs/specs/` est absent du dépôt : F-20, États 4.1 et Séquence 3.2 n'ont pas pu être relus. La conformité est jugée sur le bloc BE-024 et la consigne de revue.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat/fix | Ordre respecté |
|---|---|---|---|
| Machine d'états et contraintes | `85014a1` | `43b524e` | oui |
| Création, lecture, modification | `747e8f6` | `719a25f` | oui (rejoué : 46 échecs) |
| Photos | `e14fb6e` | `8bbee04` | oui (rejoué : 16 échecs, 5 réussites) |
| Publication | `0541592` | `ef396c4` | oui (rejoué : 25 échecs) |
| Ordre des verrous, message | `c481321` | `07ec430` | oui (non rejoué) |
| Actions, visibilité | `f69d1ed`, `6a4b88d` | `60a88f4`, `c34bc99` | oui (`f69d1ed` rejoué : 47 échecs, 2 réussites) |
| Suppression du compte | `8fd1f91` | `d266e39` | oui (rejoué : 4 échecs, 1 réussite) |
| Contrat | `7293580` | `8f0fd5d` | oui (non rejoué) |
| Ordre des verrous, suppression | `ababaa0` | `bc89e80` | oui (rejoué : `LockNotAvailable` sur `shops_shop`) |

Preuve d'échec initiale présente et cohérente : oui. Écarts déclarés au handoff (test vert dès l'écriture, test des requêtes réécrit après le rouge, 4 tests rouges entre deux commits) : acceptables. `e14fb6e` contient un squelette de production (déclaré). Aucun `skip` ni `xfail`.

**Mutations** (35, sur copie) : 31 tuées, 4 survivantes (trois verrous en M1, le rôle à la publication en m6).

## 2. Résultats automatiques
Conteneurs dédiés `qa024-api`, `qa024-db`, `qa024-redis` sur une copie de HEAD (`git archive`). Machine très chargée (charge 15 à 19 sur 12 cœurs).

| Vérification | Commande | Résultat |
|---|---|---|
| Suite complète | `scripts/ci_checks.sh all` | Arrêtée à l'étape des tests : 2756 réussis, 2 échecs et 1 erreur, tous dans `test_gunicorn_default_metrics.py` (délai de 20 s dépassé au démarrage) ; fichier relancé seul : 3 réussis |
| Couverture | idem | 98,62 % (seuil 90) ; `listing_services.py` 99 %, `models.py` 98 % |
| Lint, format, typage | idem | verts (386 fichiers) |
| bandit, pip-audit, migrations, schéma | `ci_checks.sh <étape>` une à une | codes 0 ; 1 exception d'audit existante ; `openapi/schema.yml` à jour |
| Migration 0004 sur données | 20 000 annonces, 5 000 photos, retour à 0003 puis réapplication | OK (le retour détruit les deux tables, comme attendu) |
| Contrat | `git diff 933454e..HEAD -- openapi/schema.yml` | aucune ligne retirée |
| Client frontend | `api:generate` puis comparaison | identique |
| Lint et typage frontend | `npm run lint`, `typecheck` | verts |
| Vitest | `vitest run` | 1er passage : 22 échecs (délais, charge) ; relance avec délais élargis : 1195 réussis sur 1195 |
| `npm audit --audit-level=high` | | 12 vulnérabilités (2 hautes, 2 critiques), préexistantes (dépendances non modifiées) |
| Playwright, schemathesis | | non exécutés |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---|---|---|
| Visible seulement publiée ou boostée | `test_the_public_sees_published_and_boosted_only`, `test_a_listing_is_hidden_with_its_shop` | oui |
| Prix négatif refusé | `test_an_invalid_price_is_refused`, `test_the_database_refuses_incoherent_values` | oui |
| Plus de 5 photos refusé | `test_a_sixth_photo_is_refused`, `test_the_database_keeps_at_most_five_ordered_photos` | oui |
| Chaque transition autorisée et interdite | `test_only_the_listed_transitions_are_allowed` (8 x 8 x 3) | oui |
| Publication après miniatures, outbox | `test_listing_publication.py` | oui |
| Propriétaire seul | `test_only_the_owner_*`, `test_a_third_party_learns_nothing_*` | oui |

Points vérifiés par sonde, sans défaut :
- Depuis `suspended`, l'API refuse publier, vendre et annuler (409) ; il n'existe pas d'admin Django ni de tâche qui en sorte. La table du modèle est celle du handoff.
- Tiers et anonyme : réponses identiques (code et corps) entre annonce masquée et annonce inexistante, pour toutes les méthodes ; corps illisible compris.
- Images publiques : clés `media/` seulement.
- Prix : `1e5`, `100.0`, booléen, chaîne, `NaN`, 0, -1, hors borne refusés ; substituts UTF-16 et NUL : 400. Numéros masqués, y compris coupés par des retours à la ligne.
- 25 tours de courses (suppression du compte contre publication, modification, création, message média, suspension d'annonce et de vitrine) : aucune annonce restante, aucun interblocage.
- `listing.published` : une fois par publication, identifiants seuls.
- `erase_deleted_account_shops` et la procédure de BE-015-a restent justes : les comptes supprimés avant BE-024 n'ont aucune annonce. Ajout à la procédure : appliquer la migration 0004 avant de servir le nouveau code, sinon la suppression d'un compte échoue.
- Listes à requêtes constantes ; index `media_id` et `processing` utilisés ; curseur sur `-id` stable.

## 4. Problèmes

### [MAJEUR] M1 – Le verrou qui protège la suspension n'est couvert par aucun test
- **Où :** `backend/apps/listings/listing_selectors.py:30-37` (`locked_listing`), `:80-85` (`locked_listings_of_owner`), `listing_services.py:150` (verrou des médias dans `_set_photos`).
- **Observé :** retirer chacun de ces trois verrous laisse les 384 tests `test_listing_*` verts. Le code de HEAD est correct.
- **Attendu :** un test concurrent qui échoue sans le verrou. Sans lui, un « vendu » concurrent d'une suspension écrase `suspended` par `sold`, d'où l'annonce se republie.
- **Reproduire :** dans une transaction, `suspend_listing(i)`, lancer `mark_sold(owner, i)` dans un fil, valider. Attendu : `InvalidListingTransitionError`, état `suspended`. Sonde : réussit sur HEAD ; sans `select_for_update`, obtient `['sold']`.

### [MAJEUR] M2 – Aucune limite au nombre d'annonces
- **Où :** `listing_services.py:159-187` ; effacement à `:354-358`.
- **Observé :** seul le débit général (300 requêtes par minute et par compte) s'applique. Chaque annonce publiée émet un événement ; vendre puis republier en boucle en émet à volonté et rafraîchit `published_at`. La suppression du compte efface les annonces une à une dans la requête : 1 000 en 1,9 s, 5 000 en 9,7 s (machine chargée) ; extrapolé, le délai gunicorn de 30 s serait dépassé vers 15 000, et le compte ne pourrait plus être supprimé.
- **Attendu :** quota par vitrine et effacement groupé, avant l'ouverture au public.

### [MAJEUR] M3 – Une suspension se contourne en recréant, et son contenu peut être détruit
- **Où :** `listing_services.py:159` (création), `:199-211` (modification d'une suspendue), `:343-351` (suppression).
- **Observé :** après suspension, la même annonce recréée avec les mêmes photos est `published` aussitôt. Le propriétaire peut aussi réécrire, vider de ses photos, archiver (définitif, le staff ne rétablit plus) ou supprimer l'annonce suspendue ; aucune trace de la suspension ni du contenu ne reste.
- **Attendu :** décision du responsable (hypothèses P9 et P10) avant la modération (BE-063) et avant la production. L'annonce suspendue elle-même ne sort pas de `suspended` sans le staff, hormis par archivage ou suppression.

### [MINEUR] m1 – Interblocage possible entre médias partagés
- **Où :** `listing_services.py:256-264` : les médias sont verrouillés annonce par annonce, sans ordre global.
- **Reproduit :** annonces en traitement `[B]` et `[A, B]`, message « B prêt » pendant la création d'une annonce `[A, B]` : `OperationalError: deadlock detected` sur la création (500). Aucune donnée abîmée, rejouable ; suppose les mêmes photos sur plusieurs annonces.

### [MINEUR] m2 – La publication différée ne revérifie ni la vitrine ni le rôle
- **Où :** `listing_services.py:215-233` (`_settle`).
- **Observé :** vitrine suspendue ou fermée, ou compte redevenu client, pendant le traitement : l'annonce passe `published` et `listing.published` est émis. Elle reste masquée tant que la vitrine n'est pas active. Contredit la formulation de P5 ; les futurs consommateurs de l'événement doivent filtrer.

### [MINEUR] m3 – Curseur forgé : 500 sur une liste publique
- **Où :** `apps/core/pagination.py` (préexistant), exposé sans authentification par `GET /api/v1/shops/{id}/listings/`.
- **Reproduire :** `?cursor=cD1hYmM=` (`p=abc`) : 500 (aussi sur `/listings/mine/`). Attendu : 404 comme pour un curseur illisible.

### [MINEUR] m4 – Double envoi et PATCH sans version
- **Observé :** deux `POST /listings/` identiques créent deux brouillons ; le dernier PATCH gagne, photos comprises.
- **Gravité réelle :** faible. Les doublons sont des brouillons, invisibles du public et supprimables ; un seul propriétaire écrit. Ne bloque pas la fusion : une clé d'idempotence ou un `If-Match` facultatifs s'ajoutent sans rupture. Le frontend doit désactiver le bouton pendant l'envoi.

### [MINEUR] m5 – Validations incomplètes
- Titre fait seulement de caractères sans dessin (`U+FE0F`, accents combinants seuls, `U+E000`) accepté (`listing_services.py:66-70`, `core/public_text.py`, partagé avec les légendes).
- Sous-catégorie active d'une racine inactive acceptée (`referentials/selectors.py:34`), alors que la liste publique des catégories la masque.

### [MINEUR] m6 – Rôle non testé à la publication
- Retirer `_require_professional` de `publish_listing` (`listing_services.py:241`) laisse les tests verts.

## 5. Tâches de suivi proposées
- Tests concurrents des verrous et du rôle à la publication (M1, m6).
- Quota d'annonces et effacement groupé (M2).
- Conservation du contenu suspendu et anti-republication, avec BE-063 (M3).
- Verrouiller en une fois, dans l'ordre, les médias de toutes les annonces d'un message (m1).
- Revérifier la vitrine dans `_settle` (m2) ; curseur invalide en 404 (m3) ; validations (m5).

## 6. Hypothèses produit : ce qui est difficile à changer
| Moment | Hypothèses | Raison |
|---|---|---|
| Avant la fusion (contrat et forme des données) | P1 (`price` nul = « sur devis », 0 refusé), P2 (catégorie facultative pour un service), P4 (publication sans photo) | durcir plus tard rompt le contrat ou exige de reprendre des données |
| Avant la production (perte irréversible ou modération) | P9, P10 | un contenu effacé ne se récupère pas |
| Avant l'ouverture au public | P11 | ajouter un quota est simple, résorber un abus non |
| Modifiables ensuite | P3, P5, P6, P7, P8 | ajouts ou assouplissements ; P6 (re-modération) et le durcissement de P7/P8 toucheraient la machine d'états |

Hors liste : un compte désactivé par l'admin (`is_active` faux) garde ses annonces et sa vitrine publiques (comportement déjà celui de la vitrine).

## 7. Non vérifié
`docs/specs/`, Playwright, schemathesis, API réelle avec worker, RabbitMQ et S3, test de charge, `backend/logs` (interdit), rouge de `c481321` et `7293580`.

---

## 8. Contre-revue de `a8c9e15`

**Date :** 2026-12-24
**Commit examiné :** `a8c9e15d996105890d24772149d910c9e5a6879b` (changements depuis `42d7fb1`)
**VERDICT : APPROUVÉ**
Restant ouvert : BLOQUANT 0 · MAJEUR 2 · MINEUR 3

### 8.1 Suite donnée aux réserves
| Réserve | État | Vérification |
|---|---|---|
| M1 verrous | soldé | les 3 verrous retirés font chacun échouer un test |
| M2 effacement | soldé | 5 000 annonces : 0,13 s ; 20 000 : 0,68 s ; 22 requêtes dans les deux cas (`anonymize_account` entier) ; aucune annonce, photo ou texte restant, annonces d'un autre compte intactes, aucun événement d'annonce |
| M2 quota | **ouvert (MAJEUR)** | reporté dans `docs/tasks/BE-024-a.md` §1 |
| M3 suspension | **ouvert (MAJEUR)** | décision attendue, même fiche §2 |
| m1 interblocage | soldé | scénario rejoué : aucune erreur ; verrou groupé retiré : test en échec |
| m2 publication différée | soldé | `draft` + `shop_not_active` ou `not_professional`, aucun événement ; messages répétés, reprise et message tardif sans effet ; republication : une publication, un événement |
| m3 curseur | soldé, avec m7 | aucune 500 sur les quatre listes paginées (annonces d'une vitrine, mes annonces, galerie, appareils) |
| m4 double envoi | **ouvert (MINEUR)** | limite connue, inchangée |
| m5 validations | soldé | français, pular, adlam, n'ko, arabe (chiffres compris), NFD, émojis composés acceptés ; variante, accent seul, usage privé, liant refusés ; racine inactive refusée. Seul un titre fait d'un unique émoji postérieur à Unicode 15 est refusé (négligeable) |
| m6 rôle à la publication | soldé | mutation tuée |

Effacement groupé : même transaction, verrou ordonné avant la mise à jour ; les seuls récepteurs de signaux du dépôt sont ceux des référentiels, rien n'est contourné. 25 tours de courses (suppression contre publication, modification, création, message, reprise, suppression d'annonce, suspensions) : 0 annonce ou photo restante, aucune erreur inattendue.

`referentials/signals.py` : pour `Commune`, `Quartier`, `Category` et `Trade`, l'invalidation est vérifiée à l'enregistrement, à la suppression unitaire, par lot, par l'admin (unitaire et par lot), et les listes publiques sont bien reconstruites. Les clés étrangères entre référentiels sont en `PROTECT` : il n'y a pas de suppression en cascade.

### 8.2 Discipline TDD
`df81400` (tests de M1 et m6, code déjà correct, prouvés par mutation), `6e6df9b` et `40ca829` avant `721a284`, `2bf7ab4` avant `3d252fa`, `ea28e07` avant `f9fa96d` : ordre respecté. Rouges non rejoués ; la preuve retenue est la mutation (15 mutations : 14 tuées, 1 survivante, m8).

### 8.3 Résultats automatiques
| Vérification | Résultat |
|---|---|
| `scripts/ci_checks.sh all` sur `a8c9e15` | **EXIT=0** : 2832 réussis, couverture 98,61 %, lint, typage (388 fichiers), bandit, pip-audit (1 exception existante), migrations, schéma |
| Migration 0004 | aucune migration manquante ; retour à 0003 puis réapplication avec 5 000 annonces : OK |
| Contrat | 4 lignes ajoutées (deux valeurs d'énumération), aucune retirée |
| Frontend | `api:generate` identique, `lint` et `typecheck` verts ; Vitest (délais élargis, machine chargée) : 1194 sur 1195, l'échec (`ShopCreatePage.test.tsx`) disparaît fichier relancé seul (40 sur 40) |
| Playwright, schemathesis | non exécutés |

Handoff §11, fiche BE-024-a et suivi : conformes à ce qui a été vérifié. Le handoff parle de « trois listes paginées » : il y en a quatre ; la quatrième (appareils) passe par la même classe et a été sondée.

### 8.4 Nouveaux constats
#### [MINEUR] m7 – Avec un curseur, une erreur serveur devient un 404
- **Où :** `backend/apps/core/pagination.py:33-38`.
- **Observé :** `ValueError`, `TypeError` ou `DataError` levée pendant la lecture de la page, même sans rapport avec le curseur, donne 404 dès que `?cursor` est présent, fût-il vide ou valide ; l'erreur n'est pas journalisée.
- **Reproduire :** faire lever `ValueError` par `Listing.from_db` : `/listings/mine/` répond 500 sans curseur, 404 avec `?cursor=` ou un curseur valide.
- **Attendu :** valider la position avant la requête, ou au moins journaliser l'exception. Sans curseur, l'erreur reste bien visible.

#### [MINEUR] m8 – L'ordre des verrous à la suppression n'est pas prouvé
- **Où :** `listing_selectors.py:89`, `tests/test_listing_locks.py` (`test_the_erasure_locks_the_listings_in_identifier_order`).
- **Observé :** retirer `order_by("pk")` laisse les 532 tests ciblés verts : le plan de la jointure rend ici le bon ordre par hasard. Le verrou lui-même est bien couvert, et le code de HEAD est correct.

### 8.5 Non vérifié
`docs/specs/` (absent), Playwright, schemathesis, API réelle avec worker, RabbitMQ et S3, test de charge concurrent, `backend/logs`.
