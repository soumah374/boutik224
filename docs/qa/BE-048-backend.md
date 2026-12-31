# Rapport QA BE-048 – backend

**Date :** 2026-12-31
**Commit examiné :** 48e4108 (`feat/BE-048-boost`, diff `origin/main...HEAD`, 25 commits)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 6

Revue de sécurité comprise (code de paiement). Aucune double activation, aucun interblocage et
aucune commande payée oubliée n'ont été observés. Le point M1 (jours de prolongation non servis)
demande une décision du responsable.

## 1. Discipline TDD

Chaque commit de tests a été rejoué seul (export `git archive`, base neuve).

| Comportement | Commit test | Commit feat | Échec observé au commit test | Ordre |
|---|---|---|---|---|
| Activation | 6b99cb1 | 9a5169c | 4 échecs, 3 réussites | oui |
| Prolongation | 0c8df01 | dc64290 | 3 / 1 | oui |
| Fin automatique | 59939aa | b859a11 | 5 / 0 | oui |
| Attente 30 jours | d329b72 | 01b254b | 10 / 3 | oui |
| Suspension, vente, archivage | fb4f64a | b893498 | 10 / 2 | oui |
| Expiration 60 jours | 2cf43aa | 977f365 | 2 / 2 | oui |
| Remboursement | 102037f | c40d4a1 | erreur d'import | oui |
| API du propriétaire | 3f1bcf3 | 4ee4d6b | 5 / 2 (le handoff annonce 6 / 1) | oui |
| Notifications | 1270372 | 2235683 | 2 / 0 | oui |
| Boost arrêté d'une autre commune | 6954060 | bc4f04b | 1 / 13 | oui |

Preuve d'échec initiale présente et cohérente : oui (écart d'un test sur l'API, voir m6).

Tests modifiés après coup (01b254b, 4ee4d6b, 67f5b33) : relus, justifiés, conformes au handoff §3.
Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques

| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | `pytest --cov --cov-fail-under=90` (suite complète) | 6280 passed, 2 skipped (préexistants), 98,61 %, 21 min 10 s |
| Lint / format | `ruff check .`, `ruff format --check .` | sans erreur, 561 fichiers |
| Typage | `mypy .` | sans erreur, 561 fichiers |
| Sécurité | `bandit -r . -q -c pyproject.toml` | code 0 (avertissements `nosec` préexistants) |
| Audit | `pip-audit` sur `uv.lock` exporté | 1 faille : pillow 13.0.0, CVE-2026-137940, préexistante (`uv.lock` inchangé) |
| Migrations | `makemigrations --check`, aller, retour (payments 0005, listings 0007), aller | sans erreur |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique ; ajouts seulement |
| Client TypeScript | openapi-typescript 7.13.0, puis `diff` | identique |
| Frontend | `npm run typecheck`, `lint`, `build` (Node 22) | sans erreur |
| Non lancés | schemathesis, tests Vitest, Playwright, Lighthouse | aucun écran modifié ; la CI reste juge |

Mutation (manuelle, 19 règles, tests `test_boost_*`) : 14 détectées, 5 survivantes (M2, m3).

Concurrence (scénarios jetables, fils réels, 10 à 15 tirages chacun) : deux prolongations plus
rejeu plus tâche périodique ; deux communes ; activation contre vente, archivage, suppression,
suppression de compte, suspension d'annonce et de vitrine, avec tâches périodiques et expiration ;
suppression de compte contre balayage. 20 tests passés, aucune exception, aucun interblocage, une
seule durée par commande.

## 3. Critères d'acceptation et décisions

