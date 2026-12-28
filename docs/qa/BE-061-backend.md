# Rapport QA BE-061 – backend

**Date :** 2026-12-28
**Commit examiné :** c37c733 (base 4c3d2c1)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 7

## 1. Discipline TDD
Chaque commit `test(...)` a été rejoué dans une copie extraite de ce commit.

| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Jeton push | 7b3441e (rouge : ImportError `DeviceToken`) | 3fb6b31 | oui |
| Envoi, canal, reprise | da266fc (rouge : ImportError `Notification`) | 85f2773 (`fcm.py` laissé en bouchon) | oui |
| Adaptateur FCM, production | 5650356 (rouge : 30 erreurs) | 4d05153 | oui |
| Événements d'annonces | 6e92b6e (rouge : AttributeError) | d709250 | oui |
| Deux workers | 54fe0fe (vert d'emblée) | déjà en place | non (déclaré) |
| Consommateur RGPD enregistré | f8259c1 (vert d'emblée) | déjà en place | non |

Preuve d'échec initiale présente et cohérente : oui. Seul changement de test dans un feat (85f2773) : l'essai passe par la tâche au lieu de la fonction ; assertions inchangées.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 061 --cov` | 4870 réussis, 2 ignorés, 0 échec ; couverture totale 99 % (`delivery.py` 95 %, ligne 88 non couverte, voir M1) |
| Lint / format | `checks.sh 061 lint` | OK |
| Typage | `checks.sh 061 typecheck` | OK (437 fichiers) |
| Sécurité (bandit) | `checks.sh 061 bandit` | OK ; pip-audit non lancé (aucune dépendance ajoutée) |
| Migrations | `checks.sh 061 migrations` | OK ; `core/0006` et `0007` ne créent que des tables (clé étrangère vers `accounts_user`), compatibles avec un déploiement progressif |
| Contrat OpenAPI / schemathesis | `checks.sh 061 schema` | schéma à jour ; schemathesis non lancé (API non démarrée) |
| Mutations manuelles (copie `/mut` du conteneur) | 13 mutations, 4 fichiers de tests | 5 tuées, 8 survivantes (détail au §4) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Push en priorité | `test_push_first_and_no_sms`, `test_one_delivered_device_is_enough` | oui |
| SMS si pas d'application et modèle permis | `test_sms_when_there_is_no_token_and_the_template_allows_it`, `test_no_sms_by_default` | oui (aucun modèle réel ne l'autorise : décision produit) |
| Jeton invalide supprimé, pas sur panne ni configuration | `test_an_invalid_token_is_deleted_*`, `test_replies_are_classified` | oui |
| Nouvelles tentatives bornées et espacées | `test_a_push_outage_is_retried_later_with_a_growing_delay`, `test_a_lasting_outage_ends_with_the_sms_fallback_only_then` | oui |
| Pas de marketing sans consentement | `test_marketing_is_not_sent_without_consent`, `test_consent_is_read_when_sending_not_when_requesting` | oui (voir M1) |
| Idempotence en base | `test_the_same_key_gives_one_notification_only`, `test_uniqueness_is_guaranteed_by_the_database`, `test_two_workers_...` | oui |
| Jeton chiffré, unique, borné, retiré, rotation des clés | `test_push_tokens.py` | oui |
| Production : configuration partielle refusée | `test_production_refuses_a_partial_configuration` | oui |

Aucun défaut constaté sur les journaux, les événements (identifiants seuls), les erreurs, le texte d'écran verrouillé (compteurs seuls) ni l'accès croisé (le DELETE ne vise que l'appareil du jeton d'accès).

## 4. Problèmes
Sondes : `qa_scratch/test_qa061.py`, exécutées puis supprimées (résultats cités ci-dessous).

### [MAJEUR] M1 – La relecture du consentement juste avant le SMS n'est pas testée
- **Où :** `backend/apps/core/notifications/delivery.py:88-92`
- **Observé :** remplacer la condition par `if recipient is None:` laisse les 124 tests verts. Le code est correct (sonde : consentement retiré pendant le push, 0 SMS).
- **Attendu :** un test qui retire le consentement pendant l'appel push et vérifie qu'aucun SMS ne part.
- **Reproduire :** faire la mutation puis `pytest apps/core/tests/test_notification_delivery.py`.

### [MAJEUR] M2 – La règle « un SMS n'est jamais renvoyé » n'est pas testée de bout en bout
- **Où :** `backend/apps/core/notifications/delivery.py:93` (canal écrit avant `send_sms`)
- **Observé :** supprimer cette écriture (`if False:`) laisse les 124 tests verts : le test de reprise pose `channel="sms"` à la main. Sans elle, une interruption après l'appel ferait renvoyer le SMS. Le code est correct (sonde : interruption après l'envoi, 1 SMS, état `failed`).
- **Attendu :** un test qui interrompt `deliver` après `send_sms`, lance la reprise et vérifie qu'il n'y a qu'un SMS.

### [MAJEUR] M3 – Une session expirée sans déconnexion continue de recevoir les push
- **Où :** `backend/apps/accounts/selectors.py:15-19` (`live_device_pks` ne regarde que `revoked_at`)
- **Observé :** appareil sans activité depuis 200 jours (refresh mort depuis longtemps) : `has_push_token` vaut vrai et le push part. L'ancien compte reste notifié sur ce téléphone tant qu'un autre compte n'y enregistre pas le jeton, et un push « réussi » prive du repli SMS.
- **Attendu :** ignorer (ou purger) les jetons dont la session a dépassé la durée de vie du refresh. Dette déclarée au handoff.

### [MAJEUR] M4 – Les envois partagent la file `default` avec les SMS d'OTP
- **Où :** `backend/apps/core/notifications/tasks.py:23` (aucune file dédiée), `backend/config/settings/base.py` (`CELERY_TASK_QUEUES`)
- **Observé :** la tâche quotidienne des annonces produit une notification par vitrine ; en panne FCM, chaque tâche peut occuper un processus jusqu'à 6 s par appel (jeton d'accès puis jusqu'à 5 appareils, 20 au maximum réglable). Constat à la lecture, non mesuré.
- **Attendu :** file `notifications` séparée (ou `default` réservée aux tâches urgentes) pour que la connexion par OTP ne soit pas retardée.

### [MINEUR] m1 – Push en double ou tardif
Interruption entre l'appel FCM et l'enregistrement : la reprise renvoie le push (sonde : 2 envois). Pas de `ttl` ni d'identifiant de regroupement dans le message (`fcm.py`, `send`) : un message en attente chez FCM peut arriver longtemps après, même après déconnexion.

### [MINEUR] m2 – Autres garanties sans test (mutations survivantes)
Verrou de session à l'enregistrement du jeton (`services.py`, `lock_live_session`), consommateur `account.anonymized` des notifications (seul son enregistrement est vérifié), renouvellement du jeton d'accès à expiration (`fcm.py`), suppression du jeton filtrée par empreinte (`delivery.py`). Les mutations « bail sans filtre d'état » et « bail sans numéro d'essai » survivent aussi : `next_attempt_at` et la courte durée des tests les masquent ; ajouter un rejeu après expiration du bail.

### [MINEUR] m3 – `validate_fcm` accepte une clé non RSA
`config/settings/prod_checks.py` : une clé EC démarre en production, puis `_assertion` échoue à chaque envoi (push traité comme en panne).

### [MINEUR] m4 – Erreur de configuration peu visible, et coûteuse le jour où un SMS sera permis
Un 403/404 de configuration donne `REJECTED` : simple avertissement, pas de métrique, notification perdue ; avec `sms_allowed=True`, tout le volume passerait par SMS. Prévoir une alerte et un plafond de SMS avant d'activer ce drapeau.

### [MINEUR] m5 – `rebuild_phone_hashes` ne recalcule pas `token_hash`
Après un changement de `BLIND_INDEX_KEY`, un même jeton peut appartenir à deux comptes (ancienne et nouvelle empreinte). Déclaré au handoff.

### [MINEUR] m6 – Reprise
`tasks.py` : republication chaque minute des mêmes lignes en cas de file en retard (sans effet, mais gonfle la file), sélection sans `order_by`, et les échecs `interrupted` ne sont pas journalisés.

### [MINEUR] m7 – Deux tests écrits après le code
54fe0fe et f8259c1 (voir §1).

## 5. Tâches de suivi proposées
- BE-061-a : tests M1, M2 et m2.
- BE-061-b : jetons des sessions expirées (M3), file dédiée (M4), `ttl` FCM.
- Avant d'activer un SMS sur un modèle : plafond et alerte (m4).
- Essai réel de l'adaptateur FCM en préproduction (jamais essayé contre Google).
