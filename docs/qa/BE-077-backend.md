# Rapport QA BE-077 – backend

**Date :** 2027-01-01
**Commit examiné :** 1599c55 (base a7ee864), branche `feat/BE-077-photos-de-vitrine`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 5

L'approbation suppose que la suppression de `key` en entrée sans nouvelle version d'API est
confirmée (MAJEUR 2) : c'est une dérogation à la grille QA, pas un oubli.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté | Rouge rejoué sur le commit de test |
|---|---|---|---|---|
| Rattachement `media_id` | 3956e74 | 0bcfa76 | oui | 13 échecs, 4 passés (conforme) |
| Cycle de vie des fichiers | 2f3936f | 0bcfa76 | oui | erreur d'import à la collecte (voir MINEUR 4) |
| Miniatures | f39dd51 | fc306e7 | oui | 10 échecs, 577 passés (10 échecs conformes) |
| Ordre et couverture | 818fdc9 | 799d8ac | oui | 17 échecs, 31 passés (conforme) |
| Activation, dernière photo | f66cc0f, d16cd7a | 9ee9ce7 | oui | 8 échecs, 5 passés (conforme) |
| Contrat | dcd5154 | ee787a6 | oui | 1 échec, 8 passés (conforme) |
| Concurrence, migrations | dcd5154 | — | écrits après le code (dit dans la passation) | discrimination vérifiée par mutation |

Preuve d'échec initiale présente et cohérente : oui, sauf le cycle de vie (MINEUR 4).

**Tests existants modifiés : aucun affaiblissement constaté.** La clé libre est remplacée par un
média prêt ; les deux tests de limite sont repris dans `test_photos.py` ; le test du format de clé
disparaît avec la règle ; les nombres de requêtes passent de 3 à 4 (requête des médias) ;
`account_deleted` remplace `invalid_transition` pour un ajout pendant la suppression du compte.

### Mutations (copies dans le conteneur, 17 mutants)
| Mutant | Résultat |
|---|---|
| `missing_for_activation` sur `photos.exists()` | tué (3) |
| photos absentes de `media_ids_in_use` | tué (5) |
| retrait sans verrou de vitrine | tué (2) |
| activation sans verrou de vitrine | tué (1, par le test de suppression de compte seul : MINEUR 5) |
| média sans filtre de propriétaire / sans verrou | tués (1 / 3) |
| aucun contrôle de rôle / compte non relu | tués (2 / 5) |
| lecture de toutes les photos | tué (5) |
| `mark_used` retiré, réordonnancement non filtré, positions non resserrées | tués (1 chacun) |
| dernière photo jugée sur `count()` | tué (4) |
| index non unique | tué (1) |
| `usable_photos` sans filtre sur l'état `ready` | **survit** : mutant équivalent en pratique, un média rattaché ne passe qu'à `deleted`, déjà exclu par `media_states` |
| `0009` sans `DROP INDEX` préalable | **survit** (MINEUR 5) |
| ajout sans verrou de vitrine (ni contrôle du propriétaire dans le service) | **survit** : la vue contrôle le propriétaire, le verrou du compte sérialise les ajouts (MINEUR 5) |

`mutmut` n'a pas été lancé ; ces mutations sont manuelles et ciblées.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | suite complète en 8 parties, bases et index Redis séparés | 7049 collectés, 7047 passés, 2 ignorés, 0 échec ; 99 % (14981 instructions, 145 manquées) |
| Lint / format | `ruff check`, `ruff format --check` | sans erreur |
| Typage | `mypy .` | sans erreur |
| Sécurité | `bandit -r apps config` | sans erreur ; `pip-audit` absent du conteneur, aucune dépendance modifiée |
| Migrations | `makemigrations --check` | sans erreur |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour ; `schemathesis` non lancé |
| Frontend | — | non lancé ici : Vitest complet, Playwright, lint, typage et build sont à lire dans la CI |

