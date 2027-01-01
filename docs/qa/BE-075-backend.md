# Rapport QA BE-075 – backend (et BE-078-a)

**Date :** 2027-01-01
**Commit examiné :** 2dec8f3 (contre-vérification, section « Contre-vérification du 2027-01-01 » en fin de rapport). Première revue : 5f0bad9, base 897fdf8.
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (à 2dec8f3)

> Première revue, sur 5f0bad9 : APPROUVÉ, 0 BLOQUANT · 3 MAJEUR · 6 MINEUR (BE-078-a : 0 · 0 · 0, section 6). Les sections 1 à 7 la décrivent telle quelle ; ces neuf points sont corrigés depuis.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté | Rouge rejoué |
|---|---|---|---|---|
| Réglages des versions | 6e789fc | 5d0422f | oui | erreur d'import |
| Preuve, suppression, concurrence, admin | d542ac7 | 622558d | oui | erreur d'import |
| API et `/me/` | 5a4e16a | 8c47fa3 | oui | 35 échecs, 2 réussites |
| Accord à la création de vitrine | 41ccd52 | 2574d07 | oui | 6 échecs, 6 réussites |
| BE-078-a | a73235c | 842b760 | oui | 2 échecs, 73 réussites |

Preuve d'échec initiale présente et cohérente : oui. Tests antérieurs : ajouts seulement, aucun affaibli, aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Résultat |
|---|---|
| Suite complète, 8 parties, `be075-run` | 7 353 passés, 2 ignorés, **7 355 collectés**, aucun échec (3 min 13) |
| Couverture combinée | **99 %** (15 482 instructions, 150 non couvertes) |
| `ruff check`, `ruff format --check`, `mypy`, `bandit`, `makemigrations --check` | sans erreur |
| `openapi/schema.yml` | à jour (`check_openapi_schema.sh`) |
| Migration `accounts/0012` | aller, retour en 0011, aller : sans erreur |
| `pip-audit` | non lancé (aucune dépendance modifiée) |
| Client frontend | diff relu, cohérent avec le schéma ; ni régénéré ni typé par moi |

## 3. Critères d'acceptation
| Critère | Tests et sondes | OK |
|---|---|---|
| 1. Rien de publié | API « rien de publié », 0 requête sur `/me/`, vitrine sans le champ | oui |
| 2. Réglages cohérents, refus au démarrage, `.env.example` | `test_legal_settings.py`, démarrage réel de `base` | oui |
| 3. Preuve, rejeu, versions refusées, ni IP ni appareil | `test_legal_api.py`, `test_legal_records.py` | oui (m1) |
| 4. `/me/`, point public, écriture atomique | API ; atomicité prouvée par sonde, pas par un test | oui (M2) |
| 5. Accord du professionnel, champ facultatif | `test_public_profile_consent.py` | oui |
| 6. Aucun blocage, mêmes règles pour l'équipe | API | oui |
| 7. Suppression de compte | `test_legal_records.py`, sonde | oui |
| 8. Admin en lecture seule, quota | admin, quota | oui |
| 9. Migration, requêtes de `/me/` | nombre de requêtes, sonde de verrou | oui (m3) |

### Sondes (toutes sur des copies dans le conteneur)
- **Versions :** correction mineure non redemandée ; changement important redemandé ; retour à une ancienne version sans nouvelle demande ; accord donné sur une correction puis retour en arrière : rien à redonner ; version changée entre l'affichage et l'envoi : 409, rien d'écrit. Aucune boucle trouvée. Publication d'un seul document, version mal formée, exigée postérieure à la courante : démarrage refusé.
- **Concurrence :** 20 courses accord contre suppression du compte (0 ou 2 lignes), 10 courses de 5 accords simultanés (2 lignes) : aucune erreur ni interblocage. Panne entre les deux documents : 0 ligne.
- **Admin :** aucune action de masse, ajout, modification et suppression refusés ; suppression d'un compte refusée (unitaire et en masse) ; recherche avec du texte, un numéro ou un très grand nombre : 200 ; modérateur sans permission : 403 ; la recherche par numéro ne sert pas à retrouver une personne (identifiant seul).
- **API :** corps non objet, champ `user` en trop, JSON cassé : 400 ; compte suspendu : 401, rien d'écrit ; point public : 0 requête SQL, POST 405, 429 au-delà du quota par IP, 200 si Redis est coupé.
- **Vitrine refusée (409) :** ni vitrine, ni accord, ni événement d'outbox ; le compte reste client. Le quota de création, lui, est consommé (m2).
- **Suppression du compte :** numéro, nom et vitrine vidés ; les trois accords restent, liés au seul identifiant ; une réinscription avec le même numéro crée un autre compte sans lien. Aucune donnée personnelle dans la table. Comme pour toutes les lignes conservées, une sauvegarde antérieure à la suppression, avec les clés, permettrait de relier l'identifiant à la personne : la durée de conservation des sauvegardes et des preuves reste à fixer.

