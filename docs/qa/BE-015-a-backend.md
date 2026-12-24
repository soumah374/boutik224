# Rapport QA BE-015-a – backend

**Date :** 2026-12-24
**Commit examiné :** `381bb194cd292f246ffa667219d07180a38d3a2e`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6
**Contre-revue (section 10) : APPROUVÉ sur `a87baadb6ee90a1dc9b53986b279d8b77be60698`** — BLOQUANT : 0 · MAJEUR : 1 (préexistant, reporté) · MINEUR : 4

Revue QA, sécurité et RGPD. `origin/main` a avancé depuis le départ de la branche (`d466013`, FE-015) : la fusion simulée (`git merge-tree`) est sans conflit, mais les résultats ci-dessous portent sur `381bb19`, pas sur la fusion.

## 1. Discipline TDD
Chaque commit `test(...)` a été extrait seul (`git archive`) et rejoué.

| Comportement | Commit test | Commit fix | Rouge rejoué | Ordre |
|---|---|---|---|---|
| Fermeture et effacement, concurrence | `7e0eda9` | `86a94cf` | 18 échecs, 4 réussites | oui |
| Commande de reprise | `803f3c3` | `8ffed5b` | 9 échecs, 2 réussites | oui |
| m1 | `56bb283` | `8b9b4b2` | 4 échecs | oui |
| m2, m3 | `e8c2d58` | `433e3c1` | 23 échecs, 18 réussites | oui |
| m4 | `19a56dd` | `b791646` | 13 échecs, 17 réussites | oui |
| M2, M3 (code déjà correct) | `835225d`, `a26352e` | — | caractérisation, prouvée par mutation | sans objet |

Preuve d'échec initiale présente et cohérente : oui. Aucun `skip`/`xfail`. Les 4 tests existants passés de 403 à 404 suivent le changement voulu (m4) ; ils ont été modifiés dans le commit `fix` `b791646` et non dans le commit `test`, sans conséquence ici.

## 2. Résultats automatiques
Conteneurs dédiés `be015aqa-*` (base PostGIS et Redis propres), sur des copies de HEAD.

| Vérification | Commande | Résultat |
|---|---|---|
| CI backend complète | `scripts/ci_checks.sh all` | `EXIT=0` |
| Tests + couverture | (dans `all`) | 2349 réussis, 98,46 % (`shops/services.py` 99 %) |
| Lint / format / typage | ruff, mypy | OK |
| Sécurité | bandit, pip-audit | OK ; aucune vulnérabilité (1 exception existante) |
| Migrations | `makemigrations --check` | No changes detected |
| Contrat OpenAPI | (dans `all`) | à jour ; seules des descriptions changent |
| Client d'API | `npm run api:generate` puis `diff` (Node 22) | identique |
| Lint, typage, build frontend | `npm run lint`, `typecheck`, `build` | OK ; bloc principal 111,8 Ko gzip |
| Tests frontend | `vitest run --coverage --maxWorkers=2` | 59 fichiers, 1168 réussis, 99,04 % |
| npm audit | `--audit-level=high` | 2 high, 2 critical (dépendances de développement connues depuis BE-022 ; `package.json` non modifié) |
| Mutations | 41 mutations manuelles (mutmut non installé) | 33 détectées, 8 survivantes (M1) |
| Playwright, Lighthouse, schemathesis | — | non exécutés (aucune interface modifiée, API non lancée) |

