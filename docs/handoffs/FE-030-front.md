# Handoff FE-030 – Devenir professionnel en créant sa vitrine

**Branche :** feat/FE-030-devenir-professionnel (depuis main a7ee864)
**Statut :** PRÊT POUR QA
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
