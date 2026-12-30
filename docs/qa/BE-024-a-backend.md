# Rapport QA BE-024-a – backend

**Date :** 2026-12-29
**Commit examiné :** `6f1d02b52bf5142b9d777f206dceca4fccb49db6` (branche `feat/BE-024-a-abus-annonces`, depuis `d65f64c`)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 6

Le code de production examiné se comporte comme décidé : aucun défaut fonctionnel trouvé. Le rejet porte sur un critère d'acceptation non rempli (test sous concurrence de la règle de modération). La correction ne demande que des tests.

`docs/specs/` est absent du dépôt : la conformité est jugée sur `docs/tasks/BE-024-a.md`.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Plafonds, suspendue figée, compte désactivé, m7, m8 | `e6d3c05` | `50be13c` | oui (rouge rejoué : 14 échecs, 32 réussites) |

Preuve d'échec initiale dans le handoff : **non** (voir m6). Le rejeu de `e6d3c05` confirme l'ordre.

**Trois anciens tests modifiés**, justifiés par les décisions : `test_listing_actions.py` (archiver une suspendue refusé), `test_listing_photos.py` (`suspended` retiré des états modifiables), `test_listing_expiry.py` (délai gelé pour un compte désactivé). Le troisième fait perdre une couverture (M1). Les retouches de `50be13c` sur les deux nouveaux fichiers de test n'affaiblissent aucune assertion.

**Mutations** (22, sur copie) : 18 tuées, 4 survivantes après les suites `listings`, `shops`, `trust` entières (1 424 tests) : B1, M1 et m3.

## 2. Résultats automatiques
Sur une copie de HEAD (`git archive`), conteneurs jetables. Machine partagée et chargée (charge 6 à 50).

| Vérification | Commande | Résultat |
|---|---|---|
| Tests | `all.sh` (suite en quatre parts) | 5 347 réussis, 2 ignorés (préexistants), 0 échec |
| Couverture | `pytest --cov` en quatre parts puis `coverage combine` | 98 % (seuil 90) ; `listing_services.py` 99 %, `shops/services.py` 99 % |
| Lint, format, typage, bandit | `scripts/ci_checks.sh` | codes 0 |
| Migrations | `makemigrations --check --dry-run` | aucune manquante |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour |
| Client TypeScript | `openapi-typescript` 7.13.0 puis `diff` | identique ; seules des descriptions changent |
| pip-audit, schemathesis, Playwright, tests frontend | | non exécutés (§7) |

## 3. Couverture des critères d'acceptation
| Critère | Test | OK |
|---|---|---|
| Options retenues écrites et datées | `docs/tasks/BE-024-a.md` | oui |
| Plafond de 100 par vitrine, archives comprises | `test_a_shop_has_a_maximum_number_of_listings`, `test_the_maximum_is_per_shop`, `test_simultaneous_creations_respect_the_maximum` | oui |
| 20 publications par jour et par vitrine | `test_publications_are_limited...`, `test_selling_and_publishing_again_counts`, `test_a_refused_or_repeated_request_is_not_counted`, `test_without_redis_publishing_still_works` | oui |
| Suspendue : seule la suppression permise | `test_a_suspended_listing_is_only_deleted_by_its_owner`, `test_a_reinstated_listing_is_editable_again` | oui |
| Modération sous concurrence | aucun pour la nouvelle règle | **non (B1)** |
| Compte désactivé masqué puis réaffiché | `test_disabled_account.py` | oui, sauf archivage (M1) |
| Nouvelles erreurs au contrat | schéma : `listing_limit`, `listing_suspended`, `rate_limited` | oui |

## 4. Vérifications par sondes (sans défaut)
- **Compte désactivé :** 28 routes, anonyme, tiers pro et tiers client : code et corps identiques entre vitrine ou annonce masquée et identifiant inexistant. Vitrine, annonces, galerie, fidélité, recherche, lien court, QR, boost et expiration masqués, puis réaffichés.
- **Plafond :** 12 créations simultanées à une place du plafond : 1 réussie, 11 `listing_limit`, 5 lignes pour un plafond de 5.
- **Quota :** 5 publications simultanées pour une limite de 3 : 3 réussies ; 8 demandes simultanées sur la même annonce : comptées une fois ; Redis réellement injoignable : publication réussie et erreur journalisée.
- **Suspension :** modification, archivage et vente lancés pendant une suspension non validée : ils attendent puis sont refusés. Suppression du compte (même désactivé) : annonce suspendue archivée, texte et photos effacés.
- **Curseurs :** huit listes, dont la recherche, appareils, prestations et commandes, positions aberrantes, sens inverse, décalage : uniquement 200 ou 404.
- **Verrous :** `FOR UPDATE OF "listings_listing"` et `OF "shops_shop"` : la jointure sur le compte n'élargit pas les lignes verrouillées ; aucun nouveau verrou, pas d'ordre d'acquisition changé.

Lecture inchangée à connaître : `GET /api/v1/transactions/` montre toujours à un client, dans son historique, le nom d'une vitrine masquée (même comportement que pour une vitrine suspendue). Un SMS de prestation déjà en file porte aussi ce nom.

