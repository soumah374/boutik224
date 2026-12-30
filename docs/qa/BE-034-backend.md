# Rapport QA BE-034 – backend

**Date :** 2026-12-30
**Commit examiné :** 3cf87ff (diff `49f9938..3cf87ff`, empilé sur BE-031, revue à part)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 6

Décisions de l'utilisateur prises comme acquises : 30 jours, publication immédiate, lancement sans photo.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Avis, délai, réponse, note, effacement, lecture publique | 4114733 | f922ebd | oui |
| Avis en attente d'une annulation en cours (verrou de la prestation) | f922ebd | f922ebd | non, écart déclaré (test ajouté après une mutation) |

Preuve d'échec initiale présente et cohérente : oui. Le handoff ne donne qu'un résumé (`ImportError`) ; rejoué sur 4114733, les deux modules échouent bien à la collecte (`Review` et `ReviewExistsError` absents). Cet échec ne prouve pas chaque assertion : voir les mutations.

Tests antérieurs modifiés (`test_scan.py`, `test_audience.py`) : ajout des nouveaux champs seulement, déclaré. Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest --cov`, deux moitiés (bases 4 puis 5), couverture cumulée | 5813 passés, 1 échec, 2 ignorés ; couverture 98,61 % |
| Échec de la suite | `test_celery_log_redaction.py::test_received_and_succeeded_logs_hide_task_arguments_and_result` | Fichier hors du diff ; rejoué seul : 4 passés. Instable, sans lien établi avec BE-034 |
| Routes en vraies transactions | `test_reviews.py` rejoué avec `transaction=True` et essais exploratoires | 43 passés |
| Lint / format | `ruff check .`, `ruff format --check .` | OK |
| Typage | `mypy .` | OK, 514 fichiers |
| Sécurité | `bandit -r apps config -x "*/tests/*" -q` | OK. `pip-audit` non lancé (réseau) ; `uv.lock` inchangé |
| Migrations | `makemigrations --check --dry-run` | Aucun changement |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | Identique ; aucune ligne retirée. `schema.d.ts` régénéré : identique. `schemathesis` non lancé |
| Bundle / Lighthouse / Playwright | — | Sans objet (seul le client généré change) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Pas d'avis sans prestation confirmée (403) | `test_without_a_confirmed_visit_the_review_is_refused` | oui |
| Seul le client de la prestation écrit | même test (tiers, propriétaire) | oui |
| Jamais deux avis (409), double envoi compris | `test_a_second_review_of_the_same_visit_is_refused`, `test_a_double_tap_writes_one_review` | oui |
| Note de 1 à 5, API et base | `test_a_rating_out_of_range_is_refused`, `test_the_database_refuses_a_rating_out_of_range` | oui |
| Délai de 30 jours aux bornes | `test_a_review_is_possible_for_thirty_days` | oui |
| Contestation acceptée ou rejetée | `test_an_accepted_dispute_withdraws_the_review`, `test_a_rejected_dispute_keeps_the_review` | oui |
| Réponse du professionnel et droits | `test_the_owner_replies_and_can_correct_the_reply`, `test_only_the_owner_of_the_shop_replies` | oui, sauf MAJEUR 1 |
| Note moyenne à jour, avis simultanés compris | `test_the_average_follows_the_reviews`, `test_simultaneous_reviews_all_count_in_the_average` | oui |
| Auteur jamais exposé | `test_reviews_are_listed_from_the_most_recent_without_their_author` | oui |
| Effacement à la suppression de compte | les deux `test_deleting_…` | oui, voir MINEUR 1 |
| Photo | écartée du lancement (décision de l'utilisateur) | sans objet |

### Vérifications complémentaires (essais exploratoires)
- **Courses** : création contre suppression du client ou du commerçant (15 essais chacune), décision de contestation, trois avis et une suppression en même temps sur une vitrine (10 essais), suppressions croisées de deux commerçants clients l'un de l'autre (10 essais). Aucun interblocage observé, aucun texte restant, note et nombre égaux aux avis publiés. L'ordre des verrous lu dans le code ne montre pas de cycle.
- **Vie privée** : aucun événement émis par l'avis, aucun numéro d'auteur relevé dans les journaux capturés (capture très réduite : une ligne) ni dans les réponses publiques.
- **Masquage** : masqués : séparateurs variés, retours à la ligne, un chiffre par ligne, indicatif, pleine chasse, chiffres arabes, caractères invisibles, lien `wa.me`, numéro coupé par la limite de 1000. Passages : MINEUR 5.
- **Vitrine suspendue** : liste en 404 pour le public et le client ; réponse d'un tiers 404 ; le propriétaire lit et répond (200).
- **Entrées** : identifiants énormes, octet nul, substitut Unicode, corps vide ou en liste, curseur illisible : 400, 403 ou 404, aucune 500.
- **Coût** : liste en 2 requêtes pour 1, 25 ou 26 avis ; création en 9 ; mes prestations en 3 pour une ligne.
- **Mutations** (15, `test_reviews*.py`) : 8 détectées (verrou de vitrine à l'écriture, borne des 30 jours, moyenne avec retirés, liste avec retirés, accès à la liste masquée, effacement non appelé, effacement côté commerçant, note d'une vitrine effacée). 7 survivent : MAJEUR 1 et MINEUR 6. `mutmut` non lancé.

## 4. Problèmes
### [MAJEUR] 1. Des gardes de concurrence et de droits ne sont protégées par aucun test
- **Où :** `backend/apps/trust/review_services.py` lignes 36-42 (verrou du compte), 77 (verrou de vitrine au retrait), 98-103 (réponse : vitrine masquée, avis retiré) ; `backend/apps/shops/services.py`, `set_rating` (exclusion des vitrines fermées).
- **Observé :** chacune de ces gardes peut être supprimée et les 36 tests d'avis restent verts :
  - M2 : sans `select_for_update` sur le compte ;
  - M5 : sans `lock_for_rating` dans `withdraw_review` ;
  - M6 : réponse acceptée sur un avis retiré (la ligne 103 n'est d'ailleurs jamais exécutée) ;
  - M7 : un tiers reçoit 403 au lieu de 404 sur une vitrine masquée ;
  - M10 : note réécrite sur une vitrine fermée.
- **Attendu :** une régression sur ces règles fait échouer un test. M5 compte : sans ce verrou, un retrait et un avis simultanés peuvent laisser une note et un nombre faux (déduit du code, non reproduit).
- **Reproduire :** dans une copie, `sed '/^    shop_services.lock_for_rating(subject.shop_id)$/d'` sur `review_services.py`, puis `pytest apps/trust/tests/test_reviews.py apps/trust/tests/test_reviews_concurrency.py` : 36 passés.

### [MINEUR] 1. Une réponse peut survivre à la suppression du compte du client
- **Où :** `review_services.py:123-125`, `.exclude(text="", reply="")`.
- **Observé :** (a) avis sans texte, réponse du commerçant en cours de validation pendant la suppression : la mise à jour ignore la ligne sans l'attendre, et la réponse reste après la suppression. Reproduit. (b) après la suppression, le commerçant peut encore écrire une réponse (200), qui peut nommer la personne.
- **Attendu :** (a) réponse effacée. (b) à décider : refuser la réponse aux avis d'un compte supprimé.
- **Portée :** (a) est transitoire si le relais fonctionne : le handler `account.anonymized` (`trust/events.py`) rejoue l'effacement, et la réponse alors validée est effacée (lu dans le code, non rejoué).
- **Reproduire :** dans une transaction, `reply_to_review(...)` sur un avis sans texte ; avant la validation, `anonymize_account(client)` dans un autre fil ; relire `reply`. Sans le `.exclude`, le même essai donne `reply=''` (vérifié sur une copie).

### [MINEUR] 2. `reviewable` vaut vrai quand l'avis sera refusé
- **Où :** `review_services.py:45-52`.
- **Observé :** vitrine suspendue, `GET /transactions/` annonce `reviewable: true` ; le POST répond 409 `shop_unavailable`. Même chose attendue pour une vitrine fermée.
- **Attendu :** faux (par lot, via les résumés de vitrines déjà chargés), ou un `help_text` qui le dit, pour que l'écran FE ne propose pas un formulaire voué à l'échec.

### [MINEUR] 3. Les champs inconnus sont acceptés sans rien dire
- **Où :** `api/review_views.py`, `ReviewWriteSerializer` et `ReviewReplySerializer`.
- **Observé :** `{"transaction_id": …, "rating": 5, "photo": "x", "author": 1}` répond 201 ; `photo` est ignorée alors que la fiche l'annonçait.
- **Attendu :** 400, avec `StrictFieldsMixin` comme dans d'autres modules.

### [MINEUR] 4. Avis possible pendant une contestation ouverte
- **Où :** `review_services.py:55-72`.
- **Observé :** un client qui conteste (« je ne suis jamais venu ») peut ensuite publier une note de 1, comptée jusqu'à la décision (201).
- **Attendu :** décision produit ; la règle écrite ne couvre que l'avis déjà présent.

### [MINEUR] 5. Deux écritures d'un numéro échappent au masquage (module partagé, antérieur à BE-034)
- **Où :** `backend/apps/core/log_filters.py`, `mask_phone_numbers`.
- **Observé :** `prix 622123456 GNF` (lu comme un prix) et les chiffres cerclés sont publiés tels quels. Écritures en lettres non traitées.
- **Attendu :** à arbitrer avec la règle « en cas de doute on masque » ; à traiter dans le module partagé.

### [MINEUR] 6. Autres angles morts et documents en retard
- Mutations M12 (`replied_at` conservé à l'effacement) et M13 (`reviewable` vrai pour une prestation annulée sans avis) non détectées.
- Le handoff et le suivi disaient la photo en attente ; la fiche BE-034 la mentionne toujours.

## 5. Tâches de suivi proposées
- Tests pour M2, M5, M6, M7, M10, M12, M13 (MAJEUR 1), idéalement avec BE-035 qui touche les mêmes états.
- Retirer le `.exclude` de `erase_account_texts` et tester la course ; décider de la réponse après suppression.
- `reviewable` selon la vitrine ; champs inconnus refusés ; décision sur l'avis pendant une contestation.
- `lock_for_rating` en `no_key=True`, comme la galerie : le verrou complet fait attendre toute insertion qui désigne la vitrine. Aucun interblocage constaté.
- Hors BE-034 : stabiliser `test_celery_log_redaction.py`.
- Fusion : la branche dépend de BE-031, notée « REJETÉ » dans le suivi ; elle ne doit pas être fusionnée avant son approbation.
