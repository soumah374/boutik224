# FE-010 : alignement du front sur les maquettes

Statut : PRÊT POUR QA. Branche `feat/FE-010-maquettes` (issue de `feat/FE-009-cartes-fidelite`, 32f08c4). Commits locaux seulement.

Références : images de la maquette et, pour les valeurs exactes, le code source fourni par l'utilisateur (`conakry-market-connect`, lu seulement). Image contre code : l'image fait foi.

## Écrans

| Écran | Route | Démonstration (dev, `build:demo`) | Production |
|---|---|---|---|
| Coque | toutes | en-tête sur surface, motif sur l'accueil, navigation Accueil / Mes cartes / Vitrine (+ Composants), thème, pied de page « démonstration » | ni « Composants » ni pied de page |
| Accueil | `/` | héros, recherche, quartier, panneau, six métiers, artisans, annonces | titre, métiers, quartier, « Près de chez moi » |
| Vitrine | `/shops/:id` | fiche à motif, badges, réalisations, annonces, avis ; `/shops/demo-<nom>` sans appel à l'API | fiche à motif avec les seules données de l'API |
| Vitrines | `/vitrines` | - | cible de « Vitrine » hors session, et connecté sauf professionnel |
| Profil | `/profil` | ajout de « Apparence » (Automatique, Clair, Sombre) | idem |
| Cartes | `/cartes`, `/cartes/:id` | deux cartes, QR, validité, tampon d'essai | « bientôt disponibles » |
| Guide de style | `/style` | clair et sombre côte à côte | absent |

Thème : celui du système, sauf choix gardé sur l'appareil (bouton à deux états dans l'en-tête, trois choix dans le profil, synchronisé entre onglets) (`boutik224.theme`, pas une donnée personnelle). `public/theme.js` le pose avant le premier affichage (script externe, compatible `script-src 'self'`).

Entrée « Vitrine » : sans session, la vitrine d'exemple en démonstration, `/vitrines` en production. Connecté : `/vitrine` pour un professionnel, `/vitrines` pour les autres rôles et tant que le rôle n'est pas connu. Le rôle vient de `GET /api/v1/me/`, lu dans le cache : la coquille ne le demande pas elle-même, car consulter une page publique n'envoie rien de la session (test « session périmée »). Le profil et `/vitrines` le lisent ; `/vitrines` renvoie alors le professionnel vers `/vitrine`. L'entrée n'est pas active sur `/shops/:id` d'un autre commerçant. Profil : pictogramme discret dans l'en-tête.

Aucun endpoint ajouté. `npm run api:check` : aucun écart. Aucune dépendance ajoutée.

## Preuves rouges (avant le code)

| Lot | Commit de test | Échec observé |
|---|---|---|
| Coque et thème | 2342281 | 27 échecs / 74 réussites (tests ciblés), thème 5/5 en échec |
| Accueil | dc56cbc | nombre non relevé à l'époque ; rejeu : 33 échecs, 956 réussites |
| Vitrine | 5f5b735 | `8 failed, 125 passed (133)` |
| Cartes | 40c2153 | `3 failed, 9 passed` ; `CardsPage.test.tsx` ne se chargeait pas (`resetDemoCards` absent) |
| Style | 234d299 | `7 failed (7)` |

Pas en test d'abord : les alignements visuels faits après comparaison (motif, pictogrammes, dimensions, débordement de l'en-tête, nombre d'artisans) ; le test du lien d'évitement est arrivé avec son code ; les parcours Playwright ont été mis à jour après les écrans.

### Sorties rejouées

Les sorties d'origine n'avaient pas toutes été gardées. Ce qui suit est un **rejeu** fait après la revue QA (`npx vitest run`, suite complète, chaque commit de test extrait dans un arbre de travail temporaire supprimé ensuite) : totaux et noms des tests en échec tels qu'affichés.

Commit 2342281 :

