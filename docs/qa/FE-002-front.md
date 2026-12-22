# Rapport QA FE-002 – front (profil, consentements, appareils, suppression du compte)

**Date :** 2026-12-22
**Commits examinés :** d8b852b (test), 6271c71 (feat), cf390f0 (e2e + handoff), contre `origin/feat/FE-001-initialisation-frontend` (ad1dcec)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 6

Les deux MAJEUR sont des défauts réels, prouvés par un test exploratoire (supprimé), à corriger en suivi. Aucun ne fait échouer un critère d'acceptation. Les MAJEUR de FE-001 (M1 à M8) restent ouverts et ne sont pas re-signalés ; M2 (délai sur le corps) et M4 (pas d'ErrorBoundary) s'appliquent aussi aux nouveaux blocs, sans aggravation.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre |
|---|---|---|---|
| Profil, consentements, appareils, suppression | d8b852b `test(profil)` (rouge) | 6271c71 `feat(profil)` | oui |
| e2e suppression du compte | cf390f0 (sans code produit) | n/a | n/a |

- `git log --reverse ad1dcec..HEAD` : test, feat, test e2e + handoff.
- Aucun fichier de test modifié entre d8b852b et 6271c71 (`git diff --stat d8b852b 6271c71 -- '*.test.*' frontend/src/test` : vide). Pas de test affaibli, pas de `skip`/`xfail`.
- Échec rejoué sur d8b852b sans code (export `git archive` en copie jetable) : `Tests 25 failed | 57 passed (82)`, 4 fichiers en échec. Identique au handoff.
- Les tests vérifient des comportements (corps de requête, état de l'interrupteur avant/après réponse, compteur d'appels, jetons purgés, focus). Mutation mentale : passer `marketing` en optimiste, envoyer `phone`, ou supprimer la case de confirmation ferait échouer au moins un test. Stryker non installé, non lancé.

## 2. Résultats automatiques
| Vérification | Résultat |
|---|---|
| `npm ci` | OK (12 vulnérabilités signalées, identique à FE-001) |
| `npm run lint` | OK |
| `npm run typecheck` | OK |
| `npm run test:cov` | 9 fichiers, 82 tests verts ; 97,7 % lignes, 92,8 % branches ; dossier `features/profile` 98,8 % / 93,7 % |
| `npm run build` | OK ; JS initial 90,8 Ko gzip (< 200 Ko) ; ProfilePage 6,2 Ko gzip |
| `npm run api:check` | OK, aucun diff après régénération |
| `npx playwright test` | 2 tests verts |
| `npm audit --audit-level=high` | échoue : 2 critiques, 2 hautes, identique à FE-001 M6, aucune nouvelle dépendance |
| Lighthouse | non lancé (aucun serveur de prévisualisation mobile configuré) ; à faire avec FE-003/004 |

Le handoff est exact sur tous les chiffres.

## 3. Critères → tests
| Critère | Test | OK |
|---|---|---|
| Numéro masqué, non éditable | `ProfileForm.test.tsx` | oui |
| PATCH `/me/` : seulement `full_name` et `language` | `ProfileForm.test.tsx` (corps capturé) | oui |
| 400 par champ, `aria-describedby`, `aria-invalid` | `ProfileForm.test.tsx` ; code `ProfileForm.tsx:50-54,65` | oui |
| Nom > 100 refusé localement | `ProfileForm.test.tsx` | oui |
| Réseau coupé : message général | `ProfileForm.test.tsx` | oui |
| Consentement booléen strict, faux par défaut, date | `ConsentsSection.test.tsx` | oui |
| Non optimiste, valeur inchangée en cas d'erreur | `ConsentsSection.test.tsx` ; code `profileApi.ts:53-64` (aucun `onMutate`), interrupteur contrôlé par `consents.data` | oui |
| Pagination par curseur | `DevicesSection.test.tsx` « pagine par curseur » (curseur `abc%3D` bien décodé) ; `devicesApi.ts:10-17` n'extrait que `cursor` | oui |
| DELETE appareil, 404, 429 | `DevicesSection.test.tsx` ; `onSettled` recharge la liste | oui |
| Appareil courant révoqué : déconnexion | `DevicesSection.test.tsx` | oui (mais voir M1, M2) |
| DELETE `/me/` : jetons purgés, cache vidé, session gardée si échec | `DeleteAccount.test.tsx` + e2e (`localStorage` null) | oui |
| Double confirmation, focus, Annuler, Échap | `DeleteAccount.test.tsx` ; code `DeleteAccountSection.tsx:18-32,48` | oui |
| axe par bloc | un test axe par fichier, verts | oui |
| Squelette et « Réessayer » par bloc | profil (`common.retry`), consentements, appareils | oui |
| Aucun champ ni chemin inventé | types issus de `components['schemas']` ; `Device`, `Consents`, `PatchedProfileUpdateRequest` | oui |

Sécurité et données : aucun `console.*`, aucun `dangerouslySetInnerHTML` ; `localStorage` n'est lu que par `services.ts:57` et `tokens.ts` (jeton de refresh et `device_id`, comme en FE-001) ; le numéro n'est jamais stocké en clair (seul `phone_masked` est affiché). Aucun libellé en dur dans les composants du profil (tous via `t()` ; `fr.json` +47 lignes ; seuls les messages de `errors.ts` hérités de FE-001 restent en dur).

Régression sur FE-001 : `errors.ts` (ajouts de fin de fichier), `fr.json` (une seule ligne retirée : virgule), `server.ts` (ajouts) ; les 56 tests de FE-001 restent verts. Aucune régression trouvée.

