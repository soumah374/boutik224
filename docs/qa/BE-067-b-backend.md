# Rapport QA BE-067-b – backend

**Date :** 2026-12-31
**Commit examiné :** b07a903 (contre-revue). Première revue sur 8289ba2.
**VERDICT : APPROUVÉ** (contre-revue)
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (antérieur)

Historique : première revue REJETÉ sur 8289ba2 (1 BLOQUANT · 1 MAJEUR · 2 MINEUR), conservée ci-dessous ; l'état actuel est dans la section « Contre-revue » en fin de rapport.

## Première revue (8289ba2)

**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 2

Le défaut n1 de BE-068 est corrigé dans les deux sens et aucune garde de BE-067 ou BE-068 ne cède. Le mécanisme introduit toutefois une régression : un nom contenant un retour à la ligne, que la personne peut poser elle-même par l'API, rend sa fiche impossible à enregistrer, suspension comprise.

## 1. Discipline TDD

| Comportement | Commit test | Commit correctif | Ordre respecté |
|---|---|---|---|
| n2 : équipe avec vitrine, boost et programme | e59db3d | aucun (comportement déjà juste) | sans objet |
| Fiche périmée | 9644e45, 2a15fa5 | be468b5 | oui |
| Droits d'une fiche réaffichée | 2718958 | 39dfacb | oui |

Preuve d'échec initiale présente et cohérente : **oui**. Rejouée sur des copies dans le conteneur :

| Commit | Résultat | Handoff |
|---|---|---|
| 9644e45 | 13 échecs, 17 réussites | 13 et 17, identique |
| 2a15fa5 | 13 échecs, 18 réussites | |
| 2718958 | 1 échec, 31 réussites | identique au comportement décrit |
| e59db3d (n2) | 13 réussites | annoncé comme déjà juste |

Le `TransactionManagementError` de l'historique n'est pas dans un commit rouge ; la mutation « verrou hors transaction » est bien tuée par le test ajouté.

Tests existants modifiés, sans affaiblissement : l'analyseur de `test_admin_stale_role.py` lit les listes multiples comme un navigateur ; la permission de `test_rights_changed_on_both_sides_are_refused` est désormais réellement ajoutée. Aucune assertion retirée, aucun `skip` ni `xfail` ajouté.

n2 est discriminant : les trois contrôles réduits à « pas client » (commande, paiement, programme) sont tués.

## 2. Résultats automatiques

| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | suite complète en 8 parties | 7005 passés, 2 ignorés, 7007 collectés, aucun échec ; couverture 99 % |
| Lint / format | `ruff check`, `ruff format --check` | OK (634 fichiers) |
| Typage | `mypy .` | OK (634 fichiers) |
| Sécurité | `bandit` | rc=0 (avertissements `nosec` préexistants) ; `pip-audit` non lancé (appel externe) |
| Migrations | `makemigrations --check --dry-run` | aucune |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour ; `schemathesis` non lancé |
| Frontend | | non concerné |

## 3. Couverture des critères d'acceptation

| Critère | Test qui le couvre | OK |
|---|---|---|
| 1. Fiche périmée, autre champ : état gardé, sans motif | `test_a_stale_page_saved_for_another_field_keeps_the_suspension` / `_the_reactivation` | oui, sauf nom avec retour à la ligne (B1) |
| 2. Case modifiée alors que l'état a changé : refus, deux sens | `test_unticking_...`, `test_ticking_...` | oui |
| 3. Champ caché falsifié ou absent : gardes, pas de 500 | `test_a_forged_displayed_state_opens_nothing` et sonde aléatoire | oui |
| 3. Relecture sous verrou | aucun test discriminant (M1) ; code vérifié par sonde | code oui, test non |
| 4. Autres champs | tests du nom, du numéro, des droits | non pour le nom (B1) |
| 5. Équipe avec vitrine refusée | les deux tests n2 | oui |

## 4. Problèmes

### [BLOQUANT] B1 – Un nom avec retour à la ligne rend la fiche impossible à enregistrer
- **Où :** `backend/apps/accounts/admin_stale_page.py:62` (`_as_text`) et `:91-107` (`_reconcile`). Entrée du nom : `backend/apps/accounts/api/serializers.py:176` (`full_name`, qui accepte les retours à la ligne intérieurs).
- **Observé :** après `PATCH /api/v1/me/ {"full_name": "Mariama\nDiallo"}` (200), tout envoi de la fiche répond « Le champ « Nom » de ce compte a changé depuis l'ouverture de la fiche », alors que rien n'a changé. Recharger n'y fait rien. Enregistrer sans rien toucher, décocher « actif » avec un motif et corriger le nom sont tous refusés. Même chose avec un `\r` seul. Cause : le champ visible perd le retour à la ligne, le champ caché le renvoie en `\r\n`, différent du `\n` en base.
- **Régression :** sur a7ee864, les mêmes envois réussissent, suspension comprise.
- **Portée :** une personne du public peut ainsi empêcher sa suspension depuis l'admin Django, et toute correction de son numéro. La suspension par l'API (`accounts/{id}/suspend/`) reste possible.
- **Attendu :** une valeur non touchée est gardée ; la fiche reste enregistrable quel que soit le nom stocké.
- **Reproduire :** sonde `/private/tmp/claude-501/s/369385134191/scratchpad/qa067bb/test_qa_newline.py`, à copier dans `apps/accounts/tests/` d'une copie du dépôt, puis `pytest -s apps/accounts/tests/test_qa_newline.py`. Elle reproduit le navigateur selon la norme HTML (le champ texte retire CR et LF, l'envoi change LF en CRLF) ; non essayé dans un navigateur réel. Le client de test brut ne montre pas le défaut.
- **Piste vérifiée sur une copie :** retirer `\r` et `\n` dans `_as_text` avant `strip()`. La sonde passe alors dans les 27 cas (nom gardé tel quel s'il n'est pas touché), avec les 32 tests de fiche périmée. Ajouter un test rouge qui normalise la page comme un navigateur.