## 3. Couverture des critères d'acceptation
| Critère | Test | OK |
|---|---|---|
| Fermée depuis tout état, non publique, lien mort | `test_the_shop_is_closed_and_emptied_from_every_state`, `test_the_public_shop_is_gone_...`, `test_the_short_link_and_the_qr_no_longer_redirect` | oui |
| Données effacées en base et en réponses, événements | `test_every_personal_field_is_erased_in_the_database`, `test_the_closure_is_announced_once_without_personal_data`, `test_no_personal_data_is_logged` | oui (fichiers des médias : M2) |
| Délai justifié, panne du relais | tests de `test_account_closure.py`, sans aucun handler | oui |
| Comptes déjà anonymisés, rejouable, sans verrou long | `test_erase_command.py` | oui, sélection sous-testée (M1) |
| M2 : consommateur enregistré au démarrage | `test_consumer_registration.py` | oui |
| M3 : verrous du retrait et du réordonnancement | `test_realizations_concurrency.py` | oui |
| m1 à m4 | `test_realizations_hidden_media.py`, `test_caption_cleaning.py`, `test_hidden_shop_access.py` | oui |

## 4. Vérifications propres à la revue (tests exploratoires, non commités)

- **Reproduction de M1**, pour `registered`, `phone_verified`, `active`, `suspended`, `closed` : après le 204, sans aucun handler, vitrine, galerie, `/s/`, `/q/`, QR et images répondent 401 ou 404, pour un anonyme comme pour un tiers. La recherche du nom, des numéros, de la position, des horaires et de la légende dans **toutes les tables** (outbox comprise) et dans les journaux capturés ne trouve rien. Les vitrines n'ont pas d'écran d'admin, donc pas d'historique `LogEntry`.
- **Concurrence :** 60 tirages (suppression, double suppression et 5 écritures simultanées parmi modification, photo, réalisation, ordre, retrait, légende, suspension, levée, rotation du QR) puis 30 courses création contre suppression : aucune erreur autre que métier, aucun interblocage, aucune vitrine remplie après coup.
- **Frontière de module :** `accounts` appelle un service public de `shops`, sans modèle importé ni import circulaire.
- **Sélection de la commande :** non touchés : compte actif, désactivé, désactivé sans nom ni numéro vérifié, vitrine suspendue ou fermée d'un compte vivant, vitrine vide, compte staff. Sélectionnés : chacun des restes (position, quartier, horaires, WhatsApp, métiers, photo, réalisation, non fermée). Essai à blanc sans aucune écriture. Coupure brutale au milieu puis relance : reprise complète. Journaux et sorties sans donnée personnelle. Exécution réelle par `manage.py` : `3`, `3 effacée(s)`, `0`, `0`.
- **Consommateur :** rejoué deux fois, aucun second événement ; seul `updated_at` bouge ; identifiant inconnu sans effet.
- **Réinscription :** après suppression, l'ancien jeton reçoit 401 ; le même numéro crée un nouveau compte, puis (rôle `pro`) une nouvelle vitrine (201, `phone_verified`).
- **m4 :** 2912 comparaisons (états non publiés × routes × méthodes × corps × langue, limiteur neutralisé) entre vitrine masquée et vitrine inconnue : **0 différence** de statut, corps, `Allow` ou type. Durée : voir m3.
- **Masquage des journaux :** 200 000 chaînes aléatoires, `redact_text` et `mask_free_text` identiques à ceux de `c9f8021`. Légendes : aucun numéro masqué auparavant ne passe, hors indice de prix ou de cotes.

### Compromis m2 (mesuré)
| Passent | Restent masqués |
|---|---|
| `Prix 622123456`, `Tarif : 622 123 456 appelez`, `Appelez au prix 622123456`, `GNF 622123456`, `622123456 GNF` / `CFA` / `francs`, `622123456 kg` / `cm`, `622×123×456`, `622*123*456` | `622123456`, `622 12 34 56`, `622.123.456`, `+224` et `224` même après « Prix », `Contact cm 622123456`, chiffres pleine chasse ou avec caractères invisibles |

Avis : **acceptable**. Contourner demande une écriture volontaire, et un contournement plus simple existait déjà (`622x123x456`, chiffres en lettres). La vitrine publie de toute façon le numéro professionnel ; le risque résiduel porte sur le numéro d'un tiers (client).

## 5. Problèmes

