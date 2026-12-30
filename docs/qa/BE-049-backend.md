# Rapport QA BE-049 – backend

**Date :** 2026-12-30
**Commit examiné :** 5db85da (diff `ce318f4..HEAD`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 8

Revue de sécurité comprise. Aucun relevé réel ni opérateur réel n'a été vu : tout est vérifié contre des
réponses simulées et un format CSV choisi par l'équipe (le handoff le dit). Les quatre MAJEUR sont à traiter
avant la mise en production des paiements.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Interrogation, rapprochement, limite des refus | cf7a30d | c5a1fd4 | oui |
| Références numériques acceptées dans un relevé | aucun | 5db85da (« refactor ») | non (m4) |

Rouge rejoué sur une copie de cf7a30d : `test_status_checks.py` et `test_reconciliation.py` en erreur
d'import à la collecte ; `test_webhook_refusals.py` : 3 échecs (dont un `AttributeError`), les autres verts.
Cohérent avec le handoff, qui n'en donne qu'un résumé. Seul changement de test dans le `feat` : niveau de
log attendu dans `test_webhook.py`, justifié.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture (paiements seuls) | `pytest apps/payments --cov=apps/payments` | 472 verts ; 98 % ; `status_checks.py` 96 %, `reconciliation.py` 99 %, `admin.py` 82 % |
| Lint / format | `ruff check .`, `ruff format --check .` | propre |
| Typage | `mypy .` | 548 fichiers, aucune erreur |
| Sécurité | `bandit -r . -q -x "*/tests/*"` | avertissements `nosec` préexistants, aucun constat |
| Migrations | `makemigrations --check` ; `sqlmigrate` ; 0005 appliquée, retirée, réappliquée | aucune dérive ; colonne nulle, 1 index partiel, 2 tables |
| Contrat OpenAPI | schéma régénéré comparé à `openapi/schema.yml` | identique |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Commande sans notification mise à jour | `test_a_payment_without_notification_is_found_once`, `test_mtn_momo_is_checked_too` | oui (retard possible : M1) |
| Écarts listés | `test_each_kind_of_gap_is_listed`, `test_the_command_imports_and_prints_the_gaps` | oui (réserve : M2) |
| Pas de double activation | `test_two_workers_ask_once`, `test_a_payment_without_notification_is_found_once` | oui |

Vérifié en plus, par tests exploratoires sur une copie :
- interrogation et traitement de la notification en même temps (15 commandes) : 15 événements, 0 anomalie ;
- aucune transaction ouverte pendant l'appel à l'opérateur ;
- opérateur retiré puis remis : la commande est interrogée et payée ;
- index `paymentorder_check_idx` utilisé (30 000 commandes, 335 interrogeables : 0,6 ms ; tri en mémoire) ;
- relevé de 100 000 lignes : import 3,3 s ; guillemet non fermé, champ de 200 000 caractères, octet nul,
  saut de ligne et formule dans une référence : refusés, le message ne cite que la ligne ;
- sortie : la référence est limitée à `[A-Za-z0-9._:-]`, pas d'injection de ligne ni de formule ;
- admin des anomalies : liste et fiche 200, ajout et suppression 403 ;
- référence MTN masquée dans le journal `django.request` d'un 429.

## 4. Problèmes

### [MAJEUR] M1 – Une commande en échec permanent passe pour une panne de l'opérateur
- **Où :** `backend/apps/payments/status_checks.py:88` (`_ask`), `:105-108` (compteur).
- **Observé :** tout `PaymentUnconfirmedError` compte comme « opérateur indisponible », y compris un 404 ou
  une réponse refusée propres à une commande. Cas réel : MTN, référence enregistrée avant l'appel, demande
  jamais reçue (résultat inconnu après une coupure) : 404 à chaque question, environ 63 fois sur 7 jours.
  Trois à la suite coupent l'opérateur pour le passage, avec une alerte `ERROR`
  `payment_operator_unavailable` fausse. Le passage tombe de 30 s de travail à 3 commandes par minute.
- **Mesuré :** 30 commandes en 404 : une commande saine, payée chez l'opérateur, n'est vue qu'à la minute 10 ;
  120 commandes : à la minute 40. 12 commandes : 5 fausses alertes en 5 passages.
- **Attendu :** distinguer la panne (réseau, 5xx, jeton refusé) d'une réponse propre à la commande (404,
  `order_id` différent) ; seule la première arrête l'opérateur.
