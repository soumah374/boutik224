# Rapport QA BE-046 – backend

**Date :** 2026-12-29
**Commit examiné :** 3bd445c (branche feat/BE-046-orange-money, `main` intégré, BE-030 comprise)
**Verdict en vigueur : APPROUVÉ** (contre-revue en fin de rapport)
Défauts restants : BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4 (m4, m6, n1, n2)

Les sections 1 à 5 décrivent la première revue (58a1b8c, 2026-12-28), qui s'était arrêtée avant le
verdict. Ses deux points en attente sont traités dans la contre-revue.

Règle appliquée (coordinateur) : le webhook est un signal, seule l'interrogation de l'opérateur fait
passer une commande à `paid`. « Signature fausse » se lit « authentification fausse ». Le protocole
Orange reste non vérifié contre toute documentation (adaptateur désactivé par défaut).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat/fix | Ordre respecté |
|--------------|-------------|-----------------|----------------|
| Suites QA BE-045 (verrous) | 966495b | code déjà là (preuve par mutation) | sans objet |
| Références, anomalies, contraintes | f1eff34 | 09dde5c | oui |
| Interface et adaptateur Orange | 7711c87 | 49a7d42 | oui |
| Lancement, webhook, interrogation | 5822d2e, 5d9fefa | fbf07c7 | oui |
| Configuration de production | 93fe9a7 | 33ea5e9 | oui |
| Échec avant la réponse d'initiation | 8c862d8 | c4b8701 | oui |
| Webhook-signal, `notif_token`, chiffrement | 2158b38, f7ff743 | 17b089e | oui |
| Doublon d'échec | 5df7967 | 8996da9 | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur une copie : 2158b38
`130 failed, 190 passed, 2 errors` (identique au handoff), 8c862d8 `1 failed`, f7ff743
`131 failed`, 5df7967 `2 failed`. Les tests modifiés dans les commits `feat` le sont par le format
seulement (plus un `str()`, un `noqa` et une valeur factice de secret). La réécriture de
`test_webhook.py` (2158b38) suit le changement de règle et est déclarée.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 046 --cov` | 4917 passés, 2 ignorés, 9 échecs hors module (voir ci-dessous). Total 99 %, `payments/services.py` 97 %, `orange_money.py` 98 % |
| Suite en un processus | `pytest --create-db` sur une copie | **non vérifié** (arrêté avant le résultat) |
| Lint / format | `checks.sh 046` | OK |
| Typage | `checks.sh 046` | OK, 434 fichiers |
| Sécurité | `checks.sh 046` (bandit) | OK. `pip-audit` non lancé ; aucune dépendance modifiée |
| Migrations | `checks.sh 046` | aucun changement manquant |
| Contrat OpenAPI | `checks.sh 046 schema` | à jour ; ajouts seulement par rapport à la base. schemathesis non lancé |
| Essais temporaires | `qa_scratch/` (supprimé), dans une copie du conteneur | voir ci-dessous |
| Mutations manuelles | copie `/mut`, une à la fois | 49 mutations et 2 contraintes retirées ; 7 survivantes (M2, M3, m3) |

Essais sur le code non modifié :
- Courses webhook x interrogation x expiration x `mark_failed`, 15 tours : 15 commandes payées, 15
  événements, jetons effacés.
- 4 `/pay/` simultanés, 5 tours : un seul appel à l'opérateur par commande.
- Jeton de paiement, `notif_token`, secrets client et marchand, jeton d'accès : absents des logs
  (niveau DEBUG) et des réponses essayées. Aucun admin Django ni Sentry dans le module ou le dépôt.
- Rotation des clés : les deux colonnes sont rechiffrées, lisibles avec la nouvelle clé seule.
- Corps hostiles (vide, formulaire, entier de 6000 chiffres, imbrication de 16 Kio) : 400 ou 401,
  aucun 500.
- Commande réellement `expired` : `SUCCESS` la paie, `FAILED` efface les jetons, une référence
  arrivée tard est enregistrée.
- Sans jeton, sur une commande sans empreinte : 401, aucune anomalie.

Points demandés sans défaut constaté : aucune voie du webhook ou de `/pay/` vers `paid` sans
interrogation réussie (`mark_paid` n'est appelé sur notification que pour une commande déjà payée) ;
quota d'interrogation consommé seulement par des notifications authentifiées, donc un tiers sans
jeton ne peut pas bloquer un vrai paiement ; adresse cliente via `TRUSTED_PROXY_COUNT` ; aucun appel
HTTP dans une transaction au lancement ; URL construites depuis la configuration ; événement unique ;
numéro du payeur jamais lu.

**Échecs hors module.** La suite découpée en 3 parts donne bien 9 échecs, tous dans
`listings/tests/test_listing_publication.py`. La cause annoncée (registre des consommateurs) et la
correction par la fixture de 8c19b5a **ne sont pas confirmées** par cette revue, pas plus que le
comportement en un seul processus.

**M1, M2 et mineurs de BE-045 :** soldés. Les mutations des deux verrous, de `skip_locked`, de
l'anomalie inexploitable, de l'`IntegrityError`, du quota sans Redis et des contraintes d'état font
échouer un test. Réserve : M3 (référence tardive sur commande expirée).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Notification valide, commande payée après interrogation | `test_webhook.py`, `test_status_refresh.py` | oui |
| Authentification fausse : rejet et alerte | `test_webhook.py` (jeton, commande inconnue, source) | oui, voir M2 |
| Montant, devise, référence faux : rejet et alerte | `test_webhook.py`, `test_references.py` | oui |
| Notification dupliquée sans effet | `test_webhook.py` (succès, échec, simultanés) | oui |
| Lancement, refus, délai, réponse illisible | `test_payment_start.py`, `test_orange_money.py` | oui |
| Secrets chiffrés et effacés | `test_secrets.py` | partiel, voir M3 |
| Configuration absente ou complète en production | `test_prod_settings.py` | oui |
| Interface utilisable par MTN | `test_provider_interface.py` | oui |

## 4. Problèmes

### [MAJEUR] M1 – Une liste d'adresses avec des espaces refuse le vrai opérateur
- **Où :** `backend/apps/payments/services.py`, `_source_allowed` ; `config/settings/base.py`
  (`ORANGE_MONEY_ALLOWED_IPS`) ; `prod_checks.py`, `validate_networks`
- **Observé :** `env.list` garde les espaces. Avec `203.0.113.0/24, 198.51.100.0/24`, le démarrage
  est accepté (`validate_networks` fait `strip()`), mais à l'exécution `ip_network(" 198...")` lève
  `ValueError` : une notification venant du second réseau reçoit 403 `forbidden_source`. Le paiement
  n'est pas confirmé tant que BE-049 n'existe pas.
- **Attendu :** éléments nettoyés à la lecture du réglage, même interprétation au démarrage et à
  l'exécution, avec un test.
- **Reproduire :** les deux réseaux ci-dessus, `deliver(..., REMOTE_ADDR="198.51.100.9")` : 403 ;
  depuis `203.0.113.5` : 200.

### [MAJEUR] M2 – La garde « aucune empreinte » de l'authentification n'est protégée par aucun test
- **Où :** `services.py`, `_notified_order` : `or not stored`
- **Observé :** la retirer laisse les 326 tests verts. `compare_digest("", "")` est vrai : une
  notification sans jeton serait alors acceptée pour toute commande pas encore lancée (énumération,
  anomalies créées par un anonyme). Le code actuel est correct.
- **Attendu :** un test « commande sans empreinte, notification sans jeton : 401, rien d'écrit ».
- **Reproduire :** remplacer la condition par `if not hmac.compare_digest(received, stored):` puis
  `pytest apps/payments`.

### [MAJEUR] M3 – Les commandes réellement expirées ne sont pas testées (effacement, référence tardive)
- **Où :** `services.py`, `_settle_failure` (branche `EXPIRED`) et `_record_initiation` ;
  `tests/test_secrets.py::test_an_expired_order_refused_by_the_operator_forgets_its_token`
- **Observé :** ce test ne fait qu'avancer `expires_at` : la commande est encore `pending`, elle passe
  `failed` et la branche `EXPIRED` n'est jamais exécutée. Retirer l'effacement de cette branche, ou
  ne plus enregistrer une référence sur une commande `expired`, laisse tout vert. Or c'est l'état
  normal après la tâche d'expiration. Le code actuel est correct.
- **Attendu :** ces tests passent par `expire_due_orders()` avant d'agir, et vérifient le statut.
- **Reproduire :** supprimer `order.initiation_reference = order.payment_url = ""` dans
  `_settle_failure`, puis `pytest apps/payments`.

### [MINEUR] m1 – Un signal authentifié au statut inconnu ne déclenche rien
`services.py`, `_process_notification` : `SUCCESSFULL` ou `TIMEOUT` avec un jeton valide reçoit 200
sans interrogation (0 appel). Le protocole n'étant pas confirmé, interroger pour tout statut non
`PENDING`, ou au moins journaliser et ne pas acquitter.

### [MINEUR] m2 – `payment_url` mal formée
`providers/orange_money.py`, `initiate` : `https://[bad` fait lever `ValueError` à `urlsplit`, d'où
un 500 sur `/pay/` (commande laissée `pending`) ; `https:foo`, sans hôte, est acceptée. Exiger un
hôte et traiter l'erreur comme une réponse inexploitable.

