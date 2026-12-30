# Rapport QA BE-043 – backend

**Date :** 2026-12-30
**Commit examiné :** 4a8b43e (diff `f7119a7..HEAD`)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 2 · MINEUR : 4

La protection du numéro, l'unicité de l'envoi et les quotas tiennent. Le rejet porte sur le texte du SMS, qui annonce au client une validité de récompense fausse.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Solde après chaque passage (19 tests) | 61827c3 | 4a8b43e | oui |

Preuve d'échec initiale : oui, rejouée sur 61827c3 (19 erreurs sur 19). Toutes ont la même cause (`apps.loyalty.tasks` n'a pas `send_balance_sms`, posé par une fixture `autouse`) : voir m4. Les tests n'ont pas été modifiés entre les deux commits. Ni `skip` ni `xfail`.

### Mutations (copie hors worktree, `test_balance_sms.py`)
11 tuées sur 14 : oubli du numéro (compte, suppression), lecture sans effacement, crédit retiré ignoré, quota retiré (chacun des deux chemins), quota ouvert si Redis tombe, durée de 48 h, numéro non chiffré, nom non nettoyé, erreur SMS non captée.
3 survivantes : récompense utilisée ou expirée annoncée ; panne Redis non captée dans `remember` ; panne Redis non captée dans `take` (voir M2).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests ciblés | `pytest apps/loyalty apps/core/tests -k "balance or credit or notification or reward"` | 193 réussis |
| Suite complète et couverture ≥ 90 % | non relancée (à la charge du demandeur) | non vérifié ici |
| Lint / format | `ruff check`, `ruff format --check` | OK |
| Typage | `mypy .` | OK (532 fichiers) |
| Sécurité | `bandit -r apps config` | aucun constat (avertissements `nosec` existants) |
| Audit des dépendances | `pip-audit` | non lancé (réseau) ; aucune dépendance modifiée |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | régénéré et comparé | identique |
| schemathesis, front, Playwright | sans objet (aucune route modifiée) | — |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Client sans application : SMS avec le solde après le passage (borné à un par jour, décision) | `test_a_client_without_an_account_gets_the_balance_by_sms`, `test_a_client_without_push_gets_an_sms` | oui |
| Pas de SMS si le push est disponible | `test_a_client_with_push_gets_no_sms` | oui |
| Contenu du message | `test_points_and_a_reward_to_collect`, `test_the_message_fits_in_one_sms` | non pour la récompense (B1) |
| Commande « SOLDE » | reportée en BE-043-a (décision) | — |

### Points vérifiés et conformes (tests exploratoires)
- Numéro : chiffré dans Redis, TTL ≤ 25 h, effacé à la lecture ; absent de l'outbox, du contexte des notifications, des arguments de tâche (identifiant de crédit seul) et des journaux testés. Effacé à la suppression du compte (Redis disponible). Compte créé entre le crédit et l'envoi : un seul SMS, rien de plus au rejeu.
- Unicité : 8 exécutions simultanées de `send_to_phone` donnent 1 SMS et 7 `no_phone` (sur fakeredis, pas sur un Redis réel). Notification reprise : le bail et le canal enregistré avant l'appel empêchent un second envoi (lecture du code).
- Quotas : le chemin sans compte puis le chemin avec compte, dans deux boutiques, donnent 1 SMS (`sms_quota` pour le second). Redis en panne : aucun SMS.
- Pannes : Redis en panne à la confirmation, le passage est crédité sans SMS ; broker en panne au moment de `delay`, le crédit reste acquis et le handler échoue pour être repris.
- Chaîne : `send_balance_sms` est enregistrée dans l'application Celery et routée vers `notifications` ; `LoyaltyConfig.ready` importe `events.py`.
- Abus : un SMS de solde suppose un passage confirmé (code reçu par le client, ou scan par son compte vérifié). Aucun moyen trouvé d'écrire à un tiers au-delà de BE-033, hormis ce message de plus après un code qu'il a lui-même dicté.
- Texte : un seul SMS GSM-7 avec un nom hostile et des valeurs extrêmes.

## 4. Problèmes

### [BLOQUANT] B1 – Le SMS annonce « valable 60 jours » à chaque passage, même à 2 jours de l'expiration ou après
- **Où :** `backend/apps/core/notifications/templates.py:52-53` ; `backend/apps/loyalty/balance_services.py:52` (`status=UNLOCKED`, sans regarder `unlocked_at`).
- **Observé :** récompense débloquée le 2027-01-01, expirant le 2027-03-02.
  - Passage du 2027-02-28 : « 4 tampons sur 3. Une récompense vous attend, valable 60 jours. » Il reste 2 jours.
  - Passage du 2027-04-01, avant que la tâche d'expiration ait traité la ligne : « 5 tampons sur 3. Une récompense vous attend, valable 60 jours. » La récompense est expirée et `use_reward` la refuse.
