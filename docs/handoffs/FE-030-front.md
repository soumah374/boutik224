# Handoff FE-030 – Devenir professionnel en créant sa vitrine

**Branche :** feat/FE-030-devenir-professionnel (depuis main a7ee864)
**Statut :** PRÊT POUR QA (seconde revue ; voir §9, qui prime sur les paragraphes précédents)
**Règles :** `docs/tasks/FE-030.md`. **Contrat :** `docs/handoffs/BE-068.md`. Aucun changement d'API ; client régénéré à l'identique.

## 1. Écrans et parcours

| Écran | Changement |
|---|---|
| `/vitrine/nouvelle` | Client : titre « Présenter mon activité », ce que cela change, formulaire, rappel de ce qui sera public, case d'accord obligatoire. Ambassadeur et équipe : refus avant toute saisie. Professionnel : inchangé |
| `/vitrine`, `/vitrine/modifier`, `/vitrine/realisations` sans vitrine | Client : présentation et bouton « Créer ma vitrine ». Ambassadeur et équipe : refus |
| `/vitrine` après création | Message « compte maintenant professionnel » et bouton « Ajouter des photos » (vers les réalisations) |
| `/vitrine`, `/vitrine/realisations`, non professionnel avec vitrine | Explication « vous ne pouvez pas ajouter de photos » ; le formulaire d'ajout disparaît |
| `/profil` | Client sans vitrine : carte « Présenter mon activité ». Tout compte avec vitrine : carte « Votre vitrine » |
| `/vitrines` | Visiteur et client : « Présenter mon activité » (le visiteur passe par la connexion et revient) |

## 2. Critères -> tests

`B` = `src/features/shop/BecomePro.test.tsx`, `E` = `e2e/devenir-pro.spec.ts`.

| Critère | Tests |
|---|---|
| 1. Présentation et points d'entrée | B « avant de créer », « points d'entrée » ; E « un visiteur devient professionnel » |
| 2. Accord explicite, pas de validation | B « avant de créer » ; E (accord au clavier) |
| 3. Rôle relu, menus, photos, sans reconnexion | B « après la création » ; E |
| 4. Refus | B « comptes refusés », « rôle connu suffisant », (409) « réponse perdue » ; E « refus du serveur » |
| 5. Réseau lent | B « double appui », « réponse perdue » ; E « réponse perdue » |
| 6. m4 | B « remis en client avec sa vitrine » |
| 7. n3 | `src/api/errors.test.ts` |
| 8. Accessibilité et mise en page | B (axe) ; E (axe, débordement, mots coupés, captures) |

## 3. Preuve de l'échec initial (ROUGE)

```
vitest run src/features/shop/BecomePro.test.tsx src/api/errors.test.ts
Test Files  2 failed (2)
     Tests  30 failed | 16 passed (46)
```

Parmi les réussites : les 13 tests d'erreurs déjà en place et trois gardes déjà vraies (professionnel sans case à cocher, page publique sans lecture de la vitrine, professionnel sans avertissement).

