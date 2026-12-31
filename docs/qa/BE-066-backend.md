# Rapport QA BE-066 – backend

**Date :** 2026-12-31
**Commit examiné :** 22bce80 (`feat/BE-066-tableaux-admin`, base `origin/main` intégrée)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 6

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Prix des SMS et contrôle au démarrage | 5529b5c | 56dfcac | oui |
| Indicateurs, accès, cache, nombre de requêtes | 61fba50 | 21cab02 | oui |
| Lecture unique des sous-requêtes, index (performance) | tests existants | a1ca2b1, fa98b02 | sans objet |
| Rétention de la période précédente | d3878c5 | 21cab02 (déjà là) | test ajouté après coup, signalé dans la passation |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur une copie de 61fba50 : `test_dashboard.py` 67 échecs, `test_sms_pricing.py` `ImportError: FREE_SMS_PROVIDERS`.

Tests modifiés après leur commit (`git diff 61fba50 HEAD`) : `cast` pour mypy et `forced()` pour créer des comptes que la validation refuse. Aucune assertion changée. Aucun `skip`/`xfail` ajouté.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | suite en 8 parties (conteneur `be066-run`) | 6777 collectés, 6775 passés, 2 ignorés ; couverture 99 % (seuil 90), code ajouté couvert |
| Lint / format | `ruff check`, `ruff format --check` | sans erreur |
| Typage | `mypy .` | sans erreur |
| Sécurité | `bandit` ; `pip-audit==2.10.1` sur `uv.lock` | bandit sans erreur ; une seule alerte, Pillow CVE-2026-137940, déjà exceptée dans `ci/pip-audit-ignore.txt` ; aucune dépendance changée |
| Migrations | `makemigrations --check` ; `sqlmigrate` ; `migrate core 0008` puis retour | à jour ; aller et retour propres |
| Contrat OpenAPI | `scripts/check_openapi_schema.sh` | à jour, ajouts seulement (aucune ligne retirée) |
| schemathesis | API non démarrée | non lancé |
| Client TypeScript | conteneur `node:22` jetable : `api:generate`, `typecheck`, `lint`, tests, `build` | client identique, sans erreur ; 1515 tests passés ; build réussi |
| Playwright | aucun écran touché | non lancé |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Indicateurs corrects sur un jeu connu | `test_the_dashboard_of_a_known_data_set`, bornes à minuit, cas par indicateur ; jeu indépendant de la revue | oui |
| Accès réservé aux administrateurs | `test_administrators_only`, `test_an_anonymous_visitor_is_refused`, `test_reading_only` | oui |

### Recalcul sur un jeu indépendant
`qa_scratch/test_qa_be066.py` (non commité), écrit par les services métier. Toutes les valeurs attendues, calculées à la main, sont retrouvées :

- `days=1` et `days=90`, bornes à 00:00:00 et 23:59:59.999999 UTC.
- Annonce vendue puis republiée, publiée puis supprimée ; vitrine suspendue ou compte supprimé depuis ; vitrine de l'équipe.
- Rétention 0,4 (période) et 0,0 (précédente) ; `null` sans base de comparaison.
- Paiement encaissé la veille et remboursé le jour même par `boosts.mark_refunded` (rejoué sans effet) ; somme à rembourser à part ; total de 6 milliards de GNF.
- SMS : 3 × 250 + 3 × 180,5 = 1 291,5, arrondi à 1 292 ; fournisseur gratuit ; fournisseur sans prix (`null` et nom listé).

