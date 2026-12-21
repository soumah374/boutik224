# Rapport QA BE-014 – backend

**Date :** 2026-12-21
**Commit examiné :** ba12a14 (branche `feat/BE-014-fournisseur-sms`, 5 commits au-dessus de origin/main b21a7ea)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 5

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Adaptateurs HTTP (succès, 5xx, timeouts, classification, statuts) | 0e34075 | 0230d99 | oui |
| Composite : bascule, budget, coupe-circuit | 0e34075 | 72120b1 | oui |
| `send_sms`, `SmsLog`, statuts, tâche Celery, admin, config prod | 0e34075 | f4bebda | oui |

Preuve d'échec initiale présente et cohérente : **oui**. Reproduit en extrayant 0e34075 : `128 failed, 587 passed, 2 warnings, 7 errors`, identique au handoff. Répartition : test_sms_adapters 77, test_sms_dispatch 14, test_sms_failover 14, test_sms_configuration 14, test_sms_admin 3, test_otp_sms_failover 4, plus 1 test_otp_configuration et 1 test_metrics ; 7 ERROR (test_metrics 3, test_openapi 4). Les échecs sont par assertion sur le comportement ; les 7 ERROR (et quelques échecs de configuration) viennent de `config.settings.prod`, qui lit encore `SMS_SENDER` : cause de configuration, mais c'est bien l'absence du comportement attendu (prod acceptant `SMS_PROVIDERS`). Acceptable. Aucune erreur de collecte. Les tests de couverture complémentaires ajoutés après le code sont dans les commits feat (signalé dans le handoff).

Tests existants modifiés (`git diff origin/main...HEAD -- '*tests*'`) : adaptations de signature (`purpose`), de cible de monkeypatch, `django_db` module, config prod. Aucun test supprimé (hors le test de sélection par `SMS_SENDER`, remplacé par `test_sms_configuration.py`), aucun `skip`/`xfail` ajouté. Anti-énumération BE-011 : l'assouplissement (0 requête -> même nombre de requêtes dans les deux cas, aucune lecture de `accounts_user`) est justifié : l'écriture de `SmsLog` est identique pour compte connu/inconnu (même INSERT, même `recipient_hash` calculé), la réponse et les en-têtes restent comparés strictement. Garantie préservée (nombre ET nature des requêtes testés ; timing identique par construction).