- **Reproduire :** créer N commandes MTN en attente dont le GET de statut répond 404, puis une saine, et
  appeler `tasks.check_pending_payments` de minute en minute.

### [MAJEUR] M2 – Un statut de relevé non reconnu est ignoré sans rien dire
- **Où :** `backend/apps/payments/reconciliation.py:47-49`.
- **Observé :** toute ligne dont `status` n'est pas `SUCCESS`, `SUCCESSFUL` ou `PAID` est sautée sans
  compte ni message. Avec `Réussi`, `TS`, `COMPLETED`, `SUCCESSFULL` ou vide, un débit inconnu chez nous
  donne « 0 écart(s). ». Le jour est marqué importé, donc le rapport de 9 h ne signale rien. Le handoff ne
  liste pas les valeurs acceptées.
- **Attendu :** refuser un statut inconnu (liste des statuts « non débités » connus), ou au minimum afficher
  et journaliser le nombre de lignes retenues et ignorées. À fixer avec le vrai format des relevés.
- **Reproduire :** `reference,amount,status\nT-X,1000,Réussi` puis
  `manage.py reconcile_payments r.csv --operator orange_money --day 2027-01-04`.

### [MAJEUR] M3 – La limite des « fausses » notifications compte aussi des notifications authentiques
- **Où :** `backend/apps/payments/services.py:470-483`.
- **Observé :** tout `DomainError` sauf `PaymentUnconfirmedError` et `RateLimitedError` est compté : montant
  ou devise faux, second débit, référence réutilisée (tous avec jeton valide), et aussi
  `operator_unavailable`. La clé est par adresse, commune aux deux opérateurs.
  - 30 renvois d'une même notification authentique au montant faux (400) : la notification valide d'une
    autre commande reçoit 429.
  - 30 rappels sur un opérateur non configuré : la notification de l'autre opérateur reçoit 429.
  - Adresse partagée : après 30 faux envois, la notification d'un second débit sur une commande payée reçoit
    429 et aucune anomalie n'est créée.
- **Portée :** une commande en attente est reprise par l'interrogation. Un second débit sur une commande
  payée n'est pas interrogé : sans renvoi de l'opérateur, seul le relevé le montre. `TRUSTED_PROXY_COUNT`
  est obligatoire en production ; mal réglé (0 derrière un mandataire), n'importe qui coupe toutes les
  notifications.
- **Attendu :** ne compter que les refus d'une source non authentifiée (jeton faux, corps illisible ou trop
  gros, source interdite) ; clé par opérateur.

### [MAJEUR] M4 – Règles non protégées par les tests
- **Où :** `apps/payments/tests/test_status_checks.py`, `test_reconciliation.py`.
- **Observé :** 21 mutations rejouées, 9 détectées, 12 survivantes. Les principales :
  - `reconciliation.py` : ré-import qui efface le même jour des **deux** opérateurs ; relevés de tous les
    opérateurs pris en compte ; commande remboursée non reconnue ; borne de minuit `<` en `<=` ; import non
    atomique ;
  - `status_checks.py` : abandon qui efface aussi le jeton de commandes en attente ; compteur d'échecs jamais
    remis à zéro ; exception imprévue qui arrête le passage ;
  - `services.py` : les 429 comptés comme refus ;
  - `admin.py` : anomalies modifiables ; `base.py` : `expires` retiré de beat.
  - `skip_locked` retiré survit aussi (comportement proche, non retenu comme défaut).
