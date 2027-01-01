# Rapport QA FE-044 – front

**Date :** 2027-01-01
**Commit examiné :** 3ba2792 (contre-revue ; première revue sur 5aef777)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

B1, B2 et M1 sont corrigés : voir « Contre-revue » en fin de rapport. Les sections 1 à 8 sont la première revue (5aef777, REJETÉ : 2 bloquants, 1 majeur, 5 mineurs), conservée telle quelle.

## 1. Discipline TDD

| Comportement | Commit test | Commit feat | Ordre respecté | Rouge rejoué par la QA |
|--------------|-------------|-------------|----------------|------------------------|
| Écran, liens directs, « déjà vu » | 087db16, f821fc4 | 91bbef9 | oui | oui : 16 échecs sur 087db16, 17 sur f821fc4 |
| Retour d'une vitrine (démonstration, 12 px) | 53304f3 | 48f5a96 | oui | oui : 3465 attendu, 3477 reçu |
| Choix en boutons | efc629d | d72fa8f | oui | oui : liens soulignés |
| « Aller au contenu » | 49b0389 | c4e6fe6 | oui | oui : écran fermé |

Preuve d'échec initiale présente et cohérente : oui. cb5d831 n'ajuste qu'une liste de clés, après le code. Le correctif c4e6fe6 (`|| hash`) est l'origine du bloquant B1.

## 2. Résultats automatiques

Mesures faites dans `fe044-node`, sur `/opt/repo`, comparé au commit 5aef777 (`frontend/` et `openapi/` identiques).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npx vitest run --coverage` | 83 fichiers, 1655 passés ; lignes 99,31 %, branches 95,08 % |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Sécurité (audits) | `npm audit` | non lancé (appel externe exclu) |
| Migrations, pytest | sans objet | aucun changement backend |
| Contrat OpenAPI | `npm run api:generate` puis `diff -r` | client identique |
| Bundle | `vite build` | JS initial 116,91 Ko gzip, CSS 3,47 Ko ; `Welcome` 1,05 Ko, `HomeRoute` 3,51 Ko |
| Lighthouse | non fait | |
| Playwright | `npx playwright test` | 314 passés |

## 3. Couverture des critères d'acceptation

| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| 1. Un écran, deux choix | Welcome.test « première visite » ; e2e/welcome 360 et 1280 | oui |
| 2. Passable, jamais deux fois, revu | Welcome.test « fermer », « revoir » ; e2e « au clavier » | **non** (B1) |
| 3. Deux chemins, aucun rôle changé | Welcome.test « Je présente » (seules écritures : OTP) | oui, sous réserve de la décision 1 |
| 4. Jamais en travers, connecté | Welcome.test « jamais en travers » | oui à l'exécution ; un chemin sans test (M1) |
| 5. « Déjà vu » seulement, stockage refusé ou plein | Welcome.test « stockage », « ne retient que » | oui |
| 6. Rien de demandé | Welcome.test « ne demande rien » | oui |
| 7. Textes vrais et simples | Welcome.test | voir décisions 1 et 2 |
| 8. Bundle, pas de saut, hors ligne | e2e « ne clignote pas », « hors ligne » ; build | **non** (B2 : saut à la fermeture) |
| 9. Accessibilité, mise en page | axe, focus, clavier, 200 % | oui hors B1 et B2 |

### Contrôles faits dans le navigateur (Chromium), sans défaut

- Sans accueil : `/shops/demo`, `/annonces/3`, `/recherche`, `/VITRINES/`, `/index.html`, `/paiement/retour` (renvoyé à `/`), filtre dans l'adresse.
- Rechargement, retour et avance du navigateur, second onglet, connexion faite dans un autre onglet : jamais remontré.
- Session expirée (rafraîchissement 401) : ni au premier écran, ni après « Accueil ».
- Stockage inaccessible, plein ou illisible : accueil habituel, aucune erreur en console, « Découvrir » fonctionne.
- Stockage vidé : il revient (attendu) ; seule clé écrite : `boutik224.welcome`.
- Aucun clignotement ; décalage de mise en page de l'écran : 0,0003.
- Service worker : `registerSW.js` enregistre seulement, sans rechargement forcé (lecture du code, mise à jour non simulée).

### Captures regardées

360x640, 360x740, 320x568, 1280x800, clair et sombre, police à 200 %. « Passer » sous le titre à 360 px n'est **pas gênant** : il reste en haut, à droite, avant le texte, assez grand, et les deux choix tiennent sans défiler. À 320x568 et à 200 %, les choix demandent de défiler (acceptable, « Passer » visible).

## 4. Problèmes

### [BLOQUANT] B1. L'accueil revient après « Passer » ou « Je cherche »
- **Où :** `frontend/src/features/welcome/HomeRoute.tsx:28` (avec l’état `welcomeAt`, ligne 23).
- **Observé :** `HomeRoute` reste monté après la fermeture et `welcomeAt` garde la clé du premier écran. Dès que l'adresse prend une ancre, `welcomeAt !== null && hash` est vrai : « Bienvenue sur Boutik224 » remplace l'accueil, à l'adresse `/#contenu`. Même chose après « Accueil » dans la navigation. Au clavier : « Passer », quatre Maj+Tab, Entrée.
- **Attendu :** jamais montré deux fois (critère 2). Le lien d'évitement mène au contenu de l'écran affiché.
- **Reproduire :** copier `qa_scratch/fe044_qa.spec.ts` dans `frontend/e2e/`, puis `npx playwright test e2e/fe044_qa.spec.ts -g B1` (2 échecs).
- **Piste (non essayée) :** oublier `welcomeAt` dès qu'une autre entrée sans ancre s'affiche. Ajouter le test « fermer, puis Aller au contenu » : le test actuel ne couvre que l'écran encore ouvert.

