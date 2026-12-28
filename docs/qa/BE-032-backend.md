# Rapport QA BE-032 – backend

**Date :** 2026-12-28
**Commit examiné :** f026143 (branche feat/BE-032-transaction-qr, base main)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Scan, refus, unicité par jour, événement, états, listes | 42e0ff8 | 51e2277 | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur 42e0ff8 : `61 failed`, comme annoncé.
Le commit `feat` retouche deux fichiers de tests (factory, forme d'un `with`) sans affaiblir d'assertion.
Ni `skip` ni `xfail`.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 032 --cov` | 4599 passed, 2 skipped ; total 99 % ; `apps/trust` : seul `__str__` non couvert |
| Lint / format | `ci_checks.sh lint` | OK |
| Typage | `ci_checks.sh typecheck` | OK |
| Sécurité (bandit, audits) | `ci_checks.sh bandit`, `audit` | OK ; aucune vulnérabilité connue (1 exception déjà documentée) ; dépendances inchangées |
| Migrations | `ci_checks.sh migrations` | OK ; `trust/0001` crée une seule table, réversible |
| Contrat OpenAPI / schemathesis | `spectacular --validate --fail-on-warn` puis `diff` | schéma identique, changement additif ; schemathesis non lancé (API non démarrée) |
| Mutations | 17 mutations manuelles sur une copie dans `/tmp` du conteneur | 15 tuées, 2 survivantes (voir 4) ; mutmut non lancé |
| Bundle / Lighthouse, Playwright | – | sans objet |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Scan valide -> transaction confirmée | `test_valid_scan_creates_a_confirmed_transaction` | oui |
| Second scan le même jour -> refusé | `test_second_scan_of_the_day_is_refused`, `test_simultaneous_scans_create_a_single_transaction`, `test_database_refuses_a_second_row_for_the_same_day` | oui |
| Pas de confirmation de sa propre boutique | `test_owner_cannot_confirm_their_own_shop` | oui |
| Événement en outbox, même transaction | `test_confirmation_publishes_an_event_with_identifiers_only`, `test_transaction_is_rolled_back_when_the_event_cannot_be_written` | oui |

### Vérifications exploratoires (tests temporaires, supprimés)
- Concurrence (threads, `transaction=True`) : 8 scans d'un client et 6 d'autres clients sur la même
  vitrine donnent 7 créations, 7 refus 409, 7 événements ; 10 scans croisés entre deux propriétaires
  sans interblocage ; 15 courses scan / suppression de compte sans anomalie.
- Entrées hostiles : NUL, substitut Unicode, liste, objet, nombres, booléen, null, corps non objet,
  JSON cassé, URL étrangère ou de 100 000 caractères, chiffres non ASCII : 400, sans ligne créée.
  Exception : JSON très imbriqué (voir 4).
- Jeton : absent des réponses et des logs (niveau DEBUG) sur tous ces cas, ainsi que sur une 500
  provoquée dans l'outbox (la transaction est alors annulée).
- Accès croisé : `?client_id=` ignoré, vitrine d'autrui 403, curseurs et `limit` aberrants sans 500,
  identifiant de vitrine démesuré 404.
- Vitrine dont le propriétaire est supprimé : ancien QR refusé, historique du client lisible.
- Aucune donnée personnelle dans la table, l'événement ni la liste du propriétaire.

## 4. Problèmes
### [MAJEUR] Le verrou du compte client n'est couvert par aucun test
- **Où :** `backend/apps/trust/services.py`, `_lock_live_account`
- **Observé :** en retirant `select_for_update()`, les 61 tests passent. Un test déterministe
  (suppression de compte ouverte, scan pendant ce temps) donne alors `created` au lieu de
  `AccountUnavailableError`. Le code livré se comporte correctement.
- **Attendu :** un test `transaction=True` qui échoue sans le verrou.
- **Reproduire :** dans un thread, `anonymize_account` sous `transaction.atomic()` maintenue 1 s ;
  dans un second, `confirm_by_qr` pour le même compte ; attendre `AccountUnavailableError`.
- L'autre survivante (retrait du filtre `anonymized_at__isnull`) est redondante avec `is_active` :
  pas de suite à donner.

### [MINEUR] JSON très imbriqué : 500 au lieu de 400
- **Où :** analyseur JSON de DRF, commun à toute l'API (antérieur à BE-032).
- **Observé :** `POST /api/v1/transactions/` authentifié avec `"[" * 100000 + "]" * 100000` :
  `RecursionError`, réponse 500 `server_error`. Aucune fuite ni écriture.
- **Attendu :** 400 `parse_error`.

### [MINEUR] 404 de curseur illisible non documenté sur « Mes transactions »
- **Où :** `backend/apps/trust/api/schema.py`, `mine`
- **Observé :** le schéma annonce 200, 401, 429 ; la pagination commune rend 404 `not_found` pour un
  curseur illisible.
- **Attendu :** 404 documenté.

### [MINEUR] QR lu sans verrou
- **Où :** `backend/apps/trust/services.py`, `confirm_by_qr` (`verify_qr_token` hors transaction)
- **Observé :** par lecture du code, un scan simultané à une rotation, une suspension ou la
  suppression du compte du propriétaire peut encore être enregistré (signalé dans le handoff, §9).
- **Attendu :** vérification sous verrou de la vitrine, ou risque accepté explicitement.

## 5. Tâches de suivi proposées
- Test déterministe scan / suppression de compte (MAJEUR).
- `core` : JSON trop imbriqué rendu en 400.
- BE-033 : transaction `pending` ou `expired` qui occupe le jour (limite connue).
- Produit : absence de preuve de présence (handoff §9) à peser avant BE-034 et BE-041.
