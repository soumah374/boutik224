# Rapport QA BE-012-b – front (avec revue de sécurité)

**VERDICT FINAL (2026-12-29, sur dcae886) : APPROUVÉ** : 0 BLOQUANT, 0 MAJEUR, 4 MINEUR (voir « Contre-revue finale » en fin de fichier ; les sections précédentes sont l'historique).

**Date :** 2026-12-28
**Commit examiné :** 1619d4e (branche `fix/BE-012-b-code-lie-a-la-demande`, partie frontend après 33b9998)
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 3 · MINEUR : 9

La liaison du code à la demande est correcte et concorde avec `openapi/schema.yml`. Le code de l'équipe part toujours sans `challenge_id`. Le stockage ne contient que `{id, until}`. Le rejet vient d'un double toucher qui envoie deux SMS.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Identifiant envoyé, code de l'équipe à part, rechargement, blocages | 0925b31 | 6ac0982 | oui |
| Pas de second SMS pendant une demande quittée | f0fbabd | e040cf3 | oui |
| Intro du code SMS après rechargement | 3ed72b9 | 966871a | oui |
| Parcours Playwright (nouveau contrat, double toucher, rechargement) | dans e040cf3 | 6ac0982 | non (déclaré au handoff) |

Preuve d'échec initiale présente et cohérente : **oui**. Rejouée sur `src/features/auth` : 0925b31 `90 failed | 46 passed` (comme au handoff), f0fbabd `2 failed | 134 passed`, 3ed72b9 `1 failed | 136 passed`.

**Tests modifiés ou retirés :** justifiés par le changement de comportement (confirmation avant renvoi supprimée, blocages séparés, textes et libellés). Aucun `skip`. Une perte n'est pas compensée : les tests « n'envoie rien au toucher, même répété » et « focus rendu au champ après l'envoi » ont disparu avec la confirmation, et rien ne protège ni ne teste le double toucher à réponse rapide (BLOQUANT 1, MINEUR 4).

## 2. Résultats automatiques
Outils lancés par `node node_modules/.bin/…` sous Node 21 (npm absent ; le projet demande Node 22).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `vitest run --coverage --maxWorkers=3` | 73 fichiers, 1398 verts ; 99,2 % lignes, 94,57 % branches ; `features/auth` 100 % lignes |
| Lint / format | `eslint .`, `prettier --check .` | code 0 |
| Typage | `tsc --noEmit` | code 0 |
| Contrat OpenAPI | `openapi-typescript` vers un fichier temporaire, puis comparaison | client à jour (identique) |
| Bundle | `vite build` | JS + CSS initiaux environ 118 Ko gzip (< 200 Ko) |
| Playwright | `playwright test --workers=2` (serveurs 4173/4174 de ce worktree, arrêtés ensuite) | 246 verts |
| Lighthouse mobile | non lancé | outil absent |
| `npm audit` | non lancé | npm absent ; `package.json` et le lock ne changent pas |
| Mutations manuelles (copie hors worktree, supprimée) | 19 mutants sur `features/auth` | 16 tués, 3 survivants (MINEUR 8) |
| Rendu (exploratoire) | 360 px, 180 px (zoom 200 %), police 32 px ; clair et sombre ; 4 écrans | aucun débordement, mot coupé ni cible sous 48 px ; axe sans violation réelle (le seul signalement `target-size` vient de la navigation collée en bas qui recouvre le bouton sur la capture) |

Non vérifié : vraie API, téléphone réel, lecteur d'écran réel (annonces jugées d'après les rôles ARIA et le focus).

## 3. Couverture des critères
| Critère | Test | OK |
|---------|------|----|
| `challenge_id` de la dernière demande (envoi, renvoi, renvoi en échec, réponse tardive) | `LoginChallenge.test.tsx` « Identifiant de la demande », « Réponse tardive » ; `login.spec.ts` | oui |
| Code de l'équipe sans identifiant | « n'est jamais envoyé avec le code de l'équipe » ; `login-code.spec.ts` | oui |
| Rechargement, expiration, stockage refusé ou trafiqué | « Rechargement de la page » | oui |
| Ni numéro ni code dans le stockage | « ne garde que l'identifiant et son échéance » | oui |
| Effacé après connexion | « fait ressaisir le numéro puis le code » | partiel (MINEUR 7 et 8) |
| Blocage propre à chaque sorte de code | « Blocage propre à chaque sorte de code », `login-blocked.spec.ts` | oui |
| Quota de SMS non consommé par mégarde | `login-code-taps.spec.ts` (bouton « J'ai un code de l'équipe » seulement) | **non** (BLOQUANT 1) |

