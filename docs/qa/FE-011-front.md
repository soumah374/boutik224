# Rapport QA FE-011 – front

**Date :** 2026-12-24
**Commit examiné :** 31bf650 (branche `fix/FE-011-blocage-connexion`, base `origin/main` 8079a4b)
**VERDICT : REJETÉ** (première revue, 31bf650). **Verdict en vigueur : APPROUVÉ sur 005e13d**, voir « Seconde revue » en fin de rapport.
BLOQUANT : 1 · MAJEUR : 1 · MINEUR : 6

Le blocage lui-même fonctionne. Le rejet tient à un message d'erreur en anglais introduit par le nouveau bouton de l'équipe ; la correction attendue est petite.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Écran bloqué, délai, numéro, code de l'équipe | b503a6d | 25c4b0b | oui |
| Correction d'un test (lien « Profil » de l'en-tête) | 680227d | 25c4b0b | oui |
| Parcours Playwright | 725cccc | 25c4b0b | non (écrit après, déclaré au handoff) |

Preuve d'échec initiale présente et cohérente : **oui**.

- Rejeu de b503a6d (copie `git archive`) : 15 échecs, 6 réussites, mêmes tests qu'au handoff. Les tests finaux sur 8079a4b donnent aussi 15 / 6.
- 680227d n'affaiblit rien : seul le chemin de retour change (« Profil » est dans l'en-tête), l'assertion `toBeDisabled` reste.
- Parcours Playwright copié sur 8079a4b (ports 4373/4374) : **6 échecs sur 6**, tous sur l'absence du message d'attente (`verify-wait`). La preuve rouge manquante est donc établie.

Mutations manuelles (13, sur `src/features/auth`, copie jetable ; Stryker non lancé) : 7 tuées, 6 survivantes. Deux survivantes sont équivalentes (`if (!active)` et `if (locked) return`, déjà couverts par le bouton désactivé). Les quatre autres sont au MINEUR 5.