## 4. Problèmes

### [MAJEUR] M1 – Après la révocation volontaire de l'appareil courant, l'écran de connexion affiche « session expirée »
- **Où :** `frontend/src/features/profile/devicesApi.ts:45` (`onSettled: invalidateQueries`) combiné à `DevicesSection.tsx:51` (`endSession`) et `useEndSession.ts:12`.
- **Observé :** le `onSettled` du hook s'exécute avant le callback `onSuccess` de `mutate` et relance `GET /auth/devices/` avec un jeton déjà invalide (le backend refuse l'accès dès que l'appareil est révoqué : `authentication.py:48-55`, `revoked_at__isnull=True`). Ce GET reçoit `token_not_valid`, le refresh échoue en 401, et `onSessionExpired()` repose le drapeau APRÈS que `endSession` l'a remis à faux. Test exploratoire (MSW : GET devices 401 après le DELETE, refresh 401) : `SESSION_EXPIRED_FLAG true`, le message « session expirée » apparaît sur la page de connexion.
- **Attendu :** l'utilisateur qui a cliqué sur « Déconnecter cet appareil » arrive sur la connexion sans message d'expiration (ni requête inutile). Corriger en n'invalidant pas la liste quand l'appareil révoqué est le courant (ou annuler les requêtes dans `endSession` via `queryClient.cancelQueries` avant `clear`, puis remettre le drapeau).
- **Reproduire :** test Vitest décrit ci-dessus (copie jetable, supprimé). Le test du dépôt ne le voit pas car son GET renvoie toujours 200.

### [MAJEUR] M2 – Deux révocations rapprochées : la déconnexion de l'appareil courant peut être perdue
- **Où :** `DevicesSection.tsx:47-54` (un seul `useMutation` partagé, callbacks passés à `mutate`).
- **Observé :** TanStack ne déclenche les callbacks de `mutate()` que pour le dernier appel. Test exploratoire : clic sur « Déconnecter Tecno Spark » (appareil courant, DELETE retardé 150 ms), puis clic sur « Déconnecter Samsung ». Résultat : `HASSESSION_AFTER_CURRENT_REVOKED true`, `ONLOGIN false`. L'appareil courant est révoqué côté serveur, mais l'application reste affichée avec une session morte et `pendingId` est mal remis à zéro. Les autres boutons restent actifs pendant la révocation (`pending` ne concerne que la ligne en cours).
- **Attendu :** soit désactiver tous les boutons de révocation pendant une révocation, soit déporter `onSuccess` dans `useRevokeDevice` (basé sur l'appareil passé en variable).
- **Reproduire :** test Vitest décrit ci-dessus (supprimé).

### [MINEUR] m1 – Panneau de suppression non modal
`DeleteAccountSection.tsx:48` : `role="alertdialog"` sans `aria-modal` ni piège de focus ; le reste de la page reste atteignable au clavier et au lecteur d'écran. Le focus initial sur « Annuler », le retour au bouton d'origine et Échap sont corrects. À traiter (`<dialog>` modal ou `inert` sur le reste).

### [MINEUR] m2 – L'interrupteur désactivé pendant l'envoi fait perdre le focus clavier
`ConsentsSection.tsx:35` : `disabled={update.isPending}` retire le focus de l'élément ; après la réponse, il faut re-tabuler. Préférer `aria-disabled` et ignorer l'événement, avec `aria-busy`.

### [MINEUR] m3 – `language` forcé à `fr`
`ProfileForm.tsx:20,26` : si le serveur renvoyait une autre langue (le schéma type `Profile.language` en `string`), l'enregistrement du nom la réécrirait silencieusement en `fr`. Aujourd'hui l'enum n'a que `fr` ; initialiser depuis `profile.language` dès qu'une seconde langue existera. Signalé dans le handoff (écart 3).

### [MINEUR] m4 – Message « appareil déjà déconnecté » persistant
`DevicesSection.tsx:57-61` : `revoke.error` n'est remis à zéro qu'au prochain clic ; le message reste affiché après un rechargement de la liste ou la pagination.

### [MINEUR] m5 – Duplication de `useEndSession` avec `useLogout`
`useEndSession.ts:10-15` recopie `authApi.ts:50-53` (`tokens.clear`, `sessionExpired.set(false)`, `queryClient.clear`, `navigate`). Le choix de ne pas toucher `authApi.ts` est expliqué dans le handoff, mais deux copies divergeront (M1 en est un symptôme). Suite : faire utiliser `useEndSession` par `useLogout` lors d'un prochain passage.

### [MINEUR] m6 – Couverture e2e partielle et sortie de la suppression
La liste des appareils n'a pas de parcours Playwright (reconnu au handoff). Après suppression, `navigate('/')` passe par `/profil` puis `/connexion` : acceptable tant que l'accueil public n'existe pas, mais à revoir (déjà noté).

## 5. Contrat API ↔ frontend
`api:check` sans diff. Seules les opérations `me_retrieve`, `me_partial_update`, `me_delete`, consentements et appareils du client généré sont utilisées. Les exemples du schéma imbriquant deux fois `results` (`PaginatedDeviceList`) sont un défaut du backend déjà signalé au handoff (suivi backend, non bloquant : le front suit le schéma).

VERDICT : APPROUVÉ — 0 BLOQUANT / 2 MAJEUR / 6 MINEUR — docs/qa/FE-002-front.md