```
Test Files  4 failed | 48 passed (52)
Tests  27 failed | 953 passed (980)

FAIL src/components/layout/AppShell.test.tsx > coquille sur ordinateur > une seule navigation, dans l’en-tête, avec « Composants » en démonstration
FAIL src/components/layout/AppShell.test.tsx > coquille sur téléphone > en-tête de marque avec son losange, profil, thème, et trois destinations en bas
FAIL src/components/layout/AppShell.test.tsx > coquille sur téléphone > la bande de motif est sur l’accueil, et là seulement
FAIL src/components/layout/AppShell.test.tsx > démonstration et production > démonstration : pied de page qui dit que tout est fictif
FAIL src/components/layout/AppShell.test.tsx > démonstration et production > production : ni « Composants » ni pied de page de démonstration
FAIL src/components/layout/AppShell.test.tsx > entrée « Vitrine » : jamais d’impasse > connecté, la page publique mène directement à « Ma vitrine »
FAIL src/components/layout/AppShell.test.tsx > entrée « Vitrine » : jamais d’impasse > démonstration : la vitrine d’exemple
FAIL src/components/layout/AppShell.test.tsx > entrée « Vitrine » : jamais d’impasse > la page publique dit comment voir une vitrine, et où gérer la sienne
FAIL src/components/layout/AppShell.test.tsx > entrée « Vitrine » : jamais d’impasse > production, connecté : son espace « Ma vitrine »
FAIL src/components/layout/AppShell.test.tsx > entrée « Vitrine » : jamais d’impasse > production, visiteur : une page publique qui explique, sans connexion forcée
FAIL src/components/layout/AppShell.test.tsx > profil, depuis l’en-tête > déconnexion, puis « Profil » : la connexion est de nouveau proposée
FAIL src/components/layout/AppShell.test.tsx > profil, depuis l’en-tête > les pages de gestion de la vitrine sont rangées sous « Vitrine »
FAIL src/components/layout/AppShell.test.tsx > profil, depuis l’en-tête > sans session : connexion
FAIL src/components/ui/Motif.test.tsx > Motif > bande de l’en-tête : des chevrons répétés sur toute la largeur
FAIL src/components/ui/Motif.test.tsx > Motif > grand format : chevrons, losanges emboîtés et traits, centrés et jamais déformés
FAIL src/styles/tokens.test.ts > variables de couleur > maquette en thème dark > les contours de carte ont la teinte des champs
FAIL src/styles/tokens.test.ts > variables de couleur > maquette en thème dark > motif : or sur fond couleur de marque (décor seul, sans exigence de contraste)
FAIL src/styles/tokens.test.ts > variables de couleur > maquette en thème dark > texte sur un aplat de marque ≥ 4,5
FAIL src/styles/tokens.test.ts > variables de couleur > maquette en thème light > les contours de carte ont la teinte des champs
FAIL src/styles/tokens.test.ts > variables de couleur > maquette en thème light > motif : or sur fond couleur de marque (décor seul, sans exigence de contraste)
FAIL src/styles/tokens.test.ts > variables de couleur > maquette en thème light > texte sur un aplat de marque ≥ 4,5
FAIL src/styles/tokens.test.ts > variables de couleur > un thème peut se poser sur un bloc seul (page /style, côte à côte)
FAIL src/theme/theme.test.tsx > choix du thème > le choix survit à la visite suivante, posé avant le premier affichage
FAIL src/theme/theme.test.tsx > choix du thème > sans choix, on suit le système : rien n’est forcé ni mémorisé
FAIL src/theme/theme.test.tsx > choix du thème > script externe, dans l’en-tête, avant l’application : compatible avec une CSP stricte
FAIL src/theme/theme.test.tsx > choix du thème > une valeur inconnue ou un stockage refusé ne cassent rien
FAIL src/theme/theme.test.tsx > choix du thème > « Sombre » bascule toute la page par un seul attribut, et le choix est mémorisé
```

