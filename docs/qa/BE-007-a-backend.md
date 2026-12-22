# Rapport QA BE-007-a – backend

**Date :** 2026-12-22
**Commit examiné :** 31753f2 (branche `fix/BE-007-a-masquage-logs`, base main 80fe317)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| M1 : numéros percent-encodés masqués | 794d3a5 | c1b730b | oui |
| M2 : logs `get_task_logger` masqués et en JSON | 794d3a5 | 50dea6e | oui |

Preuve d'échec initiale présente et cohérente : oui (33 échecs / 16 verts au commit 794d3a5 ; les 16 verts sont des garde-fous : faux positifs, `%0A`, formes déjà couvertes). Le test de repli (formateur de secours) a été ajouté dans le commit fix ; il couvre une branche défensive, sans impact.

Mutations manuelles (copie de HEAD, hors dépôt) :
- retrait de `RedactionFilter` de l'ajout aux handlers : 2 tests échouent (`test_every_handler...`, `test_protection_is_idempotent`) ; le test de sortie reste vert car `RedactingJsonFormatter` masque aussi (défense en profondeur, voulu) ;
- retrait de `%2E/%2D` des séparateurs : 4 tests échouent.
Les tests vérifient donc bien le comportement.

## 2. Résultats automatiques (conteneur image `boutik-be001a`, base PostGIS dédiée, nettoyée)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --create-db --cov` | branche : 1045 passed, 1 failed (voir ci-dessous) ; main (80fe317) : 995 passed, 1 failed (même test) ; couverture totale 99 % ; `log_filters.py` 95 %, `celery_signals.py` 98 % (ligne 62 : branche de repli, couverte seulement via monkeypatch dans un autre chemin) |
| Lint / format | `ruff check . && ruff format --check .` | OK (254 fichiers formatés) |
| Typage | `mypy .` | Success, 254 fichiers |
| Sécurité | `bandit -r apps config -q -x '*/tests/*'` | aucun résultat |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | test `test_committed_schema_is_up_to_date` (dans la suite) | vert ; `openapi/schema.yml` non modifié |

Échec unique, préexistant et sans lien : `apps/shops/tests/test_qr_hardening.py::test_signature_vectors_are_frozen_with_the_test_key` (vecteur de signature QR figé différent : `7.1.CCfDwrjbZ0UsAeGt7-H3Pg` obtenu au lieu de `7.1.R6fmbhZwvxeQvZ5IKTPKVg`). Il échoue à l'identique sur main dans cet environnement ; il est à instruire côté BE-023 (voir suivi). La baseline « 7 échecs, 4 erreurs » annoncée par le développeur n'est pas reproduite : main = 1 échec.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| M1 formes encodées (`%2B`, `%2b`, `%20`, `%2E`, `%2D`, parenthèses, double encodage, `00224`, `224 `) | `test_encoded_phone_is_masked_in_url_text` (25 cas) | oui |
| M1 chemin, requête `django.request` réelle, `django.server`, args/extra | `..._path_segment`, `..._django_request_log_...`, `..._django_server_...`, `..._extra_and_args_...` | oui |
| Pas de faux positifs (ids, curseurs, GNF, indicatif étranger) | `test_encoded_urls_without_phone_are_left_intact` | oui |
| Pas de décodage / pas d'injection de lignes | `test_no_decoding_of_control_characters` ; idempotence | oui |
| M2 sortie JSON et masquée via vrai `setup_task_loggers` | `test_task_logger_output_is_json_and_masked`, `..._extra_and_exception_...`, `..._carries_request_id...` | oui |
| M2 tous les handlers protégés, sans doublon | `test_every_handler...`, `test_protection_is_idempotent`, `test_worker_logger_signal...`, `test_connect_registers_receivers_once` | oui |

## 4. Vérifications supplémentaires faites par la QA
- Simulation d'un worker avec la vraie app `config.celery` (`app.log.setup`) : `celery.task` a deux handlers (NullHandler, StreamHandler), tous deux avec `RedactingJsonFormatter` + `RequestIdFilter` + `RedactionFilter` ; le logger racine garde son unique handler (2 filtres) : pas de doublon. Sortie réelle : `{"... "name": "qa.probe", "message": "a [PHONE] u=/x?phone=[PHONE]&q=[PHONE]", ...}` ; `celery.app.trace` masque aussi `{'phone': '621234567'}`. `CELERY_WORKER_HIJACK_ROOT_LOGGER=False` garantit que le handler « console » existe au moment du signal (le formateur de référence est donc bien celui de LOGGING).
- Faux positifs testés en plus : `id=1234567890`, `cursor=NjIx...`, `amount=6%2C000%2C000`, `620 000 000 GNF`, `1 620 000 000 GNF`, `621%20000%20000`, `%2B2246212345678` (10 chiffres) : intacts. `%0A` jamais décodé.
- ReDoS : entrées de 50 000 répétitions (`%20`, `/`, `1 `) traitées en < 0,15 s.
- `Celery("...", set_as_current=False)` dans le test : n'altère pas l'app courante ; le fixture restaure handlers, `propagate` et niveau de `celery.task` ; la suite complète passe (aucun effet de bord observé).

## 5. Problèmes
### [MINEUR] Perte du préfixe `task_name[task_id]` dans les logs de tâche
- **Où :** `backend/apps/core/celery_signals.py:_protect_handlers`
- **Observé :** le `TaskFormatter` de Celery est remplacé par le JSON ; ni `task_name` ni `task_id` n'apparaissent dans les logs de `get_task_logger`.
- **Attendu :** acceptable pour ce correctif (masquage prioritaire, `request_id` conservé) ; mais le diagnostic en production gagnerait à avoir `task_name`/`task_id` en champs JSON.
- **Reproduire :** logger via `get_task_logger` dans une tâche et lire la sortie.

### [MINEUR] Triple encodage et formes déjà listées en m1 non masqués
- **Où :** `log_filters.py` (`_PCT = %(?:25)?`)
- **Observé :** `%25252B224621234567` n'est pas masqué (le double encodage l'est). Les formes laissées par le développeur (`621.234.567`, `6 21 23 45 67`, `0621234567`, 13 chiffres) restent visibles ; justification (conflit avec montants GNF et identifiants) recevable.
- **Attendu :** limite documentée (déjà dans la docstring) ; à ré-évaluer si un format réel apparaît dans les logs.

### [MINEUR] Faux positifs résiduels acceptés
- **Observé :** `ref/621/23/45/67` et `ts=...%3A621234567` sont masqués (séparateur `/` et `%XX` avant un numéro local de 9 chiffres commençant par 6). Sur-masquage sans risque de fuite ; à signaler pour ne pas déboguer à tort.

### [MINEUR] Test préexistant en échec sur main
- **Où :** `apps/shops/tests/test_qr_hardening.py::test_signature_vectors_are_frozen_with_the_test_key`
- **Observé :** échoue sur main et sur la branche (hors périmètre BE-007-a). Probablement dépendant de l'environnement (version de dépendance) ; à examiner avant la CI.

## 6. Tâches de suivi proposées
- Ajouter `task_name`/`task_id` aux logs JSON de tâche (filtre basé sur `celery.current_task`).
- Instruire l'échec du vecteur QR figé (BE-023) et le corriger ou le rendre indépendant de l'environnement.
- Vérifier le journal d'accès gunicorn en production (BE-001-a), comme indiqué dans le handoff.
