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

## 5. Choix à valider (première version ; 4 à 6 sont remplacés par le §6)
1. `sessionStorage` (ouvert au handoff backend §8).
2. « J’ai déjà un code » renommé « J’ai un code de l’équipe ». Qui a un SMS passe par « Saisir le code du SMS » ; après 5 min ou dans un nouvel onglet, il faut redemander un SMS.
3. Écran du code de l'équipe : les actions SMS sont **au-dessus** du champ, pour qu'un double toucher n'envoie rien. Ordre inhabituel.
4. Renvoi sans confirmation : un double toucher rapide reste bloqué pendant l'envoi ; au-delà, chaque toucher consomme le quota (3 SMS / 15 min).
5. Après un rechargement, le numéro est inconnu : « Changer de numéro » garde alors l'identifiant, pour permettre de corriger une faute de frappe.
6. Une réponse tardive arrivée après un changement de numéro est gardée pour l'ancien numéro, et proposée pour lui seul.
7. Depuis l'écran de l'équipe, « Recevoir un code par SMS » passe à la saisie du SMS, sauf si un code a été tapé pendant l'attente.

## 6. Réponse à la revue QA (`docs/qa/BE-012-b-front.md`)
| Point | Réponse | Preuve |
|---|---|---|
| BLOQUANT 1, double toucher | Corrigé. 45 s entre deux SMS pour un numéro, comptées depuis le départ, temps restant écrit ; annonce au début et à la fin seulement. Place prise de façon synchrone avant l'envoi. Heure seule en `sessionStorage` (`boutik224.sms_sent`) | `LoginSmsGuard.test.tsx` ; `e2e/login-sms-taps.spec.ts` (vrais touchers, 4 tailles, 2 à 0 et 350 ms, 3 à 150 ms) |
| MAJEUR 1, second SMS en route | Une seule garde (`smsGuard.ts`), dans les services, seul passage vers `/auth/otp/` | « Une seule demande à la fois pour un numéro » |
| MAJEUR 2, ancien SMS | « Nouveau SMS demandé à HH:MM. Attendez-le… » (heure de Conakry), placé avant le champ ; au refus, « Vous avez un autre SMS ? Essayez une fois son code. » Aucun essai automatique | « Après un renvoi » |
| MAJEUR 3, réponse perdue | Réseau, délai, 500, 503 : « Si un SMS arrive, son code ne marchera pas », avec le délai ; après un renvoi, « le code du SMS précédent marche encore » | « Réponse à la demande perdue » |
| Mineur 1, bouton fermé sans explication | Texte du blocage des SMS sur l'écran de l'équipe | « Points mineurs de la QA » |
| Mineur 2, envoi affirmé | « Si vous avez demandé un SMS pour le …, saisissez son code. » | idem |
| Mineur 3, identifiant jeté | Gardé au retour sur le même numéro ; effacé quand la personne passe à un autre | `LoginChallenge.test.tsx`, `smsChallenge.test.ts` |
| Mineur 4, focus | Rendu au champ du code | « Points mineurs de la QA » |
| Mineur 5, quota | « Le code du dernier SMS reste utilisable. » | idem |
| Mineur 6, messages périmés | Invitation retirée à l'expiration, et sans « touchez » pour un autre numéro ; « Ce code a expiré » | idem |
| Mineur 7, connexion ailleurs | Identifiant et délai effacés dès qu'une session s'ouvre | « oublie l'identifiant et le délai… » |
| Mineur 8, mutants | Les trois sont tués (rejoués à la main) | `smsChallenge.test.ts` |
| Mineur 9, discipline | Parcours tactile commité rouge avant la correction ; l'attente fixe de 50 ms remplacée par l'arrivée de la réponse | 60f6c5e |

**TDD.** Rouges : 60f6c5e (12 échecs Vitest, 8 Playwright), 43d432b (12), puis le message avant le champ (1). Deux écarts : la correction du mineur 7 (854ea4b) a précédé son test, ajouté ensuite et vérifié en échec sans elle ; `smsChallenge.test.ts` couvre des protections déjà présentes, il n'a donc jamais été rouge.

**Tests existants ajustés :** les renvois attendent la fin du délai ; textes changés ; « efface l'identifiant au changement de numéro » devient « … quand la personne passe à un autre numéro ».

**Résultats (14cba81).** Client inchangé ; ESLint, Prettier, `tsc` sans erreur ; Vitest 75 fichiers, 1438 verts, 99,2 % des lignes ; Playwright 258 verts ; JS et CSS initiaux 118 Ko gzip. Toujours non vérifié : vraie API, téléphone réel, lecteur d'écran réel.

**Choix à valider (nouveaux).**
- Le délai restauré après un rechargement vaut pour tout numéro (le numéro n'est pas gardé), 45 s au plus.
- Après un échec net (400, 429, 503, appareil hors ligne), le bouton reste fermé 2 s. **Remplacé par le §7 pour 429 et 503.**
- Mineur 3 : « Changer de numéro » seul n'efface plus l'identifiant, ce qui nuance la consigne « effacé au changement de numéro ».
- Pendant les 45 s, une personne dont le SMS n'arrive pas ne peut qu'attendre ou utiliser un code de l'équipe.

## 7. Défaut signalé par la contre-revue interrompue (choix 2)
Confirmé et corrigé, après intégration de `main` (BE-033, BE-040, BE-045). Avant : 2 s après un 429, l'écran annonçait « Vous pouvez demander un nouveau SMS » à côté de « Réessayez dans 15 minutes ».

| Réponse à la demande de SMS | Bouton fermé pour ce numéro |
|---|---|
| 429 avec `Retry-After` | le délai imposé, une heure au plus |
| 429 sans délai | 45 s depuis le départ |
| 503 | 45 s : le serveur a pu décompter le quota du numéro avant la panne |
| 400, appareil hors ligne | 2 s, contre le double toucher (inchangé) |

**Tests :** `LoginSmsGuard.test.tsx`, « Délai de 45 secondes avant un nouveau SMS ». Rouge : 4 échecs, 171 réussites sur `src/features/auth`. Le test « n'enferme pas après un échec net (503, 429) » attendait l'ancien comportement : il ne porte plus que sur le 400. Les tests « autre numéro » et « 400 » étaient déjà verts.

**Résultats :** ESLint, Prettier, `tsc` sans erreur ; Vitest 75 fichiers, 1442 verts, 99,24 % des lignes.

**Limite :** après un rechargement, seul le délai de 45 s est restauré, pas celui du 429 (seule l'heure de départ est gardée) ; le serveur répond alors de nouveau 429.