## 4. Revue de sécurité et réponses aux points demandés
- **`challenge_id` :** juste à l'envoi, au renvoi, sur réponse tardive (la demande la plus récente l'emporte), après changement de numéro et après rechargement. Retour arrière du téléphone : il quitte `/connexion`, et au retour l'identifiant est toujours proposé. Deux onglets : chacun garde le sien (`sessionStorage` non partagé) ; saisir dans l'un le SMS demandé par l'autre échoue et consomme un essai (voir MAJEUR 2). À l'expiration, le minuteur efface le stockage ; le serveur reste juge.
- **Stockage :** `{"id","until"}` seulement. `null`, nombre, JSON cassé, `until` textuel ou infini : ignorés et effacés. Identifiant trafiqué avec une échéance valide : gardé et envoyé, refusé par le serveur, sans effet hors de l'onglet. Stockage refusé : mémoire seule.
- **Données personnelles :** URL `/connexion` seule ; `localStorage` ne contient que `device_id` ; aucun `console` dans les fichiers touchés ; aucun texte ne révèle l'existence d'un compte.
- **Choix 5 (identifiant gardé après « Changer de numéro » quand le numéro est inconnu) :** pas de risque de sécurité. L'identifiant est lié au numéro côté serveur ; avec un autre numéro il ne désigne aucun code, ne détruit rien et ne compte que sur le quota de l'IP. Seul défaut : un texte inexact (MINEUR 2).
- **Choix 6 (réponse tardive gardée pour l'ancien numéro) :** pas de risque. Elle n'est proposée que pour ce numéro (mutant « proposer pour tout numéro » tué).
- **SMS venu de la demande d'un tiers :** sans l'identifiant du tiers, son code est refusé. Mais le texte dit de prendre « le dernier », qui peut être celui du tiers (MAJEUR 2).
- **Renvoi : confirmation ou délai ?** Pas de confirmation (difficile à comprendre, et sa raison a disparu). **Un délai est nécessaire** : bouton fermé 30 à 60 s à l'arrivée sur l'écran du code et après chaque envoi, avec le temps restant écrit (non relu chaque seconde par le lecteur d'écran). Il couvre le double toucher et les renvois impatients.

## 5. Problèmes

### [BLOQUANT] 1. Un double toucher envoie deux SMS et remplace l'identifiant
- **Où :** `frontend/src/features/auth/PhoneStep.tsx:118-126` (« Recevoir un nouveau code ») et `CodeStep.tsx:84-96, 184` (« Renvoyer le code » au même emplacement, actif tout de suite).
- **Observé :** Chromium tactile, deux touchers au même point à 350 ms d'écart, réponse en 60 ms ; tailles 320x568, 360x640, 360x740, 393x727, 412x800. Après un rechargement, sur « Recevoir un nouveau code », le second toucher tombe sur « Renvoyer le code » : **2 demandes de SMS**. Sur « Renvoyer le code » lui-même : 2 demandes également (avec le premier envoi, les 3 du quota sont épuisées).
- **Attendu :** un geste, un SMS. C'est le défaut que e040cf3 corrige pour l'écran de l'équipe.
- **Conséquence :** quota consommé (15 min sans nouveau SMS), et seul l'identifiant du dernier est gardé : le premier SMS arrivé est refusé, et 3 essais avec lui détruisent le second code.
- **Reproduire :** demander un code, recharger `/connexion`, saisir le numéro, toucher deux fois « Recevoir un nouveau code » ; compter les `POST /api/v1/auth/otp/`. Contrôle Playwright : `page.touchscreen.tap(x, y)`, attendre 350 ms, second `tap` au même point.
- **Correction proposée :** le délai de renvoi décrit au § 4, avec un test tactile sur les deux boutons.

### [MAJEUR] 1. Second SMS possible pendant qu'un renvoi est en route
- **Où :** `LoginPage.tsx:74-76` (`awaitingSms` ne suit que les demandes parties de l'étape du numéro) ; `CodeStep.tsx:90`.
- **Observé :** « Renvoyer le code » (réponse lente), puis « J'ai un code de l'équipe » : « Recevoir un code par SMS » est actif et part ; **2 demandes en vol**. Même chose par « Changer de numéro » puis « Recevoir le code » (lecture du code).
- **Attendu :** pas de seconde demande pour un numéro tant que la première attend, quelle que soit son origine.
- **Reproduire :** répondre à `/auth/otp/` après 5 s, enchaîner les trois touchers.

### [MAJEUR] 2. Après un renvoi, le texte envoie vers l'ancien SMS
- **Où :** `frontend/src/i18n/fr.json:56` (`auth.code.resent`) et `:63` (`auth.code.refused.sms`).
- **Observé :** « Un nouveau SMS a été demandé. Saisissez le code du dernier SMS reçu. » s'affiche dès la réponse, avant l'arrivée du SMS : le « dernier reçu » est alors l'ancien, désormais refusé ; 3 essais détruisent le nouveau code. Le refus dit « prenez le dernier arrivé après votre demande ici » : phrase difficile, et fausse si un tiers a demandé un code après soi.
- **Attendu :** des phrases courtes, par exemple « Nouveau SMS demandé. Attendez-le, puis saisissez son code. L'ancien code ne marche plus ici. » et, au refus, « Code refusé. Vérifiez les 6 chiffres. Vous avez un autre SMS ? Essayez une fois son code. »

### [MAJEUR] 3. Première demande sans réponse : le SMS reçu ne sert à rien et rien ne le dit
- **Où :** `PhoneStep.tsx` (erreur d'envoi) ; texte « unknown » présent seulement pour une demande quittée (`LateRequests.tsx`).
- **Observé :** réseau coupé après l'envoi : « Pas de connexion. Vérifiez votre réseau et réessayez. » puis « Si l'équipe vous a donné un code, touchez… ». Si le SMS arrive, la personne n'a pas d'écran pour ce code ; saisi comme code de l'équipe, il est refusé (« demandez-en un nouveau à l'équipe »). Après un renvoi sans réponse, le refus lui dit à tort de prendre ce dernier SMS.
- **Attendu :** pour une erreur réseau, délai ou 503, la même phrase que `auth.late.unknown` (« Si un SMS arrive, son code ne marchera pas : demandez un nouveau code. »). Fréquent sur un réseau mobile faible.
- **Reproduire :** `page.route('**/api/v1/auth/otp/', r => r.abort())`, puis « Recevoir le code ».

### [MINEUR] 1. Bouton fermé sans explication
`CodeStep.tsx:89-90, 154` : après un blocage des SMS, sur l'écran de l'équipe, « Recevoir un code par SMS » est désactivé, sans aucun texte (le message ne suit que la sorte de code affichée).

### [MINEUR] 2. Envoi affirmé pour un numéro jamais demandé
`fr.json:61` : après un rechargement, saisir un autre numéro donne « Saisissez le code du SMS demandé pour le +224 655 99 99 99. » Préférer « Si vous avez demandé un SMS pour le …, saisissez son code. »

### [MINEUR] 3. « Changer de numéro » jette l'identifiant même si le numéro ne change pas
`LoginPage.tsx:79`, `smsChallenge.ts:115-122` : toucher le bouton (le premier de l'écran) puis ressaisir le même numéro oblige à payer un autre SMS. La proposition de reprise étant déjà filtrée par numéro, l'effacement n'est pas utile.

### [MINEUR] 4. Focus perdu après un renvoi
Après « Renvoyer le code » au clavier, le focus finit sur `body` (le bouton désactivé le perd). Le rendre au champ du code.

### [MINEUR] 5. Quota de SMS atteint : le message n'indique pas la sortie
Le 429 du renvoi s'affiche en erreur du champ (« Trop de tentatives. Réessayez dans 15 minutes. ») sans dire que le code du dernier SMS reste utilisable.

### [MINEUR] 6. Messages périmés et expiration muette
« Quand il arrive, touchez « Saisir le code du SMS ». » reste affiché après 5 min, ou sur l'écran d'un autre numéro, sans bouton correspondant. Après expiration, l'écran SMS répond « Code refusé » sans dire que le code a expiré.

### [MINEUR] 7. Identifiant non effacé quand la connexion se fait ailleurs
Seul `useVerifyOtp` appelle `smsChallenges.clear()` : une session ouverte depuis un autre onglet laisse l'identifiant jusqu'à son échéance (5 min au plus). Sans danger, le serveur ayant annulé les codes.

### [MINEUR] 8. Trois protections sans test (mutants survivants)
`smsChallenge.ts:109` (`rank <= floor` retiré : une réponse arrivée après la connexion réécrit l'identifiant), `:106` (échéance ignorée par `pending()`), `:117` (`forget` efface quel que soit le numéro).

### [MINEUR] 9. Discipline
Parcours Playwright écrits ou adaptés après le code (déclaré). Le test « ne remplace pas l'identifiant d'une demande plus récente » a été modifié dans le commit de correction e040cf3 et attend désormais 50 ms fixes : préférer une attente sur l'arrivée de la réponse.

## 6. Tâches de suivi proposées
- MAJEUR 1 à 3, à traiter de préférence avec le BLOQUANT (même écran).
- MINEURS 1 à 9 à regrouper.
- Essai sur téléphone réel avec TalkBack, et Lighthouse, avant l'ouverture au public.

## Contre-revue (commits 2d5106e..0d491a7)

**État : REVUE INCOMPLÈTE** (interrompue : limite d'usage). Aucun nouveau verdict ; le « REJETÉ » ci-dessus n'est ni confirmé ni levé. Commit examiné : 0d491a7.

### Vérifié par exécution
| Vérification | Résultat |
|--------------|----------|
| Client OpenAPI régénéré et comparé | identique |
| `tsc --noEmit`, `eslint .`, `prettier --check .` | code 0 |
| Vitest avec couverture | 75 fichiers, 1438 verts ; 99,21 % des lignes ; `features/auth` 100 % |
| `vite build` | JS et CSS initiaux environ 118 Ko gzip |
| Playwright complet (serveurs 4173/4174 de ce worktree) | 258 verts, dont `login-sms-taps.spec.ts` (parcours du développeur, 4 tailles) |
| Reproduction tactile indépendante du BLOQUANT 1 | **une seule combinaison terminée** : 320x568, réponse en 5 ms, 2 et 3 touchers à 0, 120, 150, 350, 1100 et 2300 ms sur les quatre boutons d'envoi : un SMS par geste |

Le cas suivant (réponse en 900 ms) a échoué en dépassant les 120 s accordées à mon scénario, sur machine très chargée : ce n'est pas un résultat, ni dans un sens ni dans l'autre.

### Lu dans le code, non reproduit
- **BLOQUANT 1 et MAJEUR 1 :** `smsGuard.ts` est le seul passage vers `/auth/otp/` (`useRequestOtp().send`), la place est prise de façon synchrone et par numéro. La correction paraît couvrir les deux.
- **MAJEUR 2 et 3 :** les textes proposés sont en place (`fr.json`, `CodeStep.tsx`, `PhoneStep.tsx`).
- **Stockage :** `boutik224.sms_sent` ne reçoit qu'une heure ; ni numéro ni code.
- **Horloge et rechargement :** compte à rebours sur deux horloges ; une heure restaurée à venir ou échue est ignorée ; aucun blocage durable visible à la lecture.

### Défaut probable à confirmer (choix 2), gravité non arrêtée
`authApi.ts` (`sendOutcome`) classe 429 et 503 en « failed », et `smsGuard.ts` rouvre alors le bouton 2 s après. `retry_after` n'est **pas** pris en compte par la garde (il n'apparaît que dans le texte d'erreur). D'après le code, après un 429 « Réessayez dans 15 minutes » serait suivi 2 s plus tard de l'annonce « Vous pouvez demander un nouveau SMS » (`SmsWaitNotice.tsx`), contradictoire. Côté serveur, un 429 répété ne prolonge pas la fenêtre (`core/rate_limit.py`), mais un 503 dû à un échec de mise en file survient **après** le décompte du quota du numéro (`accounts/services.py`) : trois essais rapprochés peuvent épuiser le quota. À reproduire avant de classer.

### Reste à faire
1. Toucher réels : 360x640, 360x740, 393x727, 412x800, et réponses lentes (900 ms, 4 s), avec un délai de test plus long.
2. Changement d'écran ou de numéro pendant l'envoi, réponse tardive, deux onglets.
3. Délai de 45 s : horloge reculée et avancée, rechargement, échec net, numéro différent, valeur trafiquée.
4. Choix 2 : reproduire 429 et 503.
5. Textes, annonces, focus, rendu (360 px, zoom 200 %, clair et sombre).
6. Les neuf mineurs un par un, mutations sur la garde, rejeu des commits rouges (60f6c5e, 43d432b, c2d86bc), vérification des tests existants ajustés.

Scénarios préparés pour les points 1 à 5 : `/private/tmp/claude-501/s/545497040244/scratchpad/qa-front-012/copy/frontend/qa_scratch/re.spec.ts` (dossier temporaire conservé pour la reprise, à supprimer ensuite).

## Contre-revue finale (dcae886)

**Date :** 2026-12-29 · **VERDICT : APPROUVÉ** · BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 4

### Vérifié par exécution (copies hors du worktree, Node 21, Chromium, API simulée)
| Vérification | Résultat |
|---|---|
| Vitest `src/features/auth` sur HEAD | 10 fichiers, 175 verts |
| Rejeu des commits rouges | 60f6c5e : 12 échecs Vitest et 8 Playwright (4 verts) ; 43d432b : 12 ; c2d86bc : 1 ; 03dccd0 : 4. Conforme au handoff |
| Touchers réels : 320x568, 360x640, 360x740, 393x727, 412x800 ; réponses en 5, 900 et 4000 ms ; 4 boutons d'envoi ; 2 et 3 touchers de 0 à 2300 ms | 360 cas : exactement un SMS par geste |
| Double toucher, délai écoulé, sur les boutons qui n'envoient rien (5 tailles) | 105 cas : aucun SMS |
| Scénarios de parcours (changement d'écran et de numéro, réponse tardive, deux onglets, horloge, stockage trafiqué, 429, 503, 500, 502, 403, 400, réseau coupé, sans réponse) | résultats ci-dessous |
| Rendu : 360 px, 180 px, police 32 px ; clair et sombre ; 7 écrans (42 cas) | aucun débordement, mot coupé ni cible sous 48 px. Signalements axe `target-size` à 180 px dus à la barre ou à l'en-tête collés : ils disparaissent barre non collée et champ centré |
| Mutations (27, sur `features/auth` et `services.ts`) | 20 tuées, 7 survivantes (MINEUR 3) |
| Bundle initial (`vite build`) | JS 114,5 Ko et CSS 3,5 Ko gzip, soit 118 Ko (< 200 Ko) |
| Fusion de `main` (bac76df) | côté frontend, seul `schema.d.ts` change, à l'identique de `main` ; rien d'abîmé |

Exécuté par l'agent appelant sur ce HEAD et **non relancé ici** : `tsc`, ESLint, Prettier (code 0), client OpenAPI identique au schéma, Vitest complet (75 fichiers, 1442 verts, 99,24 % des lignes), Playwright (258 verts).

**Seulement lu :** format du 429 côté serveur (`retry_after` au moins 1, en-tête `Retry-After`) ; diff des tests existants.
**Non vérifié :** vraie API, téléphone réel, lecteur d'écran réel (annonces jugées d'après les zones `aria-live`), Lighthouse et `npm audit` (outils absents ; `package.json` inchangé).

### État des points de la première revue (scénarios d'origine reproduits)
| Point | État | Constat |
|---|---|---|
| BLOQUANT 1, double toucher | **Corrigé** | Voir les 465 cas tactiles ci-dessus, dont « nouveau code » après rechargement puis « Renvoyer le code » |
| MAJEUR 1, second SMS en route | **Corrigé** | Renvoi lent puis écran de l'équipe, ou « Changer de numéro », ou première demande en route : bouton fermé, même numéro sous un autre format compris ; autre numéro ouvert |
| MAJEUR 2, ancien SMS | **Corrigé** | « Nouveau SMS demandé à HH:MM. Attendez-le… » avant le champ ; au refus, « Essayez une fois son code » ; un seul appel de vérification, avec l'identifiant du dernier envoi |
| MAJEUR 3, réponse perdue | **Corrigé** | Réseau coupé, délai dépassé, 500, 502, 503 : la phrase est affichée au premier envoi et au renvoi |
| Mineur 1 | Corrigé | Texte du blocage sur l'écran de l'équipe, relié au bouton (voir nouveau MINEUR 1) |
| Mineur 2 | Corrigé | « Si vous avez demandé un SMS pour le … » |
| Mineur 3 | Corrigé | Même numéro : « Saisir le code du SMS » proposé, aucun nouvel envoi |
| Mineur 4 | Corrigé | Focus sur le champ du code après un renvoi au clavier |
| Mineur 5 | Corrigé | « Le code du dernier SMS reste utilisable. » |
| Mineur 6 | Corrigé | « Ce code a expiré » ; aucune invitation sur l'écran d'un autre numéro |
| Mineur 7 | Corrigé | Connexion dans un second onglet : le premier passe au profil, son `sessionStorage` est vide |
| Mineur 8 | Corrigé | Les trois mutants sont tués |
| Mineur 9 | Corrigé en partie | Parcours tactile commité rouge ; attente fixe remplacée. Voir MINEUR 4 |

### §7 du handoff (429 et 503) : corrigé
| Réponse (premier envoi et renvoi) | Bouton rouvert |
|---|---|
| 429, `Retry-After: 900` ou `details.retry_after` | après 15 min |
| 429 sans délai, à 0 ou sous forme de date | après 45 s |
| 429 à 1 s | après 1 s (le serveur reste juge) |
| 429 démesuré | après 1 h |
| 503, 500, 502, 403, réseau coupé | après 45 s |
| 400 | après 2 s |

Le 429 vaut aussi depuis l'écran de l'équipe et après « Changer de numéro » ; un autre numéro reste ouvert. Après un rechargement passé 45 s, le bouton est rouvert (limite déclarée au handoff, sans coût : un 429 répété ne prolonge pas la fenêtre).

### Délai de 45 s, deux onglets, stockage
- Fermé à 43 s, ouvert à 46 s ; horloge reculée de 2 h : ne s'allonge pas ; avancée : finit plus tôt (voulu) ; après rechargement, restauré sans garder le numéro, ignoré si l'heure est à venir ou illisible.
- `sessionStorage` : identifiant, échéance et heure d'envoi seulement. Aucun `console` ni écriture `localStorage` ajoutés par le diff.
- Deux onglets ne partagent pas le délai : un second SMS peut être demandé depuis un autre onglet. Limite du `sessionStorage`, geste volontaire, quota tenu par le serveur ; non compté.
- Tests existants ajustés : changements justifiés par le nouveau comportement ; aucun `skip` ni `only`. Le test « échec net (503, 429) » a été remplacé par des tests plus stricts.

### Problèmes restants

#### [MINEUR] 1. Deux délais contradictoires quand les codes SMS sont bloqués
- **Où :** `frontend/src/features/auth/CodeStep.tsx` (`requestButton`) et `SmsWaitNotice.tsx`.
- **Observé :** sur l'écran de l'équipe, « Trop d’essais avec les codes SMS. Nouveau SMS possible dans 15 minutes. » puis « Nouveau SMS possible dans 45 secondes. ». À 46 s, « Vous pouvez demander un nouveau SMS. » est annoncé alors que le bouton reste désactivé.
- **Attendu :** pendant un blocage des SMS, ni compte à rebours de 45 s ni annonce de réouverture.
- **Reproduire :** demander un SMS, répondre 429 à `/auth/verify/`, saisir un code avant 45 s, toucher « J’ai un code de l’équipe », avancer l'horloge de 46 s.

#### [MINEUR] 2. Après un 429 sur l'envoi, le lecteur d'écran garde « 45 secondes »
- **Où :** `frontend/src/features/auth/SmsWaitNotice.tsx:17-22` (annonce figée au départ de la demande).
- **Observé :** l'écran affiche « Nouveau SMS possible dans 15 minutes. », la zone `sms-announce` dit toujours « … dans 45 secondes. ». À la fin du délai, l'erreur « Réessayez dans 15 minutes. » reste affichée.
- **Attendu :** une nouvelle annonce quand le serveur impose un délai plus long ; erreur retirée à l'échéance.
- **Reproduire :** `/auth/otp/` répond 429 avec `Retry-After: 900`, toucher « Recevoir le code ».

#### [MINEUR] 3. Protections sans test (mutants survivants)
- `authApi.ts` : retirer la clause « hors ligne » (l'envoi serait classé incertain : 45 s et phrase « Si un SMS arrive ») ne casse aucun test.
- `smsGuard.ts` : retirer `restored = undefined` de `clear()` (délai restauré non levé à la connexion) non plus.
- `authApi.ts` : retirer `smsChallenges.keepOnly(phone)` de `send` non plus.
- Trois autres survivants sont redondants avec une autre protection (`busy` ou `waitMs` seul dans `take`, `sent.busy` dans `persist`), et le quatrième (`settle` après `clear`) n'a pas d'effet visible dans les parcours testés.

#### [MINEUR] 4. Discipline : une correction avant son test
854ea4b (mineur 7) précède son test (déclaré au handoff). Le test protège bien : les mutants `services.ts` sont tués. Non bloquant.

### Suivi proposé
MINEUR 1 à 3 à regrouper dans une petite tâche `FE` ; essai sur téléphone réel avec TalkBack et Lighthouse avant l'ouverture au public. Le dossier temporaire de la revue précédente (`/private/tmp/claude-501/s/545497040244/scratchpad/qa-front-012`) peut être supprimé.