### Hypothèses de la passation
| Hypothèse | Constat |
|-----------|---------|
| `listing.published` à chaque publication aboutie, et seulement là | Confirmé. Seul émetteur : `_settle` (`listing_services.py:272`), seul passage « en traitement » vers « publiée ». Boost démarré puis terminé, suspension puis levée, rejeu, modification : un seul événement. Expiration puis republication : un second. `shop_id` présent depuis le premier commit de l'événement (ef396c4). |
| `status_changed_at` = date du remboursement | Confirmé. `REFUNDED` n'a aucune transition sortante, `mark_refunded` rejoué sort avant d'écrire, l'admin n'enregistre pas la fiche. |
| `SmsLog.provider` rempli seulement si accepté | Confirmé pour les échecs (exceptions : aucun fournisseur écrit). Voir m5 pour une réponse 2xx portant un statut d'échec. |
| `[: sys.maxsize]` | Effet confirmé sur le SQL : `LIMIT 9223372036854775807` dans la sous-requête, 3 lectures de chaque source au lieu de 7. Aucun `ORDER BY` ajouté, valeur dans les bornes de `bigint`, mêmes résultats (82 tests passés sans la tranche). Voir m3. |

### Accès et données personnelles
Vérifié avec de vrais jetons : administrateur 200 (`Cache-Control: private, no-store`) ; administrateur suspendu (`is_active=False`) 401 ; client, pro, ambassadeur, modérateur 403 ; anonyme et jeton invalide 401. La réponse ne contient que des comptes, des sommes, des dates et des alias de fournisseurs. Cinq requêtes quel que soit le volume (testé).

### `SMS_UNIT_PRICES_GNF`
Refusés : `NaN`, `sNaN`, `-Infinity`, `1e7`, doublon, virgule finale, fournisseur inconnu, mauvais séparateur. Acceptés, sans conséquence : `1e3`, `1_000`, chiffres pleine chasse, vide (aucun prix). Une valeur fausse arrête le démarrage (testé).

### Migration `core/0009`
`CREATE INDEX` simple, dans une transaction ; aller et retour vérifiés. Sur 500 000 événements, la lecture des publications de 30 jours passe par `outbox_type_created_idx` (37 ms). Verrou : voir m4.

### Mutations (sur une copie)
25 altérations menées par la revue sur les modules ajoutés : 24 détectées. La seule survivante est le retrait de la tranche, attendu (m3). `mutmut` non lancé.

### « Points à confirmer » de la passation
| Point | Avis |
|-------|------|
| 1. Vitrine perdue | Conforme à « vitrine active » pour la période affichée ; pour les périodes passées, c'est une interprétation que la définition ne donne pas. À confirmer par l'utilisateur, voir M1. |
| 2. Annonce publiée = l'acte de publier | Conforme : la définition dit « une annonce publiée ou un passage confirmé pendant la période », et la réponse retenue est « activité réelle ». |
| 3. Rôle actuel | Conforme à « par rôle si c'est simple et juste » : aucun historique des rôles n'existe. Conséquence à dire à l'utilisateur : un compte passé professionnel (par l'admin) ou ambassadeur plus tard change de colonne, y compris dans les périodes passées. |

## 4. Problèmes
### [MAJEUR] M1 – La comparaison avec la période précédente n'est pas faite à règles égales
- **Où :** `backend/apps/shops/selectors.py:115-116` ; description du contrat dans `backend/apps/backoffice/api/dashboard_serializers.py:40-42`.
- **Observé :** la période affichée exige une vitrine encore publique, les périodes passées non. Deux vitrines avec la même activité sur les deux périodes, dont une suspendue aujourd'hui : `active_pros` vaut 1 puis 2 pour `previous`, soit une baisse apparente de moitié. La même semaine donne aussi un chiffre différent selon qu'elle est lue comme période affichée ou, plus tard, comme précédente. `help_text` et la description de l'opération n'en disent rien.
- **Attendu :** règle confirmée par l'utilisateur (la conserver, ou appliquer le même filtre aux deux colonnes), puis écrite dans le contrat pour que l'écran l'explique.
- **Reproduire :** `pytest apps/backoffice/tests/test_dashboard.py -k a_shop_gone_since` (le test fige ce comportement).

