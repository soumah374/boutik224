# Rapport QA BE-033 – backend

**Date :** 2026-12-28
**Commit examiné :** 8630799 (base 57e1611)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 7

**Après contre-revue (3f6bd3a) : APPROUVÉ, 0 BLOQUANT · 0 MAJEUR · 4 MINEUR.** Voir la dernière section.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Code SMS, expiration, contestation, verrou du scan | 9e7783a | d11de2a | oui |
| Décision sur une contestation inconnue | 297e833 | 2d59c44 | oui |
| Effacement indépendant du registre | 6639afc (tests seuls) | — | sans objet |

Preuve d'échec initiale présente et cohérente : oui, rejouée (9e7783a : 86 échecs, 57 réussites ; 297e833 : 1 échec, 143 réussites).
Test modifié dans le commit `feat` : 400 → 401 sur un code de connexion faux (attente initiale fausse), le reste est du formatage.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests, un seul processus (comme la CI) | `pytest apps` | 4682 réussis, 2 ignorés |
| Tests + couverture, 3 parts | `btest.sh 033 --cov` | total 99 %, `trust/services.py` 96 % ; code 1 à cause du seul défaut connu en suite découpée (`test_the_event_erases_what_an_older_version_left`, listings) |
| Lint / format, typage, bandit, migrations | `checks.sh 033` | code 0 |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` | identique au fichier commité, ajouts seulement |
| schemathesis | — | non lancé (outil absent, API non démarrée) |
| pip-audit | `uvx pip-audit` sur l'export de `uv.lock` | 1 avis : `pillow` 13.0.0, CVE-2026-137940. Dépendances non modifiées par BE-033 |
| Mutations manuelles (22, copie dans le conteneur) | tests de `trust` | 15 tuées, 7 survivantes (voir MAJEUR 2 ; `settled-precheck` est à peu près équivalente, la contrainte en base répond la même 409) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Code correct → confirmée | `test_right_code_confirms_and_publishes`, `test_confirmation_is_rolled_back_when_the_event_cannot_be_written` | oui |
| Code faux, trois essais, usage unique | `test_three_wrong_codes_burn_the_code`, `test_code_is_single_use`, `test_simultaneous_wrong_codes_cannot_exceed_three_attempts` | oui |
| Sans code en 24 h → expirée (à la seconde) | `test_code_lasts_as_long_as_the_transaction`, `test_periodic_task_expires_stale_pending_transactions_in_batches` | oui |
| Autre propriétaire refusé | `test_only_the_owner_of_the_shop_of_the_transaction_may_confirm` | oui |
| Contestation dans / hors 7 jours, tiers, deux fois | `test_dispute.py` | oui |
| Contestation fondée → annulée, `transaction.cancelled` | `test_accepted_dispute_cancels_and_publishes` | oui (retrait des points et de l'avis : BE-041, BE-034) |
| Verrou scan / suppression de compte | `test_scan_waits_for_an_account_deletion_in_progress` | oui : échoue 3 fois sur 3 sans `select_for_update` |

Autres points vérifiés sans défaut :
- Code de passage et code de connexion étanches dans les deux sens (stockages et préfixes distincts).
- Force brute : quota de 3 envois par numéro, soit 9 essais par fenêtre de 24 h ; 18 au pire pour une transaction à cheval sur deux fenêtres. Par vitrine : 150 essais par jour au plus.
- La saisie ne lit aucun compte du client ; rattachement seulement après le code ou une connexion OTP.
- Redis en panne : envoi refusé (503). Nom de vitrine : ni lien, ni retour à la ligne, ni guillemet ajouté.
- Numéro, code et motif absents des logs et des événements ; caractère nul et substituts dans le motif refusés en 400.
- Concurrence réelle : contestations et décisions simultanées, scan contre code, rattachements simultanés, renvoi contre confirmation : un seul résultat.
- Migration : une insertion au format de l'ancienne version passe sur le nouveau schéma.

## 4. Problèmes
### [MAJEUR] 1. Test instable sur le nom de vitrine
- **Où :** `backend/apps/trust/tests/test_sms_initiate.py:270` (`for forbidden in (..., "999999", "622", "<")`).
- **Observé :** le message contient un code aléatoire à 6 chiffres. S'il contient « 622 », le test échoue : environ 0,4 % par cas, soit environ 3 % des exécutions de la suite (7 cas). Observé une fois pendant cette revue.
- **Attendu :** test déterministe (retirer le code du message avant les assertions, ou fixer le code).
- **Reproduire :** remplacer `code = generate_code()` par `code = "162200"` (`services.py:176`) dans une copie, puis `pytest apps/trust/tests/test_sms_initiate.py -k shop_name_cannot` : `assert '622' not in ...`.

### [MAJEUR] 2. Verrous et atomicité de la décision non testés
- **Où :** `backend/apps/trust/services.py` : `decide_dispute` (l. 486), `attach_client` (l. 421), `confirm_by_code` (verrou du compte, l. 330), `_open_pending` (l. 219).
- **Observé :** le code est correct (vérifié par des tests exploratoires), mais les tests restent verts si l'on retire ces `select_for_update`, ou si `transaction.cancelled` est publié hors de la transaction de base. Sans les verrous de `decide_dispute` et `attach_client`, deux décisions ou deux rattachements passent.
- **Attendu :** un test concurrent pour la décision (un seul `transaction.cancelled`) et le rattachement (un seul `transaction.client_linked`), et un test d'annulation de la décision quand l'outbox échoue, comme pour la confirmation.
- **Reproduire :** retirer les verrous dans une copie et lancer `pytest apps/trust` : vert.

### [MINEUR] 3. Interblocage : code ressaisi pendant la connexion du client
- **Où :** `services.py`, `confirm_by_code` et `attach_client`.
- **Observé :** `confirm_by_code` verrouille le compte avant de savoir que la transaction est déjà confirmée ; `attach_client` tient cette ligne et attend le compte (clé étrangère). PostgreSQL annule l'un des deux ; la connexion reçoit une erreur (500) alors que l'OTP est déjà consommé. 2 fois sur 10 en provoquant la course.
- **Attendu :** ne pas verrouiller le compte si la transaction n'est plus `pending`.
- **Reproduire :** confirmer un passage sans compte, créer le compte, puis lancer en même temps `attach_client(compte)` et `confirm_by_code` sur la même transaction.

### [MINEUR] 4. Compte créé exactement pendant la confirmation : deux passages le même jour
- **Observé :** le passage reste sans compte, et le client peut ensuite scanner le QR le même jour : deux transactions confirmées pour la même personne. Fenêtre de quelques millisecondes. Le handoff (§11) ne signale que le retard de rattachement.
- **Reproduire :** créer le compte et appeler `attach_client` pendant `_publish` de `confirm_by_code`, puis scanner.

### [MINEUR] 5. Deux confirmations le même jour calendaire autour de minuit
- **Observé :** demande à 23 h 50, scan à 0 h 05, puis saisie du code : deux transactions confirmées le lendemain (jours enregistrés différents). Le scan n'expire que la demande du jour.
- **Attendu :** à trancher avant BE-041 (le jour est-il celui de la saisie ou de la confirmation ?).

### [MINEUR] 6. Réglages des quotas non validés
- **Où :** `backend/config/settings/base.py:270-273`.
- **Observé :** `TRANSACTION_SMS_WINDOW_SECONDS=0` désactive tous les quotas SMS (la clé Redis expire aussitôt) : trois envois acceptés avec une limite de 1.
- **Attendu :** `validate_int_range`, comme les deux réglages voisins.

### [MINEUR] 7. Texte libre résiduel dans le SMS
- **Observé :** le nom de vitrine peut encore porter un court message (« Orange Money bloque Envoyez PI ») ou des chiffres séparés par des lettres (« 622a00b00c00 »).
- **Attendu :** acceptable avec 30 caractères et sans lien ; à surveiller à la modération.

### [MINEUR] 8. Retour arrière de la migration
- **Observé :** avec une ligne sans client, `migrate trust 0001` échoue sans rien modifier (`client_id contains null values`). Avec seulement des contestations, il réussit et supprime la table `trust_dispute` sans avertir. Le handoff (§9) dit « sans rien perdre ».
- **Jugement :** acceptable. On revient au code précédent sans défaire la migration ; corriger la phrase du handoff (les contestations sont perdues si le retour réussit).

### [MINEUR] 9. Effacement pendant un déploiement mixte
- **Observé :** une suppression de compte faite par l'ancienne API n'efface, via le consommateur, que les lignes rattachées au compte. L'empreinte d'un passage sans compte du même numéro reste jusqu'à sa purge (30 jours au plus).

## 5. Tâches de suivi proposées
- Corriger le test instable (MAJEUR 1), de préférence avant la fusion : une ligne.
- Ajouter les tests de concurrence et d'atomicité (MAJEUR 2).
- Regrouper les MINEUR 3, 6 et 8 dans un correctif BE-033-a ; décider du MINEUR 5 avant BE-041.
- Hors BE-033 : traiter l'avis `pip-audit` sur `pillow` ; corriger le test `listings` fragile en suite découpée.
- Les points « À valider » du handoff (§10) restent à trancher par le produit, en particulier le quota par numéro commun à toutes les vitrines et le passage fabriqué avec un second numéro (§11), à peser avant BE-034 et BE-041.

## Contre-revue (commits 7f6d100 à 3f6bd3a)

**VERDICT : APPROUVÉ** — BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

### Vérifications
| Vérification | Résultat |
|--------------|----------|
| TDD | d0c196c rejoué : 14 échecs, 152 réussites, puis correction deb97f2. Le test réécrit dans le commit `fix` est annoncé au handoff et justifié |
| Suite complète, un seul processus, sur 3f6bd3a | 4851 réussis, 2 ignorés |
| `checks.sh 033` (lint, bandit, migrations, typage) | code 0 |
| Arbre fusionné avec `main` actuel (BE-040), conflits résolus dans une copie | 4911 réussis, 2 ignorés ; schéma identique au résultat de la fusion ; aucune migration manquante. Lint et typage non relancés sur cet arbre |
| Migration sur une base en `trust/0001` avec 20 transactions scannées (tous états, plusieurs jours) | appliquée ; nouveau scan le jour même refusé ; expiration et effacement fonctionnent |
| Code de BE-032 sur le nouveau schéma | tous les tests `trust` passent. Dans `accounts`, 10 échecs et 14 erreurs dus au montage (l'ancien code ignore `trust_dispute` et ne peut pas vider la base de test) |
| Réglages | fenêtre 0 ou 59, limite négative ou non entière : démarrage refusé ; 60 et limite 0 acceptés |

### Unicité par personne, boutique et jour de confirmation
Vérifiée sous vraie concurrence, sans défaut : scan et SMS dans les deux ordres, avec compte ; passage sans compte puis connexion OTP réelle puis scan ; deux scans contre une saisie de code (25 fois) ; compte créé pendant la confirmation contre scan (20 fois) ; minuit. Un seul passage et un seul `transaction.confirmed` à chaque fois.

- **Rattachement en conflit :** la connexion réussit (200) et le passage reste confirmé, sans compte. Ce cas ne peut venir que d'une ligne sans empreinte écrite par l'ancienne API. Il n'est pas journalisé.
- **Empreinte posée par le scan :** absente des réponses et des événements, effacée le lendemain par la tâche périodique et à la suppression du compte. La saisie par le propriétaire répond de la même façon que le client ait scanné ou non.
- **Verrous :** compte puis transaction partout. 0 interblocage sur 30 courses « code ressaisi contre connexion », ni sur 25 courses mêlant rattachement, scan, code, saisie, expiration et suppression.
- **Verrou de contestation retiré :** sans effet ; 20 courses de trois décisions contre une suppression de compte donnent une seule décision.

### Points de la première revue
| Point | État |
|-------|------|
| M1 test instable | corrigé (code fixé) |
| M2 verrous et atomicité | corrigé : les six mutations sont tuées, rejouées ici |
| 3 interblocage | corrigé |
| 4 compte créé pendant la confirmation | corrigé (le jour est occupé) |
| 5 minuit | corrigé |
| 6 réglages | corrigé |
| 7 texte dans le SMS | accepté, inchangé |
| 8 retour arrière | corrigé (handoff §9) |
| 9 déploiement mixte | inchangé, documenté (§11) |

Autres mutations tuées : empreinte non posée au scan, jour non mis à la confirmation, contrainte d'unicité par numéro retirée, fenêtre minimale à 0.

### Problèmes restants
#### [MINEUR] 1. « Une seule demande en attente » sans test déterministe
- **Où :** `trust_one_pending_sms_per_phone` (`models.py`, migration 0002).
- **Observé :** sans la contrainte, la suite `trust` peut rester verte ; `test_simultaneous_initiations_keep_one_pending_transaction` n'a échoué que 6 fois sur 10.
- **Attendu :** un test d'insertion directe refusée, comme pour `trust_one_per_phone_shop_day`.

#### [MINEUR] 2. Suppression puis réinscription le même jour
- **Observé :** scan, suppression du compte, nouveau compte au même numéro, scan : deux passages confirmés le même jour. Existait depuis BE-032, conséquence de l'effacement de l'empreinte ; documenté (§11). À peser avant BE-041.

#### [MINEUR] 3. Texte libre résiduel dans le SMS (point 7)
#### [MINEUR] 4. Déploiement mixte (point 9)

### Avant la fusion
La branche est en conflit avec `main` depuis BE-040 : `apps/accounts/services.py` (garder les deux appels, `trust_services.erase_client_data` et `loyalty_services.erase_client_cards`) et `config/settings/base.py` (garder les deux ensembles de `ENUM_NAME_OVERRIDES`). Après résolution : régénérer le schéma et le client, relancer les contrôles.
