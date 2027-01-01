# Rapport QA FE-049-a et FE-043-a – front

**Date :** 2027-01-01 (contre-revue)
**Commit examiné :** 27d72d4 (base 8311a03), PR 106
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 1 (n5, nouveau)

## Contre-revue du 2027-01-01 (27d72d4)

La correction de l'heure reculée est retirée. M1 est accepté par décision du responsable : sa pire
conséquence est une reconnexion.

### État des points

| Point | État | Preuve |
|---|---|---|
| B1 | levé | sonde 2 sur 2 ; 27 scénarios et 3 000 sessions identiques à 8311a03 |
| Diff de session | conforme | `resend.ts` et `tokens.ts` identiques à 8311a03 ; `client.ts` : seul `Math.floor(slot.wait)` |
| M1 | accepté, écrit | fiche et passation §6, avec la conséquence |
| n1 | sans objet | les gardes citées ont disparu avec le code |
| n2 | levé | sans `consentPro`, 1 échec |
| n3 | levé | texte actionnable ; le message suit le code reçu ensuite ; sans l'effet, 1 échec |
| n4 | levé | « revenez sur cette page plus tard » |
| Tests utiles | aucun perdu | `resume.test.ts` : 43 lignes ajoutées, aucune retirée par rapport à 8311a03 |

### Chiffres

- **Simulation d'origine, 3 000 sessions :** 0 session perdue de plus que sur 8311a03, 0 de moins ; 7 envois au
  plus ; 93 envois après 35 s des deux côtés (maximum 61 997 ms des deux côtés) ; 0 révocation.
- **Scénarios :** veille, heure avancée ou reculée, rechargement, page tuée, deux onglets, sans Web Locks,
  stockage plein ou illisible, anciennes données : résultats identiques, y compris les limites
  (dernier départ à 612 s avec 600 s de fermeture et de recul).
- **Tolérance `Retry-After` :** sans elle, 3 échecs. Au plus 1 ms d'attente en plus, sept envois inchangés.
- **Rouge rejoué sur 036e811 :** `resume.test.ts` 5 échecs sur 74 (les quatre cas de B1 et la liste des clés) ;
  photos et QR 3 sur 69. Tests avant correctifs (e833fea, 36cd8e4).
- **`fe049a-node` :** ESLint, Prettier et `tsc` sans erreur ; 29 fichiers, 809 tests ciblés verts.
- **CI (run 53136124842) :** Vitest 98 fichiers et 2 070 tests verts, lignes 99,21 %, branches 94,79 % ; Playwright 393 verts ;
  `frontend-ci-ok` et `backend-ci-ok` verts.

### [MINEUR] n5 – Avec `Retry-After: 3`, le budget de sept envois s'use plus vite
- **Où :** `frontend/src/api/client.ts`, boucle de `rotate` (effet voulu de la tolérance).
- **Observé :** sur 8311a03, une demande recevant `Retry-After: 3` n'envoie souvent qu'une fois ; elle envoie
  désormais trois fois, comme pour toute autre coupure. Si le réseau ne revient qu'après le septième envoi, la
  session est fermée là où il en restait un avant. En simulation où **tous** les échecs portent
  `Retry-After: 3` (1 000 sessions, horaires absolus) : 144 sessions perdues en plus, 17 sauvées ; aucune
  révocation. Sans cet en-tête, ou avec 10 s : aucun écart. Sous recul de l'heure (limite M1), les envois
  après 35 s sont aussi plus nombreux (75 contre 14).
- **Portée :** il faut qu'un serveur ou un relais réponde avec ce délai exact de façon répétée. Dans le dépôt,
  seuls les quotas posent `Retry-After`, avec le temps restant de la fenêtre. Fréquence réelle non mesurée,
  attendue négligeable.
- **Attendu :** rien avant le pilote ; à savoir si un relais impose `Retry-After: 3`.

### Non vérifié

Aucun vrai navigateur pour la session en dehors de la CI, ni vrai serveur, appareil ou lecteur d'écran ; pas de
Lighthouse, `npm audit` ni Stryker ; bundle non remesuré (la passation annonce 121,2 Ko). Le point 5 de
FE-049-a (appareils réels) reste à faire.

---

## Historique : première revue (c489e81), REJETÉ, 1 BLOQUANT · 1 MAJEUR · 4 MINEUR

## 1. Discipline TDD

| Comportement | Commits de test | Commit de code | Rouge rejoué par la QA |
|---|---|---|---|
| Heure reculée, `Retry-After` | 1adb9a2, dbb9e6b, 2afab8e | 65c6d02 | 13 échecs sur 82 à 2afab8e |
| Petits reculs répétés | 491916f | b2947d1 | 1 sur 83 |
| Textes après un doute | 739bb7c | 5748ef3 | 4 sur 68 |
| Professionnel sans vitrine, vitrine non retirable | 9ee5ae8, a7620e5 | 155d03c | 7 sur 78 |