### [MINEUR] m1 – Superutilisateur sans `is_staff` : exclu des inscriptions, compté comme pro
- **Où :** `backend/apps/shops/selectors.py:128` (`owner__is_staff=False`) contre `backend/apps/accounts/selectors.py:75-78` (`is_staff=False, is_superuser=False`).
- **Observé :** pro avec `is_superuser=True`, `is_staff=False`, vitrine avec un passage : `signups.total` 0, `active_pros` 1, `active_shops` 1. L'admin Django permet cet état (`is_staff` n'est imposé qu'aux rôles de l'équipe).
- **Attendu :** même exclusion des deux côtés (`owner__is_superuser=False` en plus).
- **Reproduire :** `qa_scratch/test_qa_be066.py::test_superuser_without_staff_flag`.

### [MINEUR] m2 – L'activité des vitrines de l'équipe reste dans les autres indicateurs
- **Où :** `backend/apps/trust/selectors.py:99`, `backend/apps/payments/selectors.py:162`.
- **Observé :** une vitrine de l'équipe est écartée des pros et des vitrines, mais ses avis et ses paiements sont comptés.
- **Attendu :** règle écrite (exclure, ou dire que seuls comptes et vitrines sont filtrés). Les revenus encaissés doivent sans doute rester complets.

### [MINEUR] m3 – Rien ne protège la tranche `[: sys.maxsize]`
- **Où :** `backend/apps/shops/selectors.py:129`.
- **Observé :** la retirer ne fait échouer aucun test ; les sources passent de 3 à 7 lectures. La passation dit qu'aucun test ne le verrait, mais c'est testable.
- **Attendu :** un test qui vérifie `LIMIT` dans le SQL de la requête, ou le nombre de lectures du plan.

### [MINEUR] m4 – Index créé sans `CONCURRENTLY`
- **Où :** `backend/apps/core/migrations/0009_index_evenements_par_type.py:13`.
- **Observé :** les écritures dans l'outbox, donc les actions métier, attendent pendant la construction. Signalé dans la passation ; acceptable au volume du pilote.
- **Attendu :** à passer hors des heures d'usage, ou `AddIndexConcurrently` (`atomic = False`) si la table est déjà grosse.

### [MINEUR] m5 – Une réponse 2xx avec un statut d'échec compte comme « acceptée »
- **Où :** `backend/apps/core/sms_adapters.py:101-117`, lu par `backend/apps/core/selectors.py:414-420`.
- **Observé :** le fournisseur est écrit dès que la réponse est lisible, quel que soit le statut qu'elle porte (lecture du code, non reproduit). Le contrat des adaptateurs est encore hypothétique.
- **Attendu :** à trancher en branchant le fournisseur réel (facturé ou non).

### [MINEUR] m6 – L'historique des publications ne tient qu'à un commentaire
- **Où :** `backend/apps/core/models.py:23-25`.
- **Observé :** une future purge de l'outbox fausserait `active_pros` et la rétention sans qu'aucun test n'échoue.
- **Attendu :** critère à inscrire dans la tâche de purge (garder `listing.published` au moins 270 jours), avec un test.

