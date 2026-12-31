# Rapport QA BE-068 – backend

**Date :** 2026-12-31
**Commit examiné :** 2c0df1d (contre-vérification). Première revue sur e566579.
**VERDICT : APPROUVÉ** (contre-vérification)
BLOQUANT : 0 · MAJEUR : 1 (n1, antérieur à BE-068) · MINEUR : 3 (m4, n2, n3)

Historique : première revue APPROUVÉ sur e566579 (0 BLOQUANT · 3 MAJEUR · 4 MINEUR), conservée ci-dessous ; l'état actuel est dans la section « Contre-vérification » en fin de rapport.

## Première revue (e566579)

**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 4

Aucun chemin d'élévation de droits trouvé : un compte de l'équipe, ambassadeur, suspendu ou supprimé ne devient pas `pro`, y compris sous concurrence réelle. Les trois MAJEUR portent sur la solidité de la remise en client et du quota ; deux demandent une décision du responsable produit (M1, M2).

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Passage en professionnel, exclusions, journal, quota, concurrence | deea62c, bd11fe1 | ec5a448 | oui |
| Client et contrat régénérés | (sans comportement) | 037d53e | sans objet |

- Échec initial rejoué sur bd11fe1 : **34 échecs, 6 réussites**. Le handoff annonce 35 et 6 ; l'écart correspond au cas « superutilisateur au rôle client » qu'il dit avoir retiré.
- Aucun test modifié après les commits `test(...)`. Aucun `skip` ni `xfail` ajouté.
- Deux tests antérieurs modifiés (`test_api.py:70`, `test_state_machine.py:69`) : ils exigeaient le refus d'un client, règle abandonnée. Ils visent un ambassadeur, avec les mêmes assertions. Pas d'affaiblissement.

### Mutations (copie dans le conteneur, tests BE-068, API et machine d'états)

| Mutation | Résultat |
|---|---|
| Refus de l'équipe retiré ; refus `is_staff` / superutilisateur seul retiré | tuées |
| Refus de l'ambassadeur, du suspendu, du supprimé retirés (3 mutants) | tuées |
| Refus après remise en client retiré ; sens `pro -> client` non vérifié | tuées |
| Verrou du compte retiré | tuée |
| Instance du jeton au lieu de la relecture en base | tuée |
| Création non atomique | tuée |
| Appareils révoqués au passage en `pro` | tuée |
| Limite retirée ; limite fermée si Redis est en panne | tuées |
| Trace retirée ; trace aussi pour un pro ; nom de la personne au journal | tuées |
| `journal.last_details` : première entrée au lieu de la dernière | **survit** (m1), aussi sur toutes les suites `accounts` et `backoffice` (1 204 passés) |

17 mutants valides, 16 tués. Un 18e essai, équivalent au code d'origine, est écarté.

## 2. Vérifications automatiques

| Commande | Résultat | Détail |
|---|---|---|
| Suite complète, 8 parties | OK | 6 958 passés + 2 ignorés = 6 960 collectés, aucun échec |
| Couverture combinée | OK | 99 % (seuil 90 %) |
| `ruff check`, `ruff format --check` | OK | 629 fichiers formatés |
| `mypy .` | OK | 629 fichiers |
| `bandit` | OK | rc=0 (avertissements `nosec` préexistants) |
| `makemigrations --check` | OK | aucun changement |
| `sqlmigrate core 0011`, aller et retour | OK | aucune requête (`no-op`) |
| `openapi/schema.yml` | OK | à jour |
| Client TypeScript | OK | régénéré à l'identique ; `tsc --noEmit` rc=0 (copie temporaire, Node 21 local) |

## 3. Règles du responsable produit

| Règle | Verdict | Preuve |
|---|---|---|
| 1. Client actif -> `pro` dans la même transaction ; échec : reste client | conforme | tests « passage » et « échecs » ; mutant « non atomique » tué |
| 2. Équipe, ambassadeurs, suspendus, supprimés exclus, relus sous verrou | conforme | tests `refused`, `suspended`, `deleted`, concurrence ; courses réelles |
| 3. Reste connectée, droits aussitôt avec le même jeton | conforme | `test_become_pro_journey.py` ; mutant « révocation » tué ; réserve M3 |
| 4. Passage daté au journal sans donnée personnelle ; suppression possible | conforme | `test_become_pro_journal.py` ; `actor.name` vide |
| 5. Une vitrine par compte ; limite réglable, 429 et `Retry-After` | conforme par compte | contournable par suppression puis réinscription (M2) |
| 6. Activation et publication inchangées | conforme | aucun code d'activation ni de publication modifié |
| 7. Un administrateur peut remettre en client | conforme sur le rôle | effet limité sur la vitrine (M1) |

