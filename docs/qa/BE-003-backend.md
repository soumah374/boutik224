# Rapport QA BE-003 – backend (Format d'erreur, pagination et conventions d'API)

**Date :** 2026-12-21 (revue rétroactive, BE-003 réalisée en partie sous SETUP-01 puis complétée par des tâches ultérieures)
**Commit examiné :** 1a31384 (commits d'origine : tests 18ae115 et 7c6d8a3, code 7032608 et e76b12b ; `RateLimitedError` ajouté avec cc0ac2a, test 014001a)
**VERDICT : REJETÉ**
BLOQUANT : 2 · MAJEUR : 4 · MINEUR : 6

Périmètre : écart entre l'état du code et les critères de BE-003 (gestionnaire `{code, message, details}`, exceptions métier typées, pagination par curseur de 20, limitation de débit par défaut, préfixe `/api/v1`). La revue SETUP-01 n'est pas refaite. `docs/specs/` est absent du dépôt : l'Architecture §3.3 n'a pas pu être lue.

Les défauts ci-dessous sont décrits avec leur correction attendue. La tâche corrective BE-003-a (limitation de débit par défaut, 404/500 JSON, tests de pagination et de préfixe) est déjà au suivi (`docs/tasks/backend-status.md`, après BE-001-a). Son existence ne remplit pas les critères de BE-003 : le verdict porte sur l'état actuel du code.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Format d'erreur unique, DomainError | 18ae115 | 7032608 | oui |
| Pagination par curseur par défaut | 7c6d8a3 | e76b12b | oui |
| Quota dépassé : 429 + `Retry-After` (`RateLimitedError`) | 014001a | cc0ac2a | oui (via la tâche OTP) |

Preuve d'échec initiale présente et cohérente : partielle. Les ordres test puis feat existent dans l'historique, mais les fichiers ont ensuite été déplacés par le commit 088310f (« reoganisation du backend », message hors convention) : `git log` sur `apps/core/exceptions.py`, `pagination.py` et leurs tests ne remonte plus qu'à ce commit. L'ordre se reconstitue à la main avec les chemins `backend/core/...`. Je n'ai pas relu la sortie rouge du handoff SETUP-01.

Essai de mutation manuelle (mutmut non lancé), sur `test_exceptions.py` et `test_pagination.py` (13 tests, 0,6 s chacun) :

| Mutation | Résultat |
|----------|----------|
| `max_page_size` 100 -> 1000 | tué (assertion sur l'attribut, pas sur un comportement) |
| `page_size` 20 -> 25 | tué (idem) |
| `page_size_query_param` -> None | tué |
| `ordering` `-id` -> `id` | tué |
| `RateLimitedError.status_code` 429 -> 400 | tué |
| code `validation_error` -> `validation` | tué |
| 404 Django normalisé en ParseError | tué |
| `Retry-After` / en-têtes supprimés | tué (2 tests) |

Les 8 mutants sont tués. Les tests de pagination vérifient des constantes plutôt que le comportement (voir m-1).

## 2. Résultats automatiques
Phase 2 sur pile Docker isolée (projet `boutik-qa003`), commande lourde unique à la fois.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests ciblés | `pytest apps/core/tests/test_exceptions.py apps/core/tests/test_pagination.py` | 13 passés |
| Suite complète, couverture, lint, format, typage, bandit, pip-audit, migrations, schéma à jour | non relancés ici : établis sur le même commit 1a31384 par la revue BE-008 | 880 tests, couverture 98,44 %, tout OK (à citer, non vérifié par cette revue) |
| Tests exploratoires jetables | voir §4 (observations) | supprimés après usage (`backend/qa_scratch`, mutations annulées par `git checkout`, `git status` propre) |
| schemathesis | non lancé | non vérifié |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Gestionnaire `{code, message, details}` | `test_exceptions.py:29-36, 50-76` | oui |
| Exceptions métier typées | `test_exceptions.py:13-48, 90-94` | oui |
| Pagination par curseur (20), next/previous | `test_pagination.py:28-59` | partiel (m-1, M-3) |
| Limitation de débit par défaut | aucun | NON (B-1) |
| Préfixe `/api/v1` | aucun test ; 18 chemins du schéma tous sous `/api/v1/` ; aucune route d'API hors préfixe (observé : seuls `admin/`, `health/live/`, `health/ready/`, `metrics` en sont exclus) | oui, non testé (M-4) |
| 400 validation (`validation_error`, details par champ) | `test_exceptions.py:50-60` | oui |
| 401, 403, 404 via DRF | `test_exceptions.py:63-76` ; 401 observé : `not_authenticated`, JSON | oui |
| 409 exception métier | `test_exceptions.py:29-36` | oui |
| 429 | `RateLimitedError` testé (`:79-87`) ; `Throttled` natif jamais produit | partiel (B-1) |
| 404 hors DRF (URL inconnue) | aucun | NON (B-2) |
| 500 | aucun | NON (B-2) |
| 405, 406, 415, JSON illisible | observés en JSON au format commun (§4) ; 405 et `parse_error` testés dans `accounts/tests` | oui |

Les codes d'erreur sont en minuscules (`validation_error`, `not_found`), alors que le texte de la tâche écrit `VALIDATION_ERROR` et `NOT_FOUND`. C'est la convention assumée du projet (handoff SETUP-01, schéma `ErrorResponse`) : signalé, non compté comme défaut.

## 4. Problèmes

### [BLOQUANT] B-1 Aucune limitation de débit par défaut
- **Où :** `backend/config/settings/base.py:186-196` (dict `REST_FRAMEWORK` sans `DEFAULT_THROTTLE_CLASSES` ni `DEFAULT_THROTTLE_RATES`) ; `backend/apps/accounts/api/views.py:39, 109, 207, 284, 309, 364, 399, 484` (`throttle_classes = []`, sans effet puisqu'il n'y a pas de défaut).
- **Observé :** 200 requêtes consécutives sur `GET /api/v1/ref/communes/` (client de test, nombre borné) renvoient toutes 200 ; aucun 429. Les seuls quotas sont ceux de l'OTP (`apps/core/rate_limit.py`, `accounts/services.py`), propres à ces endpoints. Les routes `shops`, `me`, `refresh`, `verify` et les référentiels n'ont aucune limite.
- **Attendu :** la description de BE-003 exige une limitation de débit par défaut (anonyme et par utilisateur), cohérente avec `get_client_ip` et `TRUSTED_PROXY_COUNT` (valeur 0 par défaut : derrière un proxy non déclaré, toutes les IP se confondent). Le dépassement doit sortir au format commun avec `Retry-After`, et un test doit le prouver.
- **Reproduire :** boucle de 200 `GET` sur un endpoint public avec le client de test, vérifier l'absence de 429.
- **Correction attendue :** déclarer des classes et des taux par défaut, s'appuyer sur l'IP client calculée par `client_ip.py`, tester le 429 (code, `Retry-After`, format commun) pour anonyme et authentifié. Prévu dans BE-003-a.

### [BLOQUANT] B-2 404 et 500 hors des vues DRF en HTML, pas au format commun
- **Où :** `backend/config/urls.py` (aucun `handler404` ni `handler500`, aucun gabarit d'erreur).
- **Observé (settings de test, `DEBUG=False`) :**
  - `GET /api/v1/nope` : 404, `text/html`, page « Not Found » en anglais.
  - `GET /api/v1/ref/zzz/` : idem.
  - Exception non gérée dans une vue (`RuntimeError`) : 500, `text/html`, page « Server Error (500) » ; aucun détail dans le corps (bien), trace correctement journalisée par `django.request` au format JSON.
  - `Host` non autorisé : 400, `text/html`.
- **Attendu :** le critère « toute erreur (404, 500) suit le format commun » : JSON `{code, message, details}` pour toute URL sous `/api/`, y compris 500 sans fuite de détail avec la trace dans les logs. SETUP-01 avait signalé ce point (M-3) et demandé de le traiter avant la première tâche exposant des routes ; une quinzaine de routes existent aujourd'hui.
- **Reproduire :** `GET /api/v1/inconnu` avec le client de test ; lire `Content-Type` et le corps.
- **Correction attendue :** `handler404` et `handler500` JSON limités à `/api/`, 400 `DisallowedHost` JSON si pertinent, tests pour 404 hors DRF et 500 non géré (code, absence de fuite, journalisation). Prévu dans BE-003-a.

### [MAJEUR] M-1 `Throttled` natif et code du 429 non testés
- **Où :** `backend/apps/core/exceptions.py:63-64` (branche générique), `:71-81`.
- **Observé :** seul `RateLimitedError` (code `rate_limited`) est testé. Le handoff SETUP-01 annonce `throttled` pour le 429 ; il y aura deux codes pour la même situation dès que B-1 sera corrigé.
- **Attendu :** un seul code documenté pour 429, `Retry-After` testé aussi pour le `Throttled` de DRF.

### [MAJEUR] M-2 Erreurs de validation imbriquées et détails non dict non testés
- **Où :** `backend/apps/core/exceptions.py:35-38, 64`.
- **Observé :** aucun test sur un serializer imbriqué ou `many=True`. Une `APIException` à détail dict ou liste donnerait `str(exc.detail)` comme message (représentation Python) ; non observé car aucune vue actuelle ne la produit. Le message du `parse_error` expose le texte natif de Python en anglais (« JSON parse error - Expecting property name… »), non traduit, alors que les autres messages sont en français.
- **Attendu :** structure de `details` fixée et testée pour les cas imbriqués ; message `parse_error` en français sans détail du parseur.

### [MAJEUR] M-3 Pagination : cas limites non testés
- **Où :** `backend/apps/core/tests/test_pagination.py`.
- **Observé (comportement réel, observé avec 150 lignes) :** défaut 20, `limit=1000` plafonné à 100, `limit=0`, `limit=abc`, `limit=-1` retombent sur 20, curseur invalide `cursor=zzz` renvoie 404 `not_found` « Curseur non valide » au format commun, page 2 expose bien `previous`. Le comportement est correct mais aucun test ne le prouve : le plafond n'est testé qu'avec 3 lignes (inopérant), la taille par défaut que par la valeur de l'attribut, le curseur invalide, `limit` invalide et `previous` en page 2 pas du tout. Un curseur dont le préfixe est altéré peut rester accepté (200) : comportement standard de DRF, sans impact tant que les querysets sont filtrés par utilisateur, à garder en tête.
- **Attendu :** tests de comportement : plus de 20 lignes (défaut), plus de 100 lignes (plafond), `limit` invalide, curseur invalide, retour en arrière via `previous`.

### [MAJEUR] M-4 Pas de test sur le préfixe `/api/v1`
- **Où :** `backend/config/urls.py:10-14`.
- **Observé :** configuration correcte (voir §3) mais aucune garde automatique : une route d'API ajoutée hors `/api/v1/` ne ferait échouer aucun test.
- **Attendu :** test qui parcourt le résolveur et liste les routes hors `/api/v1/`, `admin/`, `health/`, `metrics`, `api/schema|docs|redoc`.

### [MINEUR] m-1 Tests de pagination par constantes
`test_pagination.py:28-35, 54-59` : assertions sur `page_size == 20` et `max_page_size == 100`. Les mutants sont tués, mais par la valeur de l'attribut ; préférer des assertions sur le nombre d'éléments renvoyés.

### [MINEUR] m-2 Constat BE-004 rappelé
La revue BE-004 a relevé qu'aucun test ne vérifie sur le schéma généré que les endpoints référencent `ErrorResponse` (`apps/core/api/schema_hooks.py` ne le fait que pour 401/403). Non répété ici ; le champ `details` est typé `object`, ce qui reste exact tant qu'il est toujours un dict.

### [MINEUR] m-3 `headers` mutable au niveau de la classe
`exceptions.py:23` : `headers: dict = {}` avec `noqa`, justifié mais fragile.

### [MINEUR] m-4 Branche `else` non couverte
`exceptions.py:65` : `pragma: no cover` avec le code générique `"error"` ; à supprimer ou tester.

### [MINEUR] m-5 Contrainte d'ordre de la pagination non documentée
`pagination.py:10` : `ordering = "-id"` suppose un champ `id` unique et stable sur tout modèle paginé. C'est le cas de `Device` (`accounts/selectors.py:10`). Les listes non paginées (`pagination_class = None` : santé, référentiels) sont justifiées (listes bornées et mises en cache) mais cette décision n'est écrite nulle part.

### [MINEUR] m-6 Historique et libellés
Commit 088310f sans type conventionnel ; le suivi indique « pas de rapport QA propre » (corrigé par ce rapport).

## 5. Points non vérifiés
- Architecture §3.3 (`docs/specs/` absent).
- Suite complète, couverture, lint, typage, audit, migrations, schéma : repris de la revue BE-008 sur le même commit, non relancés.
- mutmut non lancé ; schemathesis non lancé.
- Effet réel de `TRUSTED_PROXY_COUNT` derrière un proxy : lu dans `client_ip.py`, non éprouvé ; `prod.py` ne l'impose pas.
- CSRF : l'API n'utilise pas d'authentification par session, non testé.
- Le comportement 500 est celui des settings de test ; `prod.py` n'a pas été démarré (variables SMS exigées).

## 6. Tâches de suivi proposées
- BE-003-a (déjà au suivi) : limitation de débit par défaut (B-1), handlers 404/500 JSON (B-2), tests de pagination (M-3) et de préfixe (M-4). À ajouter à son périmètre : test de `Throttled` et choix d'un seul code 429 (M-1), détails imbriqués et message `parse_error` en français (M-2), garde `/api/v1` sur le résolveur.
- Après correction, nouvelle revue QA BE-003.
