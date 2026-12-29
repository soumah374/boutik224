# Rapport QA BE-030 – backend

> **Verdict en vigueur : APPROUVÉ** (revue des corrections de a86843c, en fin de document : 0 BLOQUANT · 0 MAJEUR · 3 MINEUR). Les revues précédentes portaient sur 1d5ce04 (rejet), b4ad9c6 (approbation) et 980b3e5 (rejet).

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

---

## Contre-revue

**Date :** 2026-12-28
**Commit examiné :** b4ad9c6 (corrections depuis 02bfadb, `main` 4c3d2c1 intégré)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 3

### Contrôles
| Vérification | Résultat |
|--------------|----------|
| TDD | rouges f0b69f9, 371e993, 1bda983 avant 75b0c8b et 6306043 (rouge non rejoué) |
| Suite complète avec couverture, sur b4ad9c6 | 4 907 passés, 2 ignorés, aucun échec, couverture 99 % |
| Lint, format, typage, bandit, migrations, schéma | OK (`checks.sh 030`) |
| Intégration de `main` | les réglages n'ajoutent que ceux de BE-030 ; schéma à jour |
| Mutations ciblées (8) | 6 tuées ; 2 survivent (message et trace non coupés par le filtre) car le formateur coupe une seconde fois : sans effet observable |

### Suivi des points de la première revue
| Point | Statut | Vérification |
|-------|--------|--------------|
| BLOQUANT, position et texte dans les logs | corrigé | gunicorn réel : 400, 404 (curseur, route), 405, 429, 500 (base absente, trace conservée), `DisallowedHost`, « Error handling request » (gthread et sync). Chemin, statut et trace lisibles, chaîne remplacée par `?[REDACTED]`, aucune ligne en double. Journal d'accès inchangé |
| MAJEUR 1, mots vides accentués | corrigé | « tissu à madina », « sac à dos » ; voir MAJEUR 1 et MINEUR 1 ci-dessous pour les mots qui se confondent |
| MAJEUR 2, découpage | corrigé | « – », « … », « «» », « \| », « ; », « 4/64Go », « 12V », « 12 pro », « A12/A13 » |
| MAJEUR 3, NFD | corrigé | requête et titre |
| MINEUR 1, limite de 8 mots | corrigé | test tué par mutation |
| MINEUR 2, départage par avis | corrigé | lecture du test modifié |
| MINEUR 3, verrou | corrigé | table tenue 15 s : échec après 5 s (`LockNotAvailable`), aucune colonne créée, relance réussie ; aller et retour sur 100 000 annonces, fonction supprimée au retour |
| MINEUR 4, « mécano » | corrigé | test |

Les deux tests existants modifiés ne sont pas affaiblis pour les chaînes de requête (elles disparaissent entièrement). Le décodage des numéros encodés reste couvert par les tests directs de `redact_text`, plus par un passage dans un logger.

**« coiffeuse à domicile »** ne trouve pas une vitrine par son seul métier : **acceptable**. La règle « tous les mots » est documentée dans le contrat et le handoff ; « à domicile » relèverait d'un attribut ou d'un filtre propre, à décider côté produit.