- **Attendu :** un test par règle, au moins pour les cinq premières du rapprochement et de l'abandon.

### [MINEUR] m1 – Anomalie permanente : environ 63 alertes par commande
`status_checks.py`, `_ask` / `services.py`, `mark_paid`. La ligne `PaymentAnomaly` reste unique, mais chaque
question (63 sur 7 jours) refait un `ERROR` `payment_anomaly` et incrémente
`boutik_payment_anomaly_total` : une commande fausse ressemble à 63 incidents. Ne plus interroger, ou ne
plus alerter, quand l'anomalie est déjà enregistrée.

### [MINEUR] m2 – Le rapport de 9 h ne voit que la veille, une seule fois
`tasks.py`, `report_yesterday`. Un relevé importé après 9 h n'est jamais rapporté par la tâche (la commande
d'import affiche bien les écarts à ce moment-là), et un écart des jours précédents n'est jamais redit.

### [MINEUR] m3 – La borne de 20 anomalies peut perdre un vrai second débit
`services.py`, `record_anomaly`. Après 20 anomalies, `mark_paid` avec une autre transaction lève l'erreur et
alerte, mais n'enregistre ni référence ni montant (vérifié : 0 ligne `second_payment`). Il faut un porteur du
jeton ou de la référence pour atteindre la borne. Borner par nature, ou exempter `second_payment`.

### [MINEUR] m4 – Numéro accepté comme référence ; changement de règle sans test
`reconciliation.py:50-52`, commit 5db85da. `224664900111` en colonne `reference` est enregistré en clair et
affiché. Le retrait du filtre se comprend (les références opérateur peuvent être numériques), mais il change
un comportement dans un commit « refactor », sans test avant ni après, et le filtre retiré n'en avait pas
non plus. Ajouter un test qui fixe la règle voulue.

### [MINEUR] m5 – Rouge initial partiel
Deux fichiers sur trois échouent à l'import : les comportements n'ont pas été vus échouer un par un. La
sortie brute n'est pas dans le handoff.

### [MINEUR] m6 – Deux imports simultanés du même jour : erreur brute
`reconciliation.py:66-68`. 5 essais sur 5 : `IntegrityError` non traité (trace dans la console). La base reste
cohérente.

### [MINEUR] m7 – Abandon sans dernière question
`status_checks.py`, `_give_up`. Le jeton est effacé à 7 jours même si la commande n'a jamais été interrogée
(opérateur retiré pendant plus de 7 jours, `beat` arrêté, retard dû à M1). La remise en service ne permet plus
de la retrouver.

### [MINEUR] m8 – Imprécisions du handoff
- « 429 sans lecture, requête ni log » : `django.request` (WARNING) et le journal d'accès écrivent une ligne.
- « Un paiement confirmé après 7 jours n'est vu que par le relevé » : une notification authentique « payé »
  crée aussi une anomalie `unusable_confirmation` (lecture du code).
- Valeurs de `status` acceptées absentes (M2).

## 5. Tâches de suivi proposées
- BE-049-a (avant production) : M1, M2, M3, M4.
- BE-049-b : m1, m2, m3, m4, m6, m7 ; corriger le handoff (m8).

## 6. Non vérifié
- Format réel des relevés Orange Money et MTN MoMo ; correspondance entre `txnid` /
  `financialTransactionId` et la référence du relevé ; protocoles des opérateurs (dont le code renvoyé par MTN
  pour une référence inconnue).
- Suite complète du dépôt (à la charge du demandeur), `pip-audit` (aucune dépendance modifiée),
  `schemathesis`, `mutmut` (mutations faites à la main).
- `beat` et worker réels, file en retard, limite de durée des tâches ; métriques lues par `/metrics`.
- Contournement de la limite des refus par rafale simultanée (lecture puis comptage non atomiques : par
  lecture du code, une rafale peut passer avant le premier comptage).
- Présence d'une limite de débit ou d'un masquage sur le mandataire frontal.
