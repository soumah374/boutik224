# Rapport QA BE-061 – backend

**VERDICT EN VIGUEUR : APPROUVÉ** (seconde contre-revue du 2026-12-29 sur d43c085, en fin de rapport)
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## Première revue (remplacée par la contre-revue)
**Date :** 2026-12-28
**Commit examiné :** c37c733 (base 4c3d2c1)
**Verdict d'alors :** APPROUVÉ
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

---

# Contre-revue (2026-12-29, commit de6a56e) — remplacée par la seconde

**VERDICT : REJETÉ** · BLOQUANT : 1 · MAJEUR : 0 · MINEUR : 5

Les 4 majeurs sont corrigés. La correction de m5 introduit un défaut : après une rotation de clé, un jeton en doublon revient à l'ancien compte.

## A. Problème bloquant

### [BLOQUANT] B1 – `rebuild_token_hashes` garde l'ancien propriétaire et supprime le dernier enregistrement
- **Où :** `backend/apps/core/notifications/services.py:101-113`
- **Scénario :** le compte A enregistre un jeton ; `BLIND_INDEX_KEY` change ; le compte B enregistre le même téléphone avant le passage de la commande (la session de A n'est pas révoquée) ; on lance `rebuild_phone_hashes`.
- **Observé :** la seule ligne restante est celle de A. Celle de B, plus récente, est supprimée : `has_push_token(B)` est faux et les notifications de A arrivent sur le téléphone de B. La simulation annonce seulement « à recalculer : 1 », sans signaler de doublon.
- **Attendu :** le dernier enregistrement garde le jeton (docstring de la fonction, et règle de `register_token`).
- **Cause :** le parcours va du plus ancien au plus récent. Pour la ligne de A, `filter(token_hash=<nouvelle empreinte>).delete()` supprime la ligne qui a déjà la nouvelle empreinte, donc celle créée après la rotation, la plus récente. Le commentaire de la ligne 111 dit l'inverse de ce que fait le code.
- **Pourquoi les tests ne le voient pas :** `test_changing_the_blind_index_key_keeps_one_owner_per_token` n'enregistre B qu'après la commande. Supprimer la ligne 112 laisse les 157 tests verts.
- **Reproduire :**
```python
services.register_token(a.pk, device_a.pk, fcm_token())
settings.BLIND_INDEX_KEY = "another-test-blind-index-key-0123456789"
services.register_token(b.pk, device_b.pk, fcm_token())
call_command("rebuild_phone_hashes")
assert [r.user_id for r in DeviceToken.objects.all()] == [b.pk]  # obtenu : [a.pk]
```
- **Portée :** rotation de clé seulement, et contenu limité aux textes des modèles (compteurs). B reprend son jeton à son prochain enregistrement, si le client en refait un (aucun client mobile n'existe pour le vérifier). Sans la commande, les deux lignes coexistaient et B gardait ses push : la correction les lui retire.
- **Piste :** quand une ligne porte déjà la nouvelle empreinte, comparer `registered_at` et supprimer la plus ancienne des deux ; ajouter le test ci-dessus.

## B. Points de la première revue

| Point | Statut | Vérification |
|-------|--------|--------------|
| M1 consentement relu avant le SMS | corrigé | mutation d'origine tuée |
| M2 SMS jamais renvoyé | corrigé | mutation d'origine tuée (2 tests) |
| M3 session expirée | corrigé | mutation tuée ; 29 j reçoit, 31 j ne reçoit pas ; après 31 j, un vrai `refresh_session` rétablit le push |
| M4 file partagée avec l'OTP | corrigé | essai réel avec RabbitMQ 3.13.7 (détail en C) ; mutations de routage et de compose tuées |
| m1 push en double ou tardif | corrigé | TTL et clé de regroupement dans le message, mutations tuées ; effet réel chez FCM non essayé |
| m2 garanties sans test | corrigé | verrou de session, consommateur `account.anonymized`, renouvellement d'accès, bail (état et essai) : toutes tuées. Le filtre par empreinte est retiré (voir C) |
| m3 clé non RSA | corrigé | mutation tuée |
| m4 erreur de configuration | partiel, accepté | journalisée en ERROR (mutation tuée) ; plafond et alerte SMS reportés, aucun modèle n'autorise le SMS |
| m5 rotation de la clé | **non corrigé** | voir B1 |
| m6 reprise | corrigé | ordre, `expires`, journal d'abandon : mutations tuées |

Mutations : 21, 20 tuées, 1 survivante (suppression du doublon, B1).

## C. Vérifications demandées

- **`filter(pk=device.pk)` (delivery.py:82) :** correct. Un jeton différent donne une nouvelle ligne (nouvel identifiant) ; essayé avec un renouvellement depuis une autre connexion pendant le push : le nouveau jeton est conservé. Avec `rebuild_token_hashes` pendant le push, le jeton refusé est bien supprimé. Le même jeton repris par un autre compte pendant l'appel serait supprimé, ce qui est sans conséquence puisque FCM le déclare invalide.
- **Sessions expirées :** `last_seen_at` avance à la connexion, à la rotation et au rejeu dans le délai de grâce ; le jeton de rafraîchissement expire à `date d'émission + durée`, jamais après `last_seen_at + durée`. Une session valide ne perd donc pas de push (hors réduction de `JWT_REFRESH_LIFETIME_SECONDS` avec des jetons déjà émis). Le rejeu ne prolonge le filtre que du délai de grâce (60 s au plus). `usable_tokens` : une requête.
- **File dédiée, sur un vrai broker :** sans consommateur, les envois restent dans `notifications` (3 messages après 75 s, rien sur `default` ni `events`), la notification reste `pending` avec 0 essai ; au démarrage du worker, elle est traitée une fois. `acks_late` et `reject_on_worker_lost` sont actifs globalement (lus, non éprouvés par un arrêt brutal).
- **Publications périmées :** aucune perte définitive. La ligne reste en base et le balayage la republie ; `expires` ne consomme aucun essai.
- **Confidentialité :** aucun jeton, numéro ni texte dans les journaux ni les événements relus ; arguments des tâches masqués dans les journaux du worker ; effacement à la suppression du compte testé.
- **Migrations :** `core/0006` et `0007` suivent `0005` ; aller, retour à `0005`, aller réussis ; `makemigrations --check` sans changement.
- **TDD :** rejoué. 8d3362f est rouge (5 échecs) avant 1b11b72 ; 11164d1 est rouge avant d79ea43 (dont expiration des publications, journal d'abandon, rotation de clé, RSA, niveau ERROR). 077b795 ne contient que des tests sur un comportement déjà présent.
- **Couverture :** `apps.core.notifications` à 98 % avec les seuls tests des notifications et de la rotation.

## D. Mineurs restants
- **n1** : les jetons des sessions expirées sont ignorés mais jamais supprimés (ligne encore là après 400 jours).
- **n2** : sans consommateur, la file grossit à chaque balayage, car RabbitMQ ne jette un message périmé qu'en tête de file ; le commentaire de `tasks.py:72` promet davantage. Aucune alerte, et une notification en attente n'a pas d'âge maximal avant envoi.
- **n3** (à la lecture) : dans `rebuild_token_hashes`, un jeton indéchiffrable, ou un enregistrement concurrent entre les lignes 112 et 113, fait échouer la commande (relançable dans le second cas).
- **n4** : le handoff ne montre pas l'échec initial des nouveaux tests ; d849328 a un message « wip: » hors convention.
- **m4** (reporté) : plafond et alerte avant d'autoriser un SMS.

## E. Non vérifié
Appel réel à FCM (format des champs `android`, `apns`, `webpush`) ; pile `compose.yaml` complète et `beat` (balayage appelé à la main) ; arrêt brutal d'un worker ; couverture globale, à mesurer par la CI ; suite complète, lint, mypy, bandit et schéma, non relancés (résultats du demandeur) ; configuration de production de la file (hors dépôt).

---

# Seconde contre-revue (2026-12-29, `git diff 1f3d4b5..d43c085`)

**VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## B1 : corrigé
- La reproduction d'origine passe : le dernier enregistrement (B) garde le jeton.
- Cas inverse (ligne à recalculer plus récente) : elle gagne. Avec trois clés successives, l'enregistrement le plus récent gagne aussi.
- TDD rejoué sur 495f055 : 3 échecs, 26 réussis ; d43c085 les corrige.
- Mutations : 7 sur 7 tuées (comparaison inversée, suppression du doublon, suppression de la ligne ancienne, reprise sur `IntegrityError`, capture du jeton illisible, code d'erreur, simulation qui écrit).

## n3 et commande
- Jeton illisible : compté, les autres lignes traitées, `CommandError` à la fin.
- Enregistrement concurrent sur PostgreSQL, transaction non validée : nouveau propriétaire (insertion), ancien propriétaire sur le même appareil, mise à jour du doublon. Aucune erreur, le dernier enregistrement garde le jeton.
- Simulation : table des jetons et `phone_hash` inchangés. Deux exécutions : la seconde ne modifie rien. Le recalcul des numéros est inchangé.

## n2 et n4
Commentaire de `tasks.py` et handoff §10 à jour. Le message « wip: » de d849328 reste, l'historique n'étant pas réécrit. La ligne du handoff « jamais essayée avec un vrai broker » peut être nuancée : essai fait à la première contre-revue (section C).

## Mineurs restants
- **n1** (dette déclarée) : jetons des sessions expirées jamais purgés.
- **m4** (dette déclarée) : plafond et alerte avant d'autoriser un SMS.
- **n5** (nouveau) : interblocage possible entre `_rebuild_token_hash` (ligne, puis doublon) et `register_token` (doublon, puis élagage de l'excédent). Il faut qu'un compte au-delà de `PUSH_MAX_TOKENS_PER_USER` voie élaguée la ligne en cours de recalcul. Provoqué avec la borne à 1, dans les deux sens : si l'enregistrement est la victime, il échoue (`OperationalError`) ; si c'est la commande, elle s'arrête. Une relance de la commande suffit et laisse la table cohérente ; l'application doit refaire l'enregistrement. Très improbable avec la borne par défaut (5), rotation de clé uniquement : aucune correction exigée.

## Non vérifié
Appel réel à FCM ; pile `compose.yaml` complète et `beat` ; arrêt brutal d'un worker ; couverture globale (CI) ; suites `apps/core` et `apps/accounts` complètes, lint, mypy et bandit (résultats du demandeur, non relancés) ; schéma et frontend (non touchés par ce diff) ; configuration de production de la file.