Essai de mutation (copie dans le conteneur, dépôt intact, tout restauré) :
| Mutant | Résultat |
|---|---|
| bascule neutralisée (re-raise sur erreur temporaire) | tué (test_5xx_of_primary_falls_back...) |
| 5xx classé définitif | tué |
| timeout non transmis à requests | tué (test_timeout_of_primary_falls_back) |
| erreur définitive qui bascule | tué |
| `allow_redirects=True` | tué |
| budget de temps neutralisé | tué |
| seuil du coupe-circuit `>` au lieu de `>=` | tué |
| 429 classé définitif | tué |
| `trust_env=True` | **survit** (M-2) |
| `max_retries=3` | **survit** (M-2) |
| `transaction.atomic()` retiré (plus de savepoint) | **survit** (M-1) |

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db` puis `scripts/ci_checks.sh all` (conteneur backend-api-1) | 729 passed, 2 warnings ; couverture 98,31 % (seuil 90) ; rien de désélectionné |
| Lint / format | `ruff check .` / `ruff format --check .` | OK, 238 fichiers formatés |
| Typage | `mypy .` | Success, 238 fichiers |
| Sécurité | `bandit -r apps config -x "*/tests/*"`, pip-audit | aucun problème ; No known vulnerabilities found |
| Migrations | `makemigrations --check --dry-run` ; migrate core 0002 puis core | No changes ; 0003 réversible (Unapplying/Applying OK) ; index `recipient_hash` et `(status, created_at)` |
| Contrat OpenAPI | `ci_checks.sh schema` | `openapi/schema.yml` à jour (aucun nouvel endpoint, aucun diff) |
| Bundle / Playwright | n/a (backend) | n/a |

Aucun appel réseau externe réel (tout via `responses`, plus un serveur local 127.0.0.1 pour les logs urllib3). Dépendances `requests`/`types-requests` : présentes, `uv.lock` à jour ; l'image doit être reconstruite (`make build`), noté au handoff.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Succès, un seul appel | test_sms_dispatch::test_success_with_primary_makes_one_http_call_and_writes_the_log | oui |
| 5xx du principal -> secondaire (vrais appels `responses`, composite réel) | test_sms_dispatch::test_5xx_of_primary_falls_back_and_log_keeps_both_attempts ; test_otp_sms_failover::test_primary_error_makes_the_otp_go_through_the_secondary | oui |
| ConnectTimeout/ReadTimeout -> bascule ; timeouts passés à requests | test_sms_dispatch::test_timeout_of_primary_falls_back ; test_sms_adapters::test_explicit_timeouts_... | oui |
| 4xx définitive : pas de bascule | test_sms_dispatch::test_definitive_4xx_...; test_otp_sms_failover::test_definitive_error_is_503... | oui |
| Tous en échec : `SmsAllProvidersFailedError`, 503 `otp_unavailable` sans fuite | test_sms_dispatch::test_all_providers_failing...; test_otp_sms_failover::test_all_providers_failing_is_503... | oui |
| Journal sans code/texte/numéro/clé (colonnes + logs DEBUG urllib3 réels) | test_otp_sms_failover::test_real_http_stack_logs_neither_...; test_sms_adapters::test_error_messages_never_contain_... | oui |
| Budget de temps, coupe-circuit (seuil, TTL, reset, Redis HS, tous ouverts) | test_sms_failover.py (horloge simulée) | oui |
| Statuts, tâche beat, lot, filtre 24 h | test_sms_dispatch.py, test_sms_adapters.py (mapping) | oui |
| Admin lecture seule | test_sms_admin.py | oui |
| Config prod (memory/dev_file/inconnu/vide, valeurs manquantes, https) | test_sms_configuration.py, test_otp_configuration.py | oui (sauf valeur vide, M-3) |

## 4. Problèmes

### [MAJEUR] M-1 Savepoint du `SmsLog` non couvert par un test
- **Où :** `apps/core/sms_service.py` (`_write_log`, `transaction.atomic()`), `apps/core/tests/test_sms_dispatch.py:138`
- **Observé :** retirer `transaction.atomic()` laisse les 342 tests verts (mutant survivant). Le test simule la panne en remplaçant `SmsLog.objects.create` par une exception Python, ce qui ne casse pas la transaction PostgreSQL.
- **Attendu :** un test dans un `transaction.atomic()` appelant, provoquant une vraie erreur SQL (ex. violation de contrainte/valeur trop longue) dans `_write_log`, puis une requête SQL valide dans la même transaction. Le code est correct aujourd'hui, mais la garantie « n'annule pas la transaction appelante » (demandée au handoff §6) n'est protégée par rien.
- **Reproduire :** supprimer l'`atomic` dans une copie, lancer `pytest apps/core/tests apps/accounts/tests/test_otp_sms_failover.py`.

### [MAJEUR] M-2 `trust_env=False` et `max_retries=0` non vérifiés par les tests
- **Où :** `apps/core/sms_adapters.py` (`_call`), `test_sms_adapters.py:77`
- **Observé :** `trust_env=True` et `max_retries=3` survivent. Le test nommé « ...no_redirect_no_proxy » ne vérifie que timeout et `verify`. Avec `responses` les retries urllib3 ne s'exercent pas. Risque réel : un proxy d'environnement ou des retries implicites (double SMS, dépassement du budget) réintroduits sans alerte.
- **Attendu :** tests qui monkeypatchent `HTTPAdapter`/`Session` pour asserter `trust_env is False` et `max_retries.total == 0` (ou une variable `HTTPS_PROXY` positionnée et vérifiée non utilisée ; test avec serveur local qui répond 503 et compte les connexions : 1 seule), et un test de `allow_redirects` explicite.
- **Reproduire :** mutant `session.trust_env = True` ou `max_retries=3` : 342 passed.

### [MAJEUR] M-3 La production accepte une clé d'API ou un expéditeur VIDE au démarrage
- **Où :** `config/settings/prod.py` (boucle `env(f"{_prefix}_API_KEY")` / `_SENDER_ID`)
- **Observé :** `SMS_AGGREGATOR_API_KEY=` (défini mais vide) -> import de `config.settings.prod` réussi (`SMS_PROVIDERS == ['aggregator']`). L'erreur n'apparaît qu'au premier envoi (`HttpSmsProvider._required`), i.e. 503 sur tous les OTP en production. Le handoff (§8) affirme « La production refuse de démarrer sans eux ». Seule la variable absente est testée (`test_prod_requires_the_values_of_every_listed_provider`). Les timeouts (<=0) ne sont pas non plus validés au démarrage.
- **Attendu :** prod.py refuse les valeurs vides (message citant le NOM de la variable, jamais la valeur) + test ; idéalement valider aussi les timeouts.
- **Reproduire :** `SMS_PROVIDERS=aggregator SMS_AGGREGATOR_BASE_URL=https://x.test SMS_AGGREGATOR_API_KEY= SMS_AGGREGATOR_SENDER_ID=B ... DJANGO_SETTINGS_MODULE=config.settings.prod python -c "from django.conf import settings; print(settings.SMS_PROVIDERS)"`.

