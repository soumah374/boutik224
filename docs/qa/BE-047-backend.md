# Rapport QA BE-047 – backend

**Date :** 2026-12-30
**Commit examiné :** 8181c81 (contre-revue ; première revue sur d4d19db)
**VERDICT FINAL : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 2

La contre-revue est en section 8. Les sections 1 à 7 décrivent la première revue (REJETÉ : 1 BLOQUANT,
1 MAJEUR, 5 MINEUR).

Revue de sécurité comprise. L'adaptateur n'a jamais été essayé contre MTN (le handoff le dit) : tout est vérifié
contre des réponses simulées.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Adaptateur MoMo, rappel, quota, réglages | b264241 | 0db3635 | oui |

Preuve d'échec initiale : rejouée sur b264241 (45 échecs, 36 erreurs, comme annoncé). Le handoff ne donne que
les totaux. `test_provider_interface.py` est modifié dans le commit `feat` (adresse du rappel, attribut
`needs_payer_phone`), changement cohérent avec la nouvelle conception et signalé.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests paiements + couverture | `pytest apps/payments --cov=apps/payments --cov=config/settings` | 427 verts, 95,6 % ; `mtn_momo.py` 97 %, `services.py` 99 % |
| Lint / format | `ruff check`, `ruff format --check` | propre |
| Typage | `mypy .` | 532 fichiers, aucune erreur |
| Sécurité | `scripts/ci_checks.sh bandit` | code 0 ; `pip-audit` non lancé (dépendances inchangées) |
| Migrations | `makemigrations --check`, SQL, aller-retour 0003/0004 | aucune dérive ; ajout/retrait d'une colonne nulle ; commande en attente antérieure : `/pay/` rend toujours sa page |
| Contrat OpenAPI | `spectacular --validate` puis `diff` ; `openapi-typescript` | `schema.yml` et `schema.d.ts` identiques au généré ; ajouts seulement (corps de `/pay/` facultatif) |
| Mutations (manuelles) | 15 mutations, `pytest -x apps/payments` | 13 tuées ; 2 survivantes : « refus du statut » (équivalente), « https exigé à l'exécution » (m4) |

## 3. Couverture des critères d'acceptation
| Critère (ceux de BE-046) | Test | OK |
|---------|--------------------|----|
| Rappel valide : commande payée | `test_a_valid_callback_pays_the_order_once`, `test_a_callback_alone_never_pays` | oui |
| Authentification ou montant faux : rejet et alerte | `test_a_forged_callback_is_refused_without_any_call`, `test_a_wrong_announced_amount_is_refused_and_recorded`, `test_an_incoherent_success_pays_nothing_and_is_recorded` | partiel : le secret d'authentification est journalisé (B1) |
| Doublon sans effet | `test_a_valid_callback_pays_the_order_once` | oui |
| Opérateur indisponible | `test_no_token_means_nothing_was_sent`, `test_an_unknown_result_is_never_sent_twice_but_stays_queryable` | oui |

## 4. Vérifié et conforme
- Paiement seulement après interrogation réussie ; montant, devise, `externalId` et référence de transaction
  contrôlés ; commande expirée puis payée : `paid_late`.
- Une seule demande par commande : 8 `/pay/` simultanés donnent un seul envoi. 5 rappels PUT/POST simultanés :
  un seul `payment.order_paid`.
- Aucune transaction ouverte pendant la demande ni pendant l'interrogation (`in_atomic_block` faux).
- Quota par numéro : aucun contournement par le format (+224, 00224, 224, ponctuation, chiffres arabes ou pleine
  chasse, entier JSON) ; formes avec 0 ou indicatif doublé refusées en 400. Redis en panne : rien n'est envoyé.
- Numéro du payeur : absent de la base, des journaux, des réponses et du `repr` (tests et lecture du code).
- `/pay/` d'un autre compte : 404. La référence n'apparaît dans aucune réponse d'API.
- Orange Money : ses tests restent verts ; chemins de notification et de lancement inchangés (hors m3).
- Réglages de production absent, partiel, bac à sable : couverts par `test_prod_settings_momo.py`.

## 5. Problèmes

### [BLOQUANT] B1. La référence qui authentifie le rappel est écrite en clair dans les journaux de l'application
- **Où :** `backend/apps/core/middleware.py:45-52` (`path`), journal `django.request`, route
  `apps/payments/api/urls.py` (`webhooks/<operator>/<reference>/`), conception `services.py:234-236`.