### [MINEUR] m3 – Protections sortantes et URL de retour sans test
Mutations survivantes : `allow_redirects=True`, `trust_env=True`, `max_retries=3`
(`providers/base.py`), et refus des paramètres ou fragment retiré de `validate_return_url`. Le cas
302 existant reste vert avec les redirections suivies, l'adresse cible n'étant pas simulée.

### [MINEUR] m4 – Notifications refusées sans aucun quota
Route publique sans throttle : 300 notifications à jeton faux donnent 300 réponses 401, chacune avec
une requête SQL et un log `ERROR` (dette déclarée). Limiter à la périphérie ou par adresse les seuls
refus, et baisser le niveau du log.

### [MINEUR] m5 – Le bac à sable est accepté en production
`validate_payment_provider` accepte `ORANGE_MONEY_COUNTRY=dev`, et la devise `OUV` n'est pas
contrôlée : des identifiants de test en production valideraient de vraies commandes sans argent. Les
refuser ou exiger un réglage explicite.

### [MINEUR] m6 – Double clic : message inquiétant
Un second `/pay/` pendant le premier appel reçoit 502 `payment_initiation_unknown` (constaté sur les
appels simultanés) alors que le lancement réussit. Le frontend doit bloquer le bouton et relire la
commande.

### Observations (non comptées)
- Une réponse de statut avec `amount` en `1000.0` ou `"1000.00"` donne `unusable_confirmation` et la
  commande n'est jamais payée. Choix prudent, à ajouter à la section 6 du handoff, qui ne le dit que
  pour la notification.