### [MAJEUR] M1 La sélection de la commande irréversible est sous-testée
- **Où :** `backend/apps/shops/selectors.py:31-44` ; `backend/apps/shops/tests/test_erase_command.py:38-52, 79-90`.
- **Observé :** restent vertes (414 tests) les mutations suivantes : `owner__anonymized_at__isnull=False` remplacé par `owner__is_active=False` (**la commande viderait alors les vitrines des comptes seulement désactivés**) ; suppression de la clause `status`, `location`, `quartier`, `trades`, `ShopPhoto` ou `ShopRealization` ; message d'exception journalisé à la place de son type (le masquage cache le numéro du test, pas un nom).
- **Attendu :** un test avec un compte `is_active=False` non anonymisé, qui doit rester intact ; le paramétrage `leftover` étendu à tous les champs et relations ; un nom dans le message d'erreur simulé.
- **Portée :** le code actuel est correct (vérifié à la main, section 4). À ajouter avant toute retouche du sélecteur, de préférence avant le lancement en production.
- **Reproduire :** appliquer l'une des mutations puis `pytest apps/shops apps/accounts/tests/test_account_deletion.py`.

### [MAJEUR] M2 (préexistant) Les fichiers des photos peuvent rester lisibles sans reprise
- **Où :** `backend/apps/listings/tasks.py:59-71`, `backend/apps/listings/events.py:16-19`.
- **Observé (lecture du code, non exécuté contre un stockage) :** après le 204, les miniatures répondent à leur adresse jusqu'à la purge asynchrone. Panne du relais ou du worker : reprise par l'outbox. Panne du stockage au-delà des réessais : `media_purge_gave_up` est journalisé et rien ne relance la purge. La commande de reprise ne contrôle pas non plus la purge des comptes anciens.
- **Attendu :** reprise périodique des médias d'un compte anonymisé sans `purged_at`, ou alerte exploitée ; contrôle ajouté à la procédure de production : `Media.objects.filter(owner__anonymized_at__isnull=False, purged_at__isnull=True).count()` doit valoir 0.
- **Portée :** non introduit par cette branche ; la vitrine elle-même n'est plus publiée. Avant ouverture au public.

### [MINEUR] m1 Chiffres adlam et n'ko convertis en chiffres latins
- **Où :** `backend/apps/core/public_text.py:23-25`.
- **Observé :** `clean_public_text("\U0001E951\U0001E952")` et `"\u07c1\u07c2"` donnent `"12"`. Ces écritures sont utilisées en Guinée (pular, maninka) : la légende est modifiée.
- **Attendu :** ne convertir que pour détecter les numéros, ou limiter la conversion aux formes de compatibilité.

### [MINEUR] m2 Faux négatifs du masquage des légendes
Voir le tableau ci-dessus. Compromis accepté, à confirmer par le responsable du projet.

### [MINEUR] m3 La durée distingue encore une vitrine masquée d'une inconnue
- **Où :** `backend/apps/shops/api/views.py` (`_shop_or_404`, 3 requêtes SQL contre 1).
- **Observé :** médiane 3,8 ms contre 2,0 ms en processus (300 mesures) sur `GET`, `PATCH`, QR ; galerie : aucune différence. Préexistant sur `GET`. Faible enjeu : identifiants séquentiels, aucun contenu révélé.

### [MINEUR] m4 Procédure de production à préciser
- **Où :** `docs/handoffs/BE-015-a.md`, §1 et §8.
- **Observé :** pas de commande exacte pour le conteneur ; pas de contrôle des médias (M2) ; pas de mention que les vitrines **suspendues** de comptes supprimés seront aussi vidées (décision 2 à prendre avant de lancer). §1 : le consommateur ne couvre une ancienne instance d'API que si le worker est à jour ; sinon c'est la commande du §8 qui rattrape.

### [MINEUR] m5 `401 account_deleted` absent du contrat
`POST /shops/` documente seulement « Non authentifié ». Cas de course, sans effet sur l'interface.

