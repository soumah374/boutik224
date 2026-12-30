# Rapport QA BE-049 – backend

**Date :** 2026-12-30
**Commit examiné :** 02f3a32 (contre-revue, diff `5db85da..HEAD`) ; première revue sur 5db85da
**VERDICT FINAL : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 7

La contre-revue est en section 7. Les sections 1 à 6 décrivent la première revue (0 BLOQUANT, 4 MAJEUR,
8 MINEUR).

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

## 7. Contre-revue (02f3a32, 2026-12-30)

### TDD et vérifications
`c576f5b` (tests seuls) précède `02f3a32`. Rouge rejoué sur `c576f5b` : 13 échecs sur 65, comme au handoff.
Le `fix` modifie un test existant (`test_an_old_order_is_given_up…` pose `next_check_at`), conforme à la
nouvelle règle « au moins une question avant l'abandon ».

| Vérification | Résultat |
|--------------|----------|
| `pytest apps/payments --cov` | 503 verts, 98 % |
| `ruff check`, `ruff format --check`, `mypy .`, `bandit` (paiements) | propres |
| `makemigrations --check`, schéma régénéré | aucune dérive, identique |

### Correction de la mesure de M1
En première revue, mon faux opérateur ne répondait pas aux commandes « en 404 » : il levait une erreur de
connexion. Rejoué avec de vrais 404 sur 5db85da : mêmes chiffres (minute 10 pour 30 commandes, minute 40 pour
120, fausses alertes), le constat tient. Sur 02f3a32 : commande saine payée à la minute 0 (12, 30 et 120
commandes en 404), aucune alerte.

### Suites des points relevés
| Point | Vérification | État |
|-------|--------------|------|
| M1 panne / commande refusée | les deux adaptateurs, 20 réponses à l'étape jeton et à l'étape statut : jeton toujours « panne » ; statut 400, 404, 422 et 200 JSON sans la commande « commande » ; 401, 403, 408, 409, 429, 5xx, HTML, délais « panne » | soldé, voir n1 et n2 |
| M2 statut de relevé | statut inconnu ou vide refusé avec le numéro de ligne ; les six statuts non payés sont écartés ; colonne nommée autrement : toutes les lignes comptées, donc débit visible | soldé |
| M3 limite des refus | seuls les refus sans authentification comptent, par opérateur et adresse ; réponses des notifications inchangées (`test_webhook.py` non modifié et vert) | soldé ; l'adresse partagée reste (handoff §3) : après 31 faux envois, un second débit reçoit 429 |
| M4 tests | 33 mutations rejouées, 29 détectées ; survivantes : `skip_locked`, 422 retiré, jeton refusé classé « commande » (Orange et MTN) | soldé, voir n2 |
| m1 alertes répétées | une question par jour ; montant faux puis correct : payée à +25 h, un seul événement | soldé, voir n4 |
| m2 rapport de 9 h | inchangé, documenté | gardé (MINEUR) |
| m3 borne d'anomalies | 20 par nature ; un second débit reste enregistré | soldé |
| m4 référence numérique | règle fixée par un test et documentée | gardé (MINEUR) |
| m5 rouge partiel | historique ; le rouge des corrections est complet | clos |
| m6 imports simultanés | 5 essais : `StatementError` « déjà en cours d'import » | soldé |
| m7 abandon sans question | commande de 30 jours jamais demandée : une question, puis abandon | soldé, voir n3 |
| m8 handoff | 429 et statuts corrigés | partiel (MINEUR) : §3 dit encore « vu que par le relevé » ; `django.request` écrit aussi un WARNING sur un 429 |

Aucun débit masqué trouvé dans le relevé. Limite à garder en tête avec le vrai format : une ligne `PENDING` ou
`INITIATED` est écartée ; si l'opérateur la débite ensuite, il faut réimporter le jour.

### Restent ouverts (7 MINEUR : m2, m4, m8 et les quatre suivants)
- **[MINEUR] n1 – Refus général sans aucune trace.** `status_checks.py`, `_ask`. Une mauvaise adresse de
  statut (404 pour tout) ou un format changé (200 sans `order_id`) : 5 questions, 0 ligne de log ; seule la
  métrique `refused` bouge, et aucune règle d'alerte n'existe. Les commandes sont abandonnées à 7 jours.
  Attendu : un log par passage quand l'opérateur ne reconnaît aucune commande.
- **[MINEUR] n2 – Classement partiellement testé.** `providers/orange_money.py` et `mtn_momo.py`, branche
  `token_unavailable` : un jeton refusé classé « commande » laisse les tests verts, alors que des identifiants
  faux ne déclencheraient plus l'alerte de panne. Le 422 n'est pas testé non plus.
- **[MINEUR] n3 – Très ancienne commande : un seul essai.** Si cette unique question tombe sur un 503 ou un
  404, le jeton est effacé 6 h plus tard.
- **[MINEUR] n4 – Report d'un jour pour toute anomalie.** Y compris `unusable_confirmation`, qui peut être
  passagère (par exemple `txnid` pas encore attribué, non vérifié) : sans notification, l'activation attend
  jusqu'à 24 h. Une anomalie au sixième jour n'est plus redemandée.

### Non vérifié
Les éléments de la section 6 restent valables. En particulier : codes réellement renvoyés par Orange Money et
MTN pour une commande inconnue (le classement de M1 en dépend), statuts réels des relevés, suite complète
(à la charge du demandeur).