Commit dc56cbc :

```
Test Files  2 failed | 50 passed (52)
Tests  33 failed | 956 passed (989)

FAIL src/components/ui/cards.test.tsx > ArtisanCard > nom, métiers, quartier, note et badges
FAIL src/components/ui/cards.test.tsx > ListingCard > métier et « Voir la vitrine » : montrés, sans second lien
FAIL src/components/ui/cards.test.tsx > Rating > écrit la note et le nombre d’avis
FAIL src/features/home/HomePage.test.tsx > accueil d’un visiteur sans session > au clavier : recherche, bouton « Rechercher », quartier
FAIL src/features/home/HomePage.test.tsx > accueil d’un visiteur sans session > s’affiche sur « / » sans compte, avec quartiers et métiers de l’API
FAIL src/features/home/HomePage.test.tsx > accueil d’un visiteur sans session > un seul choix : toute la ville, toute une commune ou un quartier
FAIL src/features/home/HomePage.test.tsx > démonstration > commune inconnue dans l’adresse : toute la ville, comme l’affiche la liste
FAIL src/features/home/HomePage.test.tsx > démonstration > filtre par recherche, métier et commune, et charge la suite
FAIL src/features/home/HomePage.test.tsx > démonstration > la maquette : panneau, artisans avec note, annonces avec prix et compte
FAIL src/features/home/HomePage.test.tsx > démonstration > le quartier choisi filtre les artisans et les annonces
FAIL src/features/home/HomePage.test.tsx > métiers : les six de la maquette, puis tous > démonstration : noms courts, puis les autres
FAIL src/features/home/HomePage.test.tsx > métiers : les six de la maquette, puis tous > production : noms courts, puis les autres
FAIL src/features/home/HomePage.test.tsx > métiers : les six de la maquette, puis tous > référentiel sans les six : on montre ce qu’il sert, six au plus d’abord
FAIL src/features/home/HomePage.test.tsx > production : ce qu’on peut vraiment faire > choisir un quartier n’ajoute pas d’étape à l’historique
FAIL src/features/home/HomePage.test.tsx > production : ce qu’on peut vraiment faire > démonstration : « Rechercher » est l’action principale, « Près de chez moi » en contour
FAIL src/features/home/HomePage.test.tsx > référentiels hors ligne > garde les dernières données, et elles seules, pour la visite suivante
FAIL src/features/home/HomePage.test.tsx > référentiels hors ligne > ignore une donnée gardée illisible : pas du JSON
FAIL src/features/home/HomePage.test.tsx > référentiels hors ligne > ignore une donnée gardée illisible : {"at":1,"data":[null]}
FAIL src/features/home/HomePage.test.tsx > référentiels hors ligne > ignore une donnée gardée illisible : {"at":1,"data":{}}
FAIL src/features/home/HomePage.test.tsx > référentiels hors ligne > une erreur de rafraîchissement ne cache pas les données gardées
FAIL src/features/home/HomePage.test.tsx > zone métiers > hors ligne sans données : message clair, puis chargement au retour du réseau
FAIL src/features/home/HomePage.test.tsx > zone quartiers > hors ligne sans données : message clair, puis chargement au retour du réseau
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » : précision et choix faits pendant l’attente > précision de 20000 m : aucun quartier affirmé, choix manuel proposé
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » : précision et choix faits pendant l’attente > précision de 2001 m : aucun quartier affirmé, choix manuel proposé
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » : précision et choix faits pendant l’attente > précision de NaN m : aucun quartier affirmé, choix manuel proposé
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » : précision et choix faits pendant l’attente > un choix à la main remplace le message « le plus proche »
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » : précision et choix faits pendant l’attente > une réponse tardive garde la recherche saisie entre-temps
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » : précision et choix faits pendant l’attente > une réponse tardive ne remplace pas une commune choisie à la main
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » > loin de Conakry
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » > ne demande la position qu’après un appui, puis choisit le quartier le plus proche
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » > position introuvable
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » > refus : message, et la liste reste utilisable
FAIL src/features/home/HomePage.test.tsx > « Près de chez moi » > téléphone sans géolocalisation
```

