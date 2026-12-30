# Rapport QA BE-035 – backend

**Date :** 2026-12-30
**Commit examiné :** 017d14e (diff `cd3d77b..017d14e`, empilé sur BE-034, approuvée à part)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 3

Décisions de l'utilisateur prises comme acquises : publication immédiate, avis signalé visible et compté jusqu'à la décision, pas d'états « Soumis », « Quarantaine » ni « Rejeté » ; traitement par l'équipe en BE-063.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Signalement, refus, quota, états de l'avis, décisions, effacement, attente d'une décision | c3acd42 | aff1b51 | oui |

Preuve d'échec initiale présente et cohérente : oui, en résumé seulement (MINEUR 3). Rejouée sur c3acd42 : `test_reports.py` échoue à la collecte (`ImportError: report_services`). Cet échec ne prouve pas chaque assertion : voir les mutations. `test_reports.py` n'a pas changé après son commit. Aucun `skip` ni `xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | suite complète, `pytest --cov`, deux moitiés (bases 4 et 5), couverture cumulée | 5860 passés, 2 ignorés, 0 échec ; couverture 99 % ; `apps/trust` 98 % |
| Lint / format | `ruff check .`, `ruff format --check .` | OK |
| Typage | `mypy .` | OK, 518 fichiers |
| Sécurité | `bandit -r apps config -x "*/tests/*" -q` | aucun constat (avertissements `nosec` hors du diff). `pip-audit` non lancé (réseau) |
| Migrations | `makemigrations --check --dry-run` | aucun changement |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique ; ajouts seulement. `schema.d.ts` régénéré (openapi-typescript 7.13.0) : identique. `schemathesis` non lancé |
| Bundle / Lighthouse / Playwright | — | sans objet (seul le client généré change) |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Un signalement crée une entrée à modérer (avis, annonce, vitrine) | `test_a_report_creates_an_entry_to_moderate` | oui |
| Un avis masqué disparaît de l'affichage et de la note | `test_a_hidden_review_disappears_and_no_longer_counts` | oui |
| Pas deux signalements par la même personne | `test_a_user_reports_the_same_thing_only_once`, `test_a_decided_report_cannot_be_sent_again` | oui |
| Signalé : visible et compté | `test_a_reported_review_stays_visible_until_the_decision` | oui |
| Transitions permises et interdites | `test_a_kept_review_is_published_again`, `test_a_hidden_review_can_be_restored`, `test_forbidden_transitions` | oui, sauf masqué → retiré (MAJEUR 2) |
| Prestation annulée pendant un signalement | `test_a_cancelled_visit_withdraws_a_reported_review_and_closes_its_reports` | oui |
| Propre contenu refusé | `test_nobody_reports_their_own_content` | oui |
| Contenu inconnu ou non public : même 404 | `test_only_what_is_public_can_be_reported` | oui, sauf avis d'une vitrine suspendue (MAJEUR 2) |
| Compte absent ou désactivé, quota, panne Redis | `test_reporting_requires_a_live_account`, `test_reports_are_limited_per_day`, `test_without_redis_a_report_is_still_accepted` | oui |
| Effacement des explications | `test_deleting_the_reporter_erases_the_explanations` | oui, voir MAJEUR 2 |
| Décision réservée à l'équipe | `test_only_the_team_decides` | oui, sauf équipe désactivée (MAJEUR 2) |

### Vérifications complémentaires (essais exploratoires sur copie, non commités)
- **Vraies transactions** (`transaction=True`) : route de signalement sur les trois cibles (201 puis 409), `keep`, `hide`, `restore` et `settle` : tout passe.
- **Courses** (10 tours de chacune) : deux envois simultanés, signalement du commerçant, masquage et suppression du signaleur ; puis signalement, contestation acceptée, masquage et suppression du commerçant et du client. Aucun interblocage, aucune explication restante, note égale à (aucune, 0) après masquage ou retrait, aucun signalement ouvert sur l'avis retiré. La suppression du signaleur l'a emporté à chaque tour : l'entrelacement inverse n'a pas été observé.
- **Effacement pendant une écriture** : seul l'auteur écrit ses explications, sous le verrou de son propre compte, que la suppression prend aussi. Le défaut de BE-034 (écriture par un autre compte) ne se reproduit pas ici d'après la lecture du code.
- **Masqué puis contestation acceptée** : avis retiré, note (aucune, 0).
- **Vie privée** : la réponse ne porte pas le signaleur ; la lecture publique d'un avis ne porte ni état ni signalement ; aucun événement émis ; numéro masqué dans `details` ; journaux d'accès sans corps.
- **Entrées** : identifiant 2^70 sur les trois cibles (404) ; corps liste, texte ou vide, `details` nul, octet nul, substitut Unicode, `target_id` booléen : 400, aucune 500.
- **Vitrine suspendue, propriétaire désactivé** : 404 (avis, annonce, vitrine).

## 4. Problèmes
### [MAJEUR] 1. `settle_reports` accepte un avis et le laisse « signalé », hors de la file
- **Où :** `backend/apps/trust/report_services.py`, `settle_reports` (lignes 132-137).
- **Observé :** `settle_reports(moderator, "review", id, upheld=True)` renvoie 1 ; le signalement passe à `upheld`, mais l'avis reste `reported`, visible et compté (note 1,00 sur 1 avis), et `open_reports()` est vide. L'équipe croit le signalement retenu et plus rien ne le lui représente. La règle « pour un avis : `hide_review` ou `keep_review` » n'est qu'une phrase de la docstring.
- **Attendu :** la cible `review` est refusée (erreur métier), avec un test.
- **Portée :** aucune route n'appelle ce service aujourd'hui ; à corriger avant ou avec BE-063.
- **Reproduire :** créer un avis, le signaler par la route, appeler `settle_reports` sur `"review"`, puis lire `review.status` et `open_reports()`.

### [MAJEUR] 2. Des gardes ne sont protégées par aucun test
- **Observé :** chacune peut être retirée et `test_reports.py`, `test_reviews*.py` et `test_dispute.py` (94 tests) restent verts.

| Mutation | Garde retirée | Effet si elle disparaît |
|----------|---------------|-------------------------|
| M2 | `not shop.is_public` dans `_reportable_review` | l'avis d'une vitrine suspendue est signalable (ligne 68, jamais exécutée par la suite complète) |
| T1 | `HIDDEN → WITHDRAWN` dans `Review.TRANSITIONS` | la contestation d'un avis masqué ne peut plus être acceptée (409) |
| M7 | `@transaction.atomic` de `_decide` | `hide`, `keep` et `restore` échouent hors transaction (`ATOMIC_REQUESTS=False`) |
| M5 | verrou de vitrine dans `_decide` | note fausse entre une décision et un avis simultanés |
| M6 | verrou de l'avis dans `_decide` | deux décisions, ou décision et signalement, sur un état périmé |
| M11 | `clean_public_paragraphs` sur `details` | numéros de téléphone enregistrés en clair |
| M10 | filtre `reporter_id` de `erase_reporter_texts` | une suppression de compte efface les explications de tout le monde |
| M8 | `actor.is_active` dans `_ensure_moderator` | un membre de l'équipe désactivé décide encore |
| M9 | filtre `target` de `_close` | clôture des signalements d'un autre type au même identifiant |
| R3, R4 | filtres `target` et `status` au retrait | signalements d'autrui ou déjà tranchés passés « sans objet » |
| R1 | verrou de l'avis au retrait | retrait sur un état périmé (effet faible : le verrou de vitrine reste) |

- **Attendu :** un test par garde ; en priorité M2, T1, M7, M5, M6, M11 et M10. Pour M7, M5 et M6, des tests `transaction=True` qui appellent les décisions sans bloc `atomic` englobant.
- **Détectées :** verrou du compte, filtre des états visibles et verrou de l'avis au signalement, `atomic` du signalement, double signalement d'un avis signalé, propre contenu, verrou de vitrine au retrait, réponse à un avis retiré.
- **Reproduire (exemple M2) :** dans une copie, remplacer `if shop is None or not shop.is_public:` par `if shop is None:` puis `pytest apps/trust/tests`.
- Le comportement actuel a été vérifié pour M2 (404), T1 (retrait accepté) et M11 (numéro masqué) : ce sont des trous de test, pas des bugs.

### [MINEUR] 1. Des signalements restent ouverts sur un contenu disparu
- **Où :** `report_services.open_reports`.
- **Observé :** après la suppression du compte du propriétaire, les signalements de son annonce et de sa vitrine restent `open`. D'après le code, il en va de même d'une annonce supprimée, et un signalement d'annonce ou de vitrine qui croise une suspension suivie de `settle_reports` peut rester ouvert (aucun verrou sur ces cibles).
- **Attendu :** clos « sans objet », ou présentés comme tels dans la file de BE-063.

### [MINEUR] 2. `REPORT_DAILY_LIMIT` coupe le commentaire des transactions
- **Où :** `backend/config/settings/base.py` (lignes 300-301), `backend/.env.example` (ligne 55).
- **Observé :** le réglage est inséré entre le commentaire « Transactions (BE-032) » et `TRANSACTION_CREATE_LIMIT`, qui semble alors décrire le quota de signalement.
- **Attendu :** bloc séparé.

### [MINEUR] 3. Handoff incomplet sur les preuves
- **Où :** `docs/handoffs/BE-035.md`, §3.
- **Observé :** échec initial résumé en une ligne ; 235 tests annoncés (241 sur la tête après fusion) ; suite complète, lint et typage non mentionnés. Les affirmations vérifiables sont exactes.

## 5. Tâches de suivi proposées
- BE-035-a : refuser `review` dans `settle_reports` et ajouter les tests du MAJEUR 2.
- BE-063 : traiter les signalements dont le contenu n'existe plus ; une route de décision ne doit pas passer par `settle_reports` pour un avis.
