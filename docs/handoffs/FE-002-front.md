# FE-002 – Profil, consentements, appareils connectés (front)

Branche `feat/FE-002-profil-consentements-appareils`, basée sur `feat/FE-001-initialisation-frontend` (4f91142).

## Écrans
Page `/profil` (chargée à la demande), quatre blocs sous le titre :
- **Mes informations** : `full_name` (max 100) et `language` (seul `fr` existe dans l'enum), numéro masqué en lecture seule, `PATCH /me/` avec seulement ces deux champs.
- **Communications** : interrupteur marketing (faux par défaut), date du dernier changement ou « Jamais modifié ».
- **Appareils connectés** : liste paginée par curseur, badge « Cet appareil », mention « Déconnecté », bouton « Déconnecter <nom> ».
- **Supprimer mon compte** : panneau `alertdialog` avec case « Je comprends… » puis bouton « Supprimer définitivement ».

## Critères et tests
| Critère | Test |
|---|---|
| Numéro masqué, sans champ d'édition | `ProfileForm.test.tsx` « affiche le numéro masqué… » |
| PATCH n'envoie que `full_name` et `language` | « préremplit… envoie uniquement… » |
| 400 `validation_error` sous chaque champ (aria-describedby, aria-invalid) | « affiche les erreurs 400 sous chaque champ » |
| Nom > 100 caractères refusé localement | « refuse un nom de plus de 100… » |
| Réseau coupé : message général | « message général… » |
| Consentement faux par défaut, date | `ConsentsSection.test.tsx` « propose… » |
| Booléen strict (`true` / `false`) | « envoie un booléen strict… », « retire le consentement avec false » |
| Échec : valeur inchangée + message | « laisse l'interrupteur inchangé… » |
| Réessayer (consentements) | « propose de réessayer… » |
| Liste, badge, révoqué sans bouton, vide | `DevicesSection.test.tsx` |
| Pagination curseur « Charger plus » | « pagine par curseur… » |
| Révocation d'un autre appareil | « déconnecte un autre appareil… » |
| 404 propre, 429 | « traite un 404… », « affiche une erreur compréhensible… » |
| Révoquer l'appareil courant = déconnexion | « révoquer l'appareil courant… » |
| Double confirmation, focus, Annuler | `DeleteAccount.test.tsx` |
| 204 : jetons purgés, retour à la connexion ; échec : session gardée | idem |
| Accessibilité (axe) de chaque bloc | un test `axe` par fichier |
| Parcours navigateur | `e2e/account.spec.ts` (Playwright, `page.route`, sans backend) |

## Décisions
- **Consentement non optimiste.** C'est une donnée à portée légale : l'écran ne doit jamais afficher « accordé » sans confirmation du serveur, qui fournit aussi la date. L'interrupteur est bloqué pendant l'appel et garde l'ancienne valeur en cas d'erreur (aucun retour arrière à gérer).
- **Appareil courant révoqué** : après le 204, jetons effacés, cache vidé, redirection `/connexion` (`useEndSession`, copie de la logique de `useLogout` pour ne pas toucher à `authApi.ts`).
- **Suppression de compte** : après le 204, mêmes purges puis navigation vers `/`. Il n'y a pas encore de page d'accueil publique : `/` redirige vers `/profil`, puis `/connexion`. À revoir quand l'accueil existera.
- Dates en heure de Conakry via `Intl.DateTimeFormat('fr-GN')`.
- Pas de nouvelle tentative automatique sur PATCH/DELETE (déjà la règle du client).

## Modifications de FE-001 (risque de conflit)
- `src/api/errors.ts` : ajout de `fieldErrors()` et `isNotFound()` (ajouts en fin de fichier).
- `src/features/profile/ProfilePage.tsx` : le hook `useProfile` est déplacé dans `profileApi.ts`, la page compose les nouveaux blocs.
- `src/i18n/fr.json` (clés `profile.*`, `common.cancel`), `src/styles.css` (ajouts), `src/test/server.ts` (exemples et handlers par défaut consentements et appareils).

## Écarts / questions sur le contrat
1. L'exemple `DeuxAppareils` de `PaginatedDeviceList` imbrique `results` deux fois, alors que le schéma est plat. Les tests suivent le schéma. À corriger côté backend.
2. L'URL `next` de l'exemple pointe vers `/accounts/?cursor=…` : on n'extrait que le paramètre `cursor`, jamais l'hôte ni le chemin.
3. `Profile.language` est typé `string` (et `PatchedProfileUpdateRequest.language` est l'enum `fr`) : le formulaire fixe `fr` côté client. Le profil contient aussi `marketing_consent` (lecture seule), non utilisé : la source est `/me/consents/`.
4. Playwright : la liste des appareils n'est pas couverte en e2e (couverte en tests de composants).

## Preuve du rouge
Commit `test(profil)` : `Tests 25 failed | 57 passed (82)`, p. ex. « Unable to find a label with the text of: Nom affiché », « Unable to find role="button" and name "Déconnecter Samsung A14" ».

## Vérifications finales
`npm test` 82 verts (couverture fichiers profil ≥ 93 %), `npm run lint`, `npm run typecheck`, `npm run build` (ProfilePage 6,2 Ko gzip, index 90,8 Ko gzip), `npx playwright test` 2 verts, `npm run api:check` sans diff.
