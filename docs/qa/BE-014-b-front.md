# Rapport QA BE-014-b – front

**Date :** 2026-12-22 (seconde revue)
**Commit examiné :** 5ae3c19 (`feat/BE-014-b-front-code-deja-recu`), base 26d2bd3
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 6

La première revue (commit e423274, rejetée) est conservée telle quelle en fin de document.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Protections relevées par les mutations | 02b006e | aucun | sans objet : tests de caractérisation |
| Renvoi confirmé, réponse tardive, 503, saisie | a5971f5 | 4e03a5f | oui |
| Touchers répétés à l'arrivée et pendant une demande | 09588e0 | aucun | sans objet : tests de non-régression |

Preuve d'échec initiale présente et cohérente : oui, rejouée sur des copies des commits.

- a5971f5 : 20 échecs et 103 réussites (Vitest) ; 24 échecs sur 24 (`login-code-taps`).
- 02b006e : 103/103 sur l'ancien code, comme annoncé.
- 09588e0 : ajouté après la correction, sans code de production associé. Ses 8 cas « 3 touchers » passent aussi sur la production d'avant correction : ils protègent contre une régression mais ne prouvaient pas le défaut. Pas d'infraction au TDD.

**Tests modifiés.** Aucun assouplissement qui masque un défaut.

- `LoginPage.test.tsx` (`12` devient `111 11 11 11`) et `errors.test.ts` (nouveau texte) : adaptations légitimes ; le texte lui-même pose problème (MAJEUR 1).
- `LoginDirectCode.test.tsx` : description exacte devenue motif (mention ajoutée), confirmation avant renvoi, test hors ligne réécrit avec un compteur actif (la mutation correspondante est détectée). Légitime, mais absent de la liste du handoff.
- `LoginResend.test.tsx`, écrit en rouge puis changé dans 4e03a5f : `role="status"` devient `aria-live="polite"`. Équivalent pour le code livré, où la région est toujours montée ; le test ne vérifie pas ce dernier point.

## 2. Résultats automatiques
Node 22.24.0, API simulée.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 12 fichiers, 123/123 ; lignes 98,13 %, branches 93,66 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité (audits) | `npm audit` | Non relancé, dépendances inchangées (voir première revue) |
| Contrat OpenAPI | `npm run api:check` | Aucun écart |
| Bundle (front) | `npm run build` | gzip : index 91,24 Ko, authApi 41,64 Ko, LoginPage 2,11 Ko |
| Playwright (front) | `CI=1 npx playwright test --workers=3` | 36/36 |

**Mutations** (`src/features/auth` et `src/api`, sur une copie de 5ae3c19). Les cinq survivantes de la première revue sont toutes détectées, de même que : demande sans `networkMode`, aucune confirmation, envoi sans case cochée, 429 et 503 tardifs mal classés, réinitialisation pendant l'envoi, « Changer de numéro » actif pendant la vérification, ancien message de 503, pas de focus après envoi. Cinq nouvelles survivent (MINEUR 1).

## 3. Statut des constats de la première revue
| Constat | Statut | Vérification |
|---------|--------|--------------|
| BLOQUANT 1, double toucher | levé | 200 cas Chromium (320x640, 360x640, 393x727, 412x800 ; arrivée, 503, 429, réseau, demande en cours ; 2, 3, 6 et 10 touchers ; 0, 100, 250 ms) : aucun appel en trop |
| MAJEUR 1, réponse tardive | corrigé | 202, 400, 429, 503, réseau, délai dépassé, avec et sans changement de numéro : message présent et exact |
| MAJEUR 2, 503 de vérification | corrigé | test dédié, mutation détectée |
| MAJEUR 3, comportements sans test | corrigé | les cinq mutations sont détectées |
| MINEUR 1, touche Entrée | traité | mention permanente liée au champ et au bouton ; Entrée envoie toujours, comme attendu d'un formulaire |
| MINEUR 2, format du numéro | corrigé | reste un écart marginal (MINEUR 5) |
| MINEUR 3, erreur sur le champ du code | corrigé | message rattaché au numéro et à « Changer de numéro » |
| MINEUR 4, aide non annoncée | corrigé | région `aria-live` toujours montée |
| MINEUR 5, « demandez-en un nouveau » | mal corrigé | voir MAJEUR 1 |
| MINEUR 6, assertion sans effet | corrigé | |
| MINEUR 7, changement pendant la vérification | corrigé | bouton désactivé, mutation détectée |

