# Rapport QA BE-030 – backend

**Date :** 2026-12-28
**Commit examiné :** 1d5ce04 (`feat/BE-030-recherche-geographique`, base `main`)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 3 · MINEUR : 4

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Recherche, filtres, tris, curseur, entrées hostiles, colonnes | b940c22 | fd1b5a7 | oui |
| Mot répété | ea731c9 | a03158d | oui |
| Synonymes des métiers | db53448 | 0994711 | oui |

Preuve d'échec initiale présente et cohérente : oui (b940c22 et db53448 ne contiennent que des tests). Le rouge n'a pas été rejoué. Les tests ajustés après le rouge (index, compte effacé) ne sont pas affaiblis. Aucun `skip` ni `xfail` ajouté. La correction d'isolation de `conftest.py` est saine.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `btest.sh 030 --cov` | 4 653 passés, 2 ignorés, aucun échec, couverture 99 % |
| Lint / format | `ci_checks.sh lint` | OK |
| Typage | `ci_checks.sh typecheck` | OK |
| Sécurité (bandit, audits) | `ci_checks.sh bandit`, `audit` | OK ; aucune vulnérabilité (1 exception déjà documentée) ; dépendances inchangées |
| Migrations | `ci_checks.sh migrations`, aller et retour sur 100 000 annonces | OK |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique au fichier commité |
| schemathesis (`/api/v1/search/` seul) | `schemathesis run ... --checks all` | partiel : limité par le débit (429), 5 cas, 3 erreurs réseau, 1 « échec » attendu (codes de référentiel inconnus refusés), aucune 500 |
| Bundle / Lighthouse, Playwright | | sans objet |