Tests antérieurs modifiés, la règle « un client ne peut pas créer de vitrine » étant abandonnée :
- `ShopCreatePage.test.tsx` : le 403 sans raison et le refus des rôles client et ambassadeur sont repris dans B.
- `ShopPage.test.tsx` : le refus vise un modérateur. `SessionIsolation.test.tsx` : le compte B voit la présentation.
- `src/test/server.ts` : `GET /shops/mine/` répond 404 par défaut (le profil d'un client la demande).

## 4. Fonctionnement

- Après un 201, le rôle passe à `pro` dans le cache puis `GET /me/` est relu : les menus n'attendent pas la relecture. Aucun jeton renouvelé. Après un 409, le profil et la vitrine sont relus.
- Réponse perdue (coupure, délai, 5xx, corps illisible) : un `GET /shops/mine/`. Vitrine trouvée : écran « Ma vitrine ». Sinon : erreur d'origine, saisie gardée ; un nouvel essai qui reçoit 409 mène à la vitrine.
- Double appui : un seul `POST`, par la file d'envois existante (`shopDraft`).
- m4 : la vitrine d'un compte non `pro` n'est demandée que par `/profil` (et les écrans `/vitrine*`). Le menu « Vitrine » lit ensuite le cache, sans appel.

## 5. Contrôles

Dans le conteneur `fe030-node` :

```
eslint, prettier --check, tsc --noEmit : sans erreur
npm run api:generate : aucun changement
vite build : index 116,26 Ko gzip (JS) + 3,47 Ko (CSS), sous les 200 Ko
vitest run --coverage : 82 fichiers, 1612 passés ; couverture 99,28 % lignes, 94,98 % branches
  fichiers ajoutés ou très modifiés : CannotCreate, PresentActivity, NotProNotice, ProfileShop, refusal : 100 % des lignes ;
  ShopCreatePage : 98,69 %
playwright test : 290 passés
```

Après la couverture, un test a été ajouté à B (vitrine inconnue à l'ouverture puis réponse perdue) : B passe seul, 33 sur 33 ; la suite complète n'a pas été relancée. Ce test est venu après le code.

Vitest affiche quelques avertissements `act(...)` sur `ProfileShop` (lecture de la vitrine finissant après un test du profil).

## 6. Choix à confirmer

1. L'accord est une **case à cocher obligatoire**, pour un client seulement.
2. Rien n'est dit publiquement du code d'ambassadeur ni des conditions d'utilisation (FE-028, FE-043).
3. Les annonces et la fidélité sont annoncées « réservées aux professionnels, bientôt dans l'application » : aucun écran n'existe encore.
4. « Photos » désigne les réalisations : les photos de présentation, exigées pour l'activation, ne peuvent pas encore être rattachées, et l'activation reste « bientôt ».
5. Aucun contact de l'équipe n'existe dans l'application : les refus disent « adressez-vous à l'équipe », avec les liens Accueil et Profil.
6. Les textes publics précisent que le numéro du compte n'est pas affiché (vérifié dans le code du backend : seul le numéro saisi sur la vitrine est rendu).
7. L'avertissement « pas professionnel » vaut aussi pour un membre de l'équipe qui a une vitrine.
8. « Présenter mon activité » apparaît aussi sur `/vitrines` pour un visiteur, en bouton secondaire.

## 7. Limites

- **Autres onglets :** aucun mécanisme existant ne leur transmet un changement de rôle sans recréer leur cache. Ils le découvrent à la prochaine lecture du profil (`/profil`, `/vitrines`, donnée périmée après 30 s).
- Une personne remise en client qui ouvre l'application sur une page publique a le menu « Vitrine » ordinaire tant qu'elle n'a pas ouvert le profil ou sa vitrine.
- La saisie reste après une erreur, mais pas si l'on quitte la page ou recharge (comportement antérieur ; rien n'est ajouté au stockage).
- La vérification après une réponse perdue suit les nouvelles tentatives des lectures : le bouton reste « Création en cours… » quelques secondes de plus.
- Si le serveur termine la création après la vérification, l'erreur s'affiche ; le nouvel essai reçoit 409 et mène à la vitrine.
- Police à 200 % : « Mes cartes » passe à la ligne dans la barre du bas (antérieur).

## 8. Non vérifié

- Aucun essai contre le vrai backend : API simulée (MSW, Playwright).
- Aucun téléphone réel, lecteur d'écran, réseau 2G/3G réel ni Lighthouse.
- Captures vues en partie, sous Chromium seulement.

## 9. Réponse à la revue QA (`docs/qa/FE-030-front.md`)

| Point | Réponse |
|---|---|
| B1 réponse perdue | Après une vitrine retrouvée (ou un 409), l'ancien profil est **jeté** puis relu (`reloadProfile`) : aucun rôle n'est supposé. Professionnel : aucun avertissement. Remis en client : il lit l'avertissement. Relecture en échec : aucun écran n'affirme le rôle. « Compte maintenant professionnel » ne s'affiche que si le profil le confirme (201, ou relecture réussie) |
| M1 mise en ligne | Dit avant l'accord et après la création : pas encore visible, mise en ligne bientôt ; métier, quartier et photo de présentation nécessaires, métier et quartier restant facultatifs. Les réalisations sont présentées comme telles et « ne remplacent pas la photo de présentation » |
| M2 accord | Cite nom, description, métiers, quartier, horaires, téléphone et WhatsApp, position si donnée (rappel du domicile), photos et réalisations. Vérifié dans `ShopSerializer`, `ShopDetails` et la liste publique des réalisations. Les autres champs publics (statut, note, nombre d'avis, « vérifiée sur place ») ne sont pas saisis par la personne |
| M3 rôle dans le cache | Test « le rôle est professionnel même si la relecture du profil échoue ». Mutation rejouée (écriture retirée) : 2 tests échouent |
| m1 | Case `required`, `aria-required`, décrite par le texte de l'accord puis par l'erreur |
| m2 | La zone `role="status"` est posée vide puis remplie |
| m3 | Vitrine fermée : l'avertissement ne propose plus de la modifier |
| m4 autre onglet | **Comportement gardé** : si un autre compte se connecte dans un autre onglet pendant l'envoi, la réponse de l'ancien arrive après ; l'onglet peut être renvoyé vers `/vitrine` et la saisie commencée par le nouveau compte est alors perdue. Aucune donnée du premier compte n'est affichée |
| m5 | « Le numéro de votre compte n'est pas affiché, sauf si vous le saisissez ici. » |
| m6 `act(...)` | `ProfileShop` n'affiche plus d'entrée tant que la vitrine est en cours de lecture (évite aussi d'inviter à créer une vitrine existante) ; quatre tests du profil attendent cette lecture ; deux écrans différés chargés d'avance dans `AppShell.test.tsx` |

Hors de cette reprise : preuve de l'accord (BE-075), contacts de l'équipe (FE-042), mise en ligne (BE-077, FE-049).

**Échec initial :** 9 échecs, 30 réussites sur `BecomePro.test.tsx` ; puis 1 échec pour l'entrée du profil pendant la lecture. Le test du rôle dans le cache (M3) passait d'emblée, le code étant juste : il est prouvé par mutation.

**Tests antérieurs modifiés :** le bandeau de « Ma vitrine » arrivant un instant après sa zone, `ShopCreatePage.test.tsx` et `ShopEditPage.test.tsx` l'attendent (`findByText`) au lieu de le lire aussitôt.

**Contrôles, après le dernier commit de code :**

```
eslint, prettier --check, tsc --noEmit : sans erreur
npm run api:generate : aucun changement
vite build : JS initial 116,50 Ko gzip, CSS 3,47 Ko
vitest run --coverage : 82 fichiers, 1620 passés, aucun avertissement act ; lignes 99,28 %, branches 95 %
playwright test : 302 passés
```

La sonde P1 de la QA, rejouée sur une copie : profil relu (2 lectures), pas d'avertissement, formulaire d'ajout présent.

**À confirmer :** l'écran « Présenter mon activité » sans formulaire (`/vitrine`) reprend aussi le texte de l'accord, d'où deux fois « pas encore visible » ; « Ma vitrine » dit encore « activation » (texte antérieur, que FE-049 remplacera) là où les nouveaux textes disent « mise en ligne ».

**Retouches après la contre-revue :** n1 (profil relu même si la vérification échoue), n3 (texte propre à « Ma vitrine » sans vitrine ; remplace le premier « À confirmer » ci-dessus) et n4 (« mise en ligne » partout sur ces écrans, bandeau « déjà une vitrine » qui dit qu'elle n'est pas visible). Vitest : 1627 passés, 99,29 % des lignes, l'avertissement `Suspense` de n6 est réapparu une fois. Playwright : 301 puis 302 sur 302 ; l'échec est un test de focus de `gestion-realisations`, instable aussi sur la base a7ee864 (6 échecs sur 20 répétitions du fichier). Rare : si la relecture du profil échoue après n1 et que l'envoi suivant réussit, le bandeau peut dire « créée » sans « compte maintenant professionnel ».