### [BLOQUANT] B2. L'accueil s'ouvre défilé, en-tête hors écran, après la fermeture
- **Où :** `frontend/src/features/welcome/Welcome.tsx:29` (`focus()` de `#contenu` au démontage).
- **Observé :** après « Passer » ou « Je cherche », `scrollY` vaut 84 à 360 px, 85 à 393 px, 22 à 1280 px. La marque, le thème, le profil et la bande de motif sont hors écran. Une ouverture normale de `/` est à 0. Tout nouveau venu qui ferme l'écran le subit.
- **Attendu :** l'accueil s'ouvre en haut, sans saut (critères 8 et 9).
- **Reproduire :** même fichier, `-g B2` (2 échecs).
- **Cause vérifiée :** avec `focus({ preventScroll: true })`, essayé sur une copie, les deux preuves B2 passent.

### [MAJEUR] M1. La garde « déjà connecté à l'ouverture » n'a aucun test
- **Où :** `frontend/src/app/services.ts:79` ; `frontend/src/features/welcome/Welcome.test.tsx:231` (« connectée dès l'ouverture »).
- **Observé :** ligne supprimée, les 1655 tests passent. `withSession` pose les jetons après la création des services : le test passe par l'abonnement (ligne 83), pas par une session relue dans le stockage. C'est pourtant le cas réel des personnes déjà connectées lors de la mise en production, qui verraient toutes l'accueil.
- **Attendu :** un test qui part d'un stockage contenant `boutik224.refresh`, sur un appareil sans `boutik224.welcome`.
- **Reproduire :** supprimer la ligne 79, puis `npx vitest run`.

### [MINEUR] m1. Mutations qui survivent
`HomeRoute.tsx:29` (condition `type !== 'POP'`), `Welcome.tsx:59` (`replace` de « Je cherche »), `welcomeMemory.ts:30` (`answer ??=`, utile au double rendu du mode strict, jamais testé). `|| hash` n'est couvert que par Playwright.

### [MINEUR] m2. Commentaire inexact dans la préparation commune
`frontend/src/test/render.tsx:82` : « sans rien écrire dans son stockage ». Le remplacement de `services.welcome` n'atteint pas la variable utilisée par `services.ts:79` et `:83`, qui écrit bien la clé (d'où les deux tests de connexion modifiés).

### [MINEUR] m3. « Un appui sur Accueil ensuite le montre » n'est pas toujours vrai
`HomeRoute.tsx:23`. Depuis `/?commune=kaloum` ou `/#contenu`, « Accueil » ne remonte pas le composant : pas d'accueil avant un passage par une autre page ou un rechargement. Sans effet gênant ; handoff §6.5 à préciser.