### Concurrence

Courses réelles, sans transaction tenue par le test : 40 tours par scénario, départs simultanés décalés au hasard. Scénarios : deux créations ; création contre suspension, nomination d'ambassadeur, nomination dans l'équipe, suppression, remise en client ; création pendant la suppression d'un autre administrateur et une suspension ; cinq opérations à la fois. **320 tours, aucun interblocage, aucune erreur de base, aucun état incohérent** (jamais deux vitrines, deux traces, un ambassadeur avec une vitrine créée, une vitrine ouverte sur un compte supprimé, ni une remise en client défaite).

### Sécurité

- Énumération : la route n'agit que sur le compte authentifié ; `details.reason` ne dit rien d'un tiers.
- Auto-parrainage par un ancien profil d'ambassadeur (choix 2) : un client au profil encore actif devient `pro`, puis son propre code est refusé (`SelfReferralError`) et il ne peut pas visiter sa vitrine (`VisitedShopNotFoundError`). Aucun gain pour lui.
- Fausses vitrines : activation inchangée (numéro vérifié et dossier complet).
- Compteurs BE-066 : inscriptions par rôle actuel ; pros actifs sans filtre de rôle (un client remis avec une vitrine active y reste compté, comportement antérieur).

## 4. Défauts

### MAJEUR

**M1. La remise en client n'arrête presque rien sur la vitrine.** `backend/apps/accounts/team_services.py:253-266`, `backend/apps/payments/services.py:130`, handoff §6.
- Observé, avec un client remis par `set_public_role` : modification de la vitrine 200 ; vitrine publique 200 ; QR, statistiques, tableau de bord, clients 200 ; **création d'un programme de fidélité 201** ; **commande de boost sur une annonce publiée 201** ; « vendu » 200 ; suppression d'annonce 204. Refusés : nouvelle annonce, modification, publication, envoi de média, tarifs (403).
- Attendu : la règle demande « l'option la plus prudente pour sa vitrine ». Le développeur laisse l'existant (BE-067), qui n'est pas le plus prudent. Le handoff §6 ne signale ni le boost (de l'argent encaissé pour un compte écarté) ni la fidélité.
- Jugement : acceptable avant le pilote si la remise en client est un simple changement de rôle et la suspension l'outil de coupure ; incohérent si elle sert à sanctionner un commerce. Ce n'est pas introduit par BE-068.
- Reproduire : `set_public_role(admin, pro.pk, "client")`, puis les appels ci-dessus avec ce compte.
- Suite proposée : décision produit ; au minimum refuser boost et nouveau programme à un propriétaire qui n'est pas `pro`.

**M2. Supprimer puis réinscrire le même numéro efface la remise en client et remet le quota à zéro.** `backend/apps/accounts/professional.py:45-51`, `backend/apps/shops/services.py:118`.
- Observé (`SHOP_CREATE_LIMIT=1`) : compte remis en client, 403 `removed_by_admin` ; quatre cycles « suppression, réinscription du même numéro, création » donnent 201, 201, 201, 201. Restent trois vitrines `closed` et une ouverte.
- Attendu : la personne ne défait pas seule la décision d'un administrateur ; la limite de créations ne se contourne pas.
- Portée : les annonces et le contenu de l'ancienne vitrine sont perdus ; la boucle est freinée par les quotas OTP. La trace et le quota sont liés à l'identifiant du compte.
- Suite proposée : décision produit ; sinon, quota et interdiction liés à l'empreinte du numéro (durée de conservation à fixer).