### [MINEUR] m6 (préexistant) Test instable confirmé
- **Où :** `backend/apps/core/tests/test_celery_task_logger.py:45` (`assert "621" not in raw`).
- **Observé :** un enregistrement dont les millisecondes valent 621 produit `"asctime": "2026-12-24 19:19:06,621"` : l'assertion échoue sans fuite (reproduit avec `msecs = 621`). Environ 2 exécutions sur 1000.
- **Correction proposée :**
  `assert not any(n in raw for n in ("621234567", "621 23 45 67"))`

## 6. Exactitude du handoff
Exact pour ce qui a été vérifié (rouges, mutations M2 et M3, contrat, client, CI, répétition de la commande, 403/404). Deux précisions : m4 ci-dessus, et la couverture de la reprise annoncée au §0 ne porte que sur 4 champs (M1).

## 7. Décisions pour le responsable du projet
Aucune n'est requise pour fusionner.

| # | Sujet | Avis | Échéance |
|---|---|---|---|
| 2 | Contenu d'une vitrine suspendue effacé | Aucun module de signalement n'existe encore, donc peu à conserver aujourd'hui. Mais un compte suspendu peut effacer les preuves en se supprimant, **puis se réinscrire avec le même numéro sans suspension** | avant de lancer la reprise si une vitrine suspendue est concernée ; règle complète avant ouverture au public |
| 3 | Métiers effacés, code court conservé | Raisonnable (QR imprimés, références) ; à confirmer | avant ouverture au public |
| 4 | Aucune alerte sur l'outbox ni `FailedEvent` | La purge des photos en dépend (M2) | avant ouverture au public |
| 5 | Copie hors ligne de 7 jours (`shopCache.ts`) | Nom et numéro restent sur l'appareil d'un visiteur jusqu'à sa prochaine consultation en ligne ou 7 jours. Acceptable si la politique de confidentialité le dit, sinon raccourcir (tâche frontend) | avant ouverture au public |