## 5. Tâches de suivi proposées
- M1 : faire trancher la règle des vitrines perdues, puis la décrire dans le schéma (avant l'écran).
- m1, m3 : petit correctif (filtre superutilisateur, test de la tranche).
- m2, m5, m6 : à traiter avec la règle d'exclusion, le fournisseur SMS et la purge de l'outbox.
- Exploitation : régler `SMS_UNIT_PRICES_GNF`, sinon le coût reste inconnu avec un fournisseur réel.
- schemathesis à passer quand l'API tournera.

## Contre-revue

**Date :** 2026-12-31
**Commit relu :** c60e5f4 (code : 66e541c ; tests : ccdabd3, 22fb654 ; client : 8d65d79)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 6 (ouverts)

### Règle tranchée, sur un jeu indépendant
`qa_scratch/test_qa_be066_rule.py` (non commité) : 12 tirages de 14 vitrines sur trois périodes (activités et états au hasard : intacte, fermée, suspendue, compte désactivé, suspension levée, compte réactivé), comparés à un calcul fait en Python, plus un cas par état. `qa_scratch/test_qa_be066.py` rejoué, avec deux attentes mises à la nouvelle règle (pros actifs : 4 au lieu de 3 sur un jour, 8 au lieu de 6 sur 90 jours). Tout concorde (32 tests).

- L'activité compte dans les deux périodes, quel que soit l'état actuel.
- Une vitrine perdue reste au dénominateur de la rétention affichée, pas au numérateur ; une vitrine rétablie est retenue.
- La rétention de la période précédente n'est pas réécrite par une fermeture du jour.
- Rétention toujours entre 0 et 1, ou `null`. Cinq requêtes avec 14 vitrines.

Conséquence voulue par la règle, à connaître pour l'écran : la rétention affichée tient compte des vitrines perdues, pas celle de la période précédente.

### Points de la première revue
| Point | Constat |
|-------|---------|
| M1 | Clos. Règle appliquée et écrite au contrat. |
| m1 | Clos. `owner__is_superuser=False` ; test paramétré ; retirer le filtre fait échouer un test. |
| m3 | Clos. Retirer la tranche fait échouer `test_the_activity_is_read_once_per_shop`. |
| m2 | Gardé volontairement. Noté dans la passation (piège 4 et « Suites »), qui ne justifie que les revenus, pas les avis. Le contrat ne dit « hors équipe interne » que pour les inscriptions. Reste ouvert, côté contrat seulement. |
| m4, m5, m6 | Inchangés, ouverts. |

### TDD et passation
- Ordre respecté : ccdabd3 et 22fb654 avant 66e541c.
- Rejoué sur ccdabd3 : 5 échecs, soit les 4 des règles changées et celui de la tranche, pour la mauvaise raison avouée (`ValueError`, requête mal cherchée). Sur 22fb654 : les 4 attendus, le test de la tranche passe (le code avait déjà la tranche, il est prouvé par mutation). Passation exacte.
- `test_a_closure_today_does_not_rewrite_the_previous_retention` passait dès son écriture ; la mutation correspondante le fait échouer, comme annoncé.
- Attentes du test des vitrines perdues changées de (1, 2) à (2, 2) : suit la décision de l'utilisateur.

### Exécutions
| Vérification | Résultat |
|--------------|----------|
| `pytest apps/backoffice` ; `pytest apps/shops` | 285 passés ; 523 passés |
| Suite complète sur 66e541c (journaux relus, non relancée) | 6778 passés, 2 ignorés (somme des 8 journaux) ; couverture 99 % d'après la passation, les extraits relus ne la montrent pas |
| `ruff check`, `ruff format --check`, `mypy apps/shops apps/backoffice` | sans erreur |
| `scripts/check_openapi_schema.sh` | contrat à jour |
| Client TypeScript (diff relu) | deux descriptions seulement, identiques au contrat |
| Mutations (copie, base `test_qa066` supprimée ensuite) | 8 sur 8 détectées : filtre public sur la période affichée, sur toutes les périodes, rétention sans filtre, filtre sur toutes les rétentions, sans exclusion superutilisateur, sans exclusion équipe, `is_active` ignoré, sans tranche |

### Mineurs ouverts
- m2 : écrire au contrat que les avis et les revenus incluent l'activité des vitrines de l'équipe (`dashboard_serializers.py`).
- m4 : index créé sans `CONCURRENTLY`.
- m5 : réponse 2xx avec statut d'échec comptée comme SMS accepté.
- m6 : purge future de l'outbox à borner.
- n1 : `dashboard_serializers.py:41-44` et `:49-51` disent « fermées ou suspendues » ; un compte désactivé suit la même règle (vérifié) sans être nommé.
- n2 : `docs/handoffs/BE-066.md`, « Vert et contrôles » garde les chiffres d'avant l'intégration de `main` (6764 et 1488 tests) ; les chiffres à jour sont sous « Suites de la revue QA ».
