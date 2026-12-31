# Rapport QA BE-060 – backend

**Date :** 2026-12-31
**Commit examiné :** a447aaf (`feat/BE-060-tableau-de-bord`, diff `origin/main...HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 7

Revue de sécurité comprise (isolement entre boutiques, données personnelles). Aucun chiffre faux au regard des définitions du cadrage, aucune lecture par un tiers. Le cahier des charges (F-80) n'est pas dans le dépôt : la revue porte sur la fiche et le cadrage du coordinateur.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Tableau de bord : agrégats, périodes, isolement, accès | 95728df | a6f658d | oui |
| Index des passages (performance, sans comportement) | — | 8e87bf7 | sans objet |
| Refactorisations (`days` partagé, typage) | tests existants | 6fbc292, cb256fa | sans objet |

Preuve d'échec initiale présente et cohérente : **oui**, rejouée sur 95728df : `50 failed, 6 passed`, comme au handoff (qui la résume sans la recopier).

Tests modifiés après le commit rouge, tous légitimes :
- `days=""` retiré des durées refusées : `stats/` répond 200 à `?days=` (vérifié), le tableau de bord suit la même convention. La valeur 30 ainsi obtenue n'est en revanche plus testée (m6) ;
- `shop.refresh_from_db()` retiré : il ne faisait qu'ajouter à la mesure une requête du test ; la constance à 8 requêtes reste contrôlée avant et après l'ajout de données ;
- `assert subject.client is not None` : typage seul.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | `scripts/ci_checks.sh tests` | 6427 réussis, 2 ignorés ; 98,63 % (seuil 90) |
| Lint / format | `ci_checks.sh lint` | sans erreur, 581 fichiers |
| Typage | `ci_checks.sh typecheck` | sans erreur, 581 fichiers |
| Sécurité | `ci_checks.sh bandit`, `ci_checks.sh audit` | sans erreur ; aucune vulnérabilité connue (1 ignorée, liste du dépôt) |
| Migrations | `ci_checks.sh migrations` ; `trust` 0005 → 0004 → 0005 | aucune manquante ; réversible |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `cmp` | identique ; ajouts seulement |
| Client frontend | `npm run api:generate`, `typecheck`, `lint` | client identique ; sans erreur |
| Tests frontend | `vitest run` (Node 22) | voir ci-dessous |
| Bundle, Lighthouse, Playwright, `npm audit`, build | — | non lancés : seul `schema.d.ts` (types) change côté frontend |
| schemathesis | — | non lancé |

`vitest` : sous forte charge de la machine, les passes complètes en parallélisme par défaut donnent des échecs en nombre variable (213 puis 87). Avec deux processus, 1439 tests sur 1440 passent ; le dernier (`LoginBlocked.test.tsx`) passe deux fois seul. Deux fichiers qui lisent `backend/apps/referentials/data/` passent une fois ces données présentes dans ma copie.

## 3. Couverture des critères d'acceptation
| Critère | Test (`apps/loyalty/tests/test_dashboard.py`) | OK |
|---|---|---|
| Agrégats sur un jeu connu | `test_the_dashboard_of_a_known_data_set` | oui |
| Périodes : bornes, longueur, précédente | `test_the_periods_start_at_midnight_utc`, `test_the_last_second_of_today_belongs_to_the_period`, `test_the_length_of_the_period`, `test_an_invalid_length_is_refused` | oui |
| Transactions confirmées, sans les annulées | `test_only_confirmed_visits_are_counted`, `test_a_disputed_visit_counts_until_it_is_cancelled` | oui |
| Avis visibles, moyenne, note globale | `test_a_hidden_review_is_not_counted_until_restored`, jeu connu | oui |
| Clients fidèles | section « clients fidèles » (7 cas) | oui |
| Le pro ne voit que ses données | `test_each_owner_reads_only_their_shop`, `test_nobody_else_can_read_the_dashboard`, `test_the_access_rule_is_the_one_of_the_stats` | oui, sauf m2 |
| Aucune donnée personnelle | `test_no_customer_is_designated` | oui |
| Nombre de requêtes constant | `test_the_number_of_queries_does_not_grow_with_the_data` | oui |

### Vérifications propres à la revue (hors branche)
- **Recalcul indépendant** : 60 jeux aléatoires, 3 vitrines chacun, 360 périodes comparées à un calcul tenu en Python à partir des faits joués (et non relu en base). Il porte sur 1 222 passages, 554 avis, 170 annulations après contestation, 346 clients fidèles : contestations, avis masqués, rétablis ou signalés, programme arrêté puis relancé, clients sans compte puis inscrits, comptes supprimés, bornes à la seconde près, `days` de 1 à 90. **Aucun écart.**
- **Changement de jour pendant la requête** : `timezone.now()` n'est lu qu'une fois (`Period.last`), la période précédente en est déduite (lecture du code).
- **Accès avec de vrais jetons** : propriétaire 200 ; jeton expiré, forgé, révoqué ou compte désactivé 401 `invalid_token` ; écriture 405 ; la limite de débit par défaut s'applique (429).
- **Petits nombres** : sur un jour, le propriétaire peut rapprocher un chiffre d'un client. Il n'apprend rien de plus : il a déjà son fichier clients et les avis sont publics.
- **Mutations manuelles** : 25 (définitions, bornes, isolement, accès, cache), 23 détectées. Survivent : le programme non filtré par vitrine (m2) et la limite de débit retirée (m6).
- **Coût** (500 000 passages, 300 vitrines, machine chargée) : passages 1 ms par `trust_shop_confirmed_idx` (index bien utilisé), avis 2 ms, clients fidèles 36 ms (1 500 passages), 61 ms (2 250), 186 ms (50 000).

## 4. Problèmes

### [MINEUR] m1 – `review_average` et `rating_average` n'arrondissent pas pareil
- **Où :** `backend/apps/trust/selectors.py:90` (`round(float(...), 2)`) et `backend/apps/shops/services.py:565` (`Decimal.quantize`).
- **Observé :** 40 avis dans la période, somme 161 : `review_average` = 4.03, `rating_average` = 4.02, sur les mêmes avis.
- **Attendu :** le même arrondi, donc la même valeur sur le même écran.
- **Reproduire :** créer un avis à 5 et 39 à 4, puis lire `dashboard/`. N'arrive que sur une moyenne exactement à mi-chemin (40 avis au moins).

### [MINEUR] m2 – Aucun test n'isole l'existence du programme par vitrine
- **Où :** `backend/apps/loyalty/dashboard_selectors.py:79`.
- **Observé :** remplacer `filter(shop_id=shop_id)` par `filter()` laisse les 55 tests verts : une vitrine sans programme afficherait 0 au lieu de `null` dès qu'une autre en a un. Le code actuel est juste.
- **Attendu :** un test avec deux vitrines, dont une seule a un programme.

### [MINEUR] m3 – `days` invalide est jugé avant l'accès
- **Où :** `backend/apps/loyalty/api/dashboard_views.py:124-126`.
- **Observé :** un tiers reçoit 400 sur `?days=abc` pour une vitrine suspendue ou inconnue, là où `stats/` répond 404. Aucune fuite : la réponse est la même que la vitrine existe ou non. Le handoff annonce pourtant un accès identique à `stats/`.
- **Attendu :** contrôler l'accès puis le paramètre, comme `ShopStatsView`.

### [MINEUR] m4 – `loyal_customers` vaut 0 pour une période antérieure au programme
- **Où :** `backend/apps/loyalty/dashboard_selectors.py:45-70`, 88.
- **Observé :** passages à J-45, J-40 et J-2, programme créé aujourd'hui : `period` 0 et `previous` 0 (transactions 1 et 2). Même effet pour les nouveaux clients pendant un arrêt du programme.
- **Attendu :** à trancher avec la définition de « client fidèle » ; au minimum, que l'interface ne présente pas la montée depuis 0 comme une progression.

### [MINEUR] m5 – La requête des clients fidèles parcourt toutes les cartes de la plateforme
- **Où :** `backend/apps/loyalty/dashboard_selectors.py:55-69`.
- **Observé :** `EXPLAIN` : `Parallel Seq Scan on loyalty_card` (filtre `shop_id`) et parcours complet de `accounts_user`, y compris pour une petite vitrine. Son coût croît avec la plateforme. Le « moins de 40 ms » du handoff pour 2 250 passages n'est pas retrouvé (47 à 70 ms au total, machine chargée).
- **Attendu :** sans conséquence au volume du pilote ; à remesurer quand les cartes se comptent en centaines de milliers (index `loyalty_card(shop_id)` : gain vu sur la grosse vitrine, de 200 à 140 ms, pas sur les petites).

### [MINEUR] m6 – Deux comportements annoncés sans test
- **Où :** `backend/apps/loyalty/tests/test_dashboard.py:212`.
- **Observé :** rien ne vérifie que `days=` vaut 30, ni que la route est soumise à la limite de débit (`throttle_classes = []` laisse la suite verte).
- **Attendu :** un cas pour chacun.

### [MINEUR] m7 – Le passé peut changer plus tôt que ne le dit le handoff
- **Où :** `backend/apps/core/parameters.py:61`, `backend/apps/loyalty/reward_services.py:130`.
- **Observé (lecture du code) :** la clôture d'une carte sans compte suit un paramètre réglable dès 90 jours, et non « 12 mois ». À 90 jours, la période précédente d'un tableau à 90 jours peut perdre des clients fidèles.
- **Attendu :** le dire dans le handoff et à l'écran si la durée est abaissée.

## 5. Tâches de suivi proposées
- Aligner l'arrondi (m1) et ajouter les tests manquants (m2, m6) ; ordre des contrôles (m3).
- Valider avec le porteur du produit la définition de « client fidèle », le seuil de 2 et l'affichage avant programme (m4).
- Frontend : « aucun avis » pour `review_average: null`, pas de pourcentage quand `previous` vaut 0.
