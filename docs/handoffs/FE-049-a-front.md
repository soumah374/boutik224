# FE-049-a et FE-043-a : suites de la mise en ligne, de la session et des conditions

**Branche :** fix/FE-049-a-suites-vitrine-session (depuis main 8311a03). **Statut :** PRÊT POUR QA.
**Dernier commit de code :** `6a1c039`. Aucun changement d'API, de backend ni de contrat.
Fiches : `docs/tasks/FE-049-a.md`, `docs/tasks/FE-043-a.md`.

## 1. Point par point

| Point | Fait |
|---|---|
| FE-049-a 1, heure reculée puis rechargement | corrigé (§2), avec la limite du §6 |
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

## 2. Renvoi du rafraîchissement : choix par cas

Tant qu'un envoi est en attente, la page note le dernier instant vu (`boutik224.refresh_seen` : deux
horodatages, ou `?`) quand elle est cachée, revient ou s'en va (`visibilitychange`, `pagehide`), à
chaque envoi, à son chargement et quand un autre onglet écrit le marqueur. **Aucune minuterie** : une
veille d'une seconde, essayée d'abord, a été retirée avant commit. Les écouteurs de page sont retirés
quand plus rien n'est en attente ; seul l'écouteur `storage` reste, un par client (l'application n'en
crée qu'un). La fenêtre de 35 s, les sept envois et les écarts ne changent pas.

| Cas | Choix |
|---|---|
| Heure stable, même fausse d'une heure | reprise comme avant |
| Heure corrigée d'un coup sans envoi en attente | rien n'est noté, personne n'est déconnecté |
| Heure reculée, page vivante ou rechargée | plus aucun renvoi, définitif même si l'heure est remise |
| Heure avancée d'un coup, page vivante | aucun renvoi (comme avant) ; le doute n'est pas écrit |
| Veille puis rechargement | reprise si le temps écoulé tient dans la fenêtre |
| Veille puis heure reculée | refus : l'instant du réveil est noté |
| Heure avancée puis remise, page regardée entre les deux | **refus, nouveau** : rien ne la distingue du cas précédent |
| Fenêtre passée, puis heure reculée | aucun renvoi |
| Deux onglets | l'autre onglet prend l'heure dès qu'il voit le marqueur |
| Petits reculs répétés | le dernier instant vu ne redescend jamais |
| Sans Web Locks | inchangé : jamais de renvoi, rien n'est suivi |

Seule déconnexion nouvelle en dehors d'une heure réellement reculée : la ligne « avancée puis remise ».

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
| Heure reculée, `Retry-After` | 8 sur 78, puis 10 sur 80 après la réécriture sans minuterie |
| Veille qui masque un recul | 3 sur 82 |
| Petits reculs répétés | 1 sur 83 |
| Textes après un doute | 4 sur 68 |
| Professionnel, textes « non retirable » | 7 sur 154 |

Passés d'emblée, vérifiés en retirant la garde : `useDoubtLifted` (2 échecs), report au changement de
session (1), impression sans habillage (2). `e2e/session-heure.spec.ts`, écrit après la correction,
échoue sans les écouteurs de page.

Tests existants changés par le comportement voulu : `ShopCreatePage.test.tsx` (case cochée à
l'ouverture), `BecomePro.test.tsx` (« ni présentation ni case »), `e2e/shop.spec.ts` (case cochée),
textes attendus après un doute, liste des clés écrites pendant un envoi (`resume.test.ts`).

Sonde jetable, non commitée : 300 sessions aléatoires par graine, deux onglets, rechargements, veilles,
heure reculée et avancée. Elle a trouvé le masquage par la veille et le cumul des petits reculs.

## 6. Limites et ce qui n'est pas vérifié

- **Recul fait application fermée** (ou page tuée sans événement), plus petit que le temps écoulé depuis
  le dernier instant vu : indétectable, aucune horloge du navigateur n'y survit. Un envoi peut alors
  partir au-delà de 35 s.
- Veille sans aucun événement de page, suivie d'un recul de même ampleur : les deux se compensent.
- La tolérance de 2 s, existante, vaut toujours : un recul plus petit passe, et un envoi peut partir
  jusqu'à 36 s après le premier (arrivée au plus à 56 s, sous les 60 s supposées). Observé : 35,9 s.
- Une sonde sans navigateur doit émettre `pagehide` sur l'ancienne page : sans lui, seul le dernier
  envoi est noté.
- Après un doute sur la **mise en ligne**, la carte montre l'état relu (« pas encore en ligne ») : hors
  de la fiche, non modifié.
- Aucun vrai backend, appareil, imprimante, lecteur d'écran ; pas de Lighthouse ; Chromium seulement.
  Les textes restent des projets.
- Playwright complet a tourné pendant qu'une sonde d'un autre agent avait redémarré dans `be014a-run`
  (vérification et lancement enchaînés) : ses mesures de temps ont pu en être faussées.

## 7. Résultats sur `6a1c039`

| Contrôle | Résultat |
|---|---|
| ESLint, Prettier, `tsc --noEmit` | sans erreur |
| `npm run api:generate` | client identique |
| `vite build` | réussi ; JS initial 121,5 Ko gzip -9 ; `__LEGAL_PREVIEW__` absent |
| Vitest complet avec couverture | 98 fichiers, 2 078 tests verts ; 99,21 % des lignes, 94,81 % des branches |
| Playwright complet | 394 verts |

Un avertissement `act` (« suspended resource ») pendant `AppShell.test.tsx`, fichier non modifié.