- **Observé :** avec les filtres et le formateur de production, un rappel écrit la référence deux fois :
  `boutik224.access ... "path": "/api/v1/payments/webhooks/mtn_momo/b60a892f-…/", "status": 503` et
  `django.request "Service Unavailable: /api/v1/payments/webhooks/mtn_momo/b60a892f-…/"` (champ `request` aussi).
  Le masquage laisse volontairement les UUID lisibles. Un 200 passe aussi par le journal d'accès.
- **Portée prouvée :** qui lit les journaux peut, sans aucun identifiant : (a) créer des anomalies et alertes à
  volonté (50 rappels à montants différents : 50 `PaymentAnomaly`, avant tout quota) ; (b) épuiser le quota de la
  commande (5 rappels) : le vrai rappel de succès reçoit alors 429 et la commande reste `pending`. MTN n'envoie son
  rappel qu'une fois et BE-049 n'existe pas. Il ne peut pas faire payer une commande sans paiement.
- **Attendu :** la référence est un secret (chiffrée en base, seule authentification du rappel) : jamais dans un
  journal applicatif, comme le jeton QR (`/q/<jeton>/`, BE-023). Masquer le segment de
  `/payments/webhooks/{operator}/…` dans `log_filters` (chemin, message, `request`, traceback), avec un test sur
  la sortie formatée. Couvrir aussi le chemin `…/requesttopay/<référence>` que `urllib3` écrit en DEBUG (non
  vérifié ici, les appels sont simulés). Corriger le handoff §1 et §5 : « peut figurer dans des journaux
  d'accès » et « ne permet que de déclencher une interrogation limitée » sont inexacts. Les journaux d'un
  mandataire frontal restent à traiter au déploiement.
- **Reproduire :** brancher sur le journal racine un handler avec `RedactionFilter` et
  `RedactingJsonFormatter`, lancer une demande, envoyer un rappel, chercher la référence dans la sortie.

### [MAJEUR] M1. Succès annoncé après un échec : aucune trace pour le rapprochement
- **Où :** `services.py`, `_keep_unverifiable_success` et `_signal_on_paid_order` (`uses_notification_token`).
- **Observé :** commande `failed` (statut `FAILED` confirmé, ou demande refusée en 403), puis rappel authentifié
  `SUCCESSFUL` : 503 `payment_unconfirmed`, commande `failed`, **aucune** `PaymentAnomaly`. La référence est
  effacée : BE-049 ne la reprendra jamais. De même, sur une commande payée, un rappel avec un autre
  `financialTransactionId` reçoit 200 sans anomalie.
- **Attendu :** parité avec BE-046 : anomalie `unusable_confirmation` (ou `second_payment`). Pour MTN, l'URL
  authentifie le rappel ; l'exclusion n'a de sens qu'une fois B1 corrigé. Ajouter les tests, et borner le nombre
  d'anomalies créées par des rappels.
- **Reproduire :** `FAILED` confirmé par interrogation, puis `momo.deliver(..., report(order, "SUCCESSFUL"))` ;
  `PaymentAnomaly.objects.count() == 0`.

### [MINEUR]
- **m1** `providers/mtn_momo.py` (`_report`) : un `financialTransactionId` numérique donne
  `unusable_confirmation`, commande non payée. Type non confirmé auprès de MTN et absent du handoff §4 :
  l'ajouter, ou accepter un entier.
- **m2** `services.py` (`_refuse_payer`) : un tiers peut consommer les 5 demandes par heure d'un numéro et
  empêcher son titulaire de payer pendant la fenêtre. Risque à inscrire au handoff §5.
- **m3** `api/serializers.py` : `payer_phone` invalide ou vide renvoie 400 aussi pour Orange Money, alors que le
  contrat dit « sans effet ».
- **m4** Tests : aucun ne vérifie que l'adaptateur est absent avec une adresse `http://` hors DEBUG (mutation
  survivante) ; aucun test de concurrence ni d'appel hors transaction pour MoMo.
- **m5** `test_mtn_momo.py`, `test_an_incoherent_success_pays_nothing_and_is_recorded` :
  `pytest.raises(Exception)` trop large.

## 6. Non vérifié
- Aucun échange avec MTN (protocole, format du rappel, méthode, `X-Target-Environment`).
- Suite complète (à la charge de l'appelant), `pip-audit`, schemathesis, typage et lint du frontend (seul
  `schema.d.ts` régénéré et comparé), démarrage réel en production, journaux de gunicorn ou d'un mandataire.

