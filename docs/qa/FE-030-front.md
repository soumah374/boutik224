# Rapport QA FE-030 – front

**Date :** 2027-01-01 (contre-vérification des retouches). Contre-revue le 2027-01-01, première revue le 2026-12-31.
**Commit examiné :** d24130d (base a7ee864). Contre-revue sur cd178b1, première revue sur 823c3e1.
**VERDICT : APPROUVÉ** (contre-vérification des retouches)
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 7

Historique : première revue REJETÉ sur 823c3e1 (1 BLOQUANT · 3 MAJEUR · 6 MINEUR), puis contre-revue APPROUVÉ sur cd178b1 (8 MINEUR), conservées ci-dessous ; l'état actuel est dans la dernière section.

## Première revue (823c3e1)

**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 3 · MINEUR : 6

Le parcours nominal, les refus, le double appui et la réponse perdue ordinaire fonctionnent. Un chemin de réponse perdue laisse dire à une personne devenue professionnelle que son compte ne l'est pas.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté |
|---|---|---|---|
| Parcours, accord, refus, réponse perdue, m4, n3 | 6bc7d98 | 74cc4eb | oui |
| Parcours de bout en bout et captures | d747ac0 | 74cc4eb | après le code (acceptable : mêmes comportements) |
| Soulignement du bouton | aucun | 301a753 | style seul |
| Réponse perdue, vitrine inconnue à l'ouverture | e28e23a | 74cc4eb | **test après le code** (déclaré au handoff) |

- Preuve d'échec initiale : oui. Rejouée sur 6bc7d98 : **30 échecs, 16 réussites**, conforme au handoff.
- Tests antérieurs modifiés (`ShopCreatePage`, `ShopPage`, `SessionIsolation`) : la règle « un client ne peut pas créer » est abandonnée, les cas sont repris dans `BecomePro.test.tsx`. Pas d'affaiblissement. Aucun `skip`.
- Depuis 6bc7d98, seul `BecomePro.test.tsx` a changé (e28e23a). La suite complète, relancée ici avec ce cas, est verte.
- e28e23a ne vérifie que le bandeau : il laisse passer le défaut B1.

### Mutations (copie dans le conteneur ; `BecomePro`, `ShopCreatePage`, `errors` : 95 tests)

| Mutation | Résultat |
|---|---|
| Accord non exigé | tuée |
| Bouton non désactivé ; file d'envoi retirée ; les deux | tuées (3) |
| Pas de vérification après réponse perdue ; `wasAbsent` ignoré | tuées (2) |
| **Rôle `pro` non écrit dans le cache** | **survit** (M3) |
| Profil non relu après création ; après 409 | tuées (2) |
| Message `removed_by_admin` ; `account_disabled` ignoré ; 429 au message commun | tuées (3) |
| Ambassadeur non prévenu ; menu sans propriétaire (m4) ; avertissement non pro retiré | tuées (3) |

15 mutants, 14 tués.

## 2. Résultats automatiques

| Vérification | Commande | Résultat |
|---|---|---|
| Tests + couverture | `vitest run --coverage` | 82 fichiers, **1613 passés** ; lignes 99,29 %, branches 95,01 %, fonctions 97,86 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité (audits) | `npm audit` | non fait (réseau externe) |
| Contrat OpenAPI | client régénéré dans un dossier temporaire | identique |
| Bundle | `vite build` | JS initial 116,26 Ko + CSS 3,47 Ko gzip (< 200 Ko) |
| Playwright | `CI=1 playwright test` | **290 passés** |

**Avertissements `act(...)` :** FE-030 les introduit (aucun sur la base pour `AppShell` et `features/profile`, 8 sur la branche : `AppShell`, `ProfileShop`). La lecture de la vitrine finit après la fin du test. Pas d'instabilité constatée : 3 passages de ces fichiers à 70/70, 5 passages de `BecomePro` à 33/33. Sous forte charge (trois Vitest à la fois), 3 à 4 tests du profil dépassent leur délai, sur la base comme sur la branche : sensibilité antérieure.

## 3. Couverture des critères d'acceptation