**M3. Une fiche de l'admin Django périmée remet le compte en client, et ce retrait colle.** `backend/apps/accounts/admin.py:241-246`.
- Reproduit : fiche d'un client ouverte, la personne crée sa vitrine, l'administrateur corrige seulement le nom et enregistre (302). Le rôle repasse `client`, journal `account.role_changed pro -> client` sans motif, appareils révoqués (BE-067), puis `POST /shops/` répond `removed_by_admin`.
- Attendu : un champ que l'administrateur n'a pas touché n'est pas écrit.
- Écart avec le handoff §9 : il ne dit ni la déconnexion ni que ce retrait involontaire compte comme une décision d'administrateur. Un administrateur peut rendre le rôle. La fenêtre est étroite, mais le passage en libre-service la rend possible à chaque inscription.
- Suite proposée : comparer le rôle à la valeur affichée à l'ouverture de la fiche (par exemple `show_hidden_initial` sur `role`, à vérifier) ou refuser l'enregistrement si le rôle a changé entre-temps, avec un test.

### MINEUR

- **m1.** `backend/apps/core/journal.py:40` : aucun test ne distingue la première de la dernière entrée. Cas à ajouter : ambassadeur remis en client, rendu `pro`, puis remis en client, qui doit être refusé.
- **m2.** `backend/apps/accounts/team_services.py:263` : « remettre en client » un client ne fait rien et ne laisse aucune trace ; il crée ensuite sa vitrine (201). Seule la suspension l'en empêche. À dire à l'équipe.
- **m3.** `backend/apps/shops/tests/test_become_pro.py:218` : le cas « ambassadeur remis en client » est créé sans profil d'ambassadeur ; le choix 2 (client avec ancien profil actif) n'est fixé par aucun test.
- **m4.** `frontend/src/components/layout/AppShell.tsx:61` : un client qui a une vitrine n'a pas de lien vers elle (`role === 'pro'`). Antérieur à BE-068 ; à traiter dans FE-030, avec le formulaire ouvert aux clients, les trois `details.reason`, `account_disabled`, `rate_limited` et la relecture de `GET /me/` après un 201 ou un 409 `shop_exists`.

## 5. Tâches de suivi

- Décision produit sur M1 et M2.
- M3, m1, m3 : correctif backend court.
- m4 : FE-030.

## 6. Contrôles non faits

- `pip-audit` (réseau externe interdit ; aucune dépendance modifiée).
- `schemathesis` (aucune API lancée).
- Tests, lint et build du frontend, Playwright, Lighthouse : seul un fichier de types généré change.
- `mutmut` : mutations manuelles à la place.
- Admin Django essayée par le client de test, pas dans un navigateur.
- Cahier des charges et diagrammes absents du dépôt : revue sur la fiche, le handoff et le code.

## Contre-vérification du 2026-12-31 (2c0df1d)

Lu : `git diff c86b9ae..75c5b7b`, handoff §6, §9 et §12. La fusion de main (2c0df1d) ne change ni `backend/` ni `openapi/` par rapport à 75c5b7b.

**VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 3

### État des points

| Point | État |
|---|---|
| M1 remise en client et vitrine | corrigé pour le boost et le programme ; le reste est une décision écrite au handoff §6 |
| M2 réinscription | **risque accepté par le responsable produit le 2026-12-31** (rapporté par la coordination) ; n'est plus compté |
| M3 fiche d'admin périmée | corrigé |
| m1 dernière entrée du journal | corrigé ; mutant tué |
| m2 « remettre en client » un client | dit au handoff §6, exact |
| m3 ancien profil d'ambassadeur | corrigé ; test ajouté (409 `self_referral`) |
| m4 lien « Ma vitrine » | ouvert, pour FE-030 |

### M3

- Sonde d'origine rejouée (fiche ouverte avant la création, seul le nom corrigé) : 302, rôle `pro` gardé, appareil non révoqué, journal `account.became_pro` puis `account.edited`.
- Champ caché falsifié ou absent : 720 envois (acteurs administrateur et superutilisateur ; cibles client, pro, ambassadeur, numéro non vérifié, modérateur, administrateur, superutilisateur, soi-même ; valeurs absente, vide, inconnue, balise, chaque rôle). Aucun envoi n'obtient un état qu'on n'obtient pas sans le champ, aucune 5xx. La valeur falsifiée est échappée à l'affichage. Aucune garde de BE-067 n'est contournée ; les gardes restent dans les services.

### M1