## 8. Non vérifié
`docs/specs/` absent (diagrammes d'états et de séquence) ; `backend/logs` non lu ; S3/CDN réel et purge réelle des fichiers ; relais réel par `beat` et un worker ; réglages de production ; déploiement à deux versions réellement exécuté (raisonnement sur le code) ; Playwright, Lighthouse, schemathesis, mutmut ; sauvegardes.

## 9. Tâches de suivi proposées
1. Tests de la sélection de la commande (M1), avant le lancement en production.
2. Reprise ou alerte pour la purge des médias, contrôle dans la procédure (M2, m4).
3. Chiffres adlam et n'ko (m1) ; test instable (m6) ; `account_deleted` au contrat (m5).
4. Décisions 2 à 5 avant ouverture au public.

## 10. Contre-revue de `381bb19` à `a87baad`

**VERDICT : APPROUVÉ** sur `a87baadb6ee90a1dc9b53986b279d8b77be60698`.

Les sections 1 à 9 décrivent `381bb19`. Conteneurs, base, Redis et stockage simulé dédiés `be015cr-*`, sur des copies de HEAD.

### 10.1 Sort des réserves
| Réserve | État | Vérification |
|---|---|---|
| M1 sélection sous-testée | **soldée** | les 8 mutations survivantes sont tuées (1 échec sur 19 chacune) ; sélecteur, commande et service inchangés depuis `381bb19` |
| M2 purge des médias | **procédure soldée, reprise automatique reportée** (`BE-021-e`) | contrôle et relance exécutés (10.3) |
| m1 adlam et n'ko | **soldée** | chiffres enregistrés tels quels, numéros masqués, prix conservés |
| m2 faux négatifs | accepté, inchangé | 200 000 légendes ASCII : masquage identique à `381bb19` |
| m3 durée de réponse | notée au handoff §7, non corrigée | — |
| m4 procédure | **soldée** | 10.3 |
| m5 `account_deleted` | **soldée** | une seule réponse du contrat change (`POST /shops/`, 401) ; les deux exemples BE-013-a restent ; client identique |
| m6 test instable | **soldée** | millisecondes forcées à 621 : ancienne assertion en échec, nouvelle réussie ; masquage coupé : 3 échecs ; 20 exécutions vertes |

### 10.2 Résultats
| Vérification | Résultat |
|---|---|
| `scripts/ci_checks.sh all` sur `a87baad` | `EXIT=0`, 2374 réussis, 98,50 %, mypy 368 fichiers, bandit, pip-audit (1 exception), migrations et schéma OK |
| Frontend | `api:generate` sans écart, `lint`, `typecheck` OK ; 62 fichiers, 1195 tests réussis, 99,04 % |
| Fusion de `d466013` (`69bf572`) | `--remerge-diff` vide ; `patch-id` des deux côtés identique : rien de perdu |
| Masquage des journaux | 200 000 chaînes : `redact_text` et `mask_free_text` identiques à `c9f8021` |
| Écritures adlam, n'ko, arabe | masquage équivalent à celui des chiffres latins sur les mêmes chaînes aléatoires |
| TDD | tests avant correctifs pour M1 (tests seuls), m1 et m5 ; les essais abandonnés de m5 sont déclarés au handoff §12 ; rouges de cette tranche non rejoués, remplacés par mutation |
| Fiche `BE-021-e` et suivi | exacts ; aucun identifiant en double |

### 10.3 Procédure de production (handoff §8)
Les 5 blocs de commandes ont été extraits du handoff et exécutés tels quels (seul `<api>` remplacé), avec `config.settings.prod`, des secrets factices, PostGIS, Redis et un MinIO local en https. Jeu : 3 comptes supprimés à l'ancienne manière (dont un à vitrine suspendue) et 1 compte vivant, avec leurs objets.

| Étape | Résultat |
|---|---|
| Essai à blanc | 3 |
| Suspendues | 1 |
| Reprise, puis essai à blanc | 3 effacées, 0 échec ; 0 |
| Contrôle des médias | 3 |
| Relance, stockage arrêté | 3 `PurgeIncompleteError`, restants 3 |
| Relance, stockage rétabli | restants 0 ; contrôle 0 |
| État final | objets des 3 comptes supprimés effacés ; vitrine et 4 objets du compte vivant intacts |

Aucune commande fausse ni dangereuse. La relance n'efface que les médias des comptes anonymisés. La variante de développement (`docker compose ... exec`) n'a pas été exécutée.

### 10.4 Mineurs restants issus de la contre-revue
**[MINEUR] n1 Deux angles encore non testés sur la sélection** (`backend/apps/shops/tests/test_erase_command.py`). Code correct.
- Élargir le filtre (`anonymisé OU suspendue`, `OU fermée`, `OU staff`, `OU numéro non vérifié`) laisse le fichier vert : aucun compte vivant dans ces états n'y figure.
- Confondre identifiant de vitrine et identifiant de compte (`values_list("pk", "pk")`, ou `filter(pk=user_id)`) laisse aussi le fichier vert lancé seul, les identifiants coïncidant. La suite `shops` le détecte (13 et 31 échecs), mais par le décalage des séquences dû aux tests précédents. Un test qui force `shop.pk != owner_id` le rendrait certain.

**[MINEUR] n2 La décision 2 prend effet au déploiement, pas à la commande.** Dès la nouvelle version, toute suppression vide aussi une vitrine suspendue ; le §8.1 ne la présente qu'avant la reprise.

Sans changement : m2 (compromis accepté) et m3 (durée).

### 10.5 Décisions et non vérifié
Les décisions de la section 7 restent ouvertes ; aucune ne bloque la fusion. `BE-021-e` (reprise et alertes) est à planifier avant l'ouverture au public.
Non vérifié : S3/CDN et production réels, worker et `beat` réels, déploiement à deux versions exécuté (tableau §8.5 vérifié sur le code), Playwright, sauvegardes.
