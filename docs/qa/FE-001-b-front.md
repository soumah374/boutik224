# Rapport QA FE-001-b – front

**Date :** 2026-12-23
**Commit examiné :** 09c2d41 (branche `fix/FE-001-b-reserves-qa`, diff contre `feat/FE-005-fondations-style`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 5

À fusionner après FE-001-a et FE-005. Node 22 absent : tout a tourné sous Node 21.0.0, rien n'a été installé globalement.

## 1. Discipline TDD
| Comportement | Commit test | Commit fix | Ordre respecté |
|--------------|-------------|------------|----------------|
| Refresh jamais renvoyé, session remplacée | 7c501f2 | e1e6a69 | oui |
| Montants invalides, erreurs de champ | 7c501f2 | cef6f69 | oui |
| Détecteur de couleurs | 10da1de | bfbf70a | oui |
| e2e refresh coupé au rechargement | b6c8213 | après le code (déclaré) | n/a |

Preuve d'échec initiale présente et cohérente : oui. Au commit 10da1de : 48 tests en échec, 422 verts.

Mutations manuelles (Stryker non installé), 15 mutants, 12 tués. Survivants :
| Mutant | Commentaire |
|--------|-------------|
| `if (sameSession())` retiré avant le rejeu après refresh (`client.ts:215`) | garde sans test |
| `session += 1` retiré de `set` | connexion sans déconnexion préalable sans test |
| `clear` qui garde le marqueur | équivalent en pratique (la connexion suivante l'efface) |

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Contrat OpenAPI | `npm run api:check` | OK, aucun diff |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Tests + couverture | `npm run test:cov` | 32 fichiers, 470 verts ; 98,26 % lignes, 91,41 % branches |
| Bundle | `npm run build` | JS initial 95,50 Ko gzip (< 200 Ko) ; précache 523 Kio |
| Playwright | `npx playwright test` | 44 verts |
| Sécurité | `npm audit --audit-level=high` | échoue : 12 alertes (2 critiques, 2 hautes), déjà connues ; `--omit=dev` : 1 modérée |
| Lighthouse | non lancé | – |

## 3. Couverture des critères d'acceptation
| Critère | Test / contrôle | OK |
|---------|-----------------|----|
| Refresh parti jamais renvoyé : coupure, délai, corps tronqué, 5xx, rechargement, appels concurrents, **dans un seul onglet** | `client.test.ts`, `session-reload.spec.ts`, mutations | oui |
| Même règle avec plusieurs onglets | test exploratoire QA | **non** (voir MAJEUR 1, déclaré au §8 du handoff) |
| Session conservée hors ligne, sur 400 et 429 | `client.test.ts` ; backend relu : quota puis validation avant toute rotation (`accounts/api/views.py`, `RefreshView.post`) | oui |
| Pas de boucle ni d'écran figé | tests QA | oui, sauf 200 `{}` (MINEUR 1) |
| Écriture non rejouée sous une autre session | `client.test.ts` | oui |
| Contournements des couleurs cités par la QA refermés, sans faux positifs | `findColors.test.ts`, `styles.test.ts` | oui |
| Gardes `inflight` et `resetKey` | les deux mutants sont tués | oui |
| `formatGnf` invalide, `.field-error` | `money.test.ts`, `styles.test.ts` | oui |

Cohérence avec le backend (lecture seule) : `refresh_session` révoque l'appareil dès que le `jti` présenté n'est plus le courant. La règle du client est conforme au contrat (`/auth/refresh/`).

## 4. Problèmes

### [MAJEUR] 1. Deux onglets envoient le même refresh token
- **Où :** `frontend/src/api/tokens.ts:51-54` (jeton et marqueur lus une seule fois, à la création).
- **Observé :** deux instances sur le même stockage, déjà chargées avec `R0`. A rafraîchit puis B, ou les deux en même temps : envois `["R0","R0"]`. Côté serveur, le second est une réutilisation : appareil révoqué, les deux onglets déconnectés.
- **Attendu :** relire le stockage (jeton et marqueur) juste avant l'envoi, sous verrou inter-onglets (`navigator.locks`).
- **Portée :** antérieur au lot (M3 de FE-001), non aggravé, déclaré comme non traité. C'est pourquoi il n'est pas classé bloquant. Lu au pied de la lettre, le critère « un refresh parti n'est jamais renvoyé » n'est vrai que dans un seul onglet. La phrase du §8 (« un onglet ouvert pendant le refresh voit le marqueur ») ne couvre pas un onglet déjà ouvert.
- **Reproduire :** deux `createServices` sur le même `memoryStorage` contenant `boutik224.refresh=R0`, puis `api.GET('/api/v1/me/')` sur chacun.

### [MAJEUR] 2. « Vérifiez votre réseau et réessayez » puis « Réessayer » déconnecte
- **Où :** `frontend/src/api/client.ts:171-174` ; `frontend/src/features/shop/ShopPage.tsx:98`.
- **Observé :** rechargement de `/vitrine`, une seule coupure sur le refresh : « Pas de connexion. Vérifiez votre réseau et réessayez. » Le clic sur « Réessayer » ouvre la page de connexion avec « Votre session a expiré ». Un seul envoi.
- **Attendu :** l'interface ne doit pas inviter à une action qui ferme la session. Voir la recommandation ci-dessous.
- **Portée :** conséquence du choix décrit au §6 du handoff, à confirmer par l'utilisateur.

### [MAJEUR] 3. Toujours non vérifié sous Node 22
- **Où :** `frontend/package.json` (`engines`). Aucune CI frontend.

### [MINEUR] 1. Réponses 200 ou 204 sans corps exploitable
- **Où :** `client.ts:139-141`.
- **Observé :** 200 `{}` : `rotate` reçoit `refresh: undefined`, le marqueur et le stockage sont effacés, `hasSession()` reste vrai, chaque demande répond 401 jusqu'au rechargement (écran bloqué). 204 ou 200 vide : une requête anonyme part avant la fermeture. 200 HTML : `SyntaxError` au lieu d'une `ApiError` (message générique).
- **Attendu :** valider `access` et `refresh` avant la rotation.

### [MINEUR] 2. Échec d'écriture du nouveau refresh
- **Où :** `tokens.ts:68-69`.
- **Observé :** si `setItem` du refresh échoue (quota), le marqueur est quand même retiré et l'ancien jeton reste stocké : au rechargement, `R0` consommé repart (`["R0","R0"]`).
- **Attendu :** ne retirer le marqueur que si l'écriture a réussi.

### [MINEUR] 3. Contournements restants du test des couleurs
- **Où :** `frontend/src/test/findColors.ts:31-38`, `:43`, `:155`.
- **Observé :** non détectés : `RGB(1,2,3)`, `HSL(…)`, `OKLCH(…)`, `Rgba(…)` (les fonctions CSS sont insensibles à la casse), `ctx.fillStyle = 'red'`, `filter: 'drop-shadow(0 0 2px red)'` en TSX, `-webkit-text-fill-color: var(--accent)`. Faux positifs improbables : `grid-area: tan`, `animation: gold 1s`. Le code actuel ne contient aucune de ces formes.
- **Attendu :** drapeau `i` sur `NOTATION`.

### [MINEUR] 4. Deux cas de session sans test
- Voir les mutants survivants du §1.

### [MINEUR] 5. Un 401 tardif ferme la session avant que l'erreur soit lue
- **Où :** `client.ts:213-214`.
- **Observé :** deux requêtes avec un accès expiré, refresh coupé : le 401 de la seconde arrive après l'échec et ferme aussitôt la session. Aucun double envoi.

## Recommandation sur le refresh
Déconnecter après une simple coupure est acceptable à titre provisoire, pas durablement en 3G instable. L'accès expire toutes les 900 s : chaque expiration et chaque rechargement est une occasion de perdre la session, et la reconnexion coûte un SMS. Si la requête n'a pas atteint le serveur, la déconnexion est inutile ; si elle l'a atteint, un renvoi ne ferait rien perdre de plus à la personne, mais serait journalisé comme une réutilisation.

Solution recommandée : tâche backend. Pendant une fenêtre courte (30 à 60 s), le dernier refresh remplacé du même appareil redonne un couple valide au lieu de révoquer ; au-delà, révocation comme aujourd'hui. Le client pourra alors réessayer. Contrepartie : un jeton volé reste rejouable pendant la fenêtre. En attendant, garder le comportement actuel.

## Non vérifié
Node 22, vrai réseau 3G, vrai téléphone, Firefox, Safari, Lighthouse, Stryker, backend réel (lecture du code seulement).

## 5. Tâches de suivi proposées
1. (BE) Délai de grâce sur `/auth/refresh/`.
2. (FE) Plusieurs onglets : relecture du stockage et `navigator.locks`.
3. (FE) Valider la réponse du refresh et l'écriture avant de retirer le marqueur ; ajouter les deux tests manquants.
4. (FE) Détecteur de couleurs insensible à la casse.
5. (FE/Ops) Node 22 et CI frontend.

---

## Seconde revue (réserves corrigées sur `feat/FE-006-composants-style`)

**Date :** 2026-12-23
**Commit examiné :** e152a7a
**Avis : corrections acceptées, le verdict APPROUVÉ est maintenu.** Aucun BLOQUANT nouveau.

Tests 7625218 avant le correctif 345219e : 17 échecs rejoués. Au final : 661 tests et 60 parcours verts, sous Node 21.0.0.

| Réserve | État | Constat |
|---------|------|---------|
| MAJEUR 1, plusieurs onglets | ouvert | hors périmètre, déclaré |
| MAJEUR 2, « Réessayer » déconnecte | levé sur les écrans existants | message de reconnexion et bouton « Se reconnecter » ; jeton envoyé une seule fois |
| MAJEUR 3, Node 22 | ouvert | |
| MINEUR 1, 200 ou 204 inexploitable | levé | |
| MINEUR 2, écriture refusée | levé | deux protections redondantes ; retirer les deux fait échouer un test |
| MINEUR 3, couleurs | levé en partie | `drop-shadow(… red)` en TSX et `-webkit-text-fill-color` restent, déclaré |
| MINEUR 4, gardes sans test | levé | mutants tués |
| MINEUR 5, 401 tardif | levé | |

Sessions valides : contrôle QA du refresh en 400 et 429 (jeton conservé, réutilisable) et hors ligne (rien n'est envoyé). En 403, 404, 408, 413, 500 et 502, la reconnexion est demandée, comme avant ce lot.

### Restes (MINEUR)
1. `frontend/src/features/media/useImageUpload.ts:248-251` : retirer `!error.reconnect` ne fait échouer aucun test. Sans cette condition, le suivi du traitement continuerait et fermerait la session avant que le message soit lu.
2. `frontend/src/api/client.ts:245` : les conditions `lost !== lostBefore` et `lost.refresh === tokens.getRefresh()` sont sans test.
3. `client.ts:200-206` : session déjà perdue puis hors ligne : « Vérifiez votre réseau et réessayez », et la reprise une fois en ligne mène à la connexion.
4. Formulaires et actions (profil, consentements, appareil, photo, vitrine) : le message demande de se reconnecter sans bouton ; renvoyer le formulaire mène à la connexion et la saisie est perdue.
5. `DataTable.tsx:81` et `LoyaltyCard.tsx:41` affichent toujours « Réessayer » : utiliser `RetryButton` quand ils seront branchés sur l'API.