| Compte | Nouvelle commande | Nouveau programme | Nouvelle version | Modifier la vitrine |
|---|---|---|---|---|
| Commerçant `pro` | 201 | 201 | 200 | 200 |
| Remis en client | 403 `not_professional` | 403 `not_professional` | 403 `not_professional` | 200 |
| Membre de l'équipe avec vitrine | 403 `not_professional` | 403 `not_professional` | 403 `not_professional` | 200 |

- Paiement engagé puis remise en client : par webhook et par la tâche de vérification, la commande passe à `paid`, le boost démarre, la commande et le reçu restent lisibles (200).
- Lancement au résultat inconnu : la commande reste `pending` et la route répond encore 502 `payment_initiation_unknown`, pas 403. Cohérent avec « déjà engagé ».
- Cartes, passages, récompenses et arrêt du programme : tests verts. Boost en cours : conservé. Le remboursement n'a aucun contrôle de rôle ajouté, et sa suite est verte.
- Le refus pour l'équipe est conforme au handoff §6 et à BE-067 §6.

### TDD et tests

- Ordre respecté : a18d2b3, 1c82e99, b949eb8, af4c41c et 1464185 précèdent ecd2673, 0abed5a et 40b7c04.
- Rouge rejoué sur b949eb8 : **10 échecs, 9 réussites** (fiche 5/3, paiements 2/3, fidélité 3/3), conforme au §12. Le neuvième cas de la fiche a été ajouté ensuite (1464185), avant le correctif.
- Aucun test antérieur affaibli : un seul fichier préexistant touché depuis e566579 (`test_become_pro.py`), par ajouts seuls.
- Mutations : **15 sur 15 tuées** (première entrée du journal ; 7 sur la fiche ; 5 sur la commande et le paiement ; 2 sur le programme).

### Vérifications automatiques

| Commande | Résultat |
|---|---|
| Suite complète, 8 parties | 6 980 passés + 2 ignorés = 6 982 collectés, aucun échec |
| Couverture combinée | 99 % (seuil 90 %) |
| ruff, format, mypy, bandit, `makemigrations --check` | OK |
| `openapi/schema.yml` | à jour |
| Client TypeScript | régénéré à l'identique ; `tsc --noEmit` rc=0 |

Compatibilité : la réponse 403 de `POST /payments/orders/` et de `.../pay/`, déjà au contrat sous un libellé général, est précisée. Aucun champ retiré. L'application actuelle n'appelle ni ces routes ni celles du programme.

### Nouveaux points

**n1. MAJEUR, antérieur à BE-068 (BE-067) : une fiche périmée réactive un compte suspendu entre-temps.** `backend/apps/accounts/admin.py:287`.
- Reproduit : fiche ouverte, un autre administrateur suspend le compte, le premier corrige le nom et enregistre. Refus « Le motif est obligatoire », sans dire que le compte vient d'être suspendu ; la case « actif » reste cochée. Il saisit « Correction du nom » et enregistre : 302, compte réactivé, journal `account.reactivated` avec ce motif.
- Attendu : comme pour le rôle, un champ non touché n'est pas écrit.
- L'inverse existe aussi : une fiche ouverte pendant la suspension, enregistrée avec un motif après la réactivation, suspend de nouveau.
- Gravité : deux administrateurs en même temps, motif exigé, action journalisée ; donc pas bloquant ici. À corriger vite, puisque la suspension est l'outil de coupure retenu. Le handoff §9 le signale, sans dire que le message n'avertit pas.
- Suite : BE-067-b, même traitement que `displayed_role` pour `is_active`.

**n2. MINEUR.** Les nouveaux tests de refus ne couvrent que la remise en client (`backend/apps/payments/services.py:127` et `:281`, `backend/apps/loyalty/services.py:67`), pas le membre de l'équipe avec vitrine.

**n3. MINEUR, pour le frontend.** `frontend/src/api/errors.ts:107` : le message de `not_professional` parle de créer une vitrine ; il serait faux pour un boost ou un programme. À traiter quand ces écrans appelleront l'API.

### Contrôles non faits

- `pip-audit`, `schemathesis`, tests, lint et build du frontend, Playwright, Lighthouse, `mutmut`.
- Admin Django essayée par le client de test, pas dans un navigateur.
- Courses réelles non rejouées : `professional.py` et la création de vitrine n'ont pas changé. Pas de course dédiée entre remise en client et commande de boost ; la commande lit le rôle sous le verrou du compte.