- Un `txnid` tout en chiffres (forme d'un numéro) serait conservé tel quel ; à vérifier sur le compte
  de test.
- `main` a avancé (BE-040) : fusion sans conflit ; relancer `make schema` et la suite après fusion.

## 5. Tâches de suivi proposées
- BE-046-a : M1, M2, M3, m2, m3 (petits correctifs et tests, avant toute configuration réelle).
- Avec BE-049 (préalable à la production) : m1, m4.
- Avant la production : m5, confirmation du protocole. Frontend : m6.

## 6. Contre-revue (3bd445c, 2026-12-29)

### TDD et rouge
`032617d` (tests seuls) précède `bd4ed04` (aucun test modifié). Rouge rejoué sur une copie de
`032617d` : `9 failed, 334 passed`, comme au handoff. Vert sur HEAD : `apps/payments` 343 passés.

### Suites des points relevés
| Point | Vérification | État |
|-------|--------------|------|
| M1 adresses avec espaces | scénario d'origine : les deux réseaux acceptés (503, opérateur en attente), tiers 403 ; mutation `strip` détectée | soldé |
| M2 commande sans empreinte | mutation `or not stored` : 2 échecs | soldé |
| M3 commandes expirées | les deux mutations (effacement, référence tardive) détectées | soldé |
| m1 statut inconnu | interrogation déclenchée ; retour à l'ancien filtre : 3 échecs | soldé, voir n1 et n2 |
| m2 `payment_url` | `https://[bad`, `https:foo`, `https://:443/x` : 502, commande `pending` ; 2 mutations détectées | soldé |
| m3 sorties et URL de retour | redirection, proxy, nouvelles tentatives, paramètres, fragment : 5 mutations détectées | soldé |
| m5 bac à sable | voir ci-dessous ; 3 mutations détectées | soldé |
| m4 refus sans quota | non traité | ouvert, non bloquant |
| m6 double clic | frontend | ouvert |

Mutations : 22 rejouées une à une sur `apps/payments`, 21 détectées, 1 survivante (n2).

### m1 : nouveau comportement, essayé
| Commande | Signal au statut inconnu | Résultat |
|----------|--------------------------|----------|
| échouée, jeton effacé | jeton valide | 200, aucun appel |
| payée | autre `txnid` compris | 200, aucun appel, aucune anomalie |
| expirée | opérateur SUCCESS | payée, un seul événement ; doublon sans appel |
| expirée | opérateur FAILED | 200, jeton effacé ; doublon sans appel |
| expirée | opérateur PENDING ou inconnu | 200, un appel par signal (sous quota) |
| en attente | opérateur PENDING, 8 signaux | 5 appels puis 429 |
| en attente | jeton, montant ou devise faux | 401 ou 400, aucun appel ; anomalie pour montant et devise |

Pas de boucle de notre côté : nous ne renvoyons rien, et les appels sortants sont bornés par le quota.
La réémission par l'opérateur après un 503 reste inconnue (protocole non vérifié).

### m5 : contournements
Refusés : `dev`, ` dev `, `DEV`, `Dev`, `OUV`, ` ouv `, `gnf` ; `SANDBOX` à `false`, vide, `0`, `no`.
Acceptés : devise vide, blanche ou ` GNF `. La valeur validée et la valeur utilisée concordent
(mêmes `strip()` et défaut GNF). Limite : la détection repose sur `dev` et « autre que GNF », valeurs
non confirmées ; des identifiants de test avec `gn` et GNF ne sont pas détectables.
Une liste d'adresses faite seulement de virgules et d'espaces vaut désormais « toutes » (avant :
démarrage refusé).

### m4 : acceptable avant fusion
Opérateur désactivé par défaut : 300 requêtes anonymes donnent 300 réponses 503, **0 requête SQL**,
600 lignes de log `ERROR`. Opérateur configuré, jeton faux : 300 réponses 401, 300 requêtes SQL,
300 `ERROR`, aucun appel sortant. Aucune somme ni donnée en jeu : non bloquant pour la fusion.
**Préalable à la production** (avec BE-049) : quota sur les refus ou limite à la périphérie, et niveau
`WARNING`. La présence d'une limite au proxy n'a pas été vérifiée.

### Règle centrale, sur le code intégré
- `mark_paid` n'a que deux appelants : `refresh_order_status` après une réponse « payé » portant notre
  `order_id`, et `_signal_on_paid_order`, réservé aux commandes déjà payées.
- Mutations détectées : paiement sans interrogation (29 échecs), second appel d'initiation (4), second
  événement (4), `order_id` non contrôlé (3), quotas par commande et par adresse (1 chacun).
- Essai avec un numéro dans la notification et dans la réponse de statut : numéro, `notif_token`,
  `pay_token`, secrets client et marchand, jeton d'accès absents des logs capturés (niveau DEBUG,
  appels HTTP simulés) et des réponses de `/pay/`, du webhook et de la commande. Événement :
  `{version, order_id}` seulement. Deux `/pay/` de suite : un appel.