## 3. Couverture des critères d'acceptation
| # | Critère | Tests du développeur | Sondes QA | OK |
|---|---|---|---|---|
| 1 | `media_id`, erreurs, limite, rejeu, accès | `test_photos.py`, `test_hidden_shop_access.py` | média d'autrui (prêt ou en attente), supprimé, inconnu : une seule et même réponse 404 ; 409, 422 ; rejeu 201 puis 200 ; fermée 409 | oui |
| 2 | Clé libre refusée | `test_photos.py`, `test_photos_contract.py` | `key` seule, avec `media_id`, nulle, en multipart : 400 qui nomme `media_id` | oui |
| 3 | Miniatures, aucune clé privée, sans N+1 | `test_photos_read.py` | public et `mine/`, 1 puis 10 photos : même nombre de requêtes, ni `uploads/` ni `masters/` | oui |
| 4 | Ordre et couverture | `test_photos_order.py` | liste vide, doublon, étranger, photo ancienne, 11 identifiants, zéro, chaîne : refus sans changement | oui |
| 5 | Activation, dernière photo | `test_photos_activation.py` | activation et levée de suspension refusées avec photo ancienne, média supprimé, échoué ou absent ; aucun écran `Shop` dans l'admin Django ; la modération passe par `transition_to` | oui |
| 6 | Nettoyage, 7 jours, compte supprimé, média partagé | `test_photos_lifecycle.py` | partagé avec une réalisation : gardé ; retiré 6 jours : gardé ; remis : délai effacé puis reparti ; 8 jours : fichiers effacés ; compte supprimé : lignes et fichiers effacés | oui |
| 7 | Compte remis en client | `test_photos.py` | ajout de photo 403, `upload-url` 403, ordre 200, retrait 204 ; **galerie 201** (MAJEUR 1) | oui pour les photos |
| 8 | Migrations | `test_photos_migration.py` | échec forcé de l'index concurrent (index invalide), puis relance réussie ; SQL du §6 exécuté : la ligne retrouve son média | oui |
| 9 | Compatibilité de lecture | `test_realizations.py`, `test_api.py` | `id` et `key` conservés ; `key` vaut l'identifiant du média, déjà visible dans les URL publiques, et l'ajout exige d'en être propriétaire | oui |

