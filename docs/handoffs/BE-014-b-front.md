# Handoff BE-014-b-front – « J'ai déjà un code » sur l'écran de connexion

**Agent :** frontend-react
**Branche :** feat/BE-014-b-front-code-deja-recu (depuis origin/feat/FE-002-profil-consentements-appareils, 26d2bd3 ; rien de poussé)
**Statut :** PRÊT POUR QA (seconde revue, après le rejet `docs/qa/BE-014-b-front.md`)

## 1. Critères d'acceptation
- [x] Action « J'ai déjà un code » à l'étape du numéro, disponible en permanence, sans appel à `/auth/otp/`.
- [x] Numéro obligatoire avant la saisie (même contrôle local qu'avant : non vide). Le format reste contrôlé par le serveur.
- [x] Utilisable après 503, 429 et erreur réseau, sans ressaisir le numéro.
- [x] Aucune mention d'un SMS envoyé sur ce parcours ; avertissement qu'un nouveau code annule le précédent.
- [x] Vérification, redirection et messages d'erreur inchangés ; rien sur l'existence d'un compte.
- [x] Numéro et code en mémoire seulement (ni URL, ni logs, ni stockage).
- [x] Focus au changement d'étape, erreurs en `role="alert"` reliées au champ, utilisation au clavier, axe.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Action présente, numéro exigé, focus et annonce | composant | src/features/auth/LoginDirectCode.test.tsx |
| 2 | Accès direct sans appel OTP, clavier | composant | idem |
| 3 | 503, 429, erreur réseau puis connexion | composant | idem |
| 4 | Hors ligne : erreur immédiate, aucune demande différée | composant | idem |
| 5 | Nouveau code : avertissement, succès et échec annoncés | composant | idem |
| 6 | Vérification : 401, 400 sur le numéro ; changer de numéro ; stockage | composant | idem |
| 7 | 503 puis « J'ai déjà un code » puis connexion ; accès direct avec zéro appel OTP | e2e | e2e/login-code.spec.ts |

## 3. Preuve de l'échec initial (ROUGE, commit 9289a26)
```
npm test : Test Files 1 failed | 9 passed (10) ; Tests 15 failed | 82 passed (97)
  TestingLibraryElementError: Unable to find role="button" and name "J’ai déjà un code"
playwright test login-code : 2 failed
  locator.click: Test timeout of 30000ms exceeded — waiting for getByRole('button', { name: 'J’ai déjà un code' })
```

## 4. Résultat final (VERT, Node 22.24.0, après correction)
```
npm run test:cov   12 fichiers, 123 tests verts ; total 98,13 % ; LoginPage, ResendCode, LateRequests 100 % des lignes
npm run lint       OK
npm run typecheck  OK
npm run build      OK ; gzip : index 91,24 Ko, authApi 41,64 Ko, LoginPage 2,11 Ko
npx playwright test (CI=1)  36 verts
npm run api:check  aucun écart
```

## 4 bis. Corrections après la revue QA
Rouge (commit a5971f5) : `npm test` 20 échecs et 103 verts ; `login-code-taps` 24 échecs sur 24.
Les tests du commit 02b006e passent sur l'ancien code : ils visent les cinq mutations de la QA,
rejouées après correction (toutes détectées, ainsi que « envoi sans case cochée » et « aucune confirmation »).

| Constat | Traitement |
|---|---|
| Bloquant : double toucher | Ouvrir, cocher puis envoyer ; « Changer de numéro » remonté en haut. 32 cas Playwright |
| Majeur 1 : réponse tardive | Demande suivie après le départ : en cours, acceptée, refusée (400, 429), issue inconnue (le reste) |
| Majeur 2 : 503 de vérification | `verifyMessageFor` dans `errors.ts` |
| Majeur 3 : mutations | `LoginProtections.test.tsx` |
| Mineur 1 : Entrée | Reste l'envoi du formulaire ; mention permanente liée au champ et au bouton |
| Mineur 2 : format | Refus local : caractères refusés par le backend, ou moins de 9 chiffres |
| Mineur 3 : erreur de numéro | Affichée sous le numéro, liée à « Changer de numéro » |
| Mineur 4 : phrase d'aide | Région `aria-live="polite"` |
| Mineur 5 : « demandez-en un nouveau » | « Vérifiez les 6 chiffres et saisissez-les à nouveau » |
| Mineur 6 : assertion sans effet | Compteur sur le gestionnaire actif |
| Mineur 7 : changement pendant la vérification | Bouton désactivé pendant l'appel |

Tests antérieurs modifiés : `LoginPage.test.tsx` saisit `111 11 11 11` au lieu de `12` (désormais refusé
localement) ; `errors.test.ts` suit le nouveau texte d'`invalid_otp`.

## 5. Contrat d'API
Aucun changement. `POST /api/v1/auth/verify/` est utilisé tel quel.

## 6. Écrans et parcours
**Étape numéro** : mention « Demander un SMS annule un code déjà reçu. », « Recevoir le code », phrase d'aide
après un échec d'envoi, « J'ai déjà un code ».

**Étape code** : texte, « Changer de numéro », champ, « Se connecter », avertissement, renvoi.

| | Après « Recevoir le code » | Après « J'ai déjà un code » |
|---|---|---|
| Texte | Un code à 6 chiffres a été envoyé au … | Saisissez le code reçu pour le … |
| Libellé | Code reçu par SMS | Code à 6 chiffres |
| Renvoi | Renvoyer le code (direct) | Recevoir un nouveau code par SMS, puis case à cocher et « Envoyer le nouveau code » |

Demande et vérification en `networkMode: 'always'` : hors ligne, erreur immédiate et aucun envoi différé.

## 7. Demandes au backend
Aucune.

## 8. Points d'attention / dette connue
1. Une demande `/auth/otp/` déjà partie ne peut pas être rappelée. Elle est signalée, sans garantie sur ce
   que le serveur a fait en cas d'échec ou de délai dépassé.
2. Un rechargement de la page ramène à l'étape du numéro et perd cet avertissement.
3. Un renvoi confirmé encore en cours n'est plus suivi après « Changer de numéro ».
4. Sur le parcours SMS, « Renvoyer le code » reste sans confirmation (avertissement seulement), et un double
   toucher sur « Recevoir le code » avec réponse très rapide n'a pas été testé.
5. `npm audit` (chiffres de la revue QA, non relancé) : 12 vulnérabilités dans l'outillage de développement
   (8 modérées, 2 hautes, 2 critiques : vitest, tinypool, jsdom, parse5), 1 modérée avec `--omit=dev`.
   Dépendances inchangées : tâche de suivi à créer.
6. Conflits de fusion (simulés avant correction) : FE-002 avec FE-003 (`ProfilePage.tsx`, `fr.json`,
   `styles.css`) et avec FE-004 (`styles.css`). FE-003 modifie aussi `errors.ts`.
7. `fix/FE-001-a-integration-correctifs` (fusion en cours dans un autre worktree) n'a pas été examinée.
8. Non vérifié : backend réel, lecteur d'écran réel, téléphone physique, navigateurs autres que Chromium.

## 9. Commits
- 9289a26 test(connexion): accès « J'ai déjà un code » à l'étape du numéro (rouge)
- ccb3018 feat(connexion): « J'ai déjà un code » sans nouvelle demande de SMS
- e423274 docs(front): handoff BE-014-b-front
- be216a8 docs(qa): revue frontend BE-014-b, rejetée (agent QA)
- 02b006e test(connexion): couvre les protections restées sans test
- a5971f5 test(connexion): renvoi confirmé, réponse tardive, 503 de vérification et saisie (rouge)
- 4e03a5f fix(connexion): renvoi confirmé, réponse tardive signalée, messages de vérification
- 09588e0 test(connexion): touchers répétés à l'arrivée et pendant une demande en cours
- docs(front): handoff après correction (ce commit)