## 5. Problèmes

### [BLOQUANT] B1 – La suspension figée n'a aucun test sous concurrence
- **Où :** `backend/apps/listings/listing_services.py`, `archive_listing` (contrôle de `SUSPENDED`) et `update_listing` ; `tests/test_listing_locks.py`.
- **Observé :** le critère « sous concurrence quand elle porte sur la modération » n'est couvert par aucun test de la nouvelle règle. Si le contrôle de `archive_listing` lit l'annonce sans verrou, les 1 424 tests restent verts et une annonce en cours de suspension finit `archived`. La table du modèle autorise l'archivage par le propriétaire (nécessaire à la suppression) : ce contrôle est la seule barrière. L'archivage est définitif, le staff ne peut plus rétablir.
- **Attendu :** un test concurrent pour l'archivage et un pour la modification, écrits sur le modèle de `test_a_sale_cannot_overwrite_a_suspension_in_progress`.
- **Reproduire :**
  1. Dans `archive_listing`, remplacer `if _lock_own(actor, listing_id).status == ...SUSPENDED:` par `seen = selectors.get_listing(listing_id)` puis `if seen is not None and seen.status == ...SUSPENDED:`.
  2. `make test ARGS="apps/listings apps/shops apps/trust"` : tout est vert.
  3. Ajouter à `test_listing_locks.py` un test qui, dans `transaction.atomic()`, appelle `suspend_listing`, lance `archive_listing` dans un fil (`start`, `assert_waiting`), puis attend `listing_suspended` et l'état `suspended`. Il réussit sur HEAD et échoue avec la mutation (issue obtenue : `ok`, état `archived`).

### [MAJEUR] M1 – L'archivage d'un compte désactivé n'est plus couvert
- **Où :** `backend/apps/listings/listing_selectors.py`, `due_to_archive` (`shop__owner__is_active=True`) ; `tests/test_listing_expiry.py`, `test_a_disabled_account_neither_expires_nor_archives`.
- **Observé :** l'ancien test vérifiait « jamais archivée ». Le nouveau part d'une annonce publiée, qui n'expire plus : le filtre d'archivage n'est jamais atteint. Le retirer laisse les 1 424 tests verts.
- **Attendu :** une annonce déjà `expired` au moment de la désactivation reste `expired` après le délai d'archivage. Sans le filtre, elle serait archivée définitivement et la réactivation ne la rendrait pas.
- **Reproduire :** supprimer la ligne, puis `make test ARGS="apps/listings apps/shops apps/trust"`.

### [MINEUR] m1 – Les lectures publiques chargent et déchiffrent le numéro du propriétaire
- **Où :** `apps/shops/selectors.py` (`shops_with_relations`, `get_shop_row`), `apps/shops/services.py` (`_ref`, `verify_qr_token`), `apps/listings/listing_selectors.py` (`listings`).
- **Observé :** `select_related("owner")` lit toute la ligne du compte, mot de passe haché compris, et déchiffre `phone` : 20 déchiffrements pour les 20 annonces d'une vitrine, à chaque lecture anonyme. Avec un numéro indéchiffrable, `/shops/{id}/`, ses annonces, `/listings/{id}/` et le programme de fidélité répondent 500.
- **Attendu :** ne lire que `is_active` (`defer("owner__phone", "owner__password", "owner__full_name")` ou annotation).
- **Reproduire :** `update accounts_user set phone='garbage' where id=<propriétaire>` puis `GET /api/v1/shops/{id}/` sans authentification.

### [MINEUR] m2 – La jointure sur le compte coûte à grande échelle
- **Où :** `apps/listings/listing_selectors.py` (`public_listings`), `apps/shops/selectors.py` (`public_shops`).
- **Observé :** requête de recherche, avant et après dans le même processus, appels alternés, `EXPLAIN (ANALYZE, BUFFERS)` après `VACUUM ANALYZE`, 2 % de comptes désactivés.

| Cas | 100 000 annonces, 5 000 vitrines : ms / blocs | 200 000 annonces, 30 000 vitrines : ms / blocs |
|---|---|---|
| Sans filtre | 81 → 94 / 2 787 → 3 133 | 123 → 170 / 7 421 → 8 456 |
| Distance | 447 → 486 / 17 552 → 32 552 | 1 180 → 1 475 / 95 030 → 185 027 |
| « mécanicien » et distance | 221 → 216 / 18 525 → 33 525 | 594 → 910 / 97 113 → 183 252 |
| Note | 77 → 85 / 2 787 → 3 133 | 167 → 288 / 7 421 → 256 665 |

À l'échelle de référence de BE-030, l'écart de temps est dans le bruit ; à 30 000 vitrines, +25 à +70 % sur plusieurs cas et un changement de plan sur le tri par note. Les temps absolus, pris sur machine chargée, ne se comparent pas à ceux du handoff BE-030. « Rayon 2 km » varie dans les deux sens selon le plan choisi.
- **Attendu :** à suivre ; par exemple un drapeau porté par la vitrine, ou une exclusion des seuls comptes désactivés avec index partiel.