### Mutations
26 mutations valides sur une copie : 22 tuées, 4 survivantes.

| Survivante | Effet | Suite |
|---|---|---|
| `>= required` devient `== required` | boucle de demandes | M1 |
| une transaction par document | accord à moitié enregistré | M2 |
| versions comparées comme du texte | `.10` classée avant `.9` | m4 |
| `FOR UPDATE` au lieu de `FOR NO KEY UPDATE` | verrou plus fort, sans effet fonctionnel | aucune |

## 4. Problèmes

### [MAJEUR] M1 – Aucun test d'un accord donné sur une version postérieure à la version exigée
- **Où :** `backend/apps/accounts/selectors.py:603` ; `backend/apps/accounts/tests/test_legal_api.py`.
- **Observé :** avec `==` à la place de `>=`, les 106 tests ciblés restent verts. Une personne qui accepte après une correction mineure (courante `2027-03-01.1`, exigée `2027-03-01`) serait alors redemandée à chaque fois, sans issue. Le code actuel est juste (sonde).
- **Attendu :** un test : publier courante > exigée, accepter, `pending` vide.
- **Reproduire :** appliquer la mutation puis `pytest apps/accounts/tests/test_legal_*.py apps/shops/tests/test_public_profile_consent.py`.

### [MAJEUR] M2 – L'atomicité des deux documents (critère 4) n'est pas testée
- **Où :** `backend/apps/accounts/legal_services.py:411-416`.
- **Observé :** placer chaque `_record` dans sa propre transaction laisse les tests verts. Le code actuel est atomique (sonde : panne sur le second, 0 ligne).
- **Attendu :** un test qui fait échouer le second enregistrement et exige une table vide.

### [MAJEUR] M3 – Un accord peut être enregistré sur une version que l'application n'a pas eu de raison de montrer
- **Où :** `backend/apps/accounts/legal_services.py:400-416` ; `backend/apps/accounts/selectors.py:599-606` ; `docs/handoffs/BE-075.md` § 6 point 2.
- **Observé :** accords en `terms 2027-03-01` et `privacy 2027-02-01` ; puis changement important des conditions (`2027-05-01`) et correction mineure de la politique (`2027-02-01.1`). `/me/` ne demande que les conditions. La demande exige pourtant les deux versions courantes et écrit une ligne `privacy 2027-02-01.1` (`new_version`), datée, pour la politique.
- **Attendu :** personne n'est réputé avoir accepté un texte qui ne lui a pas été présenté. Le critère 4 impose les deux documents : ce n'est pas un écart à la fiche, mais la preuve n'est fidèle que si l'écran présente les deux.
- **À faire (au choix) :** exiger dans FE-043 que les deux textes (liens et versions) soient présentés dès qu'un seul est en attente ; ou ne pas écrire de ligne pour un document déjà couvert. Décision produit.

### [MINEUR] m1 – L'ajout seul se contourne par trois chemins de l'ORM
- **Où :** `backend/apps/accounts/models.py:484-489` et `538-544`.
- **Observé :** `LegalAcceptance(pk=<existant>, ...).save()` écrase la ligne (version remplacée par `1999-01-01`) ; `_base_manager.update()` et `.delete()` passent ; `bulk_create(update_conflicts=True)` réécrit le contexte. Aucun code du projet ne les emprunte ; ni l'API ni l'admin ne sont concernés. Le handoff ne cite que le SQL direct.
- **Attendu :** au minimum `super().save(force_insert=True)` et un `bulk_create` qui refuse `update_conflicts` ; un déclencheur en base si la valeur de preuve l'exige.

### [MINEUR] m2 – Un 409 sur la version consomme le quota de création de vitrine
- **Où :** `backend/apps/shops/services.py:203` et `211-212`.
- **Observé :** avec `SHOP_CREATE_LIMIT=2`, deux demandes avec une version périmée puis une correcte : 409, 409, 429. Conforme à la règle de BE-068 (« échecs compris »), mais la personne n'y est pour rien. Quota réel : 10 par heure.
- **Attendu :** accepter et le noter dans FE-043 (recharger les versions, ne pas réessayer en boucle), ou vérifier la version avant de compter.

