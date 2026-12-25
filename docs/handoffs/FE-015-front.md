# Handoff FE-015 – Ne plus revenir à la page quittée

**Agent :** frontend-react
**Branche :** fix/FE-015-accueil-page-quittee (depuis `origin/main` ae1a72a)
**Statut :** PRÊT POUR QA

## 1. Cause

La QA décrivait un intervalle entre l'affichage du nouvel écran et le nettoyage du `useEffect` de `useNearMe`. Il existe, mais il n'est que la fin d'un intervalle bien plus long.

React Router change d'écran dans une transition (`startTransition`). L'adresse de l'historique change dès l'appui ; la page suivante étant chargée à la demande, **la précédente reste affichée et montée tant que son code n'est pas arrivé**, soit plusieurs secondes sur un réseau lent. Une position reçue pendant ce temps passait le test « page montée » : `setSearchParams`, résolu sur l'adresse encore rendue (`/`), remplaçait `/cartes` par `/?commune=…`.

`useLayoutEffect` seul **ne ferme pas** cet intervalle : essayé, le test de la page en cours d'affichage passe au vert, celui de la page en chargement reste rouge.

## 2. Correctif

`src/lib/useStillOnPage.ts` : **l'adresse** de l'historique est-elle toujours celle de la page. L'historique n'est accessible que par `UNSAFE_NavigationContext` de React Router. Trois garde-fous (`useStillOnPage.test.tsx`) : sous `BrowserRouter`, l'adresse lue est celle du moment ; un routeur sans historique lisible lève une erreur explicite ; le code de l'application ne contient ni `createBrowserRouter`, ni `createHashRouter`, ni `RouterProvider`, ni `HashRouter`. Un `basename` ne doit pas être ajouté sans le retirer avant comparaison (détecté, voir §7).

| Endroit | Réponse tardive | Effet |
|---|---|---|
| `useNearMe.ts` | position | adresse inchangée si la page est quittée, ou si c'est une autre instance de l'accueil ; l'attente du bouton s'arrête |
| `ShopCreatePage.tsx`, `ShopEditPage.tsx`, envoi | vitrine enregistrée | `/vitrine` si la personne est sur la page, même revenue après être partie ; sinon rien |
| `ShopCreatePage.tsx`, ouverture ; `VitrinesPage.tsx` | vitrine trouvée, rôle `pro` | pas de `<Navigate>` si la page est quittée |
| `LoginPage.tsx` | code vérifié | une personne connectée sur `/connexion` va à sa destination ; si elle a demandé une autre page, elle n'en est pas détournée |

**Connexion (majeur de la QA).** La redirection ne dépend plus de l'instance qui a envoyé le code : `useVerifyOtp` ouvre la session, `LoginPage` redirige toute session ouverte. Conséquences : ouvrir `/connexion` en étant déjà connecté mène au profil (avant : formulaire) ; de même après une connexion faite dans un autre onglet.

**À valider : changer de compte passe par « Se déconnecter ».** Avant, un connecté qui ouvrait `/connexion` (second onglet, lien gardé) pouvait s'y connecter avec un autre numéro. Ce n'est plus possible. Le parcours `session.spec.ts` « deux onglets » le faisait : il se déconnecte désormais avant (seul test existant modifié) ; le passage direct de A à B entre onglets n'y est plus couvert. Si cet usage doit rester, l'alternative est de ne rediriger que la session ouverte depuis l'onglet, au prix de la règle « jamais devant le formulaire ».

