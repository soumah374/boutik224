# Handoff FE-044 – Accueil des personnes qui découvrent l'application

**Branche :** feat/FE-044-accueil-nouveaux (depuis main 017aad4). Non poussée.
**Statut :** PRÊT POUR QA (seconde revue ; le §9 prime sur les paragraphes précédents)
**Règles :** `docs/tasks/FE-044.md`. Aucun changement d'API ; client régénéré à l'identique.

## 1. Écrans et parcours

| Écran | Changement |
|---|---|
| `/` à la première ouverture | Un seul écran à la place de l'accueil : titre, une phrase, « Aujourd'hui » (deux points), « Bientôt », deux choix, « Passer », « Ce choix ne vous engage à rien. » |
| `/bienvenue` (nouvelle) | Le même écran, revu à la demande, connecté ou non |
| `/` ensuite | Accueil habituel, avec en fin de page le lien « Découvrir Boutik224 » |

Les deux choix et « Passer » sont des liens : ils n'écrivent rien et ne changent aucun rôle. Le choix client s'appelle « Je suis client ». « Je présente mon activité » mène à `/vitrine/nouvelle` (parcours FE-030 : connexion, puis retour).

Code : `src/features/welcome/` (`Welcome`, `HomeRoute`, `welcomeMemory`), `services.welcome`, textes `welcome.*` et `home.discover` dans `src/i18n/fr.json`.

**Mémoire sur l'appareil :** la seule clé `boutik224.welcome` = `1`. Rien ne l'efface (déconnexion comprise).

## 2. Critères -> tests

`V` = `src/features/welcome/Welcome.test.tsx`, `E` = `e2e/welcome.spec.ts`.

| Critère | Tests |
|---|---|
| 1. Un écran, deux choix | V « première visite » ; E (360 et 1280, choix visibles sans défiler) |
| 2. Passable, une fois, revu | V « jamais remontré », « fermer l'accueil », « revoir l'accueil » ; E « au clavier » |
| 3. Deux chemins, rôle inchangé | V « Passer » / « Je cherche », « Je présente mon activité » (seules écritures : demande et vérification du code) ; E « choix professionnel » |
| 4. Jamais en travers | V « jamais en travers du chemin » (8 adresses, après un lien direct, connectée, déconnexion) |
| 5. « Déjà vu » seulement ; stockage | V « ne retient que déjà vu », « stockage refusé ou plein », « connectée dès l'ouverture » |
| 6. Rien de demandé | V « ne demande rien » |
| 7. Textes vrais | V (texte et « bientôt ») ; relecture humaine nécessaire |
| 8. Bundle, clignotement, hors ligne | E « ne clignote pas », « hors ligne » ; build |
| 9. Accessibilité, mise en page | V (axe, focus, clavier) ; E (axe, débordement, mots coupés, 200 %, mouvement réduit, « Aller au contenu ») |

## 3. Preuve de l'échec initial (ROUGE)

```
vitest run src/features/welcome        : Tests 17 failed | 7 passed (24)
  (16 failed | 8 passed après ajout du handler MSW manquant pour /shops/7/)
playwright test e2e/welcome.spec.ts    : 10 failed
```

Les 8 réussites sont les liens directs, vrais tant que l'écran n'existe pas. Pour le rouge Playwright, les deux versions ont été construites avec `vite build` seul (le typage échouait sur `services.welcome`, pas encore écrit).

Trouvés ensuite, chacun avec son test vu en échec : retour d'une vitrine décalé de 12 px (2 échecs : 4470 au lieu de 4458, 3477 au lieu de 3465), choix soulignés, « Aller au contenu » qui fermait l'accueil.

Pendant l'implémentation, le renvoi des adresses inconnues bouclait (objet `state` recréé à chaque rendu) : le test `/paiement/retour` restait bloqué ; l'objet est devenu constant.

## 4. Tests antérieurs touchés