### Intégration avec BE-030
- `apps/core` puis `listings/tests/test_listing_publication.py` dans un même processus : 2590 passés,
  2 ignorés. Les 9 échecs ont disparu.
- `payments.order_paid` n'a pas de consommateur : le boost (`boosted_until`, lu par la recherche)
  attend BE-048. Une commande payée n'active encore rien.
- Migrations : `payments` aller, retour à zéro, aller, puis retour à 0002 et aller ;
  `makemigrations --check` sans changement. BE-030 n'ajoute aucune migration `payments`.
- Schéma régénéré identique à `openapi/schema.yml` ; client TypeScript régénéré identique.
  Schéma : ajouts seulement par rapport à `main`, hors une phrase de description.
- Suite complète **en un seul processus**, commande de la CI (`pytest --cov
  --cov-fail-under=90`) : 5374 passés, 2 ignorés ; couverture totale 98,60 %,
  `payments/services.py` 98 %, `orange_money.py` 97 %.

### Problèmes restants
- **[MINEUR] n1** – `services.py`, `_process_notification` et `_enforce_webhook_quota`. Des statuts
  intermédiaires inconnus, jeton valide, consomment le quota de la commande (5 par 60 s) : un
  `SUCCESS` arrivant ensuite dans la fenêtre reçoit 429 et la commande reste `pending`. Reproduire :
  opérateur `PENDING`, 5 notifications `WHAT`, puis `SUCCESS`. Attendu : statuts réels confirmés sur
  le compte de test et ajoutés à `STATES` ; BE-049 reprend la commande.
- **[MINEUR] n2** – `services.py`, `_verify_signal` : remplacer `announced != PAID` par
  `announced == FAILED` laisse les 343 tests verts. Aucun test d'un statut inconnu sur une commande
  échouée au jeton effacé (attendu : 200, aucun appel ; le code est correct).
- **[MINEUR] m4** – voir plus haut.
- **[MINEUR] m6** – double clic : 502 `payment_initiation_unknown` pendant le premier appel ; le
  frontend doit bloquer le bouton et relire la commande.

Observation : dans `.env.example`, les deux délais sont commentés sur une même ligne ; la décommenter
telle quelle refuse le démarrage.

### Non vérifié
- Le protocole Orange Money (aucune documentation contractuelle ni compte de test) : l'adaptateur ne
  doit pas être configuré en production avant confirmation (handoff, section 6).
- schemathesis, `pip-audit` (aucune dépendance modifiée), `mutmut`, essais HTTP sur une API lancée.
- ruff, mypy, bandit : exécutés par le coordinateur sur HEAD, non relancés.

### Tâches de suivi
- BE-046-a : n1 (avec la confirmation du protocole), n2.
- Avec BE-049, préalables à la production : m4.
- Frontend : m6.