Commit 5f5b735 :

```
Test Files  1 failed | 51 passed (52)
Tests  8 failed | 992 passed (1000)

FAIL src/features/shop-public/PublicShopPage.test.tsx > ce que l’API ne fournit pas > démonstration : réalisations, avis et badges, dits fictifs par le pied de page
FAIL src/features/shop-public/PublicShopPage.test.tsx > emplacement de la photo > sans photo : motif et pictogramme du métier, décoratifs, rien qui semble charger
FAIL src/features/shop-public/PublicShopPage.test.tsx > emplacement de la photo > un seul motif sur l’écran, dans l’application
FAIL src/features/shop-public/PublicShopPage.test.tsx > retour > arrivé par un lien direct, « Retour » mène à l’accueil
FAIL src/features/shop-public/PublicShopPage.test.tsx > vitrine d’exemple de la maquette > la fiche : métier, note, badges, description, quartier, horaires, sans appel à l’API
FAIL src/features/shop-public/PublicShopPage.test.tsx > vitrine d’exemple de la maquette > réalisations, ses annonces et avis ; rien d’un autre métier
FAIL src/features/shop-public/PublicShopPage.test.tsx > vitrine d’exemple de la maquette > sans avis, on le dit
FAIL src/features/shop-public/PublicShopPage.test.tsx > vitrine d’exemple de la maquette > « Appeler » ne compose aucun numéro et le dit
```

Commit 40c2153 :

```
Test Files  2 failed | 50 passed (52)
Tests  3 failed | 969 passed (972)

FAIL src/components/ui/loyalty.test.tsx > LoyaltyCard > annonce « 6 tampons sur 10 » en texte ; les ronds sont décoratifs
FAIL src/components/ui/loyalty.test.tsx > LoyaltyCard > jamais plus de tampons que de cases
FAIL src/components/ui/loyalty.test.tsx > LoyaltyCard > un tampon posé se distingue par sa coche, pas par sa seule couleur
FAIL src/features/loyalty/CardsPage.test.tsx [ src/features/loyalty/CardsPage.test.tsx ]
```

Commit 234d299 :

```
Test Files  1 failed | 51 passed (52)
Tests  7 failed | 996 passed (1003)

FAIL src/features/style-guide/StylePage.test.tsx > page /style > Version claire : tous les composants
FAIL src/features/style-guide/StylePage.test.tsx > page /style > Version sombre : tous les composants
FAIL src/features/style-guide/StylePage.test.tsx > page /style > aucune violation axe, ni repère en double
FAIL src/features/style-guide/StylePage.test.tsx > page /style > montre côte à côte la version claire et la version sombre, sans toucher au thème
FAIL src/features/style-guide/StylePage.test.tsx > page /style > ouvre les filtres, la confirmation et un message temporaire
FAIL src/features/style-guide/StylePage.test.tsx > page /style > pose un tampon de démonstration
FAIL src/features/style-guide/StylePage.test.tsx > page /style > s’ouvre sans compte, dans la coque, avec des données dites fictives
```

## Résultats

Après les corrections ci-dessous :

- `npm test` : 56 fichiers, 1050 tests verts, 0 avertissement `act(...)` sur 8 passes.
- Couverture (`test:cov`) : 99,05 % des lignes, 94,2 % des branches.
- `npm run lint`, `npm run typecheck`, `npm run build`, `npm run api:check` : sans erreur ni écart.
- Bundle initial : 112,9 Ko gzip (JS + CSS), limite 200 Ko.
- `npx playwright test` : 137 verts (Chromium, API simulée).
- Production : ni textes ni noms de démonstration dans `dist/`.

