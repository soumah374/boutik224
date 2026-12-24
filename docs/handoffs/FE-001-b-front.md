# Handoff FE-001-b – Réserves QA de FE-001-a et FE-005

**Agent :** frontend-react
**Branche :** fix/FE-001-b-reserves-qa (depuis `feat/FE-005-fondations-style` : à relire et fusionner après FE-001-a et FE-005)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] MAJEUR : un refresh token parti n'est jamais renvoyé, sauf refus certain avant consommation.
- [x] MAJEUR : le contrôle des couleurs en dur ferme les contournements cités par la QA.
- [x] MINEUR : une écriture n'est pas rejouée avec le jeton d'une autre session.
- [x] MINEUR : tests de la garde `inflight` et de `resetKey` (les deux mutants sont désormais tués).
- [x] MINEUR : `formatGnf` affiche `—` pour `NaN`/infini, jamais `-0 GNF`.
- [x] MINEUR : `.field-error` a la couleur d'erreur, la graisse et un pictogramme « ! » en CSS.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Au rechargement : corps jamais terminé, coupure, délai, 504 : un seul envoi, aucune requête anonyme | API (MSW) | `src/api/client.test.ts` |
| 2 | Demande suivante : session fermée sans renvoi ; 200 illisible ; rechargement pendant l'envoi | API | `client.test.ts` |
| 3 | 400, 429, hors ligne : le jeton reste utilisable ; après rotation, le nouveau sert | API | `client.test.ts` |
| 4 | Session remplacée : PATCH non rejoué ; garde `inflight` | API | `client.test.ts` |
| 5 | Changement de page après une page en erreur | composant | `src/routes/AppRoutes.test.tsx` |
| 6 | Montants invalides | unitaire | `src/lib/money.test.ts` |
| 7 | Détecteur de couleurs : cas piégés et absence de faux positifs | unitaire | `src/styles/findColors.test.ts` |
| 8 | Refresh coupé puis rechargement dans un vrai navigateur (ajouté après le code) | e2e | `e2e/session-reload.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE)
```
npm test (api, lib, routes, styles.test)
 Tests  20 failed | 117 passed (137)
   × au rechargement, 200 au corps jamais terminé / coupure réseau / délai / 504 : un seul envoi…
   × après …, la demande suivante ferme la session sans renvoyer le jeton
   × une écriture partie avec l'ancienne session n'est pas rejouée avec la nouvelle
   × NaN / Infinity : un tiret ; -0 ne s'écrit pas « -0 » ; .field-error
npm test (styles, après ajout du détecteur)
 Tests  29 failed | 147 passed (176)   (teal, darkred, hwb, oklab, style en ligne, fill, var( --accent)…)