Ordre respecté. La passation donne des nombres, pas les sorties ; les rouges rejoués sont cohérents.
Tests modifiés : aucun affaibli, aucun `skip`. `BecomePro.test.tsx` et les textes après un doute suivent le
changement de comportement voulu.

## 2. Résultats

| Vérification | Source | Résultat |
|---|---|---|
| Vitest complet et couverture | CI, run 53130257525 | 98 fichiers, 2 078 verts ; lignes 99,21 %, branches 94,81 % |
| Playwright complet | même run | 394 verts |
| `frontend-ci-ok`, `backend-ci-ok` | PR 106 | verts |
| ESLint, Prettier, `tsc` | `fe049a-node` | sans erreur |
| Vitest ciblé (api, consentement, textes, QR, BecomePro) | `fe049a-node` | 10 fichiers, 334 verts |
| Client d'API, build | CI | vert |

## 3. Critères

| Point | Couvert par | État |
|---|---|---|
| FE-049-a 1, heure reculée puis rechargement | `resume.test.ts`, `session-heure.spec.ts` | recul vu, mais **B1** |
| FE-049-a 2, `Retry-After` de 3 s | `resume.test.ts` | OK |
| FE-049-a 3, textes après un doute | tests photos et QR | OK, voir n3 |
| FE-049-a 4, garde de `useDoubtLifted` | tests photos et QR | OK (mutant tué, 2 échecs) |
| FE-049-a 5, appareils réels | aucun | non fait, annoncé |
| FE-043-a 1, professionnel sans vitrine | `publicProfileConsent.test.tsx` | OK |
| FE-043-a 2, vitrine non retirable | `texts.test.ts` | OK |
| FE-043-a 3, impression | `legal.spec.ts` | OK |
| FE-043-a 4, report et session | `ConsentPage.test.tsx` | OK |
| FE-043-a 5, saisie et mise à jour | avertissement conservé | OK, aucune donnée stockée |

## 4. Problèmes

### [BLOQUANT] B1 – Des personnes sont déconnectées alors qu'elles ne l'étaient pas
- **Où :** `frontend/src/api/client.ts`, `noteSent` (l. 213-221) et `checkSent()` à la création du client
  (l. 238) et sur l'événement `storage` (l. 240-242) ; `frontend/src/api/resend.ts`, `createSendClock` (l. 63-78).
- **Cause :** `noteSent` appelle `sendClock`, ce qui **ancre l'horloge de décision** dès le chargement ou dès la
  notification, sur une page qui n'a rien envoyé. Ensuite, tout saut en avant de plus de 2 s (veille où
  `performance.now` s'arrête, heure corrigée) rend `null`, donc ferme la session, pour tous les onglets.
  Avant, cette page s'ancrait à sa première demande et reprenait.
- **Observé sur c489e81, repris sur 8311a03** (envois coupés à 0, 1 et 4 s, réseau rétabli, demande à moins de 35 s) :

| Scénario | 8311a03 | c489e81 |
|---|---|---|
| Deux onglets, veille de 3 ou 10 s, demande dans le second | session gardée | **perdue** |
| Second onglet ouvert après la coupure, veille, demande | gardée | **perdue** |
| Page rechargée sans demande authentifiée, veille, demande | gardée | **perdue** |
| Page rechargée ou second onglet, heure avancée de 3 s (sans veille) | gardée | **perdue** |

- **Ampleur en simulation** (3 000 sessions aléatoires, trois onglets au plus) : dans les profils sans aucun
  recul de l'heure, 151 sessions perdues par c489e81 et gardées par 8311a03 (86 « veille », 65 « avance »).
- **Attendu :** aucune déconnexion nouvelle hors des cas assumés (heure réellement reculée, « avancée puis remise »).
- **Reproduire :** `qa_scratch/fe-049a-deconnexion.test.ts` (copier dans `frontend/src/api/`) : 2 échecs sur
  c489e81, 2 réussites avec les `client.ts`, `resend.ts`, `tokens.ts` de 8311a03.
- **Passation inexacte** (§2) : « Heure avancée d'un coup, page vivante : aucun renvoi (comme avant) » et « Seule
  déconnexion nouvelle [...] avancée puis remise » sont faux. Le test « écran éteint puis rechargement » ne
  voit pas le défaut : il ne met jamais la veille après le chargement de la page qui reprend.
