# Handoff FE-015 – Ne plus revenir à la page quittée

**Agent :** frontend-react
**Branche :** fix/FE-015-accueil-page-quittee (depuis `origin/main` ae1a72a)
**Statut :** PRÊT POUR QA

## 1. Cause

La QA décrivait un intervalle entre l'affichage du nouvel écran et le nettoyage du `useEffect` de `useNearMe`. Il existe, mais il n'est que la fin d'un intervalle bien plus long.

React Router change d'écran dans une transition (`startTransition`). L'adresse de l'historique change dès l'appui ; la page suivante étant chargée à la demande, **la précédente reste affichée et montée tant que son code n'est pas arrivé**, soit plusieurs secondes sur un réseau lent. Une position reçue pendant ce temps passait le test « page montée » : `setSearchParams`, résolu sur l'adresse encore rendue (`/`), remplaçait `/cartes` par `/?commune=…`.

`useLayoutEffect` seul **ne ferme pas** cet intervalle : essayé, le test de la page en cours d'affichage passe au vert, celui de la page en chargement reste rouge.

## 2. Correctif

`src/lib/useStillHere.ts` : la page est montée **et** l'adresse de l'historique est toujours la sienne. L'historique n'est accessible que par `UNSAFE_NavigationContext` de React Router ; les tests échouent si une montée de version le change. Sans `basename` : en ajouter un demanderait de le retirer avant de comparer.

| Endroit | Réponse tardive | Effet quand la page est quittée |
|---|---|---|
| `useNearMe.ts` | position | adresse inchangée ; l'attente du bouton s'arrête (on peut revenir avant que l'accueil ait disparu) |
| `ShopCreatePage.tsx`, envoi | vitrine créée, ou `shop_exists` | pas de `navigate` |
| `ShopCreatePage.tsx`, ouverture | `GET shops/mine/` trouve une vitrine | pas de `<Navigate>`, squelette |
| `ShopEditPage.tsx` | vitrine enregistrée | pas de `navigate` |
| `VitrinesPage.tsx` | rôle `pro` connu | pas de `<Navigate>`, squelette |
| `authApi.ts`, `useVerifyOtp` | code vérifié | session ouverte, pas de `navigate` |

Recherche dans `src` : tous les `navigate(`, `setSearchParams`, `<Navigate>` et réponses différées. Laissés tels quels :
- `useLogout` et `useEndSession` (déconnexion, suppression du compte, appareil courant révoqué) : la session se termine, le retour à l'accueil ou à la connexion est voulu.
- `RequireAuth` : redirige à la fin de la session. Si elle expire pendant le chargement d'une page publique demandée depuis une page protégée, la connexion peut l'emporter. Déduit, non reproduit.
- `ShopLayout` (appui), `ShopForm` (position : remplit des champs, ne change pas l'adresse), `useImageUpload` (aucune navigation), rappels passés à `mutate` (non appelés après démontage, sans navigation hors ceux cités).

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
| `routes/lateRedirect.test.tsx` | les deux redirections |
| `api/resume.test.ts` | borne des envois, deux conditions |

```
0135955   7 tests Vitest en échec (accueil, vitrine, connexion) + home-leave.spec.ts en échec
          AssertionError: expected '/?commune=kaloum&quartier=kaloum-boul…' to be '/shops/demo-aissatou'
c74850c   AssertionError: … to have a length of 7 but got 8
dda4172   2 tests en échec : la page demandée n'apparaît jamais
```

Le test « à son affichage » donne la position depuis un `useLayoutEffect` de la page suivante : ordre fixe, là où un `MutationObserver` dépendait de l'ordonnancement. Il attend un rendu avant de lire l'adresse (sans cela, il passait parfois à tort). 15 exécutions de suite en échec avant correctif. Dans le commit `fix` `e788ef3`, une assertion intermédiaire du test de la page en chargement a été corrigée : la sonde montre l'adresse rendue, encore `/` à cet instant.

Le commit `11a3008` laissait le test de l'envoi de 34 s en échec (mauvais horaire, résultat mal lu) ; corrigé par le commit suivant sur ce fichier.

## 5. Résultats

Sur `2bb3980` (dernier commit hors ce handoff), Node 21.0.0 (22 absent de la machine) :
```
npm run test:cov   61 fichiers, 1183 verts ; lignes 99,09 %, branches 94,44 %
                   useStillHere.ts, useNearMe.ts, ShopEditPage.tsx, VitrinesPage.tsx 100 % (lignes)
npm run lint, typecheck, api:check   OK
npm run build      OK ; index 111,84 Ko + schemas 40,33 Ko gzip (< 200 Ko)
CI=1 npx playwright test --workers=1   169 passed
home-leave.spec.ts --repeat-each 3     3 passed (sur e788ef3)
```

## 6. Contrat, écrans

Aucun changement d'API, aucun nouvel écran ni texte.

## 7. Points ouverts

- Pendant le chargement d'une page, rien ne signale à la personne que son appui a été pris : l'ancienne reste affichée (comportement de React Router, antérieur). Un indicateur serait une autre tâche.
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