### [MAJEUR 1] « maïs » est introuvable
- **Où :** `backend/apps/search/migrations/0001_french_unaccent.py` (configuration `french_unaccent`) et `apps/search/selectors.py` (`_words`).
- **Observé :** `unaccent` transforme « maïs » en « mais », mot vide français : `to_tsvector('french_unaccent', 'maïs')` est vide. « Maïs » n'est trouvé ni par « maïs » ni par « mais » ; « farine de maïs » renvoie « Farine de blé ». Même effet sur « dés » (« Dés à jouer ») et « né ». Le défaut existait déjà sur 1d5ce04 : la première revue ne l'avait pas vu.
- **Attendu :** les mots vides sont retirés d'après leur forme écrite, avant le retrait des accents.
- **Reproduire :** publier « Maïs » (description vide), `GET /api/v1/search/?q=maïs` : aucun résultat.
- **Piste (essayée en SQL sur l'indexation seule) :** un dictionnaire `simple` (`STOPWORDS = french`, `ACCEPT = false`) puis `unaccent` puis un `french_stem` sans mots vides : « maïs » et « dés » sont gardés, « à » et « même » retirés. `_words` est à adapter. **À faire avant la mise en production** : ensuite, les colonnes générées devront être recalculées.

### [MAJEUR 2] Le tri par distance, tri par défaut avec une position, passe l'essentiel de son temps dans le JIT de PostgreSQL
- **Où :** `backend/apps/search/selectors.py` (requête de `search`) ; `jit` actif par défaut.
- **Observé :** même machine chargée (charge moyenne 35 à 49), mêmes 100 000 annonces et 5 000 vitrines, `GET /search/?lat=9.545&lng=-13.675`, 20 passes en alternant :

| `jit` | Médiane | Maximum |
|-------|---------|---------|
| on | 1 003 puis 854 ms | 2 331 puis 1 673 ms |
| off | 178 puis 118 ms | 333 puis 373 ms |

  `EXPLAIN ANALYZE` avec JIT : 1,1 à 1,3 s cumulées de compilation entre les processus, pour 0,8 à 0,9 s d'exécution.
- **Attendu :** moins d'une seconde avec une marge.
- **Piste :** désactiver le JIT pour les connexions de l'API (`OPTIONS`, `-c jit=off`) ou pour la requête (`SET LOCAL jit = off`), et l'indiquer au déploiement.

### [MINEUR 1] « été » (la saison) n'est plus cherchable
« Robe d'été » et « Collection été » ne sont plus trouvés par « été » ni « ete », alors qu'ils l'étaient sur 1d5ce04 : la liste `_UNACCENTED_STOPWORDS` écarte le mot.

### [MINEUR 2] La coupe de la chaîne de requête précède le masquage des numéros
`apps/core/log_filters.py`, `redact_log_text` : `?phone=621 23 45 67` (espaces non encodés) devient `?[REDACTED] 23 45 67`, alors que `redact_text` seul masquait tout le numéro. Masquer d'abord, couper ensuite. La coupe emporte aussi la suite d'un texte sans espace (`{"url":"/x?a=1","code":500}` perd `code`).

### [MINEUR 3] Une ligne de requête malformée laisse passer le texte
`GET /api/v1/search/?q=mot SECRET lat=9.5 HTTP/1.1` : `gunicorn.error` écrit `Invalid HTTP Version: 'SECRET lat=9.5 HTTP/1.1'`. Seul un client qui n'encode pas ses espaces est concerné.

### Performance
Conteneur PostGIS temporaire sans `tmpfs`, supprimé ensuite ; `btk-db` non utilisé. 100 000 annonces, requête HTTP complète, 3 passes. La machine n'était pas au repos (charge non relevée pour ce tableau).

| Cas | 5 000 vitrines | 30 000 vitrines |
|-----|----------------|-----------------|
| Distance seule | 525 à 1 001 ms | 477 à 618 ms |
| 8 mots dans les noms de vitrines, avec ou sans distance | 89 à 151 ms | 493 à 597 ms |
| Mot fréquent et distance | 146 à 167 ms | 351 à 488 ms |
| Métier (« plombier ») | 21 à 26 ms | 53 à 57 ms |
| Sans filtre | 34 à 263 ms | 41 à 230 ms |
| Pire de tous les cas, pages 2 comprises | 1 001 ms | 618 ms |

Critère « moins d'une seconde » tenu en conditions normales, avec une marge insuffisante pour la distance seule : sous forte charge, elle le dépasse (MAJEUR 2). Une première reprise à 20 passes, charge non relevée, a donné 1,2 à 4,5 s.

### Tâches de suivi proposées
- MAJEUR 1 et MINEUR 1 ensemble (configuration de recherche), avant la mise en production.
- MAJEUR 2 : JIT désactivé, mesure à refaire sur une machine au repos.
- MINEUR 2 et 3 : masquage des logs.

---

## Contre-revue finale

**Date :** 2026-12-29
**Commit examiné :** 980b3e5 (corrections depuis b4ad9c6, `main` 9ba2f4b intégré)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 2 · MINEUR : 3

### Contrôles
| Vérification | Résultat |
|--------------|----------|
| TDD, rouges rejoués | f9089e6 : 12 échecs ; 833443e : 4 échecs ; 47152a2 : 8 échecs ; raisons attendues, avant 4dfecee, 18b729f et 5a3182f |
| Tests modifiés | « été » retiré d'un cas de mots vides (changement voulu) ; 036d0f5 ne touche que la forme. Pas d'affaiblissement |
| Suite complète, lint, typage, bandit, migrations, schéma | non relancés (exécutés par le demandeur : 5 147 passés, 2 ignorés) |
| Intégration de `main` | `git show --remerge-diff e218451` vide ; diff 9ba2f4b..HEAD limité à BE-030 ; client TypeScript régénéré à l'identique |
| Migrations | base à l'état de `main`, puis branche : aller, `migrate search zero`, aller ; aucune erreur ; colonnes générées, dictionnaire et fonction présents |
| JIT | `SHOW jit` = `off` sur une connexion réelle ; `options` de l'URL conservées et prioritaires |
| Logs | gunicorn 27 réel, 8 requêtes dont 7 malformées : aucune saisie recopiée ; numéro à espaces masqué en entier ; temps linéaire (32 000 caractères : moins de 20 ms) |
| Mutations (6) | 5 tuées ; 1 survit (voir MINEUR 2) |

### Suivi des points de la contre-revue précédente
| Point | Statut |
|-------|--------|
| MAJEUR 1, « maïs » | corrigé pour « maïs » ; la correction crée le BLOQUANT ci-dessous |
| MAJEUR 2, JIT | corrigé |
| MINEUR 1, « été » | corrigé (sauf repli, voir BLOQUANT) |
| MINEUR 2, numéro à espaces | corrigé ; la coupe d'un JSON sans espace perd toujours la suite (MINEUR 3) |
| MINEUR 3, requête malformée | corrigé |

### Performance
100 000 annonces, 5 000 vitrines, base `btk030-db1` (amd64 émulé), charge moyenne 4 à 5, 7 appels par cas, médiane / maximum en ms.

| Cas | Page 1 | Page 2 | Requêtes SQL |
|-----|--------|--------|--------------|
| Distance seule | 405 / 563 | 777 / 880 | 6 |
| Rayon 2 km | 456 / 481 | 461 / 477 | 6 |
| Sans filtre | 77 / 476 | 86 / 96 | 5 |
| « dés » seul, avec position | 290 / 332 | 550 / 588 | 9 |
| Mot ambigu sans repli | 44 / 88 | 48 / 91 | 14 |
| Mot ambigu avec repli | 68 / 98 | 32 / 36 | 18 |
| 8 mots, dont 4 ambigus, repli | 60 / 60 | 61 / 99 | 30 |

Critère « moins d'une seconde » tenu. Requêtes SQL bornées.

### [BLOQUANT] « des » et « dés » sont confondus avec « de » : résultats faux
- **Où :** `backend/apps/search/migrations/0001_french_unaccent.py:15` (dictionnaire `boutik_french_stem` sans mots vides) et `backend/apps/search/selectors.py:122` (`_match_text`).
- **Cause :** la racinisation Snowball transforme « des » en « de » (`ts_lexize` : `des -> {de}`), et « dés » aussi après `unaccent`. L'index gardant désormais tous les mots, exiger « des » revient à exiger « de ».
- **Observé :**
  1. `q=dés` ou `q=des` renvoie toute annonce contenant « de » : « Dés à jouer », mais aussi « Sac de riz » et une annonce décrite « paire de sport ».
  2. `q=chaussures des enfants` trouve « Chaussures enfants » quand elle est seule. Dès qu'on publie « Chaussures pour enfants de 5 ans », **la première disparaît** des résultats. Sur b4ad9c6, les deux étaient trouvées.
  3. Quand le mode strict échoue, le repli retire tous les mots ambigus d'un coup : `q=robe des été` renvoie « Robe d'été » et « Robe d'hiver » (le filtre de saison est perdu à cause de l'article).