### [MINEUR] m3 – Deux contrôles du compte désactivé sans test
- `apps/trust/services.py`, `_own_active_shop` : revenir à `shop.status` laisse tout vert ; un tiers recevrait alors `not_owner` (403) au lieu de 404 sur `POST /shops/{id}/transactions/`, ce qui révèle la vitrine.
- `apps/listings/lifecycle_services.py`, `lifecycle_dates` : même constat (effet quasi invisible, le propriétaire désactivé ne pouvant pas se connecter).

### [MINEUR] m4 – Une publication en attente aboutit après la désactivation
- **Où :** `listing_services.py`, `_publication_obstacle`.
- **Observé :** l'annonce passe `published` et `listing.published` est émis pour un contenu masqué (limite déclarée au handoff). Les futurs consommateurs devront filtrer.

### [MINEUR] m5 – Une publication qui échoue compte dans le quota
- **Observé :** photo refusée au traitement : `POST .../publish/` répond 200, `draft`, `media_failed`, et le compteur passe à 1. Le handoff dit qu'une demande refusée ne compte pas ; cela vaut pour les refus en 4xx.

### [MINEUR] m6 – Traces TDD incomplètes
- Le handoff ne contient pas la sortie de l'échec initial.
- Le commit `test` `e6d3c05` ajoute les classes d'erreur dans `errors.py` (code de production), sans le signaler.

## 6. Tâches de suivi proposées
- Avant fusion : tests de B1 et M1 (m3 au passage).
- Suivi : m1 (champs du compte différés), m2 (coût de la recherche), m4.

## 7. Non vérifié
`docs/specs/` (absent), pip-audit (service externe ; aucune dépendance modifiée), schemathesis, Playwright, lint, typage, tests et build du frontend (seuls des commentaires du client généré changent), API réelle avec worker, RabbitMQ et S3, test de charge.

---

## Contre-revue

**Date :** 2026-12-30
**Commit examiné :** `7cfa6355941597d5d38d9ea381d9bbebde01d736` (fusion de `main` `c2ad1c1` ; correctifs `f0b42a5`, `c13132f`, `cd9612e`)
**VERDICT : APPROUVÉ**
Restant ouvert : BLOQUANT 0 · MAJEUR 0 · MINEUR 3 (m2, m4, m5)

### Suite donnée aux constats
| Constat | État | Vérification |
|---|---|---|
| B1, suspension sous concurrence | soldé | `test_a_suspension_in_progress_already_freezes_the_listing` : contrôle lu sans verrou à l'archivage, puis à la modification, chacun fait échouer son cas ; verrou de `locked_listing` retiré : 3 échecs |
| M1, archivage d'un compte désactivé | soldé | filtre de `due_to_archive` retiré : test en échec |
| m1, numéro du propriétaire | soldé pour les lectures | voir ci-dessous |
| m3, contrôles sans test | soldé | les deux mutations sont tuées |
| m6, traces TDD | soldé | consigné au handoff ; rouge de `f0b42a5` rejoué : 1 échec, 42 réussites, comme annoncé |
| m2, m4, m5 | ouverts (MINEUR) | déclarés au handoff |

**Mutations :** 10 sur 10 tuées (les 6 ci-dessus et le retrait de `defer` aux quatre endroits).

**m1, champs différés :**
- Suite complète avec une sonde sur `DeferredAttribute` (témoin positif vérifié) : **aucun** chargement différé de `phone`, `password` ou `full_name`.
- 16 lectures (anonyme, tiers, propriétaire), avec 1 puis 20 annonces : nombre de requêtes identique, 0 déchiffrement, 0 requête lisant `phone` ou `password`, 0 chargement différé.
- `verify_qr_token` par `get_shop_row` : `/q/<jeton>/` répond 302, saisie par QR couverte par la suite.
- Numéro illisible : vitrine, annonces, annonce, recherche et lien court répondent normalement (500 auparavant).
- Les chemins d'écriture (`locked_listing`, verrou de la vitrine) chargent toujours la ligne du compte ; ils ne sont pas des lectures publiques.

**Sondes rejouées sur cette tête :** 28 routes sans différence entre vitrine masquée et identifiant inexistant ; curseurs en 200 ou 404 ; plafond et quota sous concurrence ; Redis injoignable ; effacement d'une annonce suspendue ; suspension concurrente.

**Fusion de `main` :** sans résolution manuelle ; `apps/listings`, `shops`, `search` et `core` identiques à `cd9612e`. `payments` (BE-046) n'a pas été relu : il a sa propre revue.

### Résultats automatiques (machine partagée, bases 4 et 5)
| Vérification | Résultat |
|---|---|
| Suite complète avec couverture | 5 567 réussis, 2 ignorés, 0 échec ; couverture 98,55 % |
| Lint, format, typage, bandit, migrations, schéma | codes 0 |
| Client TypeScript | identique après régénération |

### Non vérifié
`docs/specs/` (absent), pip-audit, schemathesis, Playwright, lint, typage, tests et build du frontend, API réelle avec worker, RabbitMQ et S3, test de charge. Les mesures de m2 n'ont pas été reprises (jointures inchangées).