**Messages au regard du backend** (lu à 7c94fa8, `feat/BE-014-b-otp-admin`, `services.py` et `otp.py`). L'affirmation du développeur est exacte. Les 400 et les 429 (quota IP ou numéro) sont levés avant `otp.store_code` : « n'a pas remplacé votre code » est vrai. Un 503 peut suivre `store_code` (envoi SMS en échec) : le code précédent est alors perdu. Un 503 pour fournisseur non configuré ne l'annule pas ; « a pu quand même annuler » reste exact.

**Confirmation au clavier.** Parcours complet vérifié : ouverture, focus sur le panneau, case (Espace), « Envoyer le nouveau code », retour du focus sur le champ. Entrée sur la case n'envoie aucun SMS (elle valide le formulaire : « Le code compte 6 chiffres. »). Le panneau est compréhensible à l'écran. À 320x640 après un 503, des touchers répétés cochent et décochent la case, sans jamais atteindre le bouton d'envoi.

**Double toucher sur « Recevoir le code »** (202 en 0, 50 ou 150 ms ; écarts 80, 150, 300 ms ; 2 et 3 touchers ; quatre tailles) : un seul appel dans les 72 cas, sans retour au numéro. Sur 26d2bd3, un seul appel aussi, avec une erreur de saisie affichée dans 17 cas à 412x800. Pas de défaut.

## 4. Problèmes

