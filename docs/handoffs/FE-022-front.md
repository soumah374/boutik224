# FE-022 – Passation : gérer ses réalisations

## Livré
- Page `/vitrine/realisations` (`src/features/shop-realizations/`), sous session, ouverte par « Gérer mes réalisations » sur « Ma vitrine ».
- **Ajouter** : l'envoi existant (`ImageUploader`), puis la légende, puis `POST`. Pendant l'ajout, la photo ne peut pas être changée. En échec, photo et légende restent ; renvoyer la même photo avec la même légende ne crée pas de doublon (200 du serveur).
- **Légende** : 200 caractères au plus, comptés comme le serveur. C'est la réponse du serveur qui s'affiche, numéros masqués compris.
- **Ordre** : boutons « Monter » et « Descendre », puis un seul `PUT` avec « Enregistrer l'ordre ». Le focus suit la photo, la position est annoncée. `invalid_order` : la liste est relue, l'ordre choisi est gardé, les ajouts vont à la fin.
- **Retirer** : après confirmation ; un 404 vaut réussite.
- Vitrine fermée : retrait seulement. Suspendue : tout reste permis, comme dans l'API.
- Hors ligne, une écriture échoue tout de suite (`networkMode: 'always'`) plutôt que de partir plus tard sans qu'on le voie.

## Modifié ailleurs
- `useRealizations.ts` exporte sa clé, sa limite et sa lecture. Après une écriture, la liste du propriétaire est mise à jour et la copie publique est oubliée.
- `ImageUploader` : `onReset`, appelé par « Changer de photo ».
- « Ma vitrine » : « L'ajout de photos arrive bientôt. » disparaît ; pour une vitrine pas encore active, la note ne parle plus que de l'activation.

## À savoir
- Le modèle Lovable n'a pas d'écran de gestion : la présentation reprend celle de « Ma vitrine ».
- `/vitrine/photos` existe toujours, sans lien vers elle : c'est la photo exigée pour l'activation, que l'API n'accepte que par `key`. À décider : la relier ou la retirer.
- Pendant l'enregistrement de l'ordre, « Monter », « Descendre » et « Annuler l'ordre » sont inactifs : un seul envoi à la fois.
- Un ordre non enregistré est perdu si l'on quitte la page ; un message l'annonce tant qu'il reste à enregistrer.
- Une photo prête mais jamais ajoutée reste sur le serveur, comme les fichiers d'une réalisation retirée (BE-022, H5).

## Preuve rouge
- 82f09b9, premiers tests : `Tests 30 failed | 32 passed (62)` (« Unable to find role="heading" and name "Mes réalisations" »).
- Tests des défauts de la revue : `Tests 16 failed | 31 passed (47)`. Les quatre tests de session perdue simulaient d'abord un code que le client ne connaît pas ; corrigés, ils reprennent le scénario `b.test.tsx` de la QA, rouge avant.

## Critère → test (`ShopRealizationsPage.test.tsx`, sauf mention)
| Critère | Tests |
|---|---|
| Ouvrir, envoyer, légender, ajouter, limite de 30 | « s'ouvre depuis Ma vitrine », « photo, légende, ajout », « 30 réalisations », « galerie pleine, puis une place libérée » |
| Légende corrigée, telle que gardée | « se corrige ; celle du serveur s'affiche » |
| Ordre, un seul envoi, clavier | « plusieurs déplacements, un seul envoi », « l'ordre ne bouge plus et ne s'annule pas » ; `e2e/gestion-realisations.spec.ts` |
| Retirer après confirmation | bloc « retirer » |
| Panne, coupure, liste changée, rejeu | « coupure pendant l'ajout », « liste changée ailleurs », « page quittée pendant l'ajout », bloc « refus de l'API » (un test par code) |
| Session perdue | « session perdue » (ordre, légende, ajout, retrait) ; `SessionCut.test.tsx` pour la lecture |
| Vitrine fermée, suspendue, absente | « vitrine fermée », « vitrine fermée ailleurs », « vitrine suspendue », « sans vitrine » |
| « Ma vitrine » et page publique à jour | « montrent le changement tout de suite » |
| 320 à 1280 px, deux thèmes, police à 200 % | `e2e/gestion-realisations.spec.ts` |

## Suites de la première revue (2026-12-25)
- **B1** : rien ne bouge pendant l'enregistrement de l'ordre. **B2** : « Se reconnecter » relance la demande, ce qui ferme la session et mène à la connexion ; proposé aussi au retrait (m6). **B3** : le message d'une légende refusée parce que la réalisation ou la vitrine n'est plus là est donné par la page, avec le texte saisi, et le titre prend le focus.
- **M1** : galerie pleine, la photo prête reste visible et s'ajoute dès qu'une place se libère. **M2** : un test par code. **M3** : ce document.
- **m1 à m7** corrigés.

## Résultats
1367 tests unitaires (99,22 % des lignes, 94,57 % des branches), 244 parcours Playwright, lint, typage et `api:check` sans erreur. La page n'est plus préchargée par le service worker.

Un test antérieur de `src/api/client.test.ts` est instable (« 401 arrivé après l'échec du refresh », environ une fois sur six, seul) ; `src/api` n'est pas modifié ici. Il est traité à part, avec le code `invalid_token` que le client ne reconnaît pas.