- **Attendu :** « des » entre deux mots n'écarte aucune annonce ; « dés » seul ne renvoie pas les annonces qui contiennent seulement « de ».
- **Reproduire :** publier « Chaussures enfants » (description vide) puis « Chaussures pour enfants de 5 ans » ; `GET /api/v1/search/?q=chaussures des enfants` ne renvoie que la seconde.
- **Pourquoi les tests passent :** le bruit employé (« Sac en cuir ») ne contient pas « de ».
- **Piste (non essayée) :** ignorer « des » et « ne » dès qu'un autre mot est présent ; empêcher la réduction de « des » en « de » (dictionnaire placé avant la racinisation) pour « dés » seul ; retirer les mots ambigus un par un. `search/0001` n'étant pas fusionnée, elle peut encore être modifiée.
- Le handoff (§12) annonce seulement que « « des » seul trouve aussi les textes contenant l'article « des » » : c'est inexact.

### [MAJEUR 1] Le repli des mots ambigus ignore le rayon
- **Où :** `backend/apps/search/selectors.py:130` (`strict.exists()`), le rayon n'étant appliqué qu'ensuite (`search`, ligne 213).
- **Observé :** « Sac en cuir » à 100 m et « Sac en cuir des ateliers » à 220 km : `q=sac des cuir&radius_km=5` renvoie une liste vide. La correspondance stricte, hors rayon, empêche le repli, puis le rayon l'élimine.
- **Attendu :** « Sac en cuir » est renvoyé. Le choix strict ou repli doit porter sur les mêmes filtres que la réponse.

