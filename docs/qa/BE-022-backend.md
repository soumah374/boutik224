# Rapport QA BE-022 – backend

**Date :** 2026-12-24
**Commit examiné :** `620dcac55366d967b89fcacaacf21b5bbdd4640f` (fusion d'`origin/main` `9643ff8` dans `bdf662b`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 (dont 1 préexistant) · MINEUR : 4

Fusion vérifiée : `git show --remerge-diff HEAD` est vide (aucune résolution manuelle), et les lignes ajoutées ou retirées de chaque côté sont identiques avant et après la fusion. Rien n'est perdu.

## 1. Discipline TDD
Chaque commit `test(...)` a été extrait et rejoué seul (`git archive <sha>` puis `pytest`).

| Comportement | Commit test | Commit feat | Rouge rejoué | Ordre |
|---|---|---|---|---|
| Service public des médias | `d17b85d` | `e706936` | 9 échecs, 2 réussites | oui |
| Ajout, lecture, limite, accès | `f97273f` | `1ba7a32` | 31 échecs, 5 réussites | oui |
| Ordre, légende, retrait | `bc80c7c` | `ba5e060` | 26 échecs, 4 réussites | oui |
| Anonymisation | `fd47994` | `0469389` | 1 échec, 1 réussite | oui |
| Contrat OpenAPI | `5d00091` | `613a646` | 2 échecs | oui |

Preuve d'échec initiale présente et cohérente : oui. Aucun `skip`/`xfail`, aucune assertion affaiblie après coup (`613a646` ajoute un test de curseur, `5d00091` retire une annotation de type dans un test).
Les deux tests de concurrence ont été écrits après le verrou (déclaré). Ils prouvent bien le verrou de l'ajout : sans `select_for_update`, les deux échouent. Ils ne couvrent ni le retrait ni le réordonnancement (M3).

## 2. Résultats automatiques
Pile dédiée `be022qa-*` (supprimée après la revue), sur une copie de HEAD.

| Vérification | Commande | Résultat |
|---|---|---|
| CI backend complète | `scripts/ci_checks.sh all` | `EXIT=0` |
| Tests + couverture | (dans `all`) | 2236 réussis, 98,41 % (`shops/services.py` 99 %) |
| Lint / format / typage | ruff, mypy | OK, 356 fichiers |
| Sécurité | bandit, pip-audit | OK ; aucune vulnérabilité (1 exception existante) |
| Migrations | `makemigrations --check` | No changes detected |
| Migration sur données | `shops` 0003 -> 0002 -> 0003 | OK ; vitrines conservées, galeries perdues au retour arrière (table supprimée) |
| Contrat OpenAPI | `check_openapi_schema.sh` + comparaison avec `origin/main` | à jour ; 3 chemins et 8 schémas ajoutés, aucun existant modifié |
| Client d'API | `npm run api:generate` (Node 22) | identique |
| Lint, typage, build | `npm run lint`, `typecheck`, `build` | OK |
| Tests frontend | `vitest run --coverage --maxWorkers=2` | 4e exécution : 57 fichiers, 1098 réussis, 99,03 %. Les 3 précédentes, sous charge forte (moyenne 23 à 100), ont eu 1, 1 puis 10 échecs par dépassement de délai, dans des fichiers différents |
| npm audit | `--audit-level=high` | échoue sur les dépendances de développement (2 high, 2 critical) ; production : 1 moderate. `package.json` et le lock sont inchangés par la branche |
| Mutations | 14 mutations manuelles (mutmut non installé) | 11 détectées, 3 survivantes (M2, M3) |

## 3. Couverture des critères d'acceptation
| Critère | Test | OK |
|---|---|---|
| Ajout avec légende | `test_owner_adds_a_realization_with_a_caption` | oui |
| Ordre | `test_owner_reorders_the_whole_gallery`, `test_an_incomplete_or_foreign_order_changes_nothing`, `test_a_failure_while_saving_the_order_changes_nothing` | oui |
| Suppression | `test_deleting_closes_the_gap_and_keeps_the_media` | oui |
| 30 au plus, erreur au-delà | `test_the_thirtieth_realization_is_accepted_and_the_next_refused`, tests de concurrence | oui |
| Le propriétaire gère, tiers refusé | `test_third_party_*`, `test_anonymous_cannot_manage`, `test_items_of_another_shop_are_unknown_through_my_shop` | oui |

Vérifié par essais : contraintes en base (position 30, -1 et doublon refusés) ; 8 séries d'ajouts, retraits, ordres et légendes simultanés (positions toujours contiguës, 30 au plus, aucune erreur) ; identifiants géants et corps non objet (400/404, aucun 500) ; jeton invalide 401 ; aucune occurrence de `uploads/`, `masters/`, `media_id` ni du numéro du propriétaire dans les réponses ; aucun événement outbox publié par la galerie ; liste en 3 requêtes pour 1 comme pour 12 éléments.

## 4. Problèmes

### [MAJEUR] M1 (préexistant, à traiter en priorité) La vitrine d'un compte supprimé reste publique
- **Où :** `backend/apps/accounts/services.py:722-757` (`anonymize_account`) ; `backend/apps/shops/events.py:10-13` (seule la galerie est consommée).
- **Observé :** après `DELETE /api/v1/me/` (204) et traitement de l'événement, `GET /api/v1/shops/{id}/` sans authentification répond 200 avec `status: active`, `name`, `phone`, `whatsapp_url`, quartier et `photos` (clés). Le lien court `/s/<code>/` redirige toujours. La galerie, elle, est vide. Restent aussi en base la position et les horaires. Le compte étant inactif, plus personne ne peut fermer la vitrine par l'API.
- **Attendu :** la vitrine est fermée (ou masquée) et ses coordonnées, sa position et son nom sont effacés. L'interface annonce « votre nom et votre numéro seront effacés ».
- **Reproduire :** `ActiveShopFactory(name=..., phone=...)`, `DELETE /api/v1/me/`, exécuter les handlers `account.anonymized`, puis `GET` anonyme de la vitrine.
- **Gravité :** élevée (données personnelles publiées après une demande de suppression). Non introduit par BE-022, qui réduit l'exposition : ne bloque pas cette fusion. **Tâche prioritaire, bloquante pour toute mise en production.** La fermeture doit respecter la machine d'états (`closed` est accessible depuis tous les états) et traiter les comptes déjà anonymisés.

### [MAJEUR] M2 Aucun test ne vérifie que la purge de la galerie est branchée
- **Où :** `backend/apps/shops/apps.py:9` ; `backend/apps/shops/tests/test_realizations_account_deletion.py:20-25`.
- **Observé :** le test recharge lui-même `events`. En remplaçant `from . import events, qr` par `from . import qr`, `account.anonymized` n'a plus que le handler de `listings`, et `pytest apps/core apps/shops apps/listings apps/accounts` reste vert (2174 réussis).
- **Attendu :** un test échoue si le consommateur RGPD n'est pas enregistré au démarrage. Le code actuel est correct (vérifié : les deux handlers sont enregistrés à `django.setup()`).
- Le `clear_handlers()` de ce test modifie en plus le registre global pour les tests suivants.

### [MAJEUR] M3 Verrou du retrait et du réordonnancement non couvert
- **Où :** `backend/apps/shops/services.py:296` et `:312` ; `tests/test_realizations_concurrency.py`.
- **Observé :** en retirant le verrou de `remove_realization` seul, ou de `reorder_realizations` seul, les 87 tests de la galerie restent verts. Une sonde concurrente montre alors des trous dans les positions, des `IntegrityError`, des `DatabaseError` et un interblocage.
- **Attendu :** un test de concurrence par opération. Le code actuel est correct.

### [MINEUR] m1 `PATCH` en 500 sur une réalisation dont le média n'est plus `ready`
- **Où :** `backend/apps/shops/api/realization_views.py:212` (`[0]` sur une liste vide, filtrée par `serializers.py:314`).
- **Reproduire :** ajouter, passer le média à `deleted`, `PATCH .../realizations/{id}/` -> 500 (`IndexError`). Le `PUT order` avec les seuls éléments visibles répond alors 400 `invalid_order`.
- Aujourd'hui atteignable seulement par une course avec l'anonymisation ; deviendra réel dès qu'un média pourra être supprimé autrement. À corriger avant cela.

### [MINEUR] m2 Le masquage altère des légendes légitimes
- **Où :** `backend/apps/shops/services.py:240-242` (`mask_free_text`, conçu pour les journaux).
- **Observé :** `600×200×300 mm` -> `[PHONE] mm` ; `Lot 600-200-300` -> `Lot [PHONE]` ; `GNF 650 000 000` -> `GNF [PHONE]` ; `650 000 000 FCFA` -> `[PHONE] FCFA` ; `Prix 650000000` -> `Prix [PHONE]` ; `Secret: bois d'ébène` -> `Secret: [REDACTED] d'ébène` ; `Cookie: maison` -> `Cookie: [REDACTED]` ; `Bearer of light` -> `Bearer [REDACTED] light`.
- **Intacts :** `650 000 000 GNF`, `650.000.000 GNF`, `600 x 200 x 300 cm`, les dates, `2 500 000 GNF`.
- **Attendu :** masquer les numéros, sans les règles de jetons et secrets.

### [MINEUR] m3 Caractères invisibles acceptés dans la légende
- **Où :** `backend/apps/shops/api/serializers.py:243` (seule la catégorie `Cc` est refusée).
- **Observé :** `U+202E` (inversion du sens d'écriture) et `U+200B` sont conservés ; des chiffres pleine chasse (`６２２１２３４５６`) échappent au masquage.

### [MINEUR] m4 (préexistant) Existence d'une vitrine non publiée révélée par d'autres routes
- `PATCH /shops/{id}/` et les routes `photos` répondent 403 à un tiers, même sur une vitrine non publiée (handoff H9). La galerie répond bien 404.

## 5. Miniatures d'une réalisation retirée (décision du responsable du projet)
Le retrait supprime la réalisation, pas le média : les trois WebP restent lisibles à leur adresse (UUID non devinable, mais déjà diffusée). C'est cohérent avec BE-021 (miniatures publiques, H9 ; aucune route de suppression de média ; suppression seulement à l'anonymisation), et l'énoncé demande la suppression de la photo de la galerie. Aucune décision enregistrée ne tranche toutefois le sort des fichiers. La décision n'est pas requise pour fusionner (ajouter un effacement plus tard est compatible), mais elle l'est avant ouverture au public : une photo peut montrer un client. Elle doit tenir compte de la réutilisation du média par les annonces (BE-024).

## 6. Exactitude du handoff
Exact pour ce qui a été vérifié (rouge, mutation du verrou d'ajout, contrat, accès, H5, §8). Chiffres antérieurs à la fusion : 2162 tests backend (2236 sur `620dcac`), 1097 frontend (1098). H6 ne dit pas que les motifs de jetons et secrets sont aussi masqués (m2).

## 7. Non vérifié
`docs/specs/` absent (F-11, diagrammes d'états et de séquence) ; Playwright (laissé à la CI) ; schemathesis (API non lancée) ; Lighthouse (aucune interface modifiée) ; S3/CDN réel ; relais réel de l'événement par `beat` et le worker ; mutmut.

## 8. Tâches de suivi proposées
1. **Prioritaire :** fermer et vider la vitrine à l'anonymisation du compte, avec reprise des comptes déjà anonymisés (M1).
2. BE-022-a : test du câblage, tests de concurrence du retrait et du réordonnancement, `PATCH` sans 500, masquage limité aux numéros, caractères invisibles (M2, M3, m1 à m3).
3. Décision produit sur les fichiers d'une photo retirée.
4. Mettre à jour les dépendances de développement du frontend (`npm audit`).