### Vérifications exploratoires
- **Filtres et tris combinés :** 320 combinaisons (6 filtres, 5 tris, avec position et boosts) conformes ; pagination sans doublon ni trou pour les combinaisons jusqu'à 2 filtres.
- **Entrées hostiles :** 147 requêtes (NUL, NaN, inf, bornes, curseurs forgés aux limites d'int8), aucune 500.
- **Annonces publiques et compte supprimé :** après `anonymize_account` et traitement de l'événement, nom, titre et vecteurs sont vides, rien n'est cherchable.
- **Distances :** arrondies avant filtre, tri et réponse. La position d'une vitrine active est déjà publique sur `GET /shops/{id}/`.
- **Requêtes SQL :** 5 sans filtre, 18 avec 8 mots, 21 au plus observées ; indépendantes du nombre de résultats.
- **Métiers :** « plombier », « coiffeuse », « coiffeur », « couturière », « réparateur de téléphone » trouvent le bon métier. Les changements de métier ou de synonymes s'appliquent aussitôt (tests existants).
- **Mutations manuelles** (21, copie dans `/tmp`) : 19 tuées. « annonce supprimée visible » survit, sans effet observable (une annonce supprimée est archivée). « note sans nombre d'avis » survit (voir MINEUR 2). Pas de mutmut.

### Performance (100 000 annonces)
Base PostGIS séparée et temporaire, requête HTTP complète par le client de test, 3 passes, les trois verrous partagés des agents tenus pendant la mesure.

| Cas | 5 000 vitrines | 30 000 vitrines |
|-----|----------------|-----------------|
| Sans filtre | 37 à 286 ms | 47 à 270 ms |
| Distance seule | 434 à 793 ms | 402 à 582 ms |
| Mot fréquent et distance | 454 à 555 ms | 339 à 389 ms |
| 8 mots présents dans les noms de vitrines | 83 à 127 ms | 525 à 562 ms |
| Métier (« plombier ») | 20 à 27 ms | 51 à 54 ms |
| Pages 2 | 18 à 312 ms | 32 à 367 ms |

Critère « moins d'une seconde » rempli.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Résultats corrects selon les filtres | `test_search_filters.py` | partiel (MAJEUR 1 et 2) |
| Insensible aux accents | `test_text_search_ignores_accents_case_and_plural` | partiel (MAJEUR 3) |
| Moins de 1 s sur 100 000 annonces | mesure ci-dessus, `test_search_performance.py` | oui |
| Tri proximité, note, nouveauté, prix | `test_search_sort.py`, `test_search_pagination.py` | oui |
| Boost en tête dans sa zone | `test_search_sort.py` | oui |
| Requêtes SQL bornées | `test_query_count_does_not_depend_on_the_number_of_results` | oui |

## 4. Problèmes

### [BLOQUANT] La position de l'utilisateur et le texte cherché sont écrits dans les logs
- **Où :** `backend/config/settings/base.py:397` (`LOGGING`) et `backend/apps/core/log_filters.py:421` (`RedactingJsonFormatter`), rendu sensible par `GET /api/v1/search/`.
- **Observé :** pour toute réponse 4xx, `django.request` écrit le champ `request` avec l'URL complète. Sous gunicorn :
  `{"level": "WARNING", "name": "django.request", "message": "Not Found: /api/v1/search/", ... "request": "<WSGIRequest: GET '/api/v1/search/?q=plombier&lat=9.54512&lng=-13.67534&cursor=perime'>"}`
  Même chose en 400 ; `django.security.DisallowedHost` fait de même. Un curseur périmé (24 h) ou la limite de débit suffisent, sans entrée hostile. La 429 et la 500 n'ont pas été reproduites sur ce serveur ; Django les journalise par le même chemin.
- **Attendu :** ni position ni texte cherché dans les logs de l'application. Le handoff (sections 5 et 9) affirme que c'est le cas : c'est faux.
- **Reproduire :** lancer gunicorn puis `curl 'http://localhost:8000/api/v1/search/?q=plombier&lat=9.54512&lng=-13.67534&radius_km=500'` et lire la sortie.
- **Piste :** retirer le champ `request` (ou sa chaîne de requête) dans le formateur commun, avec un test sur la sortie réelle pour 400, 404, 429 et 500. La cause précède BE-030, mais BE-030 est ce qui met la position dans une URL.

### [MAJEUR 1] Les mots vides accentués sont exigés
- **Où :** `backend/apps/search/selectors.py:82` (`_words`) et configuration `french_unaccent` (`search/migrations/0001_french_unaccent.py:9`).
- **Observé :** `unaccent` passe avant la racinisation, donc « à » devient « a » et « même » devient « meme », que la liste des mots vides ne reconnaît plus. Ils deviennent obligatoires : « sac à main » ne trouve pas « Sac pour main », « coiffure à domicile » ne trouve pas « Coiffure domicile ».
- **Attendu :** les mots vides français sont ignorés, avec ou sans accent.
- **Reproduire :** publier « Coiffure domicile » (description vide), `GET /api/v1/search/?q=coiffure à domicile` : aucun résultat.

### [MAJEUR 2] Des mots de titres courants sont introuvables
- **Où :** `search_vector` (`listings/models.py`, `shops/models.py`) et configuration `french_unaccent`.
- **Observé :** l'analyseur PostgreSQL lit « a/b » comme un chemin et « a.b » comme un hôte. « Sacs/chaussures » n'est trouvé ni par « sacs » ni par « chaussures » ; « Robe/pagne » pas par « pagne » ; « Neuf.Occasion » pas par « occasion ». « iPhone-12 » n'est pas trouvé par « iphone 12 ». « Modèle2024 » n'est pas trouvé par « modele2024 » (`numword` n'est pas passé par `unaccent`).
- **Attendu :** chaque mot visible d'un titre permet de le retrouver.
- **Reproduire :** publier « Sacs/chaussures », `GET /api/v1/search/?q=chaussures` : aucun résultat.
- **Piste :** remplacer la ponctuation par des espaces dans l'expression des colonnes générées, et couvrir `numword`, `numhword`, `hword_numpart`. À faire avant fusion de préférence : après, cela demande une nouvelle réécriture des tables.

### [MAJEUR 3] Une requête en Unicode décomposé ne trouve rien
- **Où :** `backend/apps/search/selectors.py:51` et `:85` (`_WORD`, sans normalisation).
- **Observé :** « Électricien » envoyé en NFD (lettre puis accent combinant, cas d'un copier-coller) est coupé au niveau de l'accent : aucun résultat, alors que « electricien » trouve l'annonce.
- **Attendu :** `unicodedata.normalize("NFC", ...)` avant le découpage.
- **Reproduire :** `q=E%CC%81lectricien` sur une annonce titrée « Électricien ».

### [MINEUR 1] La limite de 8 mots compte les mots vides
`selectors.py:85` coupe avant de retirer les mots vides : « je cherche une robe de mariée pour ma fille » perd « fille ».

### [MINEUR 2] Le départage par nombre d'avis n'est pas protégé par un test
Supprimer `+ count` du tri par note ne fait échouer aucun test : dans `test_rating_sort_puts_shops_without_reviews_last`, l'ordre `-id` donne le même résultat. Créer la vitrine aux 30 avis avant celle aux 2 avis.

### [MINEUR 3] Le verrou des migrations bloque aussi les lectures
`listings/0006` réécrit la table sous `ACCESS EXCLUSIVE` : 4,3 s avec démarrage sur 100 000 annonces, soit environ 3 s de lectures et d'écritures bloquées (réécriture seule : 2,9 s ; index : 0,4 s). Le handoff ne parle que des écritures. Sans `lock_timeout`, la migration peut aussi faire la queue derrière une requête longue. À prévoir au déploiement.

### [MINEUR 4] Métiers courants sans résultat
« mécano » et « coiffeuse à domicile » ne renvoient rien sur des vitrines dont seul le métier correspond (le second par MAJEUR 1). À voir avec la validation des synonymes.

## 5. Incident pendant la revue
Le chargement de mesure de la QA a rempli le disque en mémoire (1,5 Go) du PostgreSQL partagé `btk-db` : `PANIC: No space left on device` à 18:04:04 UTC (heure du conteneur), redémarrage et reprise à 18:04:06. **Une suite d'un autre agent en cours à ce moment a pu échouer pour cette raison : à rejouer.** La base de mesure a été supprimée, la mesure refaite sur un conteneur séparé, supprimé ensuite. Le disque partagé reste presque plein (88 %, 183 Mo libres) du seul fait des bases de test accumulées.

## 6. Tâches de suivi proposées
- Test de non-régression commun : aucune chaîne de requête dans les logs, pour toutes les routes.
- Vérifier les journaux d'accès du proxy en production (position dans l'URL).
- Ménage des bases de test sur la base partagée des agents.