### [MAJEUR] M-4 Classification : toute 4xx « définitive » (dont 404/400/422 dus à NOTRE configuration) ne bascule pas
- **Où :** `apps/core/sms_adapters.py` (`_raise_for_status`, `_PROVIDER_SIDE_4XX`)
- **Observé :** le critère littéral (« si le fournisseur principal répond en erreur, l'envoi passe par le secondaire ») n'est tenu que pour 5xx, 3xx, 401/402/403/408/425/429, timeouts et réseau. Un 404 (mauvais `BASE_URL`/chemin), un 400/422 causé par un `SENDER_ID` non homologué chez le principal bloquent l'envoi alors que le secondaire fonctionnerait ; l'OTP répond 503. Le choix (pas de second SMS payé pour un numéro refusé) est défendable et documenté, mais il est lié à des contrats hypothétiques : à réexaminer avec les vrais fournisseurs. Note : 401/403/429/408 traités en temporaire est pertinent ; 3xx temporaire est cohérent (redirection non suivie) ; risque de double SMS sur ReadTimeout accepté et documenté (même code OTP) ; exception inattendue = temporaire, type seul journalisé : OK.
- **Attendu :** décision produit à consigner : soit basculer aussi sur 404/400/422 tant qu'un seul fournisseur a refusé (sans compter comme échec du circuit), soit conserver et alerter sur `http_4xx` répétés (métrique/alerte). Tâche de suivi, non bloquante vu l'avertissement explicite du handoff.

### [MINEUR] m-1 Reste de `SMS_SENDER` dans un test
- **Où :** `apps/accounts/tests/test_jwt_configuration.py:21` (`"SMS_SENDER": "apps.sms_provider.Real"`)
- **Observé :** variable supprimée par la tâche, plus aucun effet (le fixture autouse fournit `SMS_PROVIDERS`). Les autres occurrences ne sont que dans les handoffs BE-011/012 historiques ; `.github/`, `compose.yaml`, code : aucune référence.
- **Attendu :** retirer la ligne (ou l'aligner sur `SMS_PROVIDERS`).

### [MINEUR] m-2 Rafraîchissement des statuts : risque de famine
- **Où :** `apps/core/sms_service.py` `refresh_pending_statuses` (tri `status_checked_at ASC NULLS FIRST`)
- **Observé :** si le fournisseur répond en erreur, `status_checked_at` n'est pas mis à jour ; plus de 100 envois en erreur persistante occupent le lot à chaque passage pendant 24 h et affament les autres. Pas testé.
- **Attendu :** horodater la tentative (colonne ou mise à jour de `status_checked_at`) même en cas d'erreur, + test.

### [MINEUR] m-3 Coupe-circuit : INCR/EXPIRE non atomiques
- **Où :** `apps/core/sms_failover.py` `record_failure`
- **Observé :** un arrêt entre `incr` et `expire` laisse un compteur sans TTL (échecs cumulés indéfiniment, ouverture tardive intempestive). Impact faible.
- **Attendu :** `SET NX EX` puis `INCR`, ou pipeline/Lua.

### [MINEUR] m-4 `refresh_sms_status` ne rattrape pas les exceptions inattendues d'un fournisseur
- **Où :** `apps/core/sms_service.py` (`except (SmsDeliveryError, ImproperlyConfigured)`)
- **Observé :** l'exception d'un fournisseur (ex. `DevFileSmsSender`, bug d'adaptateur) interrompt toute la passe de `refresh_pending_statuses`. Le docstring promet « jamais d'exception ».
- **Attendu :** attraper `Exception` en journalisant le type seul, + test.

### [MINEUR] m-5 Rouge : 7 ERROR de configuration
- Voir §1 : acceptable, mais le rouge aurait pu mettre à jour prod.py d'abord dans un commit séparé pour garder des échecs purement par assertion.

## Vérifications complémentaires (sans constat)
- Fuites : `SmsLog` ne contient que `purpose`, `provider`, `provider_message_id`, `status`, `recipient_hash` (blind index), `recipient_hint` (« **56 », acceptable), `attempts` (provider/outcome/http_status/durée/error_type), `error_type`. Messages d'exception sans texte/numéro/clé/corps de réponse (test paramétré). Logs DEBUG avec vraie pile urllib3 testés. Clé d'API uniquement en en-tête.
- HTTP : HTTPS exigé hors DEBUG (adaptateur et prod), `allow_redirects=False` (mutant tué), `max_retries=0` et `trust_env=False` dans le code (non testés, M-2), `verify` par défaut, identifiant de message encodé dans le chemin de statut (`quote`). URL issue de la configuration seule (pas d'entrée utilisateur : pas de SSRF).
- Budget : 2 x (2+4) = 12 s < budget 15 s ; test avec horloge simulée ; à garder inférieur au timeout gunicorn (30 s). Coupe-circuit : tous écartés -> on essaie quand même, Redis HS -> ignoré, seuil 0 -> off : testés.
- Admin : ajout/modification/suppression refusés, champs en lecture seule, POST 403 (tests). Suppression en masse : `has_delete_permission` faux retire l'action.
- Secrets : aucun dans le dépôt (valeurs factices de test, `compose.yaml` ne définit que `SMS_PROVIDERS=dev_file`, `.env.example` vide).
- Handoff : chiffres exacts (729 tests, 98 %, 12 s). Seule inexactitude : « la production refuse de démarrer sans eux » (valeurs vides, M-3). Aucun fichier hors périmètre ni code mort notable. Commits en français, `test` avant `feat`.
- Anti-énumération : ok (voir §1).

## 5. Tâches de suivi proposées
- M-1 : test de savepoint avec vraie erreur SQL dans une transaction appelante.
- M-2 : tests de `trust_env`, `max_retries`, aucun retry réel.
- M-3 : refuser valeurs vides et timeouts invalides dans prod.py, corriger le handoff.
- M-4 : décision produit sur les 4xx d'ordre « configuration » une fois les contrats réels connus ; alerte sur `http_4xx`/`http_4xx_provider`.
- m-1 à m-4 ci-dessus ; purge/rétention de `SmsLog` ; webhook d'accusé de réception ; métrique du taux de bascule ; recréer le worker et reconstruire l'image (`make build`).
