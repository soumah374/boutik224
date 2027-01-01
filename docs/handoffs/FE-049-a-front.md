# FE-049-a et FE-043-a : suites de la mise en ligne, de la session et des conditions

**Branche :** fix/FE-049-a-suites-vitrine-session (depuis main 8311a03). **Statut :** PRÊT POUR QA.
**Dernier commit de code :** `78d0097`. Aucun changement d'API, de backend ni de contrat.
Fiches : `docs/tasks/FE-049-a.md`, `docs/tasks/FE-043-a.md`.
Seconde passe, après le rejet de `docs/qa/FE-049-a-front.md` (commit examiné `c489e81`) : §2.

## 1. Point par point

| Point | Fait |
|---|---|
| FE-049-a 1, heure reculée puis rechargement | **abandonné** (§2), limite acceptée |
| FE-049-a 2, `Retry-After` de 3 s | comparaison par défaut, attente arrondie au-dessus |
| FE-049-a 3, après un doute | « pas pour l'instant », jamais « n'a pas été » : retrait, ajout, ordre, QR |
| FE-049-a 4, garde de `useDoubtLifted` | un test sur les photos, un sur le QR |
| FE-049-a 5, appareils réels | **à faire** |
| FE-043-a 1, professionnel sans vitrine | case et preuve pour toute création (§3) |
| FE-043-a 2, vitrine non retirable | une phrase dans les conditions et dans la politique |
| FE-043-a 3, impression | en-tête et navigation vérifiés masqués |
| FE-043-a 4, report et changement de session | testé |
| FE-043-a 5, saisie et mise à jour | **avertissement conservé** (§4) |
| FE-043-a 6, e-mail | avec FE-040 |

## 2. Renvoi du rafraîchissement : correction retirée

La première passe notait le dernier instant vu d'un envoi en attente, pour refuser le renvoi après une
heure reculée. La revue QA a montré qu'elle fermait des sessions gardées auparavant (B1) : une page qui
n'avait rien envoyé prenait l'heure à son chargement, et la moindre veille ou avance ensuite la faisait
renoncer. Deux phrases de la première passation étaient fausses (« comme avant » pour l'heure avancée,
et « seule déconnexion nouvelle : avancée puis remise »).

Décision : retirer la correction. Le défaut visé est très rare et a au pire la même conséquence, se
reconnecter.

| Fichier | Écart avec `8311a03` |
|---|---|
| `api/resend.ts`, `api/tokens.ts` | aucun |
| `api/client.ts` | `Math.floor(slot.wait)` dans la comparaison avec l'attente automatique maximale (`Retry-After` de 3 s) |

Vérifier : `git diff 8311a03 -- frontend/src/api/client.ts frontend/src/api/resend.ts frontend/src/api/tokens.ts`.

Tests : ceux de `8311a03`, plus `Retry-After` et les quatre cas de B1 (second onglet, page rechargée, puis
3 s ou 10 s d'avance de la seule horloge murale : session gardée). La sonde de la QA
(`qa_scratch/fe-049a-deconnexion.test.ts`, non commitée) réussit : 2 sur 2. `e2e/session-heure.spec.ts`
est remplacé par `e2e/session-reprise.spec.ts`, qui ne garde que la reprise après rechargement.

**Réserves de la revue**

| Réserve | Réponse |
|---|---|
| B1 | correction retirée |
| M1 | limite acceptée, écrite dans la fiche avec son effet (§6) |
| n1, gardes sans test | les quatre gardes citées appartenaient au code retiré : plus rien à tester |
| n2, archive | test du libellé du professionnel ; il échoue sans `consentPro` |
| n3, message du QR | « quittez cette page puis rouvrez-la » ; si le nouveau code arrive, le message devient « Nouveau QR code prêt » |
| n4, message du retrait | « revenez sur cette page plus tard » (la vitrine est relue à la réouverture après 30 s) |

## 3. Preuve d'accord du professionnel

Même règle qu'un client : case, liens, informations publiques, lecture de `/legal/` à l'envoi, jamais de
vitrine sans la preuve. Sans la présentation « devenir professionnel ».

- Le libellé du client dit « je deviens professionnel » : faux ici. Le professionnel lit « J'ai compris :
  ces informations seront publiques. » (`shop.present.consentPro`), ajouté à l'instantané archivé
  (`features/legal/snapshot.ts`). Le libellé du client ne change pas.
- Quand rien n'est publié, ce compte voit la case et les informations publiques, et la vitrine part sans
  le champ. Si `/legal/` est illisible ou hors ligne, **sa création est désormais bloquée**, comme pour un
  client.
- Formulaire quitté puis rouvert : la case est à recocher, comme pour un client.

## 4. Saisie perdue à la mise à jour (N5)

La saisie contient le nom, la description, les numéros et la position. Pour survivre au rechargement,
il faudrait l'écrire dans le navigateur (`localStorage`, `sessionStorage`, IndexedDB ; `history.state`
et `window.name` sont aussi conservés par lui). Garder seulement métiers, quartier et horaires ne
rendrait pas la saisie. L'avertissement existant reste ; aucun code modifié.

## 5. Tests

Rouge observé avant le code :

| Lot | Rouge |
|---|---|
| `Retry-After` de 3 s (dans `1adb9a2`) | 3 cas sur 4 |
| Textes après un doute | 4 sur 68 |
| Professionnel, textes « non retirable » | 7 sur 154 |
| B1, session gardée (sur `036e811`) | 4 sur 87 |
| n3, n4 | 3 sur 77 |

Passés d'emblée, vérifiés en retirant la garde : `useDoubtLifted` (2 échecs), report au changement de
session (1), impression sans habillage (2), libellé archivé (1).

Tests existants changés par le comportement voulu : `ShopCreatePage.test.tsx` (case cochée à
l'ouverture), `BecomePro.test.tsx` (« ni présentation ni case »), `e2e/shop.spec.ts` (case cochée),
textes attendus après un doute.

## 6. Limites et ce qui n'est pas vérifié

- **Limite acceptée, session** (inchangée depuis `8311a03`) : après un renouvellement resté sans réponse,
  heure reculée puis rechargement, ou application fermée, un renvoi peut partir bien après 35 s (observé
  par la QA jusqu'à 612 s avec un recul de 600 s). Arrivé plus de 60 s après la rotation, il amène le
  serveur à fermer la session de l'appareil : la personne se reconnecte.
- Après un doute sur la **mise en ligne**, la carte montre l'état relu (« pas encore en ligne ») : hors
  de la fiche, non modifié.
- Aucun vrai backend, appareil, imprimante, lecteur d'écran ; pas de Lighthouse ; Chromium seulement.
  Les textes restent des projets.
- Première passe : Playwright complet avait tourné pendant qu'une mesure d'un autre agent avait redémarré
  dans `be014a-run` ; ses temps ont pu en être faussés.

## 7. Résultats sur `78d0097`

| Contrôle | Résultat |
|---|---|
| ESLint, Prettier, `tsc --noEmit` | sans erreur |
| `npm run api:generate` | client identique |
| `vite build` | réussi ; JS initial 121,2 Ko gzip -9 ; `__LEGAL_PREVIEW__` absent |
| Vitest complet avec couverture | 98 fichiers, 2 070 tests verts ; 99,2 % des lignes, 94,74 % des branches |
| Playwright complet | 393 verts |

Vitest et Playwright lancés après avoir attendu que `be014a-run` et `be076-run` soient libres.
Un avertissement `act` (« suspended resource ») subsiste dans Vitest ; à la première passe il venait
d'`AppShell.test.tsx`, fichier non modifié.
