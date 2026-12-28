# Rapport QA BE-045 – backend

**Date :** 2026-12-28
**Commit examiné :** 28aef91 (branche feat/BE-045-commandes-paiement, base main)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Machine d'états, tarifs | 1c1dc9b | a8df099 | oui |
| Création idempotente, montant serveur | 7c7df12 | cf4bd38 | oui |
| Adaptateurs, expiration, anomalies, événement | eb0ede9 | bb74cd0 | oui |
| Liste, détail, reçu, suppression de compte | 95e8c44 | 7ddbb2a | oui |
| Rejeu d'une commande périmée | 035354f | afef362 | oui |
| Refactor (format, typage, `mark_pending`) | - | 54f6430 | tests : format et typage seulement |

Preuve d'échec initiale présente et cohérente : oui (résumée ; les symboles et routes manquants
correspondent au contenu des commits de test). La correction de `helpers.boost_request` dans cf4bd38
est déclarée et ne change aucune assertion.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 045 --cov` | 4683 passés, 2 ignorés, 1 échec par délai dépassé (`test_metrics_multiprocess`, hors module), rejoué seul : 35/35. Total 99 %, `payments/services.py` 97 %, `models.py` 97 % |
| Lint / format | `scripts/ci_checks.sh lint` | OK |
| Typage | `scripts/ci_checks.sh typecheck` | OK, 409 fichiers |
| Sécurité | `scripts/ci_checks.sh bandit` | OK. `pip-audit` absent du conteneur ; aucune dépendance modifiée |
| Migrations | `ci_checks.sh migrations`, puis `migrate payments zero` et retour sur base jetable | aucun changement manquant ; annulation et réapplication OK ; contraintes présentes en base |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique, ajouts seulement. schemathesis non lancé (API non démarrée) |
| Essais temporaires (threads, `transaction=True`, entrées hostiles) | `qa_scratch/` (supprimé) | voir ci-dessous |

Essais de concurrence, code non modifié : 8 créations simultanées avec la même clé donnent une seule
commande (un 201, sept 200) ; deux demandes différentes avec la même clé donnent une commande et des 409 ;
10 tours de confirmations, expiration et échec en concurrence : commande payée, un seul
`payment.order_paid`, aucun paiement perdu. Si la publication de l'événement échoue, la commande reste
inchangée. Entrées hostiles de l'API : 400 ou 404, aucun 500.

Mutations manuelles (copie `/tmp`, une à la fois) : 21 mutations, 19 détectées par les tests du module (dont une par blocage, voir m4),
2 survivantes (M1).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Même clé, même commande ; autre demande refusée ; autre compte indépendant | `test_order_create_api.py`, `test_order_states.py` (contrainte) | oui (séquentiel, voir M1) |
| Transitions autorisées et interdites | `test_order_states.py` (64 couples) | oui, diagramme 4.3 absent (à valider) |
| Montant fixé côté serveur, figé | `test_order_create_api.py`, `test_tariffs.py` | oui |
| Expiration après 15 min | `test_order_lifecycle.py`, `test_order_read_api.py` | oui |
| Reçus, accès réservé à l'acheteur | `test_order_read_api.py` | oui |

## 4. Problèmes

### [MAJEUR] M1 – Aucun test ne protège les deux verrous anti-concurrence
- **Où :** `backend/apps/payments/services.py`, `create_order` (verrou du compte) et `_lock`
- **Observé :** retirer `select_for_update()` de l'un ou de l'autre laisse les 146 tests du module verts.
- **Attendu :** des tests à threads (`transaction=True`) sur la création avec la même clé et sur les
  confirmations concurrentes (un seul événement). Module argent.
- **Reproduire :** remplacer `User.objects.select_for_update().filter` par `User.objects.filter`, puis
  `pytest apps/payments` (vert). Les essais temporaires à threads détectent les deux mutations.

### [MAJEUR] M2 – `provider_reference` sert à la fois d'identifiant d'initiation et de transaction
- **Où :** `backend/apps/payments/services.py`, `mark_pending` et `_confirm` / `_paid_anomaly`
- **Observé :** (a) `mark_pending(id)` puis `mark_pending(id, provider_reference="INIT1")` lève
  `invalid_transition` (`pending -> pending`) : la référence est perdue. (b) `mark_pending(..., "INIT1")`,
  `mark_paid(..., "TXN1")` remplace `INIT1` par `TXN1` ; une confirmation ultérieure portant `INIT1`
  enregistre une anomalie `second_payment` pour un seul débit (risque de remboursement à tort).
- **Attendu :** enregistrer une référence arrivant après la mise en attente ; conserver la référence
  d'initiation (colonne distincte) pour l'interrogation et le rapprochement.
- **Reproduire :** les appels ci-dessus sur une commande neuve. Aucun appelant aujourd'hui : à trancher au
  début de BE-046, avant tout adaptateur.

### [MINEUR] m1 – Même référence confirmée en même temps sur deux commandes
`services.py`, `mark_paid` : la seconde lève `IntegrityError` (500) sans anomalie ; elle n'est
enregistrée qu'à la nouvelle livraison. Attraper l'erreur de contrainte.

### [MINEUR] m2 – Confirmation inexploitable sans trace
`mark_paid` avec une référence hors `[A-Za-z0-9._:-]{1,100}` (ex. `MP1234/A`, `ValueError`) ou un montant
de 2^63 (`DataError`) n'enregistre ni anomalie ni log, alors que l'argent peut être débité. L'adaptateur
(BE-046/047) doit journaliser et conserver ces cas.

### [MINEUR] m3 – Branches non testées
`services.py` lignes 54-56 (Redis indisponible, la création passe : décision 5 du handoff) et 181
(référence déjà prise dans `mark_pending`).

### [MINEUR] m4 – Test de ligne verrouillée qui se bloque au lieu d'échouer
`test_order_lifecycle.py::test_expiry_skips_an_order_locked_by_another_writer` : sans `skip_locked`, la
suite se fige. Poser un `lock_timeout`.

### [MINEUR] m5 – Invariants non garantis en base
Aucune contrainte sur les valeurs de `status`, ni « état payé implique `paid_at` et `receipt_number` ».

## 5. Tâches de suivi proposées
- BE-045-a : tests de concurrence (M1), m3, m4.
- À intégrer à BE-046 : M2, m1, m2.
- Hors module : `apps/core/tests/test_metrics_multiprocess.py` dépasse ses 60 s quand la machine est
  chargée (deux tests différents vus en échec, 35/35 seuls).