| Fichier | Changement |
|---|---|
| `playwright.config.ts` | État « déjà vu » posé pour les ports 4173 et 4174 |
| `src/test/render.tsx` | `renderApp` part de « déjà vu » ; option `firstVisit` |
| `HomePage.test.tsx` | « aucun lien » sur l'accueil de production devient « le seul lien `/bienvenue` » |
| `LoginPage.test.tsx`, `LoginDirectCode.test.tsx` | La liste exacte des clés après connexion compte `boutik224.welcome` |
| `e2e/home.spec.ts` | Le morceau précaché de « / » s'appelle `HomeRoute` ; test ajouté (retour depuis le milieu de la liste) |

**Correction hors accueil :** `src/demo/useReturnToPlace.ts` (démonstration seule). La bande de motif de l'en-tête (12 px) revenait après la restauration de la hauteur, et le navigateur compensait. Le défaut existait avant : le test en place ne passait que parce que la dernière annonce coïncidait avec le défilement maximal, ce que le nouveau lien a changé. La hauteur est restaurée une seconde fois à l'image suivante.

## 5. Contrôles

Sur cb5d831 (dernier commit de code ou de test), dans `fe044-node` :

```
npm run lint, npm run typecheck, npm run build : sans erreur
npm run api:generate : identique (lancé sur 8429cb1, API non touchée depuis)
JS initial 116,91 Ko gzip (116,50 avant, FE-030), CSS 3,47 Ko
vitest run --coverage : 83 fichiers, 1655 passés ; lignes 99,28 %, branches 94,95 %
  Welcome.tsx 100 %, welcomeMemory.ts 100 %, HomeRoute.tsx 93,75 %
playwright test : 314 passés
```

Un avertissement `Suspense`/`act` subsiste dans `AppShell.test.tsx` (déjà signalé par FE-030). Le test de focus instable de `gestion-realisations` n'a pas échoué.

**Environnement :** `npm ci` sur le montage `/repo` perd des fichiers. Tout a été exécuté sur une copie du worktree dans `/opt/repo` du conteneur (`sh /opt/sync.sh`). Le `frontend/node_modules` du worktree est resté incomplet.

## 6. Choix à confirmer

1. **Un seul écran** plutôt que trois étapes.
2. **Compté comme vu dès l'affichage** : recharger sans choisir ne le remontre pas.
3. **Stockage refusé ou plein : jamais montré d'office**, faute de pouvoir le retenir (le lien reste).
4. **Personne connectée : marquée « déjà vu »**, donc rien non plus après sa déconnexion.
5. **Lien direct** : un filtre de l'accueil (`q`, `metier`, `commune`, `quartier`), l'ancre `#contenu`, ou une adresse inconnue renvoyée à l'accueil. Rien n'est alors retenu : l'écran s'affiche à la prochaine visite de l'accueil, c'est-à-dire après être passé par une autre page (ou à la prochaine ouverture). « Accueil » touché depuis `/?commune=…` reste sur l'accueil.
6. « Passer » et « Je suis client » mènent au même accueil : la recherche n'est pas ouverte (FE-036 rétablira le libellé).
7. Textes : « Pour les commerces et les artisans de Guinée. » ; « Ouvrir la vitrine d'un commerçant avec son lien ou son QR code. » ; « Préparer la vitrine de votre activité. » ; « Bientôt : la recherche d'un commerce ou d'un artisan. »
8. Lien « Découvrir Boutik224 » en fin d'accueil.

## 7. Limites