### [MINEUR] m4. Lien vers la racine avec paramètre de suivi
`HomeRoute.tsx:24`. `/?fbclid=...` (partage sur un réseau social) ne montre pas l'accueil. Voir décision 4.

### [MINEUR] m5. Focus après « Je présente mon activité »
Il va au contenu, pas au titre de la page d'arrivée (déjà signalé par le développeur).

## 5. Tests antérieurs modifiés

Aucun affaiblissement constaté.

- `HomePage.test.tsx` : l'assertion devient « le seul lien est `/bienvenue` », aussi stricte.
- `LoginPage.test.tsx`, `LoginDirectCode.test.tsx` : liste exacte des clés conservée, une de plus.
- `e2e/home.spec.ts` : renommage du morceau et un test ajouté.
- Correctif des 12 px (`demo/useReturnToPlace.ts`) : son test échoue sans lui.
- Préparation commune retirée sur une copie : 19 échecs Vitest (5 fichiers) et 20 échecs Playwright (hors preuves QA). Ils partent de « / », sauf la coquille (`AppShell.test.tsx`), « Retour » depuis une vitrine ouverte par lien (`PublicShopPage.test.tsx`, décision 3) et « revoir l'accueil ». Elle ne cache pas B1 ni B2, qui ne sont visibles que sur un appareil neuf et qu'aucun test ne cherchait.

## 6. Décisions pour le responsable produit

1. « Je cherche un commerce ou un artisan » mène à un accueil sans recherche en production (le critère 3 parle d'une recherche « existante » qui n'existe pas). Garder ce libellé ?
2. « Aujourd'hui : ouvrir la vitrine d'un commerçant » : l'application ne permet pas encore de mettre une vitrine en ligne (le rattachement de la photo exigée est impossible). Garder la ligne, ou la passer en « bientôt » ?
3. Première visite par un lien de vitrine : « Retour » mène à l'accueil des nouveaux venus. Acceptable ?
4. Liens vers la racine avec paramètre de suivi : montrer l'accueil ?

## 7. Tâches de suivi proposées

- Renforcer les tests de m1.
- Revoir les textes avec BE-077, FE-049 et la recherche.

## 8. Non vérifié

Vrai backend, téléphone réel, lecteur d'écran, Safari/iOS, application réellement installée, mise à jour réelle du service worker, réseau lent, Lighthouse, `npm audit`.

## Contre-revue du 2027-01-01 (commit 3ba2792)

**Verdict : APPROUVÉ.** BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3.

### Résultats

Mesures dans `fe044-node`, sur `/opt/repo` remis à jour puis comparé à 3ba2792 (`frontend/` et `openapi/` identiques).

| Vérification | Résultat |
|--------------|----------|
| Lint, typage, build | sans erreur |
| Client d'API régénéré | identique |
| Vitest avec couverture | 84 fichiers, 1674 passés ; lignes 99,28 %, branches 94,99 % ; `features/welcome` 98,4 % des lignes |
| Playwright, lancé seul | 324 passés (le test de focus de `gestion-realisations` a réussi cette fois) |
| Playwright, premier passage | 317 passés, 7 échecs de délai : lancé par erreur pendant la suite de `fe049-node`, mesure écartée |
| Bundle | JS initial 117,13 Ko gzip, CSS 3,49 Ko |

Avertissement restant : un « suspended resource » hors `act` dans `Welcome.test.tsx` (« revenir en arrière… »), alors que le handoff annonce aucun avertissement `act`. Sans effet sur le résultat.

**Ordre TDD :** d8c4b6a (tests) avant d51f6b9 (correctif). Rouge rejoué sur d8c4b6a : Vitest 12 échecs, 30 réussites ; `welcome.spec.ts` 15 échecs, 6 réussites, comme annoncé.

**Tests :** aucun affaiblissement. L'assertion de focus après « Je présente » est plus stricte ; le test mal nommé est renommé et le cas réel a le sien.

### État des points