### [MAJEUR] M1 – La relecture sous verrou n'est protégée par aucun test
- **Où :** `backend/apps/accounts/admin.py:217` ; test `backend/apps/accounts/tests/test_admin_stale_page.py:274`.
- **Observé :** en supprimant le second `get_object` (la fiche compare alors un compte chargé avant le verrou), les 68 tests d'administration passent. Le test de concurrence ne lance la suspension qu'après le verrou.
- **Attendu :** un test où une suspension est validée entre le premier chargement et la prise du verrou (critère 3).
- **Reproduire :** `test_reread_under_lock` dans `/private/tmp/claude-501/s/369385134191/scratchpad/qa067bb/test_qa_conc.py` (passe sur 8289ba2, à reprendre).

### [MINEUR] m1 – Droits choisis sur une fiche réaffichée, ignorés sans message
- **Où :** `backend/apps/accounts/admin_stale_page.py:93-97`.
- **Observé :** fiche d'un compte public ouverte, compte nommé modérateur entre-temps, envoi refusé (motif manquant). La fiche réaffichée montre maintenant « groupes ». Le groupe choisi puis envoyé n'est pas enregistré, et la réponse est un succès (302).
- **Attendu :** le groupe est appliqué, ou un message demande de recharger la fiche.
- **Reproduire :** `test_silently_ignored_rights_on_redisplay` dans `/private/tmp/claude-501/s/369385134191/scratchpad/qa067bb/test_qa_misc.py`.

### [MINEUR] m2 – Ordre et condition du verrou sans test
- **Où :** `backend/apps/accounts/team_services.py:81-84`, `backend/apps/accounts/admin.py:214`.
- **Observé :** verrouiller la seule cible, ou verrouiller aussi pour un non-administrateur, ne fait tomber aucun test.
- **Attendu :** au moins l'ordre commun (auteur, cible, administrateurs actifs) tenu par un test.

## 5. Sondes indépendantes (sans défaut hors ceux ci-dessus)

- **n1 :** les tests de fiche périmée échouent sur la base et passent sur 8289ba2, dans les deux sens.
- **Envois aléatoires (1500 tirages)** : champs cachés falsifiés, absents, répétés ou très longs, avec changement du compte entre l'ouverture et l'envoi ; fiche, fiche réaffichée, historique, mot de passe, création, actions en masse, suppression. Aucune 5xx et aucun invariant violé : motif, soi-même, dernier administrateur, superutilisateur, équipe, droits, journal conforme aux écritures, `session_version` et révocations.
- **Concurrence (60 courses, transactions réelles)** : fiche contre suspension, changement de rôle, suppression (compte public et administrateur), fiches croisées entre administrateurs, mot de passe contre suspension. Aucun interblocage ni blocage ; le nom d'un compte supprimé n'est jamais repeuplé.
- **Données personnelles** : les champs cachés ne portent que les champs montrés. Aucun pour un modérateur en lecture seule ni pour un superutilisateur vu par un administrateur ordinaire ; pas de numéro pour un compte supprimé.
- **Fiche ouverte avant le déploiement** (sans champs cachés) : réactive encore un compte suspendu, avec motif. Conforme au handoff §8, non compté.
- **Mutations (21)** : 15 tuées. Survivantes : relecture (M1), ordre et condition du verrou (m2), `language` non suivi, `strip` et tri retirés, garde des droits d'une fiche sans champs cachés (sans effet notable).

## 6. Tâches de suivi proposées

- Refuser les retours à la ligne et autres caractères de contrôle dans `full_name` (`PATCH /me/`), et vérifier les noms déjà en base.
- Handoff §8, à confirmer par le responsable produit : sur une fiche à jour d'un compte supprimé, le nom reste modifiable par un administrateur (antérieur).

## 7. Contrôles non faits

- Navigateur réel (admin essayée par le client de test).
- `pip-audit`, `schemathesis`, `mutmut` (mutations manuelles à la place).
- Frontend : non concerné.

## Contre-revue du 2026-12-31 (b07a903)

**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (antérieur)

Différence examinée : `0619fc1..b07a903`.

### État des points