### [MAJEUR 2] Régression : « où », « là », « sûr », « dû » deviennent obligatoires
- **Où :** `backend/apps/search/selectors.py:101` (le test `to_tsvector('french', word)` sur le mot accentué).
- **Observé :** « où », « là », « sûr », « dû », « çà » sont absents de la liste française de PostgreSQL. `q=chaussures là`, `q=où chaussures` et `q=chaussures sûr` ne trouvent plus « Chaussures femme » ; sur b4ad9c6, les trois la trouvaient.
- **Attendu :** ces mots restent ignorés (les ajouter à la liste des mots écartés).

### [MINEUR 1] Le mode strict ou repli peut changer entre deux pages
- **Où :** `selectors.py:130` ; le curseur ne garde pas le mode.
- **Observé :** quatre annonces « Sac en cuir n », `q=sac cuir mais&limit=2` ; publier « Sac cuir mais » avant de demander la page 2 : elle ne contient que la nouvelle, les deux annonces restantes sont perdues.
- **Attendu :** le mode de la première page est conservé dans le curseur.

### [MINEUR 2] « Jamais toutes les annonces » n'est pas protégé par un test
Retirer `not sure or` à `selectors.py:130` ne fait échouer aucun des 186 tests rejoués. Ajouter le cas d'un mot ambigu seul sans aucun résultat (`q=son` sur un catalogue sans ce mot : liste vide attendue).

### [MINEUR 3] Informations de diagnostic perdues dans les logs
`apps/core/log_filters.py` : un message gunicorn sans « : » après l'adresse (ligne de requête trop longue, par exemple) devient entièrement `[REDACTED]`, nom de l'erreur compris. `{"url":"/x?a=1","code":500}` perd toujours `code`.

### Remarques
- Une base de développement ayant appliqué l'ancienne `search/0001` doit faire `migrate search zero` puis `migrate` : Django ne la rejouera pas.
- Le besoin d'accepter `options` côté PgBouncer n'est écrit que dans le handoff, pas dans `.env.example`.

### Non vérifié
Suite complète et couverture, lint, typage, bandit, audits de dépendances, schemathesis, tests et build du frontend, Playwright, mutmut, PgBouncer réel, démarrage avec les réglages de production, performance avec 30 000 vitrines.

---

## Revue des corrections du rejet

**Date :** 2026-12-29
**Commit examiné :** a86843c (rouge 89c5d37, correction 586862f)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

### Contrôles
| Vérification | Résultat |
|--------------|----------|
| TDD | rouge 89c5d37 rejoué : 19 échecs, 76 réussites, avant la correction |
| Test modifié | « cuir son été » devient « cuir son » : « été » accentué est désormais exigé ; pas d'affaiblissement |
| Mutations (6 : liste vide, contexte, mot seul, retrait de « de », accents, noms accentués) | 6 tuées |
| Migrations | depuis l'état de `main` : aller, `search zero`, aller ; même chose sur 100 000 annonces (retour à l'aller en 8 s) ; `makemigrations --check` sans changement |
| Index GIN | `Bitmap Index Scan on listing_search_idx` sur un terme rare, avec et sans second mot |
| Fonction SQL | « de » consécutifs, début, fin, retours à la ligne, « Mode de Suède » corrects ; 300 000 caractères en moins de 160 ms |
| Logs | gunicorn réel : nom gardé pour « Request Line is too large », aucune saisie recopiée |
| Suite complète, lint, typage, schéma | non relancés (exécutés par le demandeur : 4 415 passés hors `accounts`) ; `openapi/schema.yml` inchangé par ce diff |

