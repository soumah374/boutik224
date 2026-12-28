# Handoff BE-012-b – Frontend : code de connexion lié à la demande

**Agent :** frontend-react · **Branche :** fix/BE-012-b-code-lie-a-la-demande (non poussée)
**Statut :** PRÊT POUR QA
**Revue de sécurité requise** (authentification, stockage du navigateur).

## 1. Ce qui change à l'écran (`/connexion`)
- **Numéro** : « Recevoir le code », « J’ai un code de l’équipe » (ancien « J’ai déjà un code »). L'avertissement « un SMS annule le code » disparaît, il n'est plus vrai.
- **Code reçu par SMS** : « Se connecter », « Renvoyer le code » (un seul toucher, sans confirmation), « J’ai un code de l’équipe ».
- **Code de l'équipe** : « Saisir le code du SMS » (si un SMS demandé peut servir), « Recevoir un code par SMS », puis le champ.
- **Après un rechargement** (ou un retour sur l'écran) : « Saisir le code du SMS » devient l'action principale, avec « Recevoir un nouveau code ». La personne ressaisit son numéro.
- **Code refusé** : SMS, « prenez le dernier arrivé après votre demande ici, sinon Renvoyer le code » ; équipe, « il faut le code donné par l’équipe, pas le code d’un SMS ».

## 2. Contrat (handoff backend §6)
| Point | Réalisation |
|---|---|
| 1. Dernier `challenge_id`, envoi et renvoi | `features/auth/smsChallenge.ts` ; enregistré dans `useRequestOtp`, même si l'écran a été quitté ; la demande la plus récente l'emporte, quel que soit l'ordre des réponses |
| 2. Code de l'équipe sans identifiant | `useVerifyOtp`, selon le parcours |
| 3. « Code de l'équipe » toujours offert après un SMS | `CodeStep.tsx` |
| 4. Réponse tardive | identifiant récupéré ; textes de `LateRequests` revus |
| 5. Confirmation avant renvoi | supprimée (`ResendCode.tsx` retiré) |
| 6. `verifyBlocks` | un blocage par numéro **et** par sorte de code ; une connexion lève les deux |
| 7. Rechargement | `sessionStorage`, clé `boutik224.sms_challenge` = `{id, until}` |
| 8. Simulations | MSW et Playwright avec `challenge_id` ; client régénéré, sans différence |

**Stockage.** Ni numéro ni code ; 5 min au plus (moins si `expires_in` le dit) ; effacé à la connexion, à l'échéance (minuteur, et à la lecture suivante), au changement de numéro. Stockage refusé : mémoire seule. La règle du projet (« aucune donnée personnelle ») est respectée : l'identifiant n'en est pas une et ne sert à rien sans le code.

Aucun écart de contrat, aucune demande au backend.

## 3. Preuve de l'échec initial
Commit 0925b31, `vitest run src/features/auth` :
```
 Test Files  6 failed | 2 passed (8)
      Tests  90 failed | 46 passed (136)
```
Une partie de ces échecs vient des libellés renommés dans les tests existants. Commits f0fbabd et 3ed72b9 : un test rouge chacun.

### Tests existants modifiés (comportement changé)
- Confirmation avant renvoi (`LoginResend`, `LoginDirectCode`, `LoginBlocked`) : retirée avec elle.
- « Un blocage ferme le renvoi et l'autre parcours » : ne vaut plus que pour le parcours SMS.
- « Entrée sur le champ vide après le code de l’équipe » : parcours équipe seulement (le bouton n'existe plus sur l'écran SMS).
- Textes d'avertissement, de réponse tardive et de code refusé.
- Playwright : `login-blocked.spec.ts` sépare les deux blocages ; libellés renommés ailleurs.

Les parcours Playwright ont été ajustés **après** le code. Ils ont trouvé le défaut du double toucher (e040cf3) : un deuxième toucher sur « J’ai un code de l’équipe » demandait un SMS.

## 4. Résultats (commit 966871a)
| Contrôle | Résultat |
|---|---|
| `openapi-typescript` | client inchangé |
| ESLint, Prettier, `tsc --noEmit` | sans erreur |
| Vitest avec couverture | 73 fichiers, 1398 tests verts ; 99,2 % des lignes ; fichiers ajoutés : 100 % des lignes |
| `vite build` | JS et CSS initiaux : 117 Ko gzip (< 200 Ko), hors polices |
| Playwright (tout) | 246 verts |

Outils lancés par `node node_modules/.bin/...` sous Node 21 (npm absent ; le projet demande Node 22).

Non vérifié : essai contre la vraie API, téléphone réel, lecteur d'écran réel. Rendu regardé à 360 px (clair et sombre) ; police à 32 px couverte par Playwright pour les écrans bloqués et l'écran après rechargement.

## 5. Choix à valider
1. `sessionStorage` (ouvert au handoff backend §8).
2. « J’ai déjà un code » renommé « J’ai un code de l’équipe ». Qui a un SMS passe par « Saisir le code du SMS » ; après 5 min ou dans un nouvel onglet, il faut redemander un SMS.
3. Écran du code de l'équipe : les actions SMS sont **au-dessus** du champ, pour qu'un double toucher n'envoie rien. Ordre inhabituel.
4. Renvoi sans confirmation : un double toucher rapide reste bloqué pendant l'envoi ; au-delà, chaque toucher consomme le quota (3 SMS / 15 min).
5. Après un rechargement, le numéro est inconnu : « Changer de numéro » garde alors l'identifiant, pour permettre de corriger une faute de frappe.
6. Une réponse tardive arrivée après un changement de numéro est gardée pour l'ancien numéro, et proposée pour lui seul.
7. Depuis l'écran de l'équipe, « Recevoir un code par SMS » passe à la saisie du SMS, sauf si un code a été tapé pendant l'attente.