## 7. Tâches de suivi proposées
- BE-049 avant toute mise en production (rappel unique).
- Limite sur les notifications refusées (déjà m4 de BE-046).

## 8. Contre-revue (8181c81, diff `d4d19db..8181c81`)

### Vérifications rejouées
| Vérification | Résultat |
|--------------|----------|
| TDD : 8c53a85 (test) avant 8181c81 (fix) ; rouge sur 8c53a85 | 7 échecs sur 70, comme annoncé ; `test_provider_interface.py` modifié dans le commit de test |
| `pytest apps/payments apps/core/tests` | 3159 verts, 2 sautés (limite déclarée du masquage, sans lien) |
| ruff, format, mypy, bandit, migrations | propres |
| `schema.yml`, `schema.d.ts` | identiques au généré (`minLength` retiré : assouplissement compatible) |
| Mutations | 8 : 7 tuées, 1 survivante (M2) |

### Suites des constats
| Constat | État | Preuve |
|---------|------|--------|
| B1 référence journalisée | corrigé | Requêtes réelles avec le filtre et le format de production : absente sans barre finale, avec chaîne de requête, tirets ou « webhooks » percent-encodés, GET, DELETE, OPTIONS, opérateur inconnu, corps trop grand, 500 avec traceback, champ `request`, chemin `requesttopay` |
| M1 succès après échec | corrigé | `FAILED` confirmé, 403 au lancement, commande expirée puis échouée : anomalie `unusable_confirmation` ; autre transaction sur commande payée : 409 et `second_payment` ; même transaction en chaîne ou en nombre : 200 sans anomalie |
| m1 identifiant numérique | corrigé | mutation tuée |
| m2 quota consommé par un tiers | accepté | handoff §5 |
| m3 numéro et Orange Money | corrigé | `""` et `abc` acceptés |
| m4, m5 tests | corrigés | tests ajoutés ou précisés |

- **Numéro du payeur, validé dans le service :** `abc`, vide, absent, étranger, trop long : 400, commande
  `created`, quota non consommé, saisie absente de la réponse et des journaux. Dix écritures d'un même numéro
  partagent le quota et un seul envoi part en E.164.
- **Orange Money :** `BTK-<n>` reste lisible dans les journaux (avec ou sans barre finale, avec chaîne de
  requête) ; ses tests restent verts. Le seul changement de comportement attendu est que `payer_phone` est
  désormais ignoré.
- **409 rendu à MTN :** l'anomalie est enregistrée avant le refus ; la commande et sa référence de transaction
  ne changent pas. Un nouvel envoi par MTN ne créerait pas de doublon.

### [MAJEUR] M2. Rien ne teste que le quota porte sur le numéro normalisé
- **Où :** `services.py`, `_refuse_payer` ; `test_mtn_momo.py`.
- **Observé :** en remplaçant `payer_phone = normalize_phone(payer_phone)` par un appel dont le résultat est
  ignoré, tous les tests de paiement restent verts. Le quota porterait alors sur la saisie brute et se
  contournerait en changeant l'écriture du numéro. Le code actuel est correct.
- **Attendu :** un test avec `PAYMENT_PAYER_LIMIT=1` et deux écritures du même numéro (`+224664900111`, puis
  `664 90 01 11`) : la seconde reçoit 429.

### [MINEUR]
- **m2** (accepté) : voir ci-dessus.
- **m6** `core/log_filters.py` : la référence reste lisible dans le 404 d'une adresse fabriquée (`/WEBHOOKS/…`
  ou `webhooks/mtn_momo//<référence>`). Seul qui connaît déjà la référence peut l'écrire ainsi, et nous ne
  donnons jamais ces formes à MTN. Aucune action urgente.

### Non vérifié
- Aucun échange avec MTN, dont l'égalité du `financialTransactionId` entre rappel et interrogation : un écart
  créerait de fausses anomalies `second_payment`.
- Suite complète (relancée par l'appelant), `pip-audit`, schemathesis, lint et typage du frontend, production
  réelle, journaux d'un mandataire frontal (à régler au déploiement, handoff §5).
- La ligne `urllib3` en DEBUG a été simulée avec son format, les appels n'étant pas réels.
- Les anomalies restent non bornées pour qui détient la référence (déjà m4 de BE-046).