## Corrections après le rapport QA

| Réserve | Correctif | Test (échec observé avant) |
|---|---|---|
| Majeur 1 : bouton en chargement grisé | l'atténuation exclut `aria-busy` ; le bouton reste non activable | `Button.test.tsx` ; `e2e/style.spec.ts`, contraste mesuré dans les deux thèmes (2,92 avant) |
| Mineur 1 : focus après « Charger plus » | focus sur la première annonce ajoutée | `HomePage.test.tsx` |
| Mineur 2 : « Voir la vitrine » vers la page ouverte | « Ses annonces » sans lien ni mot d'action | `PublicShopPage.test.tsx` |
| Mineur 3 : thème entre onglets | écoute de `storage` | `theme.test.tsx` (1 échec) |
| Mineur 4 : « Retour » et « Tous les métiers » décalés | retrait gauche supprimé | `e2e` « s'aligne » (19 px d'écart, 4 échecs) |
| Mineur 5 : textes de démonstration en production | déplacés dans `src/demo/shell.json`, ajoutés en développement et `build:demo` seulement | `src/i18n/fr.test.ts` ; contrôle des fichiers construits dans `e2e/home.spec.ts` |
| Mineur 6 : position perdue au retour | annonces chargées et hauteur retenues en mémoire (`useReturnToPlace`) | `HomePage.test.tsx` ; `e2e/home.spec.ts` (attendu 4616, obtenu 1959) |
| Mineur 7 : sorties rouges absentes | rejeu ci-dessus | - |
| Mineur 8 : « sans rien recouvrir » non vérifié | croisements et points interceptés contrôlés | `e2e/cards.spec.ts` ; test seul, vérifié en injectant un chevauchement (2 échecs), puis retiré |
| Mineur 9 : avertissements `act(...)` | les tests attendent leur état final ; modules différés chargés d'avance dans trois fichiers | 0 avertissement sur 10 passes consécutives |

Mineur 9 : un garde faisant échouer tout avertissement avait été posé (9 échecs, 1002 réussites) puis retiré, car les avertissements de chargement différé dépendent du temps et il échouait au hasard. Rien n'empêche donc leur retour, et 10 passes ne prouvent pas qu'une machine chargée n'en verra aucun.

## Décisions de l'utilisateur (transmises par le coordinateur après la revue)

1. Madina est à Matam : « Madina, Matam » dans les données d'exemple ; tous les couples quartier, commune sont vérifiés contre le référentiel (`src/demo/artisans.test.ts`). Aucun autre n'était faux.
2. Thème : « Automatique (réglage du téléphone) », « Clair », « Sombre » dans le profil ; « Automatique » efface le choix. Le bouton de l'en-tête reste à deux états.
3. « Vitrine » selon le rôle (voir plus haut). `/vitrines` ne redirige plus que le professionnel.
4. Chevron des cartes, « Tous les métiers (20) », pictogramme Profil : conservés.
5. L'utilisateur confirme avoir le droit de réutiliser le logo, le motif et les pictogrammes de `conakry-market-connect`. Les pictogrammes tracés d'après Lucide gardent la mention de licence ISC : `frontend/public/licences/lucide-ISC.txt`.

Tests des décisions écrits avant le code : 14 échecs, 213 réussites (fichiers visés). Deux ont changé avec le code : ceux de l'entrée « Vitrine » (le rôle n'est plus demandé par la coquille) et « affiche le numéro masqué » (le libellé « Automatique (réglage du téléphone) » correspondait à `/téléphone/`).

## Tests anciens modifiés (maquette)