- **Piste, essayée hors du worktree :** ne refuser un saut en avant que sur une page qui a elle-même envoyé ;
  les autres ne gardent que la détection du recul. Les 189 tests de `src/api` passent, les scénarios
  ci-dessus sont rétablis, un seul départ après 35 s sur 3 000 sessions (35,7 s, comme c489e81). Il reste
  40 pertes « veille » et « avance » sur 3 000 : la page ancrée avant son premier envoi doit se réancrer à
  cet envoi (non essayé). La piste n'est pas un correctif prêt.

### [MAJEUR] M1 – Recul fait application fermée : envois bien après 35 s
- **Où :** `frontend/src/api/resend.ts`, limite dite en passation §6.
- **Observé :** page tuée, application fermée N secondes, heure reculée de N : le jeton repart à 22, 38, 72
  et 612 s pour N = 10, 26, 60 et 600 s (arrivée jusqu'à 20 s plus tard). Au-delà de 60 s après la rotation,
  le serveur révoque l'appareil. Identique sur 8311a03 : pas une régression.
- **Attendu :** limite acceptée par le responsable et écrite dans `docs/tasks/FE-049-a.md` (elle y est
  mentionnée, sans l'effet), ou traitée côté serveur.

### [MINEUR]
- **n1 – Gardes de session sans test** (`client.ts`, `resend.ts`, `tokens.ts`). Mutants survivants : pas de
  regard au chargement (l. 238) ; `lastSeen - first` retiré du maximum ; suivi sans Web Locks ; dernier instant
  d'un autre envoi lu comme le sien. Les 11 autres mutants de session sont tués.
- **n2 – Archive** : retirer `consentPro` de `features/legal/snapshot.ts:14` ne fait échouer aucun test ciblé.
- **n3 – Message du QR** (`fr.json`, `qr.unchanged` ; `QrPanel.tsx`) : « Revenez sur cette page avant de
  l'imprimer » s'affiche sur la page même, au-dessus du bouton « Imprimer ». Lecture du code, non reproduit :
  si une relecture au retour de focus apporte le nouveau code, le message reste (`done` n'est pas effacé).
- **n4 – Message du retrait** (`fr.json`, `photos.notRemoved`) : « vérifiez plus tard » alors que le bouton
  « Vérifier » a disparu ; « revenez sur cette page plus tard » serait plus juste.

## 5. Jugements demandés

- **Sept envois au plus :** tenu (maximum 7 en 3 000 sessions, aucune révocation par le serveur simulé).
- **Envois après 35 s :** hors application fermée, dernier départ à 35,999 s avec un recul de 1,999 s, donc
  arrivée au plus à 56 s, sous les 60 s. Sur 3 000 sessions : 1 envoi après 35 s (35,7 s) contre 93 sur
  8311a03 (jusqu'à 62 s). Le gain sur les reculs est réel.
- **Anciennes données, stockage :** marqueur actuel sans `refresh_seen` : reprise comme avant ; marqueur
  illisible : refus comme avant ; stockage plein, illisible, ou sans Web Locks : mêmes résultats que 8311a03.
- **Écouteurs :** retirés quand plus rien n'est en attente (mutant tué) ; l'écouteur `storage` reste, un par
  client, et l'application n'en crée qu'un. Aucune minuterie.
- **« Avancée puis remise » :** acceptable seul (envoi en attente, heure avancée, page regardée, heure remise) ;
  c'est au responsable de le confirmer. Les cas de B1 ne le sont pas.
- **Messages après un doute :** plus rien d'affirmé à tort ; annoncés une fois, focus sur le résultat (tests).
- **Professionnel sans vitrine :** case, preuve, échec de lecture et version périmée testés ; mutants tués
  (preuve, case, libellé). Lecture lente : même code que le client, sans test propre au professionnel. Libellé
  du client inchangé.
- **Textes :** toujours en projet. La phrase « Vous ne pouvez pas encore la retirer vous-même » est conforme
  aux routes des vitrines (aucune mise hors ligne par le propriétaire).

## 6. Contrôles non faits

- Vitest et Playwright complets en local (la CI les a exécutés) ; build et taille du bundle non remesurés
  (la passation annonce 121,5 Ko) ; Lighthouse, `npm audit`, Stryker.
- Aucun vrai navigateur pour B1 : simulation avec le code réel du client, deux horloges simulées. L'arrêt de
  `performance.now` en veille est l'hypothèse du code lui-même ; le cas « heure avancée » n'en dépend pas.
- Aucun vrai serveur, appareil, imprimante ni lecteur d'écran. Serveur simulé : grâce de 60 s.

## 7. Suivi proposé

- Corriger B1, avec des tests où la veille ou le saut d'heure suit le chargement d'une page qui n'a rien envoyé
  (second onglet prévenu, page rechargée sans demande).
- M1 : décision du responsable.
- n1 à n4.