### [MINEUR] m3 – La migration attend sans limite et bloque alors les écritures sur les comptes
- **Où :** `backend/apps/accounts/migrations/0012_legal_acceptance.py` (clé étrangère vers `accounts_user`).
- **Observé :** une transaction d'écriture ouverte 12 s : la migration demande `ShareRowExclusiveLock`, attend, et les écritures suivantes sur `accounts_user` s'empilent derrière elle (`lock_timeout` de 2 s dépassé) ; les lectures passent.
- **Attendu :** déployer hors transaction longue, ou poser un `lock_timeout` sur la migration. Le retour arrière supprime la table et les accords (dit au handoff).

### [MINEUR] m4 – L'ordre des corrections n'est testé que sur la fonction de tri
- **Où :** `backend/apps/accounts/tests/test_legal_api.py`.
- **Observé :** comparer les versions comme du texte dans `legal_status` laisse les tests verts.
- **Attendu :** un cas avec `.9` exigée et `.10` acceptée.

### [MINEUR] m5 – La pile locale ne transmet pas les réglages `LEGAL_*`
- **Où :** `backend/compose.yaml:103-147`.
- **Observé :** `environment` énumère les variables ; aucune `LEGAL_*`. Renseigner `.env` ne publie rien avec `make up`.
- **Attendu :** les ajouter avant de développer FE-043 contre la pile locale.

### [MINEUR] m6 – Demandes d'accord refusées par la validation : aucune limite
- **Où :** `backend/apps/accounts/api/views.py:254` et `297-298`.
- **Observé :** `throttle_classes = []` et le quota n'est compté qu'après validation du corps : un compte connecté peut envoyer des 400 sans limite (aucune écriture). Lu dans le code, non mesuré.
- **Attendu :** garder la limite par défaut ou compter avant la validation.

## 5. Tâches de suivi proposées
- **BE-075-a :** tests M1, M2, m4 ; m1 ; m5.
- **FE-043 :** M3 (présenter les deux textes), m2 (409 puis rechargement), message pour `legal_version_outdated` et `legal_not_published`.
- **Responsable produit :** M3 ; durée de conservation des preuves et des sauvegardes.

## 6. BE-078-a (revue à part) : APPROUVÉ, 0 · 0 · 0
| Point | État | Preuve |
|---|---|---|
| n1, mesure rejetée par SQLite | corrigé | `ci/shard_check.py` attrape `sqlite3.Error` ; test rouge avant (a73235c), vert dans la suite |
| n2, ligne `run:` entière | corrigé | `\|\| true` sur `tests-combine` et sur `tests-shard`, et `; true` : les trois font échouer le script |
| n3, jeton de réservation | corrigé | motif limité à la position `otp:admin:number:` ; test rouge avant ; deux cas de fuite restent visibles |

`test_ci_scripts.sh` : seule la section « workflow » a été rejouée (49 cas OK), `git` manquant dans le conteneur. Les 106 cas annoncés n'ont pas été rejoués.

## 7. Contrôles non faits
- Frontend : `api:generate`, `tsc`, ESLint, Vitest, Playwright, bundle, Lighthouse (aucun écran modifié).
- `pip-audit`, schemathesis, CI GitHub.
- Sections de `test_ci_scripts.sh` qui exigent `git`.
- Démarrage avec `config.settings.prod` (la validation est dans `base`, éprouvée).
- Verrou de la migration sur une base volumineuse.
- `stryker`/`mutmut` : mutations manuelles à la place.

---

## Contre-vérification du 2027-01-01 – commit 2dec8f3

Périmètre : `git diff 9520526..2dec8f3` et handoff § 10. Tests ciblés, sondes et mutations sur des copies dans les conteneurs `be075-*`.

**Verdict : APPROUVÉ** · 0 BLOQUANT · 0 MAJEUR · 1 MINEUR.

### Points de la première revue
| Point | État | Preuve |
|---|---|---|
| M3, accord sur un texte non demandé | corrigé | 64 combinaisons (attente des deux documents × valeur absente, courante, dépassée, inconnue) : 0 écart |
| M1, version postérieure à l'exigée | corrigé | mutant `==` : 3 échecs |
| M2, atomicité | corrigé | mutant « une transaction par document » : 2 échecs |
| m1, ajout seul par l'ORM | corrigé | déclencheur `0013` ; mutants sans DELETE, sans UPDATE : 2 et 4 échecs |
| m2, quota de création | corrigé | cinq 409 : compteur absent, aucune écriture, puis 201 avec un quota de 1 |
| m3, `lock_timeout` | corrigé | vrai verrou de 20 s : échec après 5 s, ni table ni historique, écritures libres, relance réussie |
| m4, ordre `.10` | corrigé | mutant « comparaison de textes » : 2 échecs |
| m5, `compose.yaml` | corrigé | test rouge avant ; mutant : 1 échec |
| m6, refus non comptés | corrigé | 400 comptés ; mutant « quota après validation » : 4 échecs |