- Motif : le contraste 3:1 entre ses formes n'est plus exigé ; motif attendu sur la photo de vitrine.
- Accueil : un seul choix « Votre quartier » ; six métiers puis « Tous les métiers », aussi sur grand écran ; la première action sans défiler est « Rechercher » en démonstration.
- Cartes : toutes en entier. « Voir la carte » et les lignes compactes n'existent plus ; le nom ouvre le détail. Les tests « action au-dessus de la navigation » sont remplacés par « le tampon d'essai s'atteint et le message est entier ». Tampons vides numérotés, sans cadeau.
- Style : plus de bascule propre à la page.
- Aides Playwright : la navigation « qui cache » est seulement celle collée en bas ; les formes internes des SVG ne comptent plus comme débordement.

## Écarts avec la maquette

1. QR code non inversé en sombre (`--qr-fg` sur `--qr-bg`) : un code inversé se lit mal. Son contenu n'est pas défini par le backend : valeur d'exemple.
2. Pictogramme « Profil » ajouté dans l'en-tête ; masqué libellé du thème sous 340 px.
3. « Tous les métiers (20) » sous les six tuiles.
4. Chevron après le nom d'une carte (ouvre le détail).
5. « Charger plus » sous les annonces (7 annonces d'exemple, 6 affichées).
6. Vitrine réelle : « Partager », état ouvert ou fermé, téléphone, semaine et itinéraire conservés.
7. Numéros au format fictif `6XX` au lieu de « 612 34 56 78 ».
8. Guide de style : exemples supplémentaires gardés ; libellés distincts pour les champs en erreur.
9. Un bouton peut désormais se passer de pictogramme (revient sur la règle FE-006).
10. Défauts non repris : « common.neuf », restauration chez la couturière, bouton soleil invisible, thème à moitié appliqué, tuiles « Restauration » collées aux bords.
11. Désaccord entre images : quatre artisans (clair) ou cinq (sombre et code) ; cinq retenus.
12. Bouton en chargement : la maquette le grise, l'accessibilité l'emporte.
13. « Ses annonces » : la maquette montre « Voir la vitrine » sur la vitrine elle-même ; retiré, puis rétabli (voir « Seconde reprise »).
14. « Madina, Matam » au lieu de « Madina, Dixinn ».

## Limites à connaître

- « Automatique » ne se choisit que dans le profil, donc avec un compte : un visiteur qui a touché le bouton de l'en-tête ne peut pas revenir au réglage du téléphone.
- Après un rechargement, l'entrée « Vitrine » d'un professionnel pointe `/vitrines` jusqu'à ce que son rôle soit lu ; la page le renvoie alors vers sa vitrine.

## Corrections après la seconde revue

| Point | Correctif | Test (échec observé avant) |
|---|---|---|
| Données d'une session à l'autre | un cache de requêtes par session (`AppProviders`), pour toute connexion ou fin de session | `SessionIsolation.test.tsx` ; `e2e/session.spec.ts` |
| Onglets | la session suit les autres onglets (`api/tokens.ts`, repère `boutik224.session`) | `tokens.test.ts` ; `SessionIsolation.test.tsx` ; `e2e/session.spec.ts` |
| N1 : écoute du thème | une fonction par abonnement | `theme.test.tsx` |
| N2 : page publique avant « Ma vitrine » | squelette pendant la lecture du rôle, 4 s au plus ; rien sans session, hors ligne ou en échec | `AppShell.test.tsx` |
| N3 : « Retour » sans effet | `replace` sur « Ma vitrine » | `e2e/session.spec.ts` |

### Session

- La cause était commune : le cache n'était vidé qu'à certaines sorties volontaires. Il est désormais lié à l'identifiant de session du magasin de jetons, qui change à la connexion, à l'expiration, au refus du rafraîchissement, à la déconnexion, à la suppression du compte, à la révocation de l'appareil courant et à un changement fait dans un autre onglet. Les gardes propres à la déconnexion et à la suppression (`queryClient.clear()`) sont retirées.
- L'écran repart à neuf : saisies en cours et mémoires de liste comprises ; les réponses tardives et les envois en attente hors ligne de la session précédente sont sans effet. Une déconnexion qui répond après la connexion d'un autre compte ne le déconnecte pas.
- `boutik224.session` est un identifiant aléatoire de connexion, sans donnée du compte. Restent sur l'appareil : référentiels, vitrines publiques, identifiant d'installation, choix du thème.

Tests écrits avant le code : 15 échecs, 44 réussites (fichiers visés), et les 3 parcours Playwright en échec. Le cas « écritures reçues une à une » a été trouvé par le parcours à deux onglets, puis fixé par deux tests d'abord en échec.

Tests existants ajustés au repère de session : contenu du stockage dans `tokens.test.ts`, `LoginPage.test.tsx` et `LoginDirectCode.test.tsx`.

### Non couvert

- Entre l'écriture par un onglet et la notification des autres, un bref intervalle subsiste ; les écritures et fermetures de session d'un onglet en retard sont refusées, mais ce cas n'est pas testé dans un vrai navigateur.
- Deux onglets d'une même session qui rafraîchissent en même temps : inchangé.
- Sessions ouvertes avant ce correctif : le repère n'apparaît qu'à la connexion suivante.
- Un onglet passe au compte connecté ailleurs sans message qui l'annonce.
- Vérifié sur Chromium avec API simulée seulement.

## Reprise de la vitrine (2026-12-23)

Demande : « intègre la vitrine conformément au modèle fourni ». Le premier alignement avait les bons éléments, dans le bon ordre, mais pas les cotes : jusqu'à 34 px d'écart vertical sur la fiche.

Cotes relevées sur `vitrine-mobile.png` et `vitrine-desktop (1).png`, contrôlées par `e2e/vitrine-maquette.spec.ts` (2 px près).

| Mesure (px) | Maquette | Avant | Après |
|---|---|---|---|
| Téléphone : haut de « Retour » / de la fiche | 97 / 161 | 89 / 149 | conforme |
| Téléphone : nom (taille) | 28 | 26 | conforme |
| Téléphone : bas de la fiche | 918 | 885 | conforme |
| Ordinateur : fiche (haut, bas) | 169, 611 | 165, 585 | conforme |
| Ordinateur : description / lieu / encart | 382 / 462 / 530 | 372 / 444 / 504 | conforme |
| Note : valeur, nombre d'avis (x) | 619, 665 | 609, 653 | conforme |
| Réalisations : photo / tuile | 180 / 230, sans filet | 157 / 207, avec filet | conforme |
| Annonces (ordinateur) : étiquette, titre, prix, lieu | 39, 34, 40 | 35, 33, 35 | conforme |
| Contacts sur ordinateur : largeur de chaque bouton | 203 | 199 | conforme |
| Contacts sur téléphone | filet, 65 px de haut | sans filet, 64 | conforme |
| Vitrine de l'API : étiquette métier, puis nom à l'état | 32 et 20 | 36 et 12 | conforme |

Aussi : icônes « Retour » et contacts à 20 px, badges à 28 px de haut.

Composants partagés ajustés sur les valeurs du code de la maquette, donc visibles ailleurs : note et étoiles (espacements), badges, étiquette métier, carte d'annonce (accueil), en-tête (interlettrage de la marque, bouton de thème), navigation basse (68 px ramenés à 65). La suite Playwright complète passe ; l'accueil a été revu à l'œil à 1280 px.

### Preuve rouge

Commit `test(vitrine)` 5b95da2 : `4 failed`, dont « cardBottom : 885 au lieu de 918 », « workMedia : 157 au lieu de 180 », `border-bottom-width` à `1px`, « tagHeight : 36 au lieu de 32 ».

Le test a changé après le rouge : à 360 px, le titre et le prix d'annonce ne sont plus vérifiés (le titre passe à la ligne et l'image de référence ne montre pas cette zone) ; ils le restent à 1280 px. Au rouge, chaque test s'arrête à son premier groupe d'écarts : la barre de contact, la navigation et la marque, écrites avant le code, n'ont pas été vues en échec. Le bouton de thème (icône 20 px, écart 4 px) n'est couvert par aucun test.