## 2. Résultats automatiques
Node 21.0.0 (le projet demande Node 22, absent de la machine).

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npx vitest run --coverage` puis 5 `npx vitest run` | 6 passages sur 6 : 57 fichiers, **1078 passés** ; couverture 99,07 % des lignes, `features/auth` 100 %. Les deux tests instables signalés avant la tâche ne sont pas réapparus |
| Lint / format | `npm run lint` | sans erreur |
| Typage | `npm run typecheck` | sans erreur |
| Contrat | `npm run api:check` | aucun écart ; `openapi/` et `package*.json` inchangés |
| Audit | `npm audit --audit-level=high` | 12 vulnérabilités (8 modérées, 2 hautes, 2 critiques), préexistantes |
| Build / bundle | `npm run build` | OK ; `index` 110,46 Ko + `schemas` 40,33 Ko + CSS 3,32 Ko gzip (< 200 Ko) |
| Playwright | `CI=1 npx playwright test` | **154 passés** |
| Exploration | Chromium, API simulée, `vite preview` | 72 états (320, 360, 768, 1280 px ; polices 16, 24, 32 px ; clair et sombre) : aucune violation axe, aucune cible sous 48 px |

Précision sur l'exploration : les 6 seules anomalies relevées sont à 320 px / 32 px sur le titre « Connexion » (261 px pour une boîte de 256 px, resté dans l'écran), hors zone modifiée ; la page y déborde de 126 px du fait de l'en-tête (défaut connu).

## 3. Couverture des critères d'acceptation
| Critère | Test / vérification | OK |
|---------|---------------------|----|
| Délai tiré de `Retry-After`, sans inviter à redemander un code | « affiche le délai… » (SMS et direct) ; navigateur : 59 → « 59 secondes », 61 → « 2 minutes », corps `retry_after` pris en repli | oui |
| Vérification et renvoi désactivés puis réactivés | idem ; onglet en arrière-plan ; navigation, retour, numéro réécrit sous 6 formes | oui, sauf horloge reculée (MAJEUR 1) |
| Sans `Retry-After` exploitable : message générique | absent, texte, 0, négatif, décimal, date HTTP : message générique, 60 s | oui |
| Annonce sans répétition | « n'est annoncé qu'une fois » ; observateur DOM : une annonce au 429, une à la fin | oui (MINEUR 2) |
| Changer de numéro reste possible | « laisse changer de numéro » ; connexion réussie sur un autre numéro | oui |
| 401, 503, hors ligne inchangés | tests et navigateur, plus 403 ; 429 de la **demande** distinct (« Trop de tentatives », rien de désactivé) | oui |
| Données personnelles | `localStorage` (identifiant d'appareil et caches de référence seuls), `sessionStorage` vide, URL, `history.state`, console : ni numéro ni code ; aucun `console.*` ajouté | oui |

Déconnexion et sessions : le blocage d'un numéro A survit à la connexion puis déconnexion d'un numéro B dans le même onglet. Il n'apparaît que si l'on ressaisit A, et le serveur répondrait 429 de toute façon : accepté. Au rechargement, le blocage disparaît (déclaré) ; le serveur reste juge.

## 4. Problèmes
### [BLOQUANT] 1. Message d'erreur en anglais après « L'équipe m'a donné un nouveau code »
- **Où :** `frontend/src/features/auth/LoginPage.tsx:224` (`form.resetField('code')`), avec le formulaire sans `defaultValues` (`:141`) et le schéma `z.string().regex(...)` (`:140`).
- **Observé :** après le bouton, un appui sur Entrée (touche « OK » du clavier mobile) dans le champ vide affiche **« Invalid input: expected string, received undefined »**. Reproduit sur les deux parcours, dans Chromium et sous jsdom. Aucune requête n'est envoyée. Toucher « Se connecter » affiche bien « Le code compte 6 chiffres. ».
- **Attendu :** « Le code compte 6 chiffres. » dans tous les cas ; aucun texte anglais à l'écran.
- **Reproduire :** `/connexion` → numéro → « J'ai déjà un code » → code quelconque, réponse 429 → « L'équipe m'a donné un nouveau code » → Entrée. Ou copier `qa_scratch/FE-011-entree-champ-vide.test.tsx` dans `frontend/src/features/auth/` puis `npx vitest run` sur ce fichier (1 échec).
- **Piste :** `defaultValues: { code: '' }` (ou `resetField('code', { defaultValue: '' })`), avec un test rouge d'abord.

### [MAJEUR] 1. Une horloge reculée prolonge le blocage d'autant
- **Où :** `frontend/src/features/auth/verifyBlocks.ts:50` et `:71` (échéance et reste calculés avec `Date.now()`).
- **Observé :** horloge reculée d'une heure pendant un délai de 15 min : « Réessayez dans 75 minutes », puis encore « 59 minutes » après 16 minutes réelles ; vérification et SMS restent désactivés, à l'étape du numéro aussi. Seuls le rechargement ou, pour la vérification, le bouton de l'équipe en sortent.
- **Attendu :** jamais plus que la durée annoncée par le serveur.
- **Reproduire :** `page.clock.install()`, provoquer le 429, puis `page.clock.setSystemTime(maintenant - 3 600 000)`.
- **Piste :** borner le reste à la durée initiale, ou le doubler d'une mesure `performance.now()`. L'horloge avancée débloque trop tôt, sans gravité : le serveur répond de nouveau 429.

### [MINEUR] 1. Focus perdu
Au clic sur « Se connecter », le focus passe à `body` (le bouton se désactivait déjà pendant l'envoi ; il n'est plus rendu ensuite). Tab mène alors au bouton de l'équipe. De même, « Garder mon code » pendant un blocage vise un bouton désactivé (`ResendCode.tsx:25`). Déplacer le focus sur le message ou le champ.

### [MINEUR] 2. Message lu deux fois
`VerifyBlockNotice.tsx:34-37` : le paragraphe visible et le `role="alert"` portent le même texte ; en lecture continue il est rencontré deux fois.

### [MINEUR] 3. Étape du numéro après le bouton de l'équipe
Le message commence par « Saisissez le code de l'équipe » alors qu'aucun champ de code n'est affiché (`VerifyBlockNotice.tsx:28-30`). La consigne « touchez « J'ai déjà un code » » n'est pas incluse dans l'annonce (`:37`).

### [MINEUR] 4. `Retry-After` très grand non borné
`999999999999999999999` → « 16666666666666666000 minutes » ; 400 chiffres → « Infinity minutes » et blocage jusqu'au rechargement ; 86400 → « 1440 minutes ». Le serveur n'envoie pas ces valeurs. Borner (par exemple à la fenêtre connue) réglerait aussi une partie du MAJEUR 1.

### [MINEUR] 5. Comportements sans test (mutations survivantes)
Levée du blocage sur 403 ; levée à la connexion réussie (`authApi.ts`, `onSuccess`) ; `clearExpired` avant un nouvel essai ; durée de 60 s (la ramener à 1 s ne fait rien échouer).

### [MINEUR] 6. Second 429 après le code de l'équipe peu explicite
Si le quota global de l'IP est atteint, le code de l'équipe n'est pas lu et l'écran réaffiche « Trop d'essais… », sans dire que le code reste à essayer plus tard.

## 5. L'écart volontaire : bouton de l'équipe
**Acceptable**, une fois le BLOQUANT corrigé.
- Compréhensible : libellé conditionnel, champ vidé et focalisé, SMS toujours désactivé.
- Pas de boucle : aucune requête automatique, un champ vide n'envoie rien, chaque essai exige un appui puis 6 chiffres.
- Pas d'impasse : un 429 rétablit le blocage et le bouton ; « Changer de numéro » reste actif ; la fin du délai réactive tout.
- Quota de l'IP partagée (lu dans le code, `api/views.py:192` puis `services.py:251-262`, et mesuré par la QA BE-012-a ; non relancé ici) : toute tentative refusée coûte 1 des 20 unités / 15 min. Au moment du blocage, 7 sont consommées (6 échecs et 1 refus). Il faut 13 nouveaux essais volontaires pour épuiser l'IP, ce qui toucherait alors les autres abonnés derrière elle jusqu'à la fin de la fenêtre. Ce n'est pas plus qu'avant le correctif, où le bouton « Se connecter » restait actif.

## 6. Tâches de suivi proposées
- Corriger BLOQUANT 1 et, de préférence dans le même lot, MAJEUR 1.
- Backend : ne pas consommer le quota IP sur un refus du quota par numéro (MINEUR 3 de BE-012-a), ce qui supprimerait le coût de l'écart.
- MINEURS 1 à 6 à regrouper ; découper `CodeStep`.
- Hors tâche : mise à jour des dépendances signalées par `npm audit`.

## 7. Décisions qui reviennent à l'utilisateur
1. Accepter l'écart au critère « vérification désactivée pendant le délai » (recommandé).
2. Accepter que le blocage ne survive ni au rechargement ni à un autre onglet (recommandé : pas de numéro dans le stockage).

## 8. Non vérifié
Vrai lecteur d'écran, vrai backend, vrai code d'administration, appareil réel et clavier mobile réel, Firefox et Safari, Node 22, Lighthouse, Stryker, `docs/specs` (absent d'après la QA BE-012-a).

---

# Seconde revue

**Date :** 2026-12-24
**Commit examiné :** 005e13d (diff `eb5f083..005e13d`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

## A. Constats de la première revue
| Constat | État | Vérification rejouée |
|---------|------|----------------------|
| BLOQUANT 1, message en anglais | **levé** | SMS et direct ; clic, Entrée sur le bouton, Entrée dans le champ vide : « Le code compte 6 chiffres. » dans les 6 cas, aucune requête |
| MAJEUR 1, horloge reculée | **levé** | voir C |
| MINEUR 1, focus perdu | **levé** pour le blocage | après le clic sur « Se connecter » et après « Garder mon code » : focus sur le champ du code (effet de bord : MINEUR 1 ci-dessous) |
| MINEUR 2, message lu deux fois | **levé** | annonce vidée après 3 s, champ décrit par la seule consigne (effet de bord : MINEUR 2 ci-dessous) |
| MINEUR 3, étape du numéro | **levé** | plus de « Saisissez le code » ; la consigne « J'ai déjà un code » est annoncée |
| MINEUR 4, `Retry-After` démesuré | **levé** pour la vérification | 86400, 1e21, 400 chiffres : « 60 minutes » |
| MINEUR 5, comportements sans test | **levé** | les quatre comportements ont un test |
| MINEUR 6, second 429 | **levé** | « Votre code n'a pas été lu… », avec et sans `Retry-After` |

## B. TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Corrections des constats | 2507362 | 092abec | oui |
| Course dans « connexion réussie » | 532eeaf | 092abec | oui |

- 2507362 ne contient que des tests. Rejoué (code identique à eb5f083) : **14 échecs, 26 réussites** ; Playwright **1 échec, 6 réussites**, comme annoncé.
- Le parcours d'horloge y échoue d'abord sur le focus, avant d'atteindre l'horloge. En retirant cette seule assertion, il échoue encore : « Réessayez dans 65 minutes » au lieu de 5. La preuve sur l'horloge est donc établie.
- 532eeaf n'affaiblit rien : il attend le retour à `/` avant de cliquer « Profil » ; les assertions sont inchangées.

## C. Compte à rebours
| Scénario (Chromium) | Résultat |
|---------------------|----------|
| Reculée 1 h, puis 16 min | 15 min affichées, puis débloqué |
| Reculée puis veille ; veille puis reculée de 2 h | la veille compte, fin à l'échéance |
| Trois reculs de 10 min intercalés | 15, 10, 5 min, puis fin |
| Oscillation de ± 60 s | chaque avance est comptée : fin anticipée, jamais prolongée |
| Avancée 1 h, puis reculée | débloqué, ne se rebloque pas tout seul |
| Arrière-plan jusqu'à l'échéance | débloqué |
| Sans horloge simulée, seule `Date.now` décalée de -24 h, 0, +24 h, délai 6 s | fin après 6,3 s, 6,3 s, 1,3 s |

Aucun cas plus long que le délai imposé, aucun blocage sans fin. Une fin anticipée est sans gravité : le serveur répond de nouveau 429.

## D. Régressions recherchées
- **401, 403, 503, hors ligne :** messages, boutons actifs et code conservé. Le focus va à `body` après un clic, comme avant cette tâche (bouton désactivé pendant l'envoi).
- **429 de la demande de code :** toujours distinct. Sa durée n'est pas bornée (« 16666667 minutes » avec une valeur absurde) : préexistant et déclaré.
- **Focus :** jamais sur un champ désactivé ; aucun déplacement pendant le décompte ni à l'échéance.
- **`defaultValues` :** seul le formulaire du code est réinitialisé ; saisie et validation correctes.

## E. Résultats automatiques
| Vérification | Résultat |
|--------------|----------|
| `vitest run --coverage` puis 5 `npm test` | 6 passages sur 6 : **1097 passés** ; 99,06 % des lignes, `features/auth` 100 % ; aucun test instable vu |
| `lint`, `typecheck`, `api:check` | sans erreur ; `openapi/` et `package*.json` inchangés |
| `build` | OK ; `index` 110,62 Ko + `schemas` 40,33 Ko + CSS 3,32 Ko gzip |
| `CI=1 npx playwright test` | **155 passés** |
| axe et mise en page | 96 états (320, 360, 768, 1280 px ; polices 16, 24, 32 px ; deux thèmes ; bloqué, équipe, code non lu, numéro) : aucune violation axe, aucune cible sous 48 px. Seule anomalie : le titre à 320 px / 32 px, déjà relevé, hors zone modifiée |
| Mutations manuelles (19, code nouveau) | 16 tuées, 1 équivalente, 2 survivantes (MINEUR 3) |

## F. Problèmes
### [MINEUR] 1. Le focus est repris à la personne quand le 429 arrive
- **Où :** `frontend/src/features/auth/LoginPage.tsx:171`.
- **Observé :** pendant un envoi lent, si le focus est sur « Accueil » ou sur la case de confirmation du renvoi, il saute au champ du code à l'arrivée du 429. Sur mobile, ce focus pourrait ouvrir le clavier et masquer une partie du message (non vérifiable ici).
- **Attendu :** ne reprendre le focus que s'il est sur `body` ou sur le bouton désactivé.

### [MINEUR] 2. Après le bouton de l'équipe, le message n'est plus transmis au lecteur d'écran
- **Où :** `LoginPage.tsx:208` (champ sans `verify-wait`) et absence d'annonce dans cet état.
- **Observé :** le focus arrive sur « Code à 6 chiffres » avec la seule consigne ; « Saisissez le code de l'équipe. Envoi d'un SMS possible dans… » n'est ni annoncé ni rattaché à un élément atteignable au clavier (« Se connecter » l'est encore, une fois atteint).
- **Attendu :** rattacher `verify-wait` à la description du champ dans le seul état « code de l'équipe ».

### [MINEUR] 3. Deux mutations survivent
- `verifyBlocks.ts:49` : sans `monotonic = nextMonotonic`, le temps écoulé est recompté à chaque lecture et le blocage fond ; aucun test ne le voit (il faudrait plusieurs lectures successives avec une attente vérifiée entre elles).
- `VerifyBlockNotice.tsx:34` : « Votre code n'a pas été lu » pourrait apparaître à l'étape du numéro sans faire échouer de test.

## G. Suivi et décisions
- Regrouper les trois MINEUR ; borner aussi le délai du 429 de la demande ; simuler `/ref/communes/` dans le test « connexion réussie » (avertissement MSW dans la sortie).
- Les deux décisions de la première revue restent à confirmer par l'utilisateur (écart « bouton de l'équipe », blocage en mémoire seulement). La mesure du quota IP est inchangée.

## H. Non vérifié
Vrai lecteur d'écran (dont l'effet du focus simultané sur l'annonce), appareil et clavier mobile réels, veille réelle d'un appareil, vrai backend et vrai code d'administration, Firefox, Safari, Node 22, Lighthouse, Stryker.

`qa_scratch/` (mon seul fichier) a été supprimé ; son contenu est repris par le test « Entrée sur le champ vide reste en français ».