### Suivi du rejet
| Point | Statut | Vérification |
|-------|--------|--------------|
| BLOQUANT, « des » et « de » | corrigé | `dés` et `des` ne renvoient que « Dés à jouer » ; « chaussures des enfants » garde les deux annonces ; « robe des été » garde la saison ; noms de métiers et de catégories contenant « de » ou « des » trouvés |
| MAJEUR 1, rayon | corrigé | l'annonce proche est renvoyée |
| MAJEUR 2, « où », « là », « sûr », « dû », « çà » | corrigé | les cinq sont ignorés |
| MINEUR 1, pages | corrigé | page 2 : les deux annonces restantes |
| MINEUR 2, liste vide | corrigé | mutation tuée |
| MINEUR 3, logs | corrigé pour le nom de l'erreur ; la coupe d'un JSON sans espace reste (acceptée, documentée) |

### Limites du handoff §14 : coût pour l'utilisateur
« farine mais » (toutes les farines), « maïs » qui trouve aussi la conjonction, « Des a jouer » introuvable par « dés » : des résultats en trop ou un cas rare, sans annonce légitime masquée pour les deux premiers. Acceptables jusqu'à BE-089.

### Performance
100 000 annonces, 5 000 vitrines, base `btk030-db1` (amd64 émulé), charge moyenne 4 à 5, 7 appels par cas, médiane / maximum en ms.

| Cas | Page 1 | Page 2 |
|-----|--------|--------|
| Distance seule (le plus lent) | 413 / 553 | 761 / 909 |
| Rayon 2 km | 449 / 469 | 470 / 504 |
| « maïs » | 134 / 143 | 213 / 217 |
| « où chaussures là » | 94 / 96 | 128 / 136 |
| « farine de mais » | 64 / 68 | 71 / 89 |
| « sac des fêtes », « robe d'ete », mot ignoré | 59 à 67 / 72 | 25 à 28 / 48 |

Critère « moins d'une seconde » tenu ; 19 requêtes SQL au plus.

### [MINEUR 1] « dés » et « né » : confusions restantes
- **Où :** `apps/search/migrations/0001_french_unaccent.py`, expression `(^|\s)(de|des|ne)(?=\s|$)`.
- **Observé :** `q=dés` trouve encore « Dès 5000 GNF » ; « Sac de riz » écrit avec des espaces insécables, « «de» » ou « de… » (non couverts par `\s` et la ponctuation ASCII). `q=dé` seul ne renvoie rien, même avec « Dé à coudre » (« dé à coudre » fonctionne). « NOUVEAU NE », sans accent, est retiré du texte et n'est pas trouvé par « né ».
- **Attendu :** seuls les mots saisis sont trouvés. Du bruit ou un cas rare, sans effet sur les autres recherches.

### [MINEUR 2] « farine de son » renvoie toutes les farines
- **Où :** `apps/search/selectors.py`, `_words` : « son » derrière « de » n'est pas lu comme un nom.
- **Observé :** « Farine de son » et « Farine de blé » sont renvoyées.
- **Attendu :** « Farine de son » seule. Le bon résultat reste présent.

### [MINEUR 3] Le tableau du handoff §14 ne décrit pas « ete » et « etes »
Il les dit ignorés à côté d'autres mots ; ils sont exigés (`robe ete` donne `robe`, `ete`). Le comportement convient à l'utilisateur : corriger le tableau.

### Remarques
- « près », « chez », « cherche », « acheter » restent exigés (« plombier près de moi ») : antérieur à ces corrections, à traiter avec BE-089.
- Une base de développement ayant appliqué l'ancienne `search/0001` doit faire `migrate search zero` puis `migrate`.

### Non vérifié
Suite complète et couverture, lint, typage, bandit, audits de dépendances, schemathesis, frontend et Playwright, mutmut, PgBouncer réel, démarrage avec les réglages de production, performance avec 30 000 vitrines.