### Résultats

`npm test` 1050 verts (56 fichiers) ; `npm run lint`, `typecheck`, `build`, `api:check` sans erreur ni écart ; `npx playwright test` 141 verts.

### Écarts restants sur la vitrine, à trancher par l'utilisateur

- Pictogramme « Profil » dans l'en-tête : à partir de 1280 px, il est sorti de la rangée et ne décale plus rien ; en dessous, le bouton de thème reste décalé d'environ 50 px.
- « Madina, Matam » au lieu de « Madina, Dixinn ».
- Démonstration : les boutons de contact n'appellent aucun numéro.
- Vitrine de l'API : « Partager », état ouvert ou fermé, téléphone, horaires de la semaine et itinéraire en plus ; ni description, ni horaires en une ligne, ni encart. Notes, badges, réalisations et avis d'exemple en développement et `build:demo` seulement ; ni annonces.
- Connecté, l'entrée « Vitrine » mène à `/vitrine` ou `/vitrines`, pas à la vitrine d'exemple : ouvrir `/shops/demo-aissatou`.

## Seconde reprise de la vitrine (2026-12-23)

| Point | Avant | Après |
|---|---|---|
| « Voir la vitrine » dans « Ses annonces » | retiré (Mineur 2 de la QA) | rétabli comme sur la maquette ; ramène en haut de la fiche, focus compris |
| Cartes d'annonce / titre des avis (ordinateur, px) | bas à 1361 / 1406 | 1422 / 1469, conforme |
| Navigation et bouton de thème à 1280 px | décalés de 25 et 49 px | conforme (2 px près) |
| Pastilles des pictogrammes | 66 px | 64 px, conforme |