| Critère ou décision | Test ou preuve | OK |
|---|---|---|
| Boost actif dès le paiement | `test_boost_activation.py` | oui |
| Fin automatique | `test_boost_expiry.py` | oui |
| Annonce suspendue non boostable | `test_an_unavailable_listing_is_not_boosted_and_the_order_waits`, `test_order_create_api.py` | oui |
| Prolongation | `test_boost_extension.py` | oui |
| D1 attente 30 jours, sinon à rembourser | `test_boost_waiting.py` | oui, réserve m1 |
| D2 suspension : temps rendu | `test_boost_pause.py` | oui, réserve m2 |
| D3 vente, archivage, suppression | `test_boost_pause.py` | oui, réserve M1 |
| D4 pas d'expiration pendant un boost | `test_boost_listing_expiry.py` | oui |
| Archivée ou supprimée avant démarrage : à rembourser | `test_a_listing_that_never_comes_back_is_refunded_without_waiting` | oui, réserve M1 |
| Autre commune : 409 ; commandes croisées | `test_boost_extension.py`, `test_boost_waiting.py` | oui |

Sécurité : `boost` réservé au propriétaire (mutation détectée) ; `boost_state` sur les seules
commandes de l'acheteur ; événements et logs sans donnée personnelle ; admin sans ajout, saisie ni
suppression ; action réservée aux administrateurs et tracée. Après la date de fin, la fiche
publique montre `published` et `boost: null`, et la recherche classe par `boosted_until > at`.

## 4. Problèmes

### [MAJEUR] M1 – Une prolongation payée et pas encore servie est perdue à l'archivage
- **Où :** `backend/apps/payments/boosts.py:148-154` (`_complete_boost`),
  `backend/apps/listings/boost_services.py:150` (`forfeit`)
- **Observé :** boost de 7 jours en cours, seconde commande de 7 jours dans la même commune, puis
  archivage à J+1. La seconde commande passe `completed`, `refund_due_at` nul : aucun de ses 7
  jours n'a été servi et elle n'est pas dans la liste « à rembourser ». Même chemin pour la
  suppression, et par lecture du code pour la fermeture de vitrine et la suppression du compte.
- **Attendu :** à arbitrer. La décision 3 (« perdu sans remboursement ») peut couvrir le cumul ;
  le choix « archivée ou supprimée avant démarrage = à rembourser » peut couvrir ces jours non
  commencés. Ni le handoff ni les tests ne traitent ce cas.
- **Reproduire :** `boosted(zone)` à T0 ; `order_for(listing, zone)`, `confirm`, `deliver_paid` ;
  à J+1 `listing_services.archive_listing(...)` puis `sweep()`. Résultat : `completed None`.

### [MAJEUR] M2 – Le refus de rembourser une commande encore en attente n'est pas testé
- **Où :** `backend/apps/payments/boosts.py:104` ; `tests/test_boost_refunds.py`
- **Observé :** en remplaçant la condition par `if order.status != _Status.PAID:`, tous les tests
  du boost passent. Une telle régression laisserait l'admin marquer remboursée une commande qui
  devait encore démarrer. Le code actuel est correct.
- **Attendu :** un test `paid` sans `refund_due_at` (annonce suspendue) : `RefundNotDueError`,
  puis le boost démarre au rétablissement.

### [MAJEUR] M3 – `process_boosts` revoit chaque minute toutes les commandes en cours
- **Où :** `backend/apps/payments/boosts.py:118-145`
- **Observé (mesure) :** 5 000 boosts actifs, 2 000 en attente, 30 000 commandes closes,
  37 000 annonces :
  - premier passage 45,8 s, budget épuisé, 6 800 commandes sur 7 000 vues ; soit environ 150
    commandes par seconde et un processus `worker` (files `default` et `events`) occupé
    45 s sur 60 ;
  - 9 requêtes par commande active, 10 par commande en attente (chargement des photos compris) ;
  - pas de N+1 entre commandes au-delà de ce coût unitaire ; l'index `paymentorder_boost_idx` sert
    le filtre, puis un tri (`NULLS FIRST` contre index `NULLS LAST`), 5 ms par lot ;
  - `sync_boosts` : 0,02 s à vide, 8,3 s pour finir 5 000 boosts d'un coup ;
    `boosts_to_restore` parcourt toute la table des annonces (21 ms).
