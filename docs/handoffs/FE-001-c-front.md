# FE-001-c – Passation : renouveler la session sur le code 401 du contrat

## Corrigé
`SESSION_401_CODES` (`src/api/client.ts`) reconnaît `invalid_token` et `not_authenticated`, les deux codes du contrat depuis BE-013-a (section « Pour le frontend » de son handoff). `token_not_valid`, que le backend n'émet plus, disparaît du front. Avant, un accès expiré affichait « Votre session a expiré » jusqu'au rechargement.

`/auth/refresh/` répond aussi `invalid_token` quand il refuse : cette route est publique pour le client, ce refus ferme toujours la session et ne provoque pas de boucle.

## Tests
- Les simulations répondent le code réel. `codes 401 du contrat` lit les codes dans le schéma généré : un renommage fera échouer ce test.
- « 401 arrivé après l'échec du refresh » était instable (environ une fois sur six) : il supposait l'ordre d'arrivée de deux demandes identiques. Il utilise maintenant deux routes ; 8 passages sur 8.

## Preuve rouge
`src/api/client.test.ts` : `Tests 16 failed | 49 passed (65)` ; écrans compris, 24 échecs.

## Résultats
1315 tests unitaires (99,15 % des lignes, 94,48 % des branches), lint et typage sans erreur. Playwright : laissé à la CI et à la QA.

## Non vérifié
Expiration réelle contre le backend en service.