### M3 : ignorer une valeur fausse pour un document couvert
Sans risque pour la preuve : rien n'est écrit pour ce document, et le type et la longueur restent contrôlés (400). Si le document redevient en attente entre l'affichage et l'envoi : absent, `legal_document_missing` ; ancienne version, `legal_version_outdated`. Reste un cas étroit, ci-dessous.

### [MINEUR] n1 – Une version montrée nulle part peut encore être enregistrée si l'application l'envoie
- **Où :** `backend/apps/accounts/legal_services.py:82-89` ; `docs/handoffs/BE-075.md` § 6 point 2.
- **Observé :** écran affiché avec les seules conditions en attente ; l'application envoie aussi la version courante de la politique (correction mineure, non montrée) ; avant l'envoi, la version exigée de la politique est relevée jusqu'à cette version courante, sans la changer. Réponse 200, ligne `privacy 2027-02-01.1` enregistrée.
- **Attendu :** le serveur ne peut pas savoir ce qui a été affiché. La consigne de FE-043 doit dire « ne jamais envoyer un document non montré », et non « n'a pas à être envoyé ».
- **Portée :** demande à la fois ce réglage inhabituel au mauvais instant et une application qui envoie plus qu'elle ne montre.

### Déclencheur `0013`
| Chemin ou situation | Résultat |
|---|---|
| `save()` d'un identifiant existant, `_base_manager`, `bulk_create(update_conflicts=True)`, SQL direct | refusés (tests) |
| `get_or_create`, `bulk_create(ignore_conflicts=True)` sur l'existant | sans erreur, rien de modifié |
| Suppression de compte (anonymisation) | réussit, accords gardés |
| Suppression d'un compte dans l'admin | 403, sans 500 |
| `rotate_encryption_keys` | réussit |
| `pg_dump` puis restauration dans une base vide | réussit ; la garde est restaurée et refuse UPDATE et DELETE |
| `loaddata` par-dessus des lignes existantes | `IntegrityError` (voulu) |
| Future migration ajoutant une colonne avec défaut | réussit |
| Future migration faisant un UPDATE ou un DELETE des lignes | échouera : à désactiver explicitement dans cette migration |
| `TRUNCATE` (tests, `flush`) | non couvert, comme documenté |
| Retour en `0012` | ligne gardée, déclencheur et fonction retirés ; retour en `0013` réussi |

Aucun chemin applicatif ne modifie ni n'efface un accord : aucune action légitime ne rencontre la garde.

### Quota d'accord et rejeux
Fenêtre fixe : 50 refus au-delà du quota ne prolongent pas l'expiration, et l'accord repasse à la fin de la fenêtre. Blocage maximal : une heure. `GET` et `OPTIONS` ne comptent pas.

### Quota de création (remarques, sans suite demandée)
La version est désormais jugée avant le quota, le rôle et la vitrine existante : un compte exclu ou déjà pourvu reçoit `legal_version_outdated` avant son vrai refus. Ces 409 n'écrivent rien et restent bornés par la limite par défaut de l'API.

### Tests, ordre, contrat
- Aucun test affaibli. Trois corps sortent de la liste des 400, justifiés par le changement de contrat et couverts par un test `legal_document_missing`.
- Test avant correctif partout. Rouge rejoué : 892be81, 8 échecs ; c7c296a, 9 ; 360721e, 2 ; b84f461, 5. 882e6e9 ne contient que des tests de garde, éprouvés par mutation.
- 15 mutants : 14 tués. Survivant : attente lue avant le verrou, sans effet observable (`_record` dédoublonne sous verrou).
- Les quatre fichiers de tests des accords : 132 verts. Concurrence : 8 courses de 4 envois, 10 courses contre la suppression, aucune erreur.
- `openapi/schema.yml` à jour. `schema.d.ts` : diff relu, cohérent (champs et corps devenus facultatifs, changement compatible).

### Contrôles non faits
- Suite complète et couverture : non relancées en local (consigne) ; la CI de la PR n'a pas été consultée (aucun appel externe). Les 7 379 tests du handoff ne sont pas vérifiés par moi.
- Lint, typage, bandit, `makemigrations --check` : non relancés.
- Frontend : client ni régénéré ni typé ; ni Vitest ni Playwright.
- `docker compose config` sur la pile locale (lecture du fichier seulement).
