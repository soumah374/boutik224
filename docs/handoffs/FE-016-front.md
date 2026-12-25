# Handoff FE-016 – Page en chargement, saisie reprise, déconnexion hors ligne

**Branche :** `feat/FE-016-page-en-chargement` (reprend `feat/FE-016-chargement-pages` et son travail non enregistré, sur `main` dbe345c) · **Statut :** PRÊT POUR QA

## Ce qui change
| Critère | Réalisation |
|---|---|
| Appui signalé | `AppRoutes` diffère l'affichage (`useDeferredValue`, `BrowserRouter useTransitions={false}`) ; `PageLoading` : barre en haut après 150 ms, annonce unique « Ouverture de la page… » |
| Contenu jamais vide | `Redirect` : `<Navigate>` et un squelette, pour la connexion, « Vitrines », la création et `RequireAuth` |
| Saisie reprise avant la réponse | `shopDraft.ts` : une saisie faite depuis l'envoi empêche la redirection ; message « Enregistré, sauf ce que vous avez saisi depuis. » si la page n'a pas été quittée |
| Nouvel envoi avant la première réponse | les envois se suivent, et seul le dernier quitte le formulaire ; à la création, le second attend le premier, puis modifie la vitrine créée (PATCH) ou la crée si le premier a échoué |
| Déconnexion hors ligne | bouton présent sans profil lu ; `useLogout` en `networkMode: 'always'`, sinon elle attendait le réseau |
| Fin de session | `RequireAuth` ne redirige que si l'adresse est encore la sienne |
| Bascule A → B | `e2e/session.spec.ts`, deux onglets, sans déconnexion |
| Couverture | `useStillOnPage.test.tsx` lit les sources par `src/test/sources.ts` |

## À savoir
- **Boucle trouvée à la reprise :** avec le travail d'origine, une session finie sur une page protégée faisait rediriger `RequireAuth` à chaque rendu, sans fin (`sessionEnd.test.tsx` ne se terminait pas). L'adresse change maintenant avant l'écran : toute redirection rendue doit passer par `useStillOnPage`.
- **Modification :** l'envoi compare à ce que le formulaire montrait à l'ouverture, et non à la vitrine relue depuis. Sinon un champ laissé tel quel annulait l'enregistrement précédent.
- La saisie en cours est attachée au cache TanStack, recréé à chaque session : rien ne passe d'un compte à l'autre.
- `HomeLeave.test.tsx` : une assertion attendait l'ancienne adresse pendant le chargement ; elle attend la nouvelle.
- Hors ligne, la déconnexion est locale : l'appareil reste dans la liste du serveur, comme avant lors d'une panne.

## Preuve rouge
bd7be4c (tests d'origine), puis `test(navigation)` : 3 échecs (deux reprises en modification, une en création) ; `test(profil)` : 1 échec (bouton introuvable). Le premier jet du test de déconnexion passait à tort (profil lu malgré tout) ; corrigé avant le code. Le parcours A → B passe dès l'écriture : il couvre un comportement existant.

## Suites de la première revue QA (REJETÉ)
- BLOQUANT 1 (nouvel envoi avant la réponse) : corrigé, voir le tableau. Rouge : `Tests 3 failed | 66 passed (69)`, dont « le premier ne redirige pas, l’échec du second se voit » et « créée : la suite la modifie ».
- MAJEUR 1 (`useNavigationType()` toujours « POP ») : `AppRoutes` diffère tout le contexte d'adresse (`UNSAFE_LocationContext`) au lieu de `<Routes location>`. Rouge : « arrivée par la navigation : rien ne se déplace ».
- MINEUR 1 : test ajouté pour `setInitial` à la création ; le délai et le squelette restent vus par Playwright seulement.
- MINEUR 2 laissé : revenue sur un formulaire neuf, la personne ne voit pas l'échec du premier envoi (antérieur).
- MINEUR 3 et 5 : antérieurs, hors tâche.

## Résultats (Node 21)
1306 tests unitaires verts, 99,18 % des lignes, 94,51 % des branches ; 231 parcours Playwright verts ; lint, typage, client et build sans erreur ; index 112,9 Ko gzip.

## Limites
- À 320 px et police à 200 %, l'accueil déborde déjà en largeur : la zone visible peut se décaler et sortir la barre de l'écran. L'annonce reste.
- Non essayés : vrai backend, Safari, Firefox, téléphone réel, Lighthouse.

## Suites de la contre-revue du 2026-12-25
- **BLOQUANT 2, corrigé.** `draft.send` retient la session au moment de l'envoi. Si elle a changé quand son tour arrive (autre compte ou fin de session), l'envoi est abandonné : il partirait avec le jeton du compte suivant. Le formulaire n'est alors plus à l'écran, aucun message n'est affiché.
- **MINEUR 6, corrigé.** Deux tests couvrent la vitrine créée puis fermée, et la vitrine venue d'ailleurs ; retirer l'une ou l'autre condition de `save` les fait échouer.
- Vérifié : 1312 tests unitaires, 231 Playwright, `qa_scratch/FE-016/deux-onglets-file.cjs` (seul `access-a` envoie).
- Restent ouverts, inchangés : premier envoi en échec sans retour visible sur le formulaire retrouvé, double appui en double dans l'historique, `npm audit`.