- **Attendu :** ne jamais annoncer une récompense expirée (même filtre que `usable_rewards` : `unlocked_at > now - REWARD_VALIDITY`) ; donner la date limite (« jusqu'au 02/03 »), ou ne rien dire de la durée. Toujours un seul SMS.
- **Conséquence :** le client croit disposer de 60 jours et perd sa récompense, sur la foi d'un SMS de la plateforme.
- **Reproduire :** programme à 3 tampons ; sous `freeze_time("2027-01-01")`, `visits(shop, client, count=3)` puis envoi ; sous `freeze_time("2027-02-28")`, un passage de plus puis envoi ; lire `InMemorySmsSender.sent[-1].message`.

### [MAJEUR] M1 – Numéro gardé 25 h alors qu'aucun SMS de solde ne partira
- **Où :** `backend/apps/trust/services.py:190` (`remember` sans condition) ; `backend/apps/loyalty/balance_services.py:72-74` (retour `cancelled` sans effacer) ; `_expire` n'efface pas.
- **Observé :** après le traitement complet, la clé `trust:visit:phone:*` subsiste : boutique sans programme de fidélité (0 crédit, 1 numéro gardé) ; passage annulé avant l'envoi ; demande expirée. Même chose, à la lecture du code, pour une vitrine fermée.
- **Attendu :** la décision autorise à garder le numéro « jusqu'à l'envoi du solde ». Quand il est établi qu'il n'y en aura pas, l'effacer (après `credit_visit` sans crédit, au retour `cancelled`, à l'expiration ou à l'annulation), ou ne pas le garder pour une vitrine sans programme actif. La borne de 25 h est respectée : c'est un défaut de minimisation, pas une fuite.
- **Reproduire :** confirmer un passage par SMS dans une vitrine sans programme, relayer les événements, puis `scan_iter("trust:visit:phone:*")`.

### [MAJEUR] M2 – Deux garanties sans test : panne Redis non bloquante, récompense non disponible non annoncée
- **Où :** `backend/apps/trust/visit_phones.py:35` et `:50` ; `backend/apps/loyalty/balance_services.py:52`.
- **Observé :** remplacer `except redis.RedisError` par `except KeyError` dans `remember` ou dans `take`, ou retirer le filtre de statut des récompenses, ne fait échouer aucun test. Dans `remember`, la régression ferait échouer la saisie du numéro par le professionnel, après la mise en file du code.
- **Attendu :** un test de `initiate_by_sms` et de la confirmation avec Redis du magasin de numéros en panne ; un test « récompense utilisée ou expirée : le SMS n'en parle plus » (à écrire avec B1).

### [MINEUR] m1 – Suppression du compte pendant une panne Redis : le SMS part quand même
- **Où :** `backend/apps/trust/visit_phones.py:62` ; `balance_services.send_to_phone` ne regarde pas le compte de la carte.
- **Observé :** passage confirmé, tâche en file, Redis en panne le temps de la suppression puis rétabli : `send_to_phone` renvoie `sent` vers le numéro du compte supprimé. Fenêtre très étroite.
- **Attendu :** renoncer si la carte appartient à un compte supprimé.

### [MINEUR] m2 – Passage annulé entre la demande de notification et l'envoi : ancien solde envoyé
- **Où :** `balance_services.py:64` (contexte figé à la demande), chemin avec compte.
- **Observé :** contestation acceptée après `notify` : SMS « 1 tampon sur 3 » alors que la carte est à 0. Les reprises du push peuvent élargir la fenêtre à une quinzaine de minutes.

### [MINEUR] m3 – « 4 tampons sur 3 »
- **Où :** `templates.py:50-51`. Les tampons en trop sont gardés (décision), mais la formule se lit mal. Proposer « vous avez 4 tampons (récompense à 3) ».

### [MINEUR] m4 – Phase rouge peu informative
- Les 19 tests échouent sur la même erreur de fixture : aucun comportement n'a été vu échouer pour sa propre raison. Le handoff le dit ; il n'en reproduit pas la sortie.

## 5. Tâches de suivi proposées
- Permettre au client de refuser les SMS de solde (limite notée dans le handoff, à trancher avec l'utilisateur).
- Rejouer le test de simultanéité sur un Redis réel.

## 6. Non vérifié
- Suite complète, couverture globale, `pip-audit`.
- Worker et broker réels (enregistrement et routage vérifiés par l'application Celery, pas par un worker en marche).
- Redis réel (panne simulée par substitution du client).
- Fournisseur SMS réel : aucun SMS envoyé.
