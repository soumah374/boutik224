# Rapport QA FE-030 – front

**Date :** 2026-12-31
**Commit examiné :** 823c3e1 (base a7ee864)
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
