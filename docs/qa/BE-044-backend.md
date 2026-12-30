# Rapport QA BE-044 – backend

**Date :** 2026-12-30
**Commit examiné :** eb02c6b (diff `f7119a7..eb02c6b`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 6

Revue avec volet sécurité (données personnelles de clients). Essais et mutations menés sur une copie, hors du worktree : `/private/tmp/claude-501/s/530346074933/scratchpad/qa044.xyFg/` (`w/backend/apps/loyalty/tests/test_qa_*.py`, `mut.py`). Ce dossier est temporaire.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Fichier clients (accès, masquage, filtres, pagination) | b1f4bc5 | c5b682c | oui |
| Correctif « tri stable » | eb02c6b (test et code ensemble) | eb02c6b | voir m6 |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur b1f4bc5 : 15 échecs sur 15.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/loyalty --cov=apps.loyalty` | 157 réussis ; 98,29 % ; `customer_selectors.py` et `customer_views.py` à 100 % |
| Lint / format | `ruff check .`, `ruff format --check .` | sans erreur |
| Typage | `mypy .` | sans erreur (531 fichiers) |
| Sécurité | `bandit -r apps/loyalty -x apps/loyalty/tests -q` | sans constat ; `pip-audit` non lancé |
| Migrations | `makemigrations --check --dry-run` | aucune |
| Contrat OpenAPI | `spectacular --validate` puis `diff` | identique ; `schema.d.ts` régénéré (openapi-typescript 7.13.0) identique |
| Schemathesis | — | non lancé |
| Bundle / Lighthouse / Playwright | — | sans objet (aucun écran) |

## 3. Couverture des critères d'acceptation
| Critère | Test (`loyalty/tests/test_customers.py`) | OK |
|---------|--------------------|----|
| Le pro ne voit que ses clients | `test_the_owner_sees_only_their_own_customers`, `test_nobody_else_can_read_the_customers` | oui |
| Numéros partiellement masqués | `test_a_customer_is_described_without_the_full_number`, `test_a_number_cannot_be_guessed_through_the_search` | oui, réserve M1 |
| Filtres et pagination | `test_customers_are_sorted_by_last_visit_and_paginated`, `test_filters_by_reward_and_by_name`, `test_an_expired_reward_no_longer_counts` | oui, réserves M3 et m6 |
| Export Pro | reporté à la V1 | sans objet |

### Droits et fuites vérifiés
- Autre commerçant, client, modérateur : 403 sur une vitrine active, 404 sur une vitrine suspendue ou fermée. Non connecté : 401.
- Propriétaire d'une vitrine suspendue ou fermée : 200 (à confirmer comme choix produit).
- Propriétaire désactivé, avec un vrai jeton JWT : 200 avant, 401 après.
- Comptes supprimés absents ; clients sans compte : nom vide, `phone` nul. Ni empreinte ni identifiant de compte dans la réponse (`id` est celui de la carte).
- Journaux (accès, `django.request`, succès, 400, 404) : ni nom cherché, ni numéro, ni empreinte.
- `q` : `%`, `_`, `\` pris au pied de la lettre ; caractère nul et plus de 100 caractères refusés (400). Aucune recherche sur le numéro du compte (voir toutefois M1).
- `has_reward` et `not_seen_days` ne portent que sur des données déjà affichées.
- Filtres absents : ignorés. `q=` vide : ignoré. `has_reward=` et `not_seen_days=` vides : 400, conforme au typage du contrat.
- Curseurs forgés (positions illisibles, hors bornes, décalages négatifs ou énormes) : 200 ou 404, jamais 500, jamais hors de la vitrine.
- Une récompense expirée ne compte plus.

## 4. Problèmes

### [MAJEUR] M1 – Le nom montre un numéro complet saisi dans le profil, et la recherche le retrouve
- **Où :** `backend/apps/loyalty/api/customer_views.py:38-39` ; `backend/apps/loyalty/customer_selectors.py:47` ; origine : `accounts/api/serializers.py:176` (aucun filtrage de `full_name`).
- **Observé :** `PATCH /api/v1/me/` avec `full_name="Mariama +224 664 90 01 11"` est accepté. Le fichier clients renvoie `name` avec le numéro entier à côté de `phone="+224 ******11"`, et `?q=664 90` retrouve la carte.
- **Attendu :** le numéro reste masqué partout où un tiers le lit, comme pour les textes publiés (`mask_phone_numbers` sur la récompense).
- **Gravité :** MAJEUR et non bloquant : seul le titulaire peut y mettre son numéro, le champ `phone` est bien masqué. C'est la première fois que `full_name` est montré à un tiers.
- **Correction proposée :** masquer `name` à la sortie (`mask_free_text`) et empêcher `q` de porter sur des chiffres, sinon la recherche permet encore de les deviner.
- **Reproduire :** `test_qa_explore.py::test_name_with_number`.

### [MAJEUR] M2 – Un client dont tous les passages sont annulés reste dans le fichier, nom et numéro masqué compris
- **Où :** `backend/apps/loyalty/customer_selectors.py:39-44`.
- **Observé :** un passage unique puis son annulation (contestation acceptée, par exemple « je ne suis jamais venu ») : la ligne reste avec `name`, `phone`, `balance=0`, `last_visit_at=null`. Elle est triée et filtrée (`not_seen_days`) d'après la date d'ouverture de la carte.
- **Attendu :** le fichier liste des clients fidélisés ; une carte sans passage valide, sans solde ni récompense, ne devrait plus exposer la personne. Aucun test ne fixe ce cas, le handoff ne le dit pas.
- **Correction proposée :** exclure ces cartes, ou faire confirmer par le produit qu'elles restent, et le tester.
- **Reproduire :** `test_qa_explore.py::test_only_visit_cancelled`.

### [MAJEUR] M3 – Aucun test ne vérifie qu'une récompense utilisée ou annulée n'est plus « à remettre »
- **Où :** `backend/apps/loyalty/customer_selectors.py:36`.
- **Observé :** en retirant `status=Reward.Status.UNLOCKED`, les 15 tests restent verts. Le code actuel est correct.
- **Attendu :** un test qui utilise la récompense (BE-042) puis vérifie `has_reward=false` et le filtre.
- **Reproduire :** `python3 -I mut.py`, mutation « recompense utilisee comptee ».

### [MINEUR] m1 – Page précédente fausse quand plusieurs passages ont exactement le même instant
- **Où :** `backend/apps/loyalty/api/customer_views.py:59-60`.
- **Observé :** 9 clients au même `seen_at`, `limit=4` : en avant, les 9 ; en arrière, `c3`, `c2`, `c1` disparaissent. Comportement de `CursorPagination` de DRF, qui ne positionne que sur le premier champ de tri. En avant, et avec des instants distincts dans les deux sens, tout est juste.
- **Portée :** les instants sont à la microseconde, l'égalité est très improbable.
- **Reproduire :** `test_qa_explore.py::test_back_and_forth`.

### [MINEUR] m2 – Un passage survenu entre deux pages peut faire sauter un client
- **Observé :** le client de la page 2 qui revient avant son chargement passe en tête et n'apparaît sur aucune page parcourue ; une annulation peut à l'inverse le montrer deux fois.
- **Attendu :** limite du tri sur valeur mouvante, à connaître côté interface (recharger depuis le début).

### [MINEUR] m3 – La recherche tient compte des accents
- **Où :** `customer_selectors.py:47`.
- **Observé :** `q=aissatou` ne trouve pas « Aïssatou Barry » ; une saisie en forme décomposée (NFD) non plus.

### [MINEUR] m4 – Le nom cherché passe dans l'URL (`?q=`)
- **Observé :** les journaux applicatifs ne le contiennent pas ; un proxy en amont, non présent dans le dépôt, le journaliserait avec l'URL.
- **Suivi :** exclure la chaîne de requête des journaux du proxy à la mise en production.

### [MINEUR] m5 – Coût proportionnel au nombre de cartes et de passages
- **Observé :** 4 000 cartes et 40 000 passages : 2 requêtes, environ 96 ms de SQL (page 1), 81 ms (`not_seen_days=30`), environ 185 ms (page 2). La sous-requête du dernier passage est évaluée pour chaque carte avant le tri, et plusieurs fois par ligne quand on filtre sur `seen_at` (curseur). La mesure HTTP de la première requête (309 ms) inclut le démarrage à froid.
- **Attendu :** acceptable au MVP. Au-delà, dater le dernier passage sur la carte et l'indexer.

### [MINEUR] m6 – Tests du tri incomplets et commit « tri stable » mal nommé
- **Observé :** retirer `-id` du tri, ou le repli `Coalesce(..., created_at)`, laisse les 15 tests verts. eb02c6b ne change pas le tri (le même `("-seen_at", "-id")` passe d'un attribut à `get_ordering`, apparemment pour le typage) ; son test n'a pas pu échouer avant.

## 5. Tâches de suivi proposées
- BE-044-a : M1 (masquage du nom, recherche sans chiffres) et M3 (test récompense utilisée).
- Décision produit puis correctif : M2 ; accès au fichier par une vitrine suspendue ou fermée ; présence des comptes désactivés (`is_active=False`, non supprimés), aujourd'hui listés.
- FE : dire au client que son nom est montré aux commerçants chez qui il a une carte.
- Plus tard : m1, m3, m5.

## 6. Non vérifié
- Suite complète (lancée à part par le demandeur), `pip-audit` (réseau), schemathesis. Lint, typage et tests du frontend non lancés (seul le fichier généré change).
- Volumes au-delà de 4 000 cartes, charge concurrente, journaux d'un proxy ou d'un serveur réel.
- `docs/specs/` absent : conformité jugée sur la fiche BE-044, le handoff et le code.