`ListingCard` reçoit `onOpen`. L'espace au-dessus de « Voir la vitrine » (8 px) et les pastilles changent aussi sur l'accueil.

Preuve rouge : `PublicShopPage.test.tsx` 1 échec, `vitrine-maquette.spec.ts` 2 échecs. Deux repères du test d'en-tête ont été corrigés ensuite : bord du lien et non du mot (475), thème sombre comme sur l'image.

`vitrine-desktop.png` est une capture prise pendant un changement de thème (nom illisible, couleurs mêlées, texte brut `common.neuf`, plat du jour chez une couturière) : ces défauts ne sont pas repris. Référence de couleurs : `vitrine-desktop (1).png`.

### Après la troisième revue QA

- Débordement horizontal avec une police agrandie : le seuil de l'icône « Profil » passe de 1280 px à 80rem. Test Playwright à 18, 20 et 24 px, 4 échecs sur 5 avant le correctif (12 à 21 px d'excès).
- Clic modifié et absence de navigation avec `onOpen` : tests ajoutés après le code, vérifiés en retirant chaque garde.
- Résultats : `npm test` 1055 verts, Playwright 148 verts, `lint` et `typecheck` sans erreur.
- Reste : après « Voir la vitrine » au clavier, le focus va sur le contenu, sans contour visible ; la tabulation suivante montre « Retour ».

## Demandes au backend

Sans ces API, les écrans restent en démonstration : recherche et annonces, notes et avis, badges, réalisations, cartes de fidélité (tampons, récompense, validité, contenu du QR code).

## Non vérifié

Firefox et Safari, appareils réels, lecteur d'écran à la main, Lighthouse, en-tête CSP réel, Node 22 (exécuté avec 21.0.0), backend réel. Pas de revue par un agent de relecture.

Pour la vitrine réelle (`GET /api/v1/shops/{shop_id}/`) :

- `photos` ne donne que `id` et `key` : il manque les adresses des images (et de leurs tailles) pour remplacer le motif et les emplacements.
- Aucune description de la vitrine.