| Point | État | Vérification |
|---|---|---|
| B1 nom avec retour à la ligne | **Levé** | 600 noms aléatoires écrits directement en base (tous les contrôles, `\r`, `\n`, séparateurs Unicode, BOM, emoji, chevrons), page normalisée comme un navigateur : envoi sans retouche (nom gardé tel quel) et suspension réussissent à chaque fois. Sonde de la première revue rejouée : 9 passés |
| M1 relecture sous verrou | **Levé** | mutant « sans relecture » tué par `test_a_suspension_committed_before_the_lock_is_seen` |
| m1 droits ignorés | **Levé** | sonde rejouée : le groupe choisi est appliqué ; le cas inverse (membre retiré) est refusé avec « Rechargez la fiche » |
| m2 ordre et condition du verrou | **Levé** | mutants « cible seule », « cible verrouillée d'abord » et « sans condition administrateur » tués |

### Autres valeurs bloquantes, champ par champ

Aucune trouvée. Nom : voir B1 ; une valeur plus longue que la colonne ne peut pas exister. Numéro : normalisé à l'écriture. Rôle, langue, droits : valeurs de listes. « actif » : `0` ou `1`. Une valeur écrite hors de l'application dans un format invalide (numéro, langue hors liste) relève de la validation antérieure du modèle, non de la comparaison ; non testé.

### `PATCH /me/`

- Retours à la ligne, tabulation, contrôles et U+2028/U+2029 deviennent une espace ; CRLF en donne une seule. Nom vide ou devenu vide : 200, nom vide.
- Longueur : mesurée après remplacement et retrait des bords (100 caractères suivis de `\n` : 200 ; 101 caractères : 400 ; 300 000 caractères : 400).
- Accents, emoji composés et caractères invisibles de format (BOM, U+200B) intacts. Substituts isolés : 400, comme avant.
- Changement de comportement voulu : un caractère nul, refusé (400) sur 8289ba2, devient une espace (200).
- Contrat inchangé (`openapi/schema.yml` à jour). Seules entrées du nom : cette route et l'admin Django, qui ne nettoie pas les tabulations ; la fiche reste enregistrable avec de tels noms.

### Droits et comptes supprimés

- **Élévation :** aucune. Les droits apparus sur une fiche réaffichée ne sont appliqués que là où la fiche à jour les offre déjà (administrateur, compte de l'équipe, ni soi ni un superutilisateur pour un non-superutilisateur), avec refus si un collègue les a changés. 900 chaînes aléatoires (ouverture, changement du compte, envoi, fiche réaffichée jusqu'à 4 fois) : aucune écriture par un modérateur, aucun droit sur un compte du public ou sur soi, aucune 5xx.
- **Saisie ignorée :** aucune, hors les deux cas antérieurs de m3.
- **Compte supprimé :** aucune donnée personnelle modifiable, sur fiche à jour ou périmée ; 1500 envois falsifiés (actions en masse, historique, suppression, mot de passe compris) n'écrivent au plus que le mot de passe.

### Non-régression

| Vérification | Résultat |
|---|---|
| Suite complète sur b07a903 | 7069 passés, 2 ignorés, 7071 collectés, aucun échec ; couverture 99 % |
| `ruff check`, `ruff format --check`, `mypy` (637 fichiers), `bandit`, migrations, contrat | OK |
| n1 et gardes de BE-067, BE-068 | 1500 envois aléatoires : 0 violation |
| Concurrence (60 courses) | aucun interblocage ; fiche contre suppression désormais refusée quand un nom a été saisi |
| Mutations (34) | 31 tuées. Survivantes sans effet notable : garde des droits d'une fiche sans champs cachés, tri des identifiants, droits apparus sans fiche suivie |

### TDD

Ordre respecté : `3523327` avant `4e7a24e` ; `2d2b0d6` avant `a507907`, `f891a30`, `6dc03cc` ; M1 et m2 (`7df02e5`, `9049d30`) portaient sur un code juste, prouvés par mutation. Tests de la reprise rejoués sur le code de 8289ba2 : **24 échecs**, 72 réussites (le handoff annonce 24 échecs et 63 réussites, sur un jeu de fichiers qu'il ne détaille pas). Aucun test antérieur retiré ni affaibli.

### Point restant

**[MINEUR] m3, antérieur (BE-067) – deux saisies encore remplacées avec un succès.** `backend/apps/accounts/admin.py`, `save_model` et `save_related`.
- Membre de l'équipe à qui l'on choisit « client » ou « professionnel » : il est retiré de l'équipe avec son ancien rôle, pas celui choisi.
- Droits choisis dans le même envoi qu'un changement de rôle : non appliqués.
- Les deux règles sont écrites dans le handoff de BE-067 ; seul le message à l'écran manque.

### Suivi proposé

- m3 : avertir à l'écran.
- Antérieur, d'après le code : le mot de passe d'un compte supprimé reste définissable dans l'admin (compte inactif, aucune donnée personnelle).

### Contrôles non faits

Navigateur réel (comportement HTML reproduit par transformation de la page), `pip-audit`, `schemathesis`, `mutmut` (mutations manuelles), frontend (non concerné).