- **Attendu :** ne prendre les commandes `service_activated` que lorsque le boost de l'annonce est
  fini ou perdu, et espacer la reprise des attentes. Sans effet au volume de lancement.

### [MINEUR] m1 – Échéance des 30 jours et tâche en retard
- **Où :** `backend/apps/listings/boost_services.py:102`
- **Observé :** annonce remise en vente à J+29, tâche passée à J+30 + 1 s : commande à rembourser,
  alors que l'annonce était publiée dans le délai. En marche normale la fenêtre est d'environ une
  minute (plus avec M3) ; le handoff §7.5 ne parle que de « secondes ». L'argent n'est pas perdu.
- **Attendu :** démarrer les attentes à la remise en vente et au rétablissement, ou comparer à la
  date de retour de l'annonce.

### [MINEUR] m2 – Suspension de vitrine et `beat` arrêté
- **Où :** `backend/apps/listings/boost_services.py:185` (`sync_boosts`),
  `listing_selectors.py:157`
- **Observé :** boost de 7 jours, vitrine suspendue à J+1, aucun passage avant J+9 : au
  rétablissement le boost est fini, commande `completed`. Limite annoncée (handoff §8).
- **Attendu :** arrêter le compteur à la date de la suspension, pas à celle du constat.

### [MINEUR] m3 – Autres règles sans test (mutations survivantes)
- administrateur désactivé refusé (`boosts.py:98`) ;
- action d'admin soumise au droit de modification pour le rôle `admin` (`admin.py:100`) : le test
  n'emploie qu'un modérateur, déjà refusé par le rôle ;
- commande terminée quand le boost en cours est d'une autre commune (`boosts.py:153`) ;
- annonce au compteur arrêté exclue de l'expiration (`listing_selectors.py:116`).

### [MINEUR] m4 – Index créés sans `CONCURRENTLY`
- **Où :** `listings/migrations/0008`, `payments/migrations/0006` et `0007`
- **Observé :** `CREATE INDEX` bloque les écritures sur `listings_listing` et
  `payments_paymentorder` pendant la construction. Négligeable au volume actuel ; aucune migration
  du dépôt n'emploie `AddIndexConcurrently`.

### [MINEUR] m5 – Outils de l'équipe pour les remboursements
- **Où :** `backend/apps/payments/admin.py:102`
- L'action groupée s'applique sans confirmation, à un état final ; la référence du remboursement
  chez l'opérateur n'est pas saisie ; seul un log signale une commande à rembourser.

### [MINEUR] m6 – Traçabilité
- Un test ajouté dans un commit `docs` (fbc880a, `test_boost_expiry.py`).
- Handoff §3 : « API : 6 failed, 1 passed », rejoué à 5 échecs et 2 réussites.

## 5. Points du développeur examinés

| Doute | Constat |
|---|---|
| Échéance et tâche en retard | m1 |
| Vitrine suspendue ou compte désactivé | conforme ; panne de `beat` : m2 |
| Attente derrière un boost arrêté | échéance normale de 30 jours, testée |
| Vitrine fermée = à rembourser | conforme, testé |
| Volume de `process_boosts` | mesuré, M3 |
| Suite complète après les derniers tests | relancée : 6280 passed |

Commandes payées avant le déploiement : reprises par la tâche (testé). Ancienne version pendant le
déploiement : un événement consommé sans gestionnaire est rattrapé par le balayage. Paiement
tardif : activé, testé.

## 6. Tâches de suivi proposées

- Arbitrer M1 puis l'écrire en test (décision du responsable).
- Ajouter les tests de M2 et m3.
- Alléger `process_boosts` (M3) avant quelques milliers de boosts simultanés.
- Démarrer les attentes dès le retour de l'annonce (m1) ; dater l'arrêt à la suspension (m2).
- Liste « à rembourser » : alerte, confirmation, référence du remboursement (m5).
- Hors tâche : mettre à jour pillow (CVE-2026-137940).