### Concurrence (courses réelles, PostgreSQL)
Aucun interblocage, aucune vitrine `active` sans photo prête : activation contre retrait (60),
levée de suspension contre retrait (40), même média ajouté deux fois, en réalisation et pendant
une modification de la vitrine (40), tempête mêlant ajout, retraits, ordre, activation,
suspension, galerie et nettoyage (60), ajout contre suppression du compte (30, aucune photo ne
reste), ajout contre purge (40, la purge a toujours gagné, l'ajout répond `media_not_found` ;
l'ordre inverse est couvert par `test_a_media_being_attached_is_not_purged`).

## 4. Problèmes

### [MAJEUR 1] Un compte remis en client ajoute encore à la galerie de réalisations
- **Où :** `backend/apps/shops/services.py:316` (`add_realization`)
- **Observé :** propriétaire repassé en `client`, `POST /shops/{id}/realizations/` avec un média déjà prêt : **201**, contenu publié sur la vitrine. La même personne reçoit 403 sur `photos/` et sur `upload-url`. Défaut antérieur à BE-077, confirmé par essai ; la passation le signale.
- **Attendu :** 403 `not_professional`, comme pour les photos.
- **Reproduire :** créer une vitrine et un média prêt, `User.objects.filter(pk=...).update(role="client")`, appeler la route.
- **Correction :** simple, essayée dans une copie (6 lignes), dans `add_realization`, avant le verrou de la vitrine : `account, _ = professional.lock_shop_creator(actor.pk)`, puis `lock_for_media_write(account, shop)`, puis `NotProfessionalError` si `account.role != User.Role.PRO`. Avec elle : `apps/shops` et le nettoyage, 660 passés, et l'essai répond 403. Ajouter le test d'abord. À voir en même temps : la modification de légende, qui ne contrôle pas non plus le rôle (lu dans le code, non essayé).

### [MAJEUR 2] `key` retirée de l'entrée sans nouvelle version d'API
- **Où :** `openapi/schema.yml` (`PhotoCreateRequest`), `backend/apps/shops/api/serializers.py:148`
- **Observé :** `{key}` était accepté, il reçoit 400. La grille QA classe ce cas BLOQUANT.
- **Pourquoi MAJEUR ici :** la tâche demande ce refus (critère 2) ; la route ne servait qu'à créer des photos sans fichier ; sur a7ee864, le seul appelant du frontend est l'adaptateur `attachPhotoByKey`, qu'aucun écran n'appelait ; `mobile/` est vide.
- **Attendu :** dérogation confirmée par le responsable produit, ou `/v2`.

### [MINEUR 1] Message d'erreur hors sujet pour un ajout de photo
- **Où :** `backend/apps/shops/photo_services.py:49`, message dans `backend/apps/shops/errors.py:8`
- **Observé :** 403 `not_professional` : « Ce compte ne peut pas créer de vitrine. » alors que la personne ajoute une photo à sa vitrine.
- **Attendu :** un message propre à l'ajout (à régler avant FE-049).

### [MINEUR 2] `0008` sans `lock_timeout`
- **Où :** `backend/apps/shops/migrations/0008_shopphoto_media.py:15`
- **Observé :** `ADD COLUMN` nul, immédiat, mais il prend un verrou exclusif : derrière une transaction longue sur `shops_shopphoto`, les requêtes suivantes font la queue. `shops/0005` fixe `SET LOCAL lock_timeout = '5s'` pour ce risque.
- **Attendu :** même garde.

### [MINEUR 3] Retour arrière puis réapplication : 500 tant que le SQL du §6 n'est pas passé
- **Où :** `backend/apps/shops/photo_services.py:52-62`
- **Observé :** après `0007` puis `0009`, réajouter un média déjà rattaché lève `IntegrityError` (`uniq_photo_key_per_shop`, donc 500) ; ces médias comptent aussi comme inutilisés et seraient purgés après 7 jours. Avec le SQL, tout rentre dans l'ordre (vérifié).
- **Attendu :** SQL inscrit comme étape obligatoire de la réapplication, ou reprise par une migration de données. Même vigilance pour le déploiement : `beat` doit être à jour, un ancien `beat` laissé plus de 7 jours purgerait les photos.

### [MINEUR 4] Preuve de rouge du cycle de vie non reproductible
- **Où :** `docs/handoffs/BE-077.md:24`
- **Observé :** la passation donne `3 failed, 37 passed` ; sur 2f3936f, `test_photos_lifecycle.py` échoue à l'import (`photo_services` absent). La sortie citée vient d'un état intermédiaire non commité. La discrimination des tests est confirmée par mutation.

### [MINEUR 5] Trois garde-fous sans test dédié
- **Où :** `backend/apps/shops/tests/test_photos_concurrency.py`, `test_photos_migration.py`
- **Observé :** aucun test activation contre retrait (le mutant n'est tué que par le test de suppression de compte) ; relance de `0009` après index invalide non testée ; verrou de vitrine de l'ajout non testé.
- **Attendu :** au moins le test activation contre retrait. Un essai déterministe passe sur 1599c55 et échoue sans le verrou (vitrine `active` avec 0 photo) : retirer la dernière photo dans une transaction ouverte, lancer `activate_shop` dans un fil, attendre `shop_incomplete`.

## 5. Tâches de suivi proposées
- Contrôle du rôle sur la galerie de réalisations (ajout, légende), test d'abord.
- FE-049 : message d'ajout refusé, affichage de `images`, `photos: []` possible.
- Petit lot : `lock_timeout` sur `0008`, tests de MINEUR 5, procédure de réapplication.
- Avant mise en production : ordre de déploiement `migrate`, puis API, worker et `beat` ensemble.

## 6. Contrôles non faits
Vitest complet, Playwright, lint, typage et build du frontend (CI) ; Lighthouse ; `schemathesis` ;
`pip-audit`, `npm audit` (aucune dépendance modifiée) ; `mutmut` ; envoi réel vers un stockage et
pile lancée ; durée des migrations sur un gros volume.