| Critère | Test | OK |
|---|---|---|
| 1. Présentation et points d'entrée, retour après connexion | « avant de créer », « points d'entrée », e2e visiteur | oui |
| 2. Accord explicite et exact | « avant de créer », e2e clavier | partiel (M2) |
| 3. Rôle relu, menus, suite vers photos et activation | « après la création », e2e | **non** dans un cas (B1) ; voir M1, M3 |
| 4. Refus, 409, 429 | « comptes refusés », « rôle connu suffisant », e2e refus | oui |
| 5. Double appui, réponse perdue | « double appui », « réponse perdue » | **non** dans un cas (B1) |
| 6. m4 | « remis en client avec sa vitrine » | oui ; aucune lecture de la vitrine sur une page publique |
| 7. n3 | `errors.test.ts` | oui |
| 8. Accessibilité, mise en page, stockage | axe, e2e, captures | oui, réserves m1 et m2 ; rien d'ajouté au stockage |

Vérifié par sonde : 401 pendant l'envoi (un rafraîchissement, un renvoi, une vitrine) ; délai dépassé puis création tardive (erreur, puis 409 et la vitrine) ; déconnexion pendant l'envoi (écran de connexion, rien d'affiché) ; autre compte avec vitrine connecté dans un autre onglet (aucune donnée du premier compte).

## 4. Problèmes

### [BLOQUANT] B1. Après une réponse perdue, « Votre compte n'est pas professionnel » s'affiche à une personne qui vient de le devenir
- **Où :** `frontend/src/features/shop/ShopCreatePage.tsx`, fonction `recover` (`if (!wasAbsent) throw …`, avant `becomePro`) ; effet dans `NotProNotice.tsx:9` (`useNotPro`).
- **Conditions :** `GET /shops/mine/` échoue à l'ouverture du formulaire (5xx ou réseau), le formulaire s'ouvre quand même ; la réponse du `POST /shops/` est perdue ; la vérification retrouve la vitrine.
- **Observé :** `/vitrine` affiche « Vous avez déjà une vitrine : la voici. » puis « Votre compte n'est pas professionnel : vous ne pouvez pas ajouter de photos ». `/vitrine/realisations` retire le formulaire d'ajout. `GET /me/` n'est lu qu'une fois : le profil en mémoire reste « client », tant que la page n'est pas remontée après les 30 s de fraîcheur. L'erreur synthétique `shop_exists` ne passe pas par `onError` de `useCreateShop`, qui relirait le profil.
- **Attendu :** critères 3 et 5 : profil relu, rôle `pro`, aucune erreur alors que la vitrine existe.
- **Reproduire :** copier `qa_scratch/FE-030/zzQaProbe.test.tsx` dans `frontend/src/features/shop/`, puis `npx vitest run src/features/shop/zzQaProbe.test.tsx -t P1 --silent=false` (lignes « PAS PRO affiché: true », « ME READS 1 »). Retirer la copie ensuite.
- **Piste contrôlée sur une copie :** relire le profil aussi quand `wasAbsent` est faux (avec `becomePro` avant le `throw` : « PAS PRO affiché: false », formulaire d'ajout présent). Une simple invalidation de `PROFILE_KEY` évite d'écrire `pro` pour un compte remis en client. Le test e28e23a doit vérifier le rôle, l'absence d'avertissement et la relecture.

### [MAJEUR] M1. La mise en ligne est impossible, et on ne le dit pas avant la création
- **Où :** `frontend/src/i18n/fr.json` (`shop.present.*`, `profile.present.text`, `shop.notice.becamePro`), `ShopCreatePage.tsx`, `NoShop.tsx`.
- **Vérifié dans le code :** une vitrine n'est publique qu'à l'état `active` (`backend/apps/shops/models.py`, `is_public`). L'activation exige nom, métier, quartier et **au moins une photo de présentation** (`missing_for_activation`), et un numéro vérifié. Il manque entre la création et la vitrine publique :
  1. une photo de présentation : `POST /shops/{id}/photos/` n'attend qu'une clé `shops/<id>/<fichier>`, alors qu'aucun envoi de l'application ne produit cette clé (les médias vont sous `uploads/` puis `media/`) ; `attachMediaToShop` refuse toujours (`features/shop-photos/photoAttachment.ts`) ;
  2. l'action « activer » : `POST /shops/{id}/activate/` existe au contrat, aucun écran ne l'appelle ;
  3. métier et quartier, facultatifs dans le formulaire, à compléter.
- **Observé :** avant la création, « Votre vitrine est une page publique » et « Une fois la vitrine activée… », sans dire que l'activation n'existe pas. Après, « Prochaine étape : ajoutez des photos de votre travail » mène aux réalisations, qui ne comptent pas pour l'activation. Seul `/vitrine` dit ensuite « L'activation de la vitrine arrive bientôt ».
- **Attendu :** avant un passage en professionnel que la personne ne peut pas défaire elle-même, dire que la mise en ligne arrive bientôt ; ne pas laisser croire que ces photos y mènent.
- **Gravité :** les textes restent conditionnels, donc pas de promesse explicitement fausse ; décision produit.

### [MAJEUR] M2. L'accord ne dit pas que la position et la description seront publiques
- **Où :** `fr.json` `shop.present.public` et `shop.present.page` ; `ShopForm.tsx` (bloc `askConsent`).
- **Observé :** « tout le monde verra son nom, son quartier et les numéros », puis « ces informations seront publiques ». Le formulaire propose « Utiliser ma position » (coordonnées au millionième de degré) ; la page publique affiche ces coordonnées en itinéraire (`ShopDetails.tsx:126`), ainsi que la description et les horaires.
- **Attendu :** l'accord nomme la position (qui peut être un domicile) et le reste de ce qui est saisi, ou dit « tout ce que vous saisissez ici ».

### [MAJEUR] M3. Aucun test ne protège l'écriture du rôle `pro` dans le cache
- **Où :** `frontend/src/features/shop/shopApi.ts`, `becomePro` ; `BecomePro.test.tsx`, « les menus du professionnel sont là même si la relecture du profil échoue ».
- **Observé :** en retirant `setQueryData`, les 95 tests restent verts. Le menu mène à `/vitrine` grâce à la seule présence de la vitrine (`owner`, m4) : le test ne distingue plus le rôle.
- **Attendu :** vérifier un effet propre au rôle quand la relecture échoue (« Professionnel » sur `/profil`, par exemple).

### [MINEUR]
- **m1.** `ShopForm.tsx` (bloc `askConsent`) : le paragraphe « ce qui sera public » n'est pas lié à la case (`aria-describedby` ne porte que l'erreur), et la case n'est pas `required` / `aria-required`. Au clavier avec un lecteur d'écran, « ces informations » n'a pas de référent.
- **m2.** `ShopPage.tsx` : le bandeau `role="status"` est inséré avec son texte après la navigation ; il peut ne pas être annoncé (non vérifié avec un lecteur d'écran ; motif antérieur).
- **m3.** `fr.json` `shop.notPro` : « vous pouvez la modifier » est faux pour une vitrine fermée.
- **m4.** `ShopCreatePage.tsx`, `onSubmit` : un autre compte sans vitrine, connecté dans un autre onglet pendant l'envoi, est renvoyé vers `/vitrine` quand la réponse de l'ancien arrive, et perd sa saisie (sonde P6). Navigation antérieure, désormais ouverte à plus de comptes. Aucune donnée ne fuit.
- **m5.** `fr.json` `shop.present.public` : « Le numéro de votre compte n'est pas affiché » trompe qui saisit ce même numéro dans « Téléphone », cas courant. Ajouter « sauf si vous le saisissez ici ».
- **m6.** Avertissements `act(...)` nouveaux (section 2) : attendre la fin de la lecture dans les tests concernés.

## 5. Tâches de suivi proposées

- Backend et frontend : rattacher une photo de présentation (`media_id`) puis activer la vitrine. Sans cela, aucune vitrine créée ne devient publique.
- Backend, hors périmètre : `POST /shops/{id}/photos/` accepte une clé bien formée sans vérifier que l'objet existe (lecture du code, non essayé) : l'API permettrait d'activer sans photo réelle.
- Produit : contact de l'équipe dans les refus ; trace de l'accord (la case n'est ni envoyée ni conservée, le contrat n'a pas de champ), à voir avec FE-043.

## 6. Contrôles non faits

- Aucun essai contre le vrai backend (API simulée).
- `npm audit`, Lighthouse (service worker et manifeste non modifiés), Stryker (mutations manuelles).
- Aucun téléphone réel, lecteur d'écran, réseau 2G/3G, Firefox ni Safari.
- Captures regardées en partie (Chromium) : formulaire à 360 px, 1280 px et 200 % ; après création à 360 px et 200 % ; profil sombre et 200 % ; vitrines sombre ; refus à 200 %. Pas de capture à 1280 px en thème sombre, ni des écrans « client remis avec vitrine » et « sans vitrine » d'un client.
- Police à 200 % : « Mes cartes » passe à la ligne dans la barre du bas (antérieur).
- Cahier des charges et diagrammes absents du dépôt.

## Contre-revue du 2027-01-01 (cd178b1)

Lu : `git diff 6219769..cd178b1`, handoff §9.

**VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 8

### État des points

| Point | État |
|---|---|
| B1 réponse perdue | **corrigé** ; un enchaînement plus étroit reste (n1) |
| M1 mise en ligne non annoncée | **corrigé** (avant l'accord et après la création) |
| M2 accord incomplet | **corrigé** |
| M3 rôle dans le cache non testé | **corrigé**, mutant tué |
| m1 case et texte | corrigé : `required`, `aria-required`, décrite par le texte puis l'erreur |
| m2 bandeau non annoncé | corrigé dans le DOM (zone vide puis remplie) ; annonce réelle non vérifiée |
| m3 vitrine fermée | corrigé |
| m4 autre onglet | **non corrigé, comportement assumé** au handoff ; rejoué, aucune donnée du premier compte |
| m5 numéro du compte | corrigé (« sauf si vous le saisissez ici ») ; voir n3 |
| m6 `act(...)` | corrigé à la cause pour les 8 avertissements ; voir n6 |

### B1 : sonde et variantes

| Cas | Résultat |
|---|---|
| Sonde P1 (lecture initiale en échec, réponse perdue, retrouvée) | profil relu, aucun avertissement, ajout possible |
| 409, relecture réussie | aucun avertissement, pendant comme après |
| 409, relecture en échec | rien n'est affirmé du compte |
| 409, compte remis en client | rien pendant la relecture, avertissement ensuite (exact) |
| Session changée pendant la relecture | rien du premier compte, aucun message faux |
| Relecture sans réponse | aucun message faux ; attente (n2) |
| Autre onglet, déconnexion, délai dépassé puis 409 | comme à la première revue |

L'ancien profil est jeté (`resetQueries`) avant relecture : aucun rôle n'est supposé. La mutation « invalidation au lieu de remise à zéro » est tuée.

### Textes (M1, M2)

- Liste publique comparée à `ShopSerializer`, à `is_public` (404 tant que la vitrine n'est pas active, sauf pour son propriétaire) et à la page publique : nom, description, métiers, quartier, horaires, téléphone, WhatsApp, position, photos et réalisations sont cités. Les autres champs publics (statut, note, vérification) ne sont pas saisis par la personne.
- « Pour la mettre en ligne, il faudra un métier, un quartier et une photo de présentation » : conforme à `missing_for_activation` (le nom est déjà obligatoire, le numéro est vérifié à la connexion).
- Les réalisations sont dites ne pas remplacer la photo de présentation. Textes sans jargon. Répétitions : n3 et n4.

### Vérifications automatiques

| Vérification | Résultat |
|---|---|
| Lint, typage, build | OK |
| Client régénéré | identique |
| Bundle initial | JS 116,50 Ko + CSS 3,47 Ko gzip |
| `vitest run --coverage` | 82 fichiers, **1620 passés** ; lignes 99,29 %, branches 95,02 %, fonctions 97,87 % ; 0 « An update to », 1 avertissement `Suspense` (n6) |
| Playwright (`CI=1`) | **302 passés** |

### TDD et tests

- Tests avant correctif : 09e0b21 puis 2c4c19a précèdent la fin du correctif. Rouge rejoué : **9 échecs, 30 réussites** sur 09e0b21, puis 1 échec (entrée du profil) sur 2c4c19a. Conforme au handoff. Histoire des commits : n5.
- Aucun test affaibli. `getByText` devenu `findByText` (le bandeau arrive après sa zone) ; les attentes ajoutées portent sur un élément, pas sur une durée ; aucun masquage de la console.
- Mutations : **13 sur 13 tuées** (rôle dans le cache ; relecture après réponse perdue et après 409 ; remise à zéro ; bandeau sans confirmation ; entrée du profil ; case non liée, non obligatoire ; bandeau non différé ; vitrine fermée ; accord ; vérification après réponse perdue ; double appui).

### Entrée du profil pendant la lecture

Acceptable. Un professionnel la voit aussitôt. Un client l'attend le temps d'une lecture ; en échec ou hors ligne elle s'affiche. Sur un réseau qui ne répond pas, elle peut manquer environ une minute (20 s par essai, trois essais, calculé), sans indication, puis apparaît en décalant la carte suivante. L'entrée de `/vitrines` n'attend pas.

### Points restants et nouveaux (tous MINEUR)

**n1. Un message faux reste possible après trois échecs rapprochés.** `ShopCreatePage.tsx`, `recover`, `if (!found) throw error;`.
- Conditions : lecture de la vitrine en échec à l'ouverture, réponse du `POST` perdue, vérification en échec aussi, puis Profil et « Ma vitrine » moins de 30 s après l'ouverture.
- Observé (sonde `V-double`) : « Votre compte n'est pas professionnel » à une personne devenue professionnelle.
- Piste contrôlée sur une copie : `void reloadProfile(queryClient)` avant ce `throw` ; le message disparaît et les 40 tests de `BecomePro` restent verts.
- Non bloquant : l'erreur affichée invite à réessayer, ce qui mène au 409 et relit le profil ; l'enchaînement est très étroit et se corrige à la relecture suivante.

**n2.** `recover` attend `reloadProfile` alors que la vitrine est déjà retrouvée : si `GET /me/` ne répond pas, le bouton reste « Création en cours… » environ une minute (calculé ; 7,6 s mesurées avec le délai de test de 2 s). Aucun double envoi.

**n3.** `/vitrine` sans vitrine (`NoShop.tsx`) reprend le texte de l'accord : « sauf si vous le saisissez **ici** » sur un écran sans champ ; « ce que vous y **avez mis** » avant toute saisie ; « pas encore visible du public » deux fois à un paragraphe d'écart.

**n4.** Après la création, le bandeau dit « mise en ligne », la carte dit « L'activation de la vitrine arrive bientôt » (texte que FE-049 remplacera). Par le bandeau « Vous avez déjà une vitrine » (409, vitrine inconnue), l'annonce « pas encore visible » n'est pas répétée.

**n5.** Le commit 2c4c19a, intitulé `test(profil)`, contient l'essentiel du correctif (8 fichiers de production) ; 8de0acf `fix(vitrine)` n'a que `ProfileShop`. L'ordre test puis code est tenu, l'historique est trompeur.

**n6.** Il reste un avertissement en suite complète (« A suspended resource finished loading inside a test », `AppShell.test.tsx`, « la page publique dit comment voir une vitrine »). Présent aussi sur 823c3e1 ; absent d'un passage de la base (79 fichiers sur 81 chargés dans cette copie) ; non reproduit en 6 passages du seul fichier (28/28). Le handoff annonce « aucun avertissement ».

**n7.** Entrée du profil sans indication pendant la lecture (ci-dessus).

**m4 (gardé).** Autre compte connecté dans un autre onglet pendant l'envoi : saisie perdue.

### Captures

Vues en plus : 1280 px sombre (formulaire, sans vitrine, remis en client), « remis en client avec vitrine » et « sans vitrine » à 360 px, « sans vitrine » à 200 %, « après création » à 360 px. Pas de débordement ni de texte illisible.

### Contrôles non faits

- Vrai backend ; `npm audit` ; Lighthouse ; Stryker.
- Lecteur d'écran, téléphone réel, réseau 2G/3G, Firefox et Safari.
- Toutes les captures n'ont pas été ouvertes (Playwright contrôle débordement et axe sur chacune).

## Contre-vérification des retouches, 2027-01-01 (d24130d)

Périmètre : `git diff c2b215a..d24130d -- frontend`. La fusion de main au-dessus (a254fb8) ne change ni `frontend/` ni `openapi/`.

**VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 7

### Points vérifiés

| Point | Résultat |
|---|---|
| n1 message faux | **corrigé** : sonde `V-double` rejouée, aucun avertissement. Mutant « relecture retirée » tué par le test de l'enchaînement exact |
| n3 texte de `/vitrine` sans vitrine | **corrigé** : court, sans « ici » ni « y avez mis », « pas encore visible » une fois (capture à 360 px vue) ; l'accord détaillé reste sur l'écran de création |
| n4 « mise en ligne », bandeau du 409 | **corrigé** : en attente (`registered`, `phone_verified`) « pas encore visible, mise en ligne bientôt » ; active, rien ; suspendue ou fermée, « pas visible » sans promesse. Conforme à `is_public` |
| Tests de 64afb24 et 2e4c1c5 | aucun affaibli : ajouts seuls, et le texte attendu de `ShopDesign.test.tsx` suit le nouveau libellé. 2e4c1c5 ne touche aucun test |
| Ordre | 64afb24 (tests) avant 2e4c1c5 ; rouge rejoué : **7 échecs, 53 réussites** |

### Contrôles

| Vérification | Résultat |
|---|---|
| Lint, typage | OK |
| Vitest ciblé (`features/shop`, `features/profile`, `AppShell`) | 16 fichiers, **242 passés** ; 1 avertissement `Suspense` (n6) |
| Playwright ciblé (`devenir-pro`, `shop`, `vitrine-maquette`, `vitrine-gestion-maquette`, `gestion-realisations`) | **88 passés** |
| `gestion-realisations` répété 15 fois | 193 passés, **2 échecs** (focus, ci-dessous) |

Les suites complètes, le build et le bundle ne sont pas relancés (laissés à la CI de la PR).

### Points MINEUR ouverts

- Repris : **n2** (« Création en cours… » tant que `GET /me/` ne répond pas), **n5** (historique des commits), **n6** (avertissement `Suspense`), **n7** (entrée du profil sans indication), **m4** (autre onglet).
- **r1. Limite annoncée, confirmée.** Relecture du profil en échec après une réponse perdue, puis envoi suivant réussi (sonde `V-limite`) : le bandeau dit « Votre vitrine est créée », sans « compte maintenant professionnel » ni bouton « Ajouter des réalisations ». Rien de faux ; le bouton « Gérer mes réalisations » reste sur la fiche.
- **r2.** `fr.json` `shop.present.overview.later` dit « la carte de fidélité », le formulaire dit « le programme de fidélité » (terme du critère 1).

### Focus instable de `gestion-realisations` : vrai défaut de l'écran, antérieur

- `e2e/gestion-realisations.spec.ts:152` : après un retrait, le titre n'a pas le focus. `toBeFocused` réessaie 5 s : le focus est perdu pour de bon, ce n'est pas une attente trop courte du test.
- Cause probable, d'après le code (non prouvée par un essai dédié) : `GalleryManager.tsx`, `confirmRemoval`, appelle `focusTitle` par `setTimeout(…, 0)`. S'il passe avant la fermeture de la fenêtre, la page est encore `inert` (`useModal.ts`) : l'appel au focus est sans effet, puis le bouton d'origine a disparu.
- Ni `confirmRemoval` ni `useModal` ne sont touchés par FE-030. Un utilisateur au clavier ou au lecteur d'écran retombe en haut de page, par intermittence.
- Suite proposée (hors FE-030, MINEUR) : donner le focus au titre depuis un effet exécuté après la fermeture, pas par un délai.