- Les visiteurs déjà venus, sans session, le verront une fois : rien ne permet de les reconnaître.
- Données du navigateur effacées, autre navigateur ou stockage séparé d'une application installée : il revient.
- FE-049 (mise en ligne) doit être fusionnée avant toute mise en service : « Ouvrir la vitrine d'un commerçant » en dépend. La recherche (FE-036) fera revoir « Bientôt » et le choix client.
- À 360 px, « Passer » passe sous le titre ; à police 200 %, les choix demandent de défiler (« Passer » reste visible à l'ouverture).
- Sur `/bienvenue`, un professionnel voit aussi « Je présente mon activité ».

## 8. Non vérifié

- Aucun essai contre le vrai backend ni sur un téléphone réel.
- Aucun lecteur d'écran, Safari/iOS, application réellement installée, réseau 2G/3G, Lighthouse.
- Captures sous Chromium seulement, vues en partie.

## 9. Réponse à la revue QA (`docs/qa/FE-044-front.md`)

| Point | Réponse |
|---|---|
| B1 l'accueil revient | `HomeRoute` oublie son état dès qu'une autre entrée d'historique le remplace : ni ancre, ni « Accueil », ni retour ou avance ne le rouvrent. Le lien d'évitement garde l'écran encore ouvert (correctif c4e6fe6) |
| B2 page ouverte défilée | Nouveau `useAnnounceArrival` (dans `AppShell`) : après un lien de l'écran, la page d'arrivée s'ouvre en haut, focus sur son titre sans défilement. Même traitement à l'ouverture de l'écran (« Découvrir » depuis le bas de l'accueil le montrait défilé). Le focus sur `#contenu` au démontage est retiré |
| M1 garde sans test | « session déjà enregistrée à l'ouverture » part d'un stockage avec `boutik224.refresh` et sans la clé |
| m1 mutations | Tests pour le retour arrière (`POP`), `replace` (« Passer » et « Je suis client »), `answer ??=` (`welcomeMemory.test.ts`) et l'ancre |
| m2 commentaire | `render.tsx` dit que `services.ts` note quand même la clé pour une session |
| m3 « Accueil » depuis un lien filtré | Comportement gardé, testé et précisé (§6.5) |
| m4 suivi des réseaux sociaux | `/?fbclid=…`, `/?utm_source=…`, `/#_=_` montrent l'accueil |
| m5 focus | Le titre « Connexion » (ou de création de vitrine) est focalisé ; `RequireAuth` transmet l'information |

**Décisions appliquées :** « Je suis client » avec la ligne « Bientôt : la recherche d'un commerce ou d'un artisan. » (la mention de la mise en ligne est retirée, FE-049 la rendant disponible) ; « Ouvrir la vitrine » reste dans « Aujourd'hui » ; « Retour » depuis une vitrine ouverte par lien mène à l'accueil des nouveaux venus (inchangé).

**Échec initial (d8c4b6a) :** Vitest 12 échecs, 30 réussites ; `welcome.spec.ts` 15 échecs, 6 réussites. Les tests de M1 et de `answer ??=` passaient d'emblée, le code étant juste.

**Mutations rejouées** (sur une copie, chacune fait échouer `vitest run src/features/welcome`) : garde de session retirée (1 échec), condition `POP` (1), `replace` (2), `??=` (1), ancre (1), oubli de l'état (3).

**Contrôles sur d51f6b9 :**

```
npm run lint, npm run typecheck, npm run build : sans erreur
npm run api:generate : identique
JS initial 117,13 Ko gzip, CSS 3,49 Ko
vitest run --coverage : 84 fichiers, 1674 passés, aucun avertissement act ;
  lignes 99,30 %, branches 95,05 % ; features/welcome : 100 % des lignes
playwright test : 323 passés, 1 échec
```

L'échec est le test de focus connu de `gestion-realisations.spec.ts:127` (défaut de `GalleryManager`, corrigé dans FE-049) ; rejoué seul 4 fois : 3 réussites, 1 échec. Les preuves de la QA (`qa_scratch/fe044_qa.spec.ts`, libellé du choix client adapté) : 4 passées.

Les tests ciblés ont donné des dépassements de délai, changeants d'un passage à l'autre, pendant que d'autres conteneurs exécutaient leurs suites ; la passe complète, lancée seule, est verte.

**Non vérifié :** comme au §8 ; captures regardées : 360 px clair et sombre, 1280 px clair, 200 % clair.
