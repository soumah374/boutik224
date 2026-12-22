# Rapport QA BE-005-b – backend

**Date :** 2026-12-22
**Commits examinés :** f56bc53, a47ea65 (tests), 448e5aa (fix), 3eb124a (refactor du test), eae56c3 (docs), contre `origin/fix/BE-005-a-bus-evenements`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 2

Les deux constats visés sont corrigés pour ce que le handoff déclare (réception, succès, échec, retry sur `celery.worker.strategy` et `celery.app.trace`). La revue a toutefois trouvé, sur un vrai worker, deux fuites d'arguments que ce correctif ne couvre pas (M-1, M-2) : elles deviennent des tâches de suivi.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Arguments/résultat absents des logs Celery (M4) | f56bc53, a47ea65 | 448e5aa | oui |
| Test de masquage stable (M5) | f56bc53 (test paramétré) | aucun code de prod nécessaire | oui |

Rejeu de l'échec sur a47ea65 (copie jetable, code de prod de la base) : `4 failed, 19 passed`.
- `test_received_and_succeeded_logs_hide_task_arguments_and_result`, `test_failure_logs_hide_task_arguments`, `test_retry_logs_hide_task_arguments` échouent avec « 'Mamadou Diallo' apparaît dans les logs Celery ».
- `test_task_identity_stays_in_logs` passe (garde, déclaré).
- Le 4e échec est `test_stored_error_and_logs_hide_phone_numbers[0000...62100000]` (`assert '621' not in ...`). Il vient de ce que a47ea65 contient encore l'ancienne assertion : le rouge de M5 est reproduit (le handoff annonçait « 3 échecs, 1 réussite » pour M4 seul ; cohérent).
Preuve d'échec présente et cohérente : oui.