### [MAJEUR] 1. « Saisissez-les à nouveau » enferme la personne quand le code n'est plus valable
- **Où :** `frontend/src/api/errors.ts:83` (modifié par 4e03a5f)
- **Observé :** pour tout `invalid_otp`, l'écran dit « Code incorrect ou expiré. Vérifiez les 6 chiffres et saisissez-les à nouveau. ». Le serveur supprime le code au troisième échec et après 5 minutes : la ressaisie ne peut alors jamais aboutir. Le message est identique après trois essais. Cela touche aussi le parcours SMS, qui invitait auparavant à demander un nouveau code.
- **Attendu :** inviter à vérifier, puis, si le refus persiste, à obtenir un autre code (auprès de l'équipe ou par SMS, en rappelant que celui-ci annule le précédent).
- **Reproduire :** MSW répond 401 `invalid_otp` à `/auth/verify/`, trois saisies de `000000`.

### [MINEUR] 1. Cinq garde-fous sans test
- **Où :** `ResendCode.tsx:31` (case remise à zéro) et `:56` (envoi désactivé pendant un appel) ; `LateRequests.tsx:17` (400 tardif) ; `LoginPage.tsx:224` (effacement des avertissements, ni son absence ni son excès ne sont détectés)
- **Observé :** les mutations correspondantes survivent. La remise à zéro de la case compte : sans elle, rouvrir le panneau permettrait d'envoyer en un toucher.

### [MINEUR] 2. Avertissement tardif périmé
- **Où :** `frontend/src/features/auth/LoginPage.tsx:224`
- **Observé :** l'effacement compare la saisie brute. Après un 503 tardif pour `622 12 34 56`, un envoi accepté pour `622123456` laisse « La demande … n'a pas abouti » à côté de « Un code à 6 chiffres a été envoyé ».
- **Attendu :** comparer les chiffres normalisés.

### [MINEUR] 3. Messages tardifs « en cours » et « refusée » possiblement muets
- **Où :** `frontend/src/features/auth/LateRequests.tsx:23-29`
- **Observé :** la région `status` est créée en même temps que son contenu ; plusieurs lecteurs d'écran ne l'annoncent pas. Non vérifié sur un lecteur réel.
- **Attendu :** région montée en permanence.

### [MINEUR] 4. Parcours SMS : « Renvoyer le code » en un seul toucher
- **Où :** `frontend/src/features/auth/ResendCode.tsx:80` (bouton antérieur)
- **Observé :** après un 202 sans SMS reçu, l'équipe peut donner un code ; un toucher l'annule. L'avertissement ajouté le dit, et le critère est rempli. Décision produit.

### [MINEUR] 5. Quelques saisies acceptées par le serveur sont refusées
- **Où :** `frontend/src/features/auth/LoginPage.tsx:14`
- **Observé :** sur 14 050 saisies acceptées par `normalize_phone`, 1 428 sont refusées, toutes à cause de chiffres non ASCII (arabes-indiens, pleine chasse) ou des séparateurs U+001C et U+0085. Toutes les formes ASCII usuelles passent.
- **Attendu :** normaliser (`NFKC`) et accepter `\p{Nd}`.
- **Reproduire :** saisir `６２２１２３４５６`.

### [MINEUR] 6. Handoff en partie périmé
- **Où :** `docs/handoffs/BE-014-b-front.md`, §1
- **Observé :** « même contrôle local qu'avant : non vide » et « messages d'erreur inchangés » ne sont plus vrais.

## 5. Tâches de suivi proposées
- Corriger le MAJEUR 1 avant la mise en service du code donné par l'équipe.
- Voir aussi les tâches de la première revue (audit, délai des tests).
- Non vérifié : backend réel et parcours intégré avec la branche admin, lecteur d'écran réel, téléphone physique et clavier virtuel, navigateurs autres que Chromium, Lighthouse, stabilité de la suite (une seule exécution complète sur 5ae3c19).

---

## Première revue (e423274) : REJETÉ, 1 bloquant, 3 majeurs, 7 mineurs

**Date :** 2026-12-22
**Commit examiné :** e423274 (`feat/BE-014-b-front-code-deja-recu`), base 26d2bd3
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 3 · MINEUR : 7

### 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Accès « J'ai déjà un code » et parcours associés | 9289a26 | ccb3018 | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée avec les sources de 26d2bd3 : 15 échecs, 82 réussites sur 97, comme dans le handoff. Les tests n'ont pas été modifiés par le commit `feat`. L'échec Playwright initial n'a pas été rejoué. Deux comportements ajoutés n'ont aucun test (voir MAJEUR 3).

### 2. Résultats automatiques
Node 22.24.0, API simulée.

| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `npm run test:cov` | 10 fichiers, 97/97 ; lignes 97,85 %, branches 93,22 % ; `LoginPage.tsx` 100 % |
| Lint / format | `npm run lint` | OK |
| Typage | `npm run typecheck` | OK |
| Sécurité (audits) | `npm audit --audit-level=high` | Échec : 12 vulnérabilités (8 modérées, 2 hautes, 2 critiques) dans l'outillage de développement (vitest, tinypool, jsdom, parse5). `--omit=dev` : 1 modérée. `package.json` et le verrou sont inchangés : dette antérieure |
| Migrations | – | Sans objet |
| Contrat OpenAPI | `npm run api:check` | Aucun écart ; `openapi/` et `backend/` non modifiés. Schemathesis non lancé (pas d'API) |
| Bundle / Lighthouse (front) | `npm run build` | gzip : index 90,99 Ko, authApi 41,63 Ko, LoginPage 1,23 Ko (< 200 Ko). Lighthouse non lancé |
| Playwright (front) | `CI=1 npx playwright test --workers=2` | 4/4 |

**Stabilité.** 12 exécutions consécutives de `npx vitest run` : 12 fois 97/97. 10 exécutions des tests de `features/auth` : 10 fois 28/28. La charge moyenne sur 1 min était d'environ 50 pendant la mesure, loin des 300 signalés : l'échec du développeur n'a pas été reproduit. En abaissant `asyncUtilTimeout` (3 exécutions par valeur) : aucun échec à 300 ms ; à 150 ms, seuls des tests antérieurs échouent (Profil, Consentements, Appareils, Suppression du compte) ; à 60 ms, des anciens et des nouveaux échouent. La sensibilité au délai existait donc avant cette tâche et les nouveaux tests ne sont pas plus fragiles. Cela reste une indication, pas la preuve de la cause des deux échecs observés.

**Mutations manuelles** (`npx vitest run src/features/auth`, sources restaurées après chacune) :

| Mutation | Résultat |
|----------|----------|
| Demande sans `networkMode` | détectée |
| L'accès direct appelle aussi `/auth/otp/` | détectée |
| L'accès direct annonce un SMS | détectée |
| Le parcours SMS affiche les textes de l'accès direct | détectée |
| Avertissement non relié au bouton | détectée |
| Phrase « équipe Boutik224 » jamais affichée | détectée |
| Pas de focus au retour sur le numéro | détectée |
| 400 de la vérification en message générique | détectée |
| Pas de confirmation de renvoi | détectée |
| **Vérification sans `networkMode`** | **survit** |
| **Renvoi sans `verify.reset()`** | **survit** |
| **Phrase « équipe » affichée aussi sur un 400** | **survit** |
| **Renvoi non désactivé pendant l'envoi** | **survit** |
| **Vérification non désactivée pendant l'envoi** | **survit** |

**Ajouts au-delà de la demande.** `networkMode: 'always'` est justifié sur les deux mutations : aucun réessai automatique (mutations sans `retry`, client API limité aux GET) et, hors ligne, une seule tentative de vérification sans envoi différé au retour du réseau. Il n'est testé que sur la demande. Le message serveur sur 400 est justifié (le numéro est contrôlé pour la première fois à la vérification) et testé. La confirmation de renvoi est testée. L'avertissement sur le parcours SMS est justifié (code de l'équipe possible après un 202) mais, à la lecture des tests, vérifié seulement sur l'accès direct.

**Non-régression SMS.** `LoginPage.test.tsx` est inchangé et vert, comme le parcours `login.spec.ts`.

### 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Action permanente à l'étape du numéro | « propose l'action dès l'arrivée » | oui |
| Visible après 503, 429, réseau, sans ressaisie | « reste proposée après … » ; e2e 503 | oui |
| Numéro obligatoire et validé | « exige le numéro » ; « montre le message du serveur (400) » | oui, format contrôlé tard (MINEUR 2) |
| L'accès direct n'appelle jamais `/auth/otp/` | « mène à la saisie du code … » ; e2e direct | **non** (BLOQUANT 1) |
| Aucun texte annonçant un SMS ; renvoi annoncé comme remplaçant | « mène à la saisie … » ; « prévient que … » | oui, sauf MAJEUR 1 et 2 |
| Même parcours après vérification (connexion et inscription) | « reste proposée … puis connecte » (`is_new_user: true`) ; e2e (`false`) | oui |
| Erreurs de vérification sans révéler l'existence d'un compte | « même message … » ; « 400 » | partiel (MAJEUR 2) ; rien ne révèle un compte |
| Ni numéro ni code dans l'URL, les logs, un stockage | « ne garde ni … » ; e2e 503 | oui |
| Focus, clavier, annonces, français simple, réseau lent | axe, focus, clavier | partiel (MAJEUR 1, MINEUR 4) |
| Contrat OpenAPI inchangé | `api:check` | oui |

### 4. Problèmes

#### [BLOQUANT] 1. Un double toucher sur « J'ai déjà un code » demande un SMS et annule le code de l'équipe
- **Où :** `frontend/src/features/auth/LoginPage.tsx:66-69` (phrase puis bouton) et `:121-131` (bouton de renvoi)
- **Observé :** après un échec d'envoi, la phrase d'aide pousse « J'ai déjà un code » vers le bas, à l'endroit où l'étape suivante place « Recevoir un nouveau code par SMS ». Le second toucher d'un double toucher tombe sur le renvoi et appelle `/auth/otp/`, puis l'écran affiche « Un nouveau code a été envoyé. ». Reproduit à 320x640, 360x640, 393x727 et 412x800, avec des écarts de 0, 100 et 250 ms (12 cas sur 12). Mesure à 360x640 : bouton d'accès à y 390-447, bouton de renvoi à y 372-429. Sans phrase d'aide, pas de recouvrement au centre du bouton.
- **Attendu :** l'accès direct n'appelle jamais `/auth/otp/`. C'est le scénario principal (SMS en panne, téléphone lent) ; quand un fournisseur est configuré mais en échec, le serveur remplace le code de l'admin avant de tenter l'envoi, et le code est perdu.
- **Reproduire :** `npm run build && npm run preview -- --port 4173 --strictPort`, puis en Playwright (profil Pixel 5, viewport 360x640, `/auth/otp/` simulé : 503 au premier appel, 202 ensuite) :
  ```js
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).tap();
  await page.getByRole('alert').waitFor();
  const b = await page.getByRole('button', { name: 'J’ai déjà un code' }).boundingBox();
  await page.touchscreen.tap(b.x + b.width / 2, b.y + b.height / 2);
  await page.touchscreen.tap(b.x + b.width / 2, b.y + b.height / 2);
  // attendu : 1 appel à /auth/otp/ ; observé : 2
  ```
- **Piste :** demander une confirmation avant le renvoi, ou ne pas placer le renvoi sous le doigt et l'ignorer un court instant après le changement d'étape ; ajouter le test Playwright du double toucher après un 503.

#### [MAJEUR] 1. Réponse tardive de `/auth/otp/` après le passage en accès direct : aucun signal
- **Où :** `frontend/src/features/auth/LoginPage.tsx:44` et `:67`
- **Observé :** « J'ai déjà un code » reste actif pendant « Envoi en cours… ». Si la personne le touche puis que le 202 arrive, l'écran ne change pas et ne dit rien : un SMS vient pourtant de partir et le code reçu auparavant est annulé. La saisie de ce code donnera « Code incorrect ou expiré ». Même silence pour un 503 tardif. Le handoff (§8.1) ne signale que la course côté serveur ; aucun test ne couvre ce cas.
- **Attendu :** la personne est informée qu'une demande était en cours et qu'elle a pu remplacer son code.
- **Reproduire :** MSW retarde `/auth/otp/`, toucher « Recevoir le code », puis « J'ai déjà un code », puis libérer la réponse 202 : le contenu de `<main>` ne mentionne aucun envoi.

#### [MAJEUR] 2. Un 503 de la vérification parle d'un échec d'envoi
- **Où :** `frontend/src/api/errors.ts:86` (antérieur), atteint par `frontend/src/features/auth/LoginPage.tsx:90`
- **Observé :** `/auth/verify/` documente un 503 `otp_unavailable` « Vérification impossible ». L'écran affiche « L'envoi du code est momentanément impossible. Réessayez dans un instant. », y compris sur l'accès direct où rien n'a été envoyé.
- **Attendu :** un message de vérification impossible, qui invite à réessayer avec le même code. Le texte actuel peut pousser à demander un nouveau code.
- **Reproduire :** MSW répond 503 `otp_unavailable` sur `/auth/verify/`, accès direct, saisir 6 chiffres.

#### [MAJEUR] 3. Comportements ajoutés sans test
- **Où :** `frontend/src/features/auth/authApi.ts:23` ; `frontend/src/features/auth/LoginPage.tsx:33-34`, `:117`, `:124`, `:126`
- **Observé :** les cinq mutations du tableau ci-dessus survivent. `networkMode` sur la vérification et `verify.reset()` au renvoi sont annoncés au handoff sans test ; les deux protections contre le double envoi à l'étape du code (antérieures) ne sont pas testées non plus. Classé majeur et non bloquant : les critères d'acceptation ont bien été écrits en test d'abord.
- **Attendu :** un test qui échoue pour chacun, et un test de l'avertissement sur le parcours SMS.
- **Reproduire :** retirer par exemple `authApi.ts:23`, puis `npx vitest run src/features/auth` : 28/28.

#### [MINEUR] 1. La touche Entrée du champ numéro demande un SMS
- **Où :** `frontend/src/features/auth/LoginPage.tsx:41-46`
- **Observé :** Entrée (ou « OK » du clavier mobile) déclenche « Recevoir le code ». Avant tout échec, rien à l'étape du numéro ne prévient que cela annule le code de l'équipe.
- **Attendu :** une courte mention permanente près du bouton « J'ai déjà un code ».

#### [MINEUR] 2. Format du numéro contrôlé seulement à la vérification
- **Où :** `frontend/src/features/auth/LoginPage.tsx:29`
- **Observé :** « abc » mène à « Saisissez le code reçu pour le abc. » ; le refus n'arrive qu'après la saisie du code.
- **Attendu :** refus dès l'étape du numéro d'une saisie manifestement invalide.

#### [MINEUR] 3. L'erreur de numéro (400) est portée par le champ du code
- **Où :** `frontend/src/features/auth/LoginPage.tsx:90` et `:108-115`
- **Observé :** le champ du code est marqué `aria-invalid` avec le message « Numéro de téléphone invalide ».
- **Attendu :** message rattaché au numéro, avec un accès au changement de numéro.

#### [MINEUR] 4. La phrase d'aide n'est pas annoncée
- **Où :** `frontend/src/features/auth/LoginPage.tsx:66`
- **Observé :** seule l'erreur est en `role="alert"` ; un lecteur d'écran n'annonce pas l'invitation à utiliser le code de l'équipe.
- **Attendu :** région `status` ou liaison `aria-describedby` au bouton.

#### [MINEUR] 5. « Demandez-en un nouveau » sur l'accès direct
- **Où :** `frontend/src/api/errors.ts:83` (antérieur)
- **Observé :** après une simple faute de frappe, le message invite à demander un nouveau code alors que celui de l'équipe est encore valable.
- **Attendu :** inviter d'abord à vérifier et ressaisir.

#### [MINEUR] 6. Assertion sans effet dans le test hors ligne
- **Où :** `frontend/src/features/auth/LoginDirectCode.test.tsx:142`
- **Observé :** `calls.otp` vaut toujours 0, son gestionnaire étant remplacé à la ligne suivante la déclaration (`server.use`). L'assertion utile est `later.otp`.
- **Attendu :** supprimer l'assertion ou compter dans le gestionnaire actif.

#### [MINEUR] 7. « Changer de numéro » pendant une vérification connecte quand même (antérieur)
- **Où :** `frontend/src/features/auth/authApi.ts:31`
- **Observé :** si la réponse arrive après le retour à l'étape du numéro, la session s'ouvre et le profil s'affiche.
- **Attendu :** ignorer la réponse d'une vérification abandonnée, ou désactiver le bouton pendant l'appel.

### 5. Tâches de suivi proposées
- Mettre à jour vitest et jsdom (audit `high` et `critical` sur l'outillage de développement).
- Stabiliser la suite sous forte charge (`asyncUtilTimeout` plus large dans `src/test/setup.ts`).
- Non vérifié : backend réel et branche `feat/BE-014-b-otp-admin` intégrée, lecteur d'écran réel, téléphone physique, navigateurs autres que Chromium, Lighthouse.