| Point | État | Preuve |
|-------|------|--------|
| B1 accueil qui revient | corrigé | mes preuves passent ; 4 marches de 45 gestes chacune (ancre, marque, « Accueil », « Mes cartes », retour, avance, rechargement) après « Passer », « Je suis client », « Accueil » et la marque : jamais revu, en production et en mode strict ; second onglet et `/bienvenue` ouvert exprès puis quitté : corrects ; écran encore ouvert : « Aller au contenu » le garde |
| B2 page ouverte défilée | corrigé | `scrollY` 0 et focus sur le titre à 360x740, 1280x800, 360x420, 360x300 et à 200 %, par « Passer », « Je suis client », « Je présente » et « Découvrir » |
| M1 garde sans test | corrigé | mutant tué |
| m1 mutations | corrigé | `POP`, `replace` (deux liens), `??=`, ancre : tués |
| m2 commentaire | corrigé | `render.tsx` |
| m3 « Accueil » après un lien filtré | accepté | comportement testé et précisé au handoff §6.5 |
| m4 suivi des réseaux sociaux | corrigé | voir ci-dessous |
| m5 focus après « Je présente » | corrigé, sauf n1 | titre focalisé hors session et en session, réseau et code lents compris |

**Paramètres d'adresse :** avec accueil des nouveaux venus : `?fbclid`, `?utm_*`, `?gclid` avec `#_=_`, `#_=_`, `#autre`, `?`, `?Commune=`, `?page=2`. Sans accueil : `?q=`, `?commune=` (même vides), `?quartier=`, `?metier=` mêlé à `utm_source`, `?fbclid&commune`, `?fbclid#contenu`, `#contenu`, clé encodée `?%71=`.

**Décisions produit appliquées :** « Je suis client » et « Bientôt : la recherche d'un commerce ou d'un artisan. » (captures 360 clair et 1280 sombre regardées). « Ouvrir la vitrine d'un commerçant » reste dans « Aujourd'hui » à la condition que FE-049 soit fusionnée avant toute mise en service.

**Mutants sur le nouveau code :** oubli de l'état, filtres, renvoi d'adresse inconnue, ancien « tout paramètre est direct », transmission par `RequireAuth`, état du lien « Je présente », focus à l'ouverture et à l'arrivée, `scrollTop` (Playwright) : tous tués. Les deux `preventScroll` survivent, redondants avec `scrollTop = 0`.

### Nouveaux points

#### [MINEUR] n1. Focus perdu quand la vitrine existe déjà
- **Où :** `frontend/src/features/shop/ShopCreatePage.tsx:122` (renvoi vers `/vitrine` qui remplace l'état).
- **Observé :** depuis `/bienvenue`, « Je présente mon activité » avec une vitrine existante (client, professionnel, ambassadeur) arrive sur `/vitrine`, focus sur le corps de page. Sur 5aef777, il allait au contenu.
- **Attendu :** titre de « Ma vitrine » ou contenu focalisé.
- **Portée :** session ouverte et écran revu exprès seulement.

#### [MINEUR] n2. L'attente d'un titre tardif n'a pas de test
- **Où :** `frontend/src/features/welcome/useAnnounceArrival.ts:29-33`.
- **Observé :** sans l'observateur, Vitest et `welcome.spec.ts` passent ; le cas essayé (profil et vitrine lents) fonctionne aussi sans lui.
- **Attendu :** un test d'un titre qui arrive après le code, ou retrait de ce code.

#### [MINEUR] n3. L'arrivée est rejouée quand la session change
- **Où :** `frontend/src/features/welcome/useAnnounceArrival.ts:14`.
- **Observé :** accueil atteint par « Passer », page défilée (526 px), connexion dans un autre onglet : retour en haut et focus repris au titre. Un rechargement ne le rejoue pas.
- **Portée :** rare, l'écran étant de toute façon reconstruit à ce moment.

### Non vérifié

Vrai backend, téléphone réel, lecteur d'écran, Safari/iOS, application installée, mise à jour réelle du service worker, réseau 2G/3G, Lighthouse, `npm audit`. Le fichier `qa_scratch/fe044_qa.spec.ts` d'origine cherche l'ancien libellé « Je cherche… » : rejoué avec « Je suis client ».
