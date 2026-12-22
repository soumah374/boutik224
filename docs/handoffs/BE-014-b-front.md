# Handoff BE-014-b-front – « J'ai déjà un code » sur l'écran de connexion

**Agent :** frontend-react
**Branche :** feat/BE-014-b-front-code-deja-recu (depuis origin/feat/FE-002-profil-consentements-appareils, 26d2bd3 ; rien de poussé)
**Statut :** PRÊT POUR QA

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

## 4. Résultat final (VERT, Node 22.24.0)
```
npm run test:cov   10 fichiers, 97 tests verts ; total 97,85 % ; LoginPage.tsx 100 %, authApi.ts 100 % (branches 92,85 %)
npm run lint       OK
npm run typecheck  OK
npm run build      OK ; gzip : index 90,99 Ko, authApi 41,63 Ko, LoginPage 1,23 Ko
npx playwright test (CI=1)  4 passed
npm run api:check  aucun écart
```
Sous forte charge de la machine (charge moyenne > 300), deux exécutions de `npm test` sur quatre
faites à ce moment ont eu chacune un échec différent (délai de 1 s de Testing Library) :
`Consentements > propose le consentement…` et `J’ai déjà un code > s’utilise au clavier`.

## 5. Contrat d'API
Aucun changement. `POST /api/v1/auth/verify/` est utilisé tel quel.

## 6. Écrans et parcours
**Étape numéro** : « Recevoir le code » (principal), puis « J'ai déjà un code » (secondaire). Après un échec
d'envoi (503, 429, réseau, 5xx ; pas un 400), une phrase invite à utiliser le code donné par l'équipe.

**Étape code** :
| | Après « Recevoir le code » | Après « J'ai déjà un code » |
|---|---|---|
| Texte | Un code à 6 chiffres a été envoyé au … | Saisissez le code reçu pour le … |
| Libellé | Code reçu par SMS | Code à 6 chiffres |
| Bouton | Renvoyer le code | Recevoir un nouveau code par SMS |

Sur les deux parcours : avertissement « Demander un nouveau code annule le code que vous avez déjà reçu… »
(une personne peut aussi recevoir le code de l'équipe après un 202) et confirmation « Un nouveau code a été envoyé. ».

Autres changements de comportement :
- demande et vérification du code en `networkMode: 'always'` : hors ligne, l'erreur s'affiche tout de suite et
  aucune demande en attente ne part au retour du réseau (elle annulerait le code de l'équipe) ;
- focus sur le champ du code à l'arrivée, sur le numéro après « Changer de numéro » ;
- un 400 `validation_error` de la vérification affiche le message du serveur sur le numéro ;
- demander un nouveau code efface l'erreur de vérification précédente.

## 7. Demandes au backend
Aucune.

## 8. Points d'attention / dette connue
1. Une demande `/auth/otp/` **déjà partie** (réseau lent) quand la personne touche « J'ai déjà un code » ne peut
   pas être rappelée : elle peut remplacer un code émis avant qu'elle atteigne le serveur.
2. Un rechargement de la page ramène à l'étape du numéro (état en mémoire) ; il faut toucher de nouveau
   « J'ai déjà un code », pas « Recevoir le code ».
3. Conflits de fusion (simulés avec `git merge-tree`) : FE-002 avec FE-003 (`ProfilePage.tsx`, `fr.json`,
   `styles.css`) et FE-002 avec FE-004 (`styles.css`). Cette tâche n'en ajoute pas : FE-003 et FE-004 ne
   modifient ni `LoginPage.tsx` ni `authApi.ts`. FE-003 et FE-004 entre eux : `AppRoutes.tsx`, `styles.css`.
4. `fix/FE-001-a-integration-correctifs` (fusion en cours dans un autre worktree) n'a pas été examinée.
5. Non vérifié : backend réel, lecteur d'écran réel, navigateurs autres que Chromium (profil Pixel 5).

## 9. Commits
- 9289a26 test(connexion): accès « J'ai déjà un code » à l'étape du numéro (rouge)
- ccb3018 feat(connexion): « J'ai déjà un code » sans nouvelle demande de SMS
- docs(front): handoff BE-014-b-front (ce commit)