```
Les tests des gardes `inflight` et `resetKey` passaient déjà (code existant) : vérifiés par mutation (1 échec chacun).

## 4. Résultat final (VERT), sous Node 21.0.0
```
npm run api:check   : OK
npm run lint        : OK
npm run typecheck   : OK
npm run test:cov    : 32 fichiers, 470 tests verts ; 98,26 % lignes, 91,41 % branches
npm run build       : OK ; JS initial 95,50 Ko gzip
npx playwright test : 44 tests verts
```

## 5. Contrat d'API
Aucun changement, aucun nouvel appel.

## 6. Comportement retenu pour le refresh
Contrat (`/auth/refresh/`) et `refresh_session` : un refresh déjà remplacé est une réutilisation, l'appareil est révoqué. Le navigateur ne peut pas savoir si une requête partie a été traitée.

| Issue du refresh | Effet |
|------------------|-------|
| Succès | Rotation normale |
| 401 | Session fermée (inchangé) |
| 400, 429 (refus avant rotation) | Erreur affichée, jeton conservé et réutilisable |
| `navigator.onLine === false` | Rien n'est envoyé, session conservée |
| Coupure, délai, corps tronqué ou illisible, 5xx | Erreur réseau affichée, session conservée à l'écran ; à la demande suivante qui a besoin d'un jeton, « Votre session a expiré. Reconnectez-vous. », sans renvoi |

Le marqueur `boutik224.refresh_sent` (valeur `1`, aucune donnée personnelle) est écrit dans `localStorage` avant l'envoi : un rechargement ou une fermeture pendant l'envoi ne fait pas repartir le jeton. Au démarrage, un refresh en échec remonte son erreur ; la requête ne part plus sans jeton.

**À confirmer par l'utilisateur.** La règle « jamais deux envois » a un coût sur un réseau instable : si la requête n'a en réalité jamais atteint le serveur, la personne doit quand même redemander un code OTP. Autoriser un renvoi ne coûterait rien de plus à la personne (si le jeton était consommé, elle doit se reconnecter dans les deux cas), mais le serveur journaliserait une réutilisation. Une solution sans ce compromis demande le backend : voir §7.

## 7. Demandes au backend
- (Facultatif) Délai de grâce sur `/auth/refresh/` : rejouer le dernier refresh remplacé, pendant quelques dizaines de secondes, renvoie le même couple au lieu de révoquer. Le client pourrait alors réessayer sans risque sur réseau instable.

## 8. Points d'attention / dette connue
- Plusieurs onglets (M3 de FE-001) : non traité. Un onglet ouvert pendant le refresh d'un autre voit le marqueur et peut fermer la session ; auparavant il renvoyait le même jeton, ce qui la révoquait côté serveur.
- Le détecteur de couleurs ne suit pas les valeurs passées par une variable (`const c = 'red'; style={{ color: c }}`) ni les couleurs système (`Canvas`…).
- Node 22 toujours non testé (absent de la machine) ; aucune CI frontend.

## 9. Commits
- test(api): refresh jamais renvoyé, session remplacée, montants invalides, erreurs de champ (rouge)
- test(style): contournements du contrôle des couleurs signalés par la QA (rouge)
- fix(api): refresh jamais renvoyé après un envoi au sort inconnu, pas de rejeu sous une autre session
- fix(ui): montants invalides affichés par un tiret, erreurs de champ visibles
- fix(style): contrôle des couleurs en dur complet (noms CSS, notations, style en ligne, SVG)
- test(e2e): au rechargement, un refresh coupé n'est envoyé qu'une fois
- docs(front): handoff FE-001-b

## 10. Corrections des réserves QA sans dépendance backend

Faites sur `feat/FE-006-composants-style`, en commits séparés.

| Réserve | Correctif | Test |
|---------|-----------|------|
| MAJEUR 2, « Réessayer » déconnecte | Refresh au sort inconnu : « Votre session n'a pas pu être renouvelée. Par sécurité, il faut vous reconnecter avec un nouveau code. » et bouton « Se reconnecter » (`RetryButton`, envoi de photo compris). Le jeton n'est jamais renvoyé | `client.test.ts`, `SessionCut.test.tsx`, `ImageUploader.test.tsx`, `session-reload.spec.ts` |
| MINEUR 1, 200 `{}`, 204, corps vide ou HTML | `access` et `refresh` exigés avant la rotation ; sinon même traitement que ci-dessus, sans requête anonyme | `client.test.ts` |
| MINEUR 2, écriture du nouveau jeton refusée | L'ancien jeton est retiré du stockage et le marqueur reste | `client.test.ts` |
| MINEUR 3, couleurs | `RGB()`, `HSL()`, `OKLCH()`… détectés ; `fillStyle` et `strokeStyle` aussi | `findColors.test.ts` |
| MINEUR 4, gardes sans test | Deux tests ; les deux mutants sont tués | `client.test.ts` |
| MINEUR 5, 401 tardif | Même erreur, la session reste le temps de la lire | `client.test.ts` |

Ce qui remplace le §6 : la ligne « Coupure, délai, corps tronqué… » affiche désormais le message de reconnexion, plus une erreur réseau qui invite à réessayer. Hors ligne avéré, 400 et 429 : inchangés.

Dette connue, non traitée :
- **Plusieurs onglets (MAJEUR 1)** : le même jeton peut encore partir deux fois. Piste : relire le stockage avant l'envoi, sous `navigator.locks`.
- **Délai de grâce côté serveur** : tâche BE-013-b, à faire. Le client ne l'anticipe pas ; une coupure pendant le refresh coûte toujours un nouveau code.
- Couleurs encore non détectées : `filter: drop-shadow(… red)` en TSX, `-webkit-text-fill-color: var(--accent)`, valeurs passées par une variable.
- Node 22 non testé, aucune CI frontend.

Résultats : voir FE-006, §12.