Test M5 modifié (`apps/core/tests/test_event_retry.py:244-270`) : les assertions portent maintenant sur `621 23 45 67`, `621234567`, `+224` (absents de l'erreur stockée et des logs), `[PHONE]` présent, identifiant journalisé. Pas d'affaiblissement sur les cas réalistes, mais voir m-1.

Mutations (copie jetable, `test_celery_log_redaction.py`) : toutes tuées.
| Mutation | Résultat |
|----------|----------|
| retirer `args` | 3 échecs |
| retirer `kwargs` | 3 échecs |
| retirer `return_value` | 1 échec (test de succès) |
| logger `celery.worker.strategy` seul retiré | 3 échecs |
| logger `celery.app.trace` seul retiré | 3 échecs |
| ne plus masquer `record.args` | 1 échec |
| ne plus masquer `data` | 3 échecs |

## 2. Résultats automatiques (Docker, pile `qa005b-*`, `openapi/` monté en `/openapi`)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov` | 939 passed, couverture 98 % (seuil 90) |
| Lint / format | `ruff check .` / `ruff format --check .` | OK / 254 fichiers formatés |
| Typage | `mypy .` | Success, 254 fichiers |
| Sécurité | `bandit -r apps config` (hors tests) | aucun constat |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `test_committed_schema_is_up_to_date` (dans la suite) | OK, schéma inchangé |
| Stabilité | 3 exécutions complètes, test Celery en tête | 939 passed ×3, aucun blocage ni effet sur les autres tests |

Pas de plugin d'ordre aléatoire installé (`pytest-randomly` absent). L'essai « test Celery en dernier » n'a pas été valide : `--ignore` l'a exclu (935 tests), ordre inverse non vérifié. Les tests voisins ne perdent pas le mode eager après le test Celery (il est lancé en premier, les 935 suivants passent).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| M4 réception/succès : args, kwargs, résultat masqués | `test_received_and_succeeded_logs_hide_task_arguments_and_result` | oui |
| M4 échec | `test_failure_logs_hide_task_arguments` | oui |
| M4 retry | `test_retry_logs_hide_task_arguments` | oui |
| Logs restent exploitables (nom, id), JSON valide | `test_task_identity_stays_in_logs`, `json_lines` | oui |
| Handler réel du worker | handler « console » de LOGGING ; vérifié aussi sur un vrai worker `celery -A config worker -l info` (broker Redis, settings dev) : la réception et le succès affichent `"args": "[REDACTED]"`, `"kwargs": "[REDACTED]"`, `return_value` masqué | oui |
| M5 test déterministe | `test_stored_error_and_logs_hide_phone_numbers[...]` (2 cas dont UUID « 621 ») | oui |

## 4. Problèmes

### [MAJEUR] M-1 – Tâche non enregistrée : le corps complet du message (arguments) est journalisé
`apps/core/log_filters.py:49-52` limite le masquage à deux loggers. Celery 5.7.0 journalise l'échec « Received unregistered task » via `celery.worker.consumer.consumer` avec « The full contents of the message body was: ... ».
Preuve (worker réel, tâche `apps.core.tasks.nonexistent_task` envoyée avec args `{phone, name, address, token}`) : le log contient `"name": "Mamadou Diallo"` et `"address": "Rue 12 Kaloum"` en clair ; seuls téléphone et jeton sont masqués par les regex. Cas réaliste lors d'un déploiement échelonné ou d'un renommage de tâche.
Attendu : aucun argument dans ce log (masquer le corps ou le logger `celery.worker.consumer.consumer` pour ce message). Pas de test.
Non BLOQUANT : les critères du handoff (strategy et trace) sont remplis, et M4 initial était déjà MAJEUR.

### [MAJEUR] M-2 – Les logs de `get_task_logger` ne passent pas par le handler « console » filtré
Preuve (worker réel, `-I` d'un module de test avec `get_task_logger`, `CELERY_WORKER_HIJACK_ROOT_LOGGER = False`) : la ligne `[2026-12-22 14:09:12,179: INFO/MainProcess] qa005b.ok[...]: traitement pour +224 621 23 45 67 token=abc123secret` sort en texte brut, téléphone et jeton non masqués, hors JSON. Le worker pose son propre handler sur le logger de tâches ; le filtre `redact` n'y est pas.
Aujourd'hui aucune tâche applicative n'utilise `get_task_logger` (`grep` vide dans `backend/apps`) : latent, mais le moindre usage futur fuit. Attendu : filtre posé aussi sur ce handler (signal `after_setup_task_logger` ou configuration), avec test. Le test actuel ne le détecte pas, car il lit uniquement le handler « console ».

### [MAJEUR] M-3 – Écart déclaré : texte d'exception non masqué pour noms et adresses
`exc` (`safe_repr` de l'exception) reste journalisé, y compris dans `data` et le traceback. Preuve (worker réel) : `ValueError('échec pour Mamadou Diallo tel [PHONE]')` reste lisible. Écart documenté au handoff §5, mais c'est une exposition de données personnelles ; à traiter par une règle de rédaction des exceptions (lint, revue) ou un masquage du message de `ExceptionInfo`. Les valeurs locales ne sont pas affichées (`secret_local` absent des logs ; traceback Python standard).

### [MINEUR] m-1 – Assertions M5 par formes complètes
`test_event_retry.py:262-266` : une fuite partielle (`23 45 67` seul) ne serait plus détectée, alors que l'ancien `"621" not in` la détectait (de façon instable). Ajouter une assertion sur les fragments `23 45 67` serait plus strict.

### [MINEUR] m-2 – Chemin ETA invalide non testé
`celery/worker/strategy.py:188` (« Couldn't convert ETA ... req.info(safe=True) ») peut contenir les arguments (repr). Non déclenché avec `eta` en l'an 9999 (acceptée) ; chemin rare, non prouvé, à surveiller si M-1 est traité via un filtre générique.

## 5. Autres constats
- Fixture du test : restaure application Celery courante/par défaut et handlers racine ; aucun effet observé sur les autres tests, environ 7 s pour les 4 tests, aucune instabilité sur 3 exécutions.
- Pas de secret ni de donnée personnelle réelle dans le dépôt (valeurs factices).
- Nettoyage : pile `qa005b-*`, worktrees et scratchpad supprimés en fin de revue.