**Vitrine, même aller-retour.** La création et la modification avaient la même régression (formulaire resté affiché après l'enregistrement) : corrigé, testé.

Recherche dans `src` : tous les `navigate(`, `setSearchParams`, `<Navigate>` et réponses différées. Laissés tels quels :
- `useLogout` et `useEndSession` (déconnexion, suppression du compte, appareil courant révoqué) : la session se termine, le retour à l'accueil ou à la connexion est voulu.
- `RequireAuth` : **reproduit par la QA** (mineur 3, antérieur, hors critères). La redirection de fin de session l'emporte sur une page publique demandée et encore en chargement.
- `ShopLayout` (appui), `ShopForm` (position : remplit des champs, ne change pas l'adresse), `useImageUpload` (aucune navigation).

## 3. Réserves de FE-014

- **Sept envois au plus** (`resend.ts`) : borne explicite `MAX_SENDS`. Une minuterie en avance de 1 ms faisait partir le créneau de 34 s à 33,999 s, puis un huitième envoi.
- **Deux conditions de `client.ts`** : tests ajoutés (envoi de 34 s en échec ; renouvellement par un autre onglet pendant l'attente), vérifiés en retirant chaque condition. Le code était juste.
- **Attente après `Retry-After`** : texte corrigé (handoff FE-014 §6), comportement gardé. Couper l'attente rendrait la main plus tôt, mais obligerait à retoucher « Réessayer » entre l'instant imposé et la fin de la fenêtre : avec `Retry-After: 30`, il resterait environ 4 s, sinon reconnexion. Attendre sauve la session sans geste de plus. Le cas suppose un quota atteint pendant une reprise. La règle des 35 s ne change pas.

## 4. Tests et preuve rouge

| Fichier | Tests |
|---|---|
| `features/home/HomeLeave.test.tsx` | page en chargement (2), page à son affichage, page rouverte |
| `e2e/home-leave.spec.ts` | le cas réel : code de « Mes cartes » retenu, position donnée ensuite |
| `ShopCreatePage`, `ShopEditPage`, `LoginRedirect` | réponse après le départ (5 cas) |
| `routes/lateRedirect.test.tsx` | les deux redirections, connexion quittée pendant le chargement |
| `LoginRedirect`, `ShopCreatePage`, `ShopEditPage` | page quittée puis retrouvée ; session déjà ouverte |
| `e2e/home-leave.spec.ts` (second parcours) | connexion quittée puis retour arrière |
| `lib/useStillOnPage.test.tsx`, `HomeLeave` (StrictMode) | API du routeur, mode strict |
| `api/resume.test.ts` | borne des envois, deux conditions |

```
0135955   7 tests Vitest en échec (accueil, vitrine, connexion) + home-leave.spec.ts en échec
          AssertionError: expected '/?commune=kaloum&quartier=kaloum-boul…' to be '/shops/demo-aissatou'
c74850c   AssertionError: … to have a length of 7 but got 8
dda4172   2 tests en échec : la page demandée n'apparaît jamais
```

Le test « à son affichage » donne la position depuis un `useLayoutEffect` de la page suivante : ordre fixe, là où un `MutationObserver` dépendait de l'ordonnancement. Il attend un rendu avant de lire l'adresse (sans cela, il passait parfois à tort). 15 exécutions de suite en échec avant correctif. Dans le commit `fix` `e788ef3`, une assertion intermédiaire du test de la page en chargement a été corrigée : la sonde montre l'adresse rendue, encore `/` à cet instant.

Le commit `11a3008` laissait le test de l'envoi de 34 s en échec (mauvais horaire, résultat mal lu) ; corrigé par le commit suivant sur ce fichier.

Majeur de la QA, commit `15bbb4a` : 7 tests Vitest en échec (`Unable to find role="heading" and name "Mariama Diallo"`, `/vitrine` jamais atteint), le parcours en échec (`Received string: "http://localhost:4173/connexion"`), et `useStillOnPage.test.tsx` qui ne se charge pas (module absent).

## 5. Résultats

Après la revue QA, sur `3115ff6` (dernier commit hors ces résultats), `origin/main` c9f8021 fusionnée, Node 21.0.0 (22 absent de la machine) :
```
npm run test:cov   62 fichiers, 1195 verts ; lignes 99,05 %, branches 92,60 %
npm run lint, typecheck, api:check   OK
npm run build      OK ; index 111,84 Ko + schemas 40,33 Ko gzip (< 200 Ko)
CI=1 npx playwright test --workers=1   170 passed
```

## 6. Contrat, écrans

Aucun changement d'API, aucun nouvel écran ni texte.

## 7. Points ouverts

- Pendant le chargement d'une page, rien ne signale à la personne que son appui a été pris : l'ancienne reste affichée (comportement de React Router, antérieur). Un indicateur serait une autre tâche.
- `useStillOnPage` : `useStillOnPage.test.tsx` échoue si un `basename` est ajouté dans `main.tsx` (corrigé par FE-016 ; ce point disait le contraire).
- Commits `11a3008` et `9f364e0` : un test y est en échec (QA, mineur 4), corrigé par `480d3fb`. Historique non réécrit.
- `npm audit` : 12 vulnérabilités, hors branche (QA, mineur 5).
- Node 22, CI, Safari, Firefox et appareils réels non vérifiés. Aucun agent de revue lancé (outil non disponible) : relecture et mutations par l'auteur.

## 8. Commits

- `0135955` test(front): aucune réponse tardive ne ramène à la page quittée
- `e788ef3` fix(front): une réponse tardive ne change l'adresse que si la page est encore la sienne
- `c74850c` test(api): huitième envoi avec une minuterie en avance, et deux conditions non couvertes
- `11a3008` test(api): le test de l'envoi de 34 s détecte la condition retirée
- `9f364e0` fix(api): sept envois au plus par jeton, même avec une minuterie en avance
- `dda4172` test(front): redirection tardive vers la vitrine après avoir quitté la page
- `c1918cf` fix(front): pas de redirection tardive depuis une page déjà quittée
- `480d3fb` test(api): corrige l'horaire du test de l'envoi de 34 s
- `2bb3980` docs(front): handoff FE-015, attente après Retry-After et statut
- ce handoff, résultats
- `1e39b97` docs(qa): FE-015, front approuvée avec un majeur à corriger
- `d5503e8` Merge remote-tracking branch 'origin/main' into fix/FE-015-accueil-page-quittee
- `15bbb4a` test(front): une personne connectée ne reste pas devant le formulaire de connexion
- `0fad82b` fix(front): une personne connectée ne reste jamais devant le formulaire de connexion
- `3115ff6` docs(front): handoffs après la revue QA de FE-015
- résultats après la revue QA
