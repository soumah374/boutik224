# FE-001-c – Passation : renouveler la session sur le code 401 du contrat

## Corrigé
`SESSION_401_CODES` (`src/api/client.ts`) reconnaît `invalid_token` et `not_authenticated`, les deux codes du contrat depuis BE-013-a (section « Pour le frontend » de son handoff). `token_not_valid`, que le backend n'émet plus, disparaît du front. Avant, un accès expiré affichait « Votre session a expiré » jusqu'au rechargement.

`/auth/refresh/` répond aussi `invalid_token` quand il refuse : cette route est publique pour le client, ce refus ferme toujours la session et ne provoque pas de boucle.

## Tests
- Les simulations répondent le code réel. `codes 401 du contrat` lit les codes dans le schéma généré : un renommage fera échouer ce test.
- « 401 arrivé après l'échec du refresh » était instable (environ une fois sur six) : il supposait l'ordre d'arrivée de deux demandes identiques. Il utilise maintenant deux routes ; 8 passages sur 8.

## Preuve rouge
`src/api/client.test.ts` : `Tests 16 failed | 49 passed (65)` ; écrans compris, 23 échecs selon la QA (24 annoncés d'abord : l'écart est le test instable corrigé ensuite, probablement).

## Résultats
1315 tests unitaires (99,15 % des lignes, 94,48 % des branches), lint et typage sans erreur. Playwright : laissé à la CI et à la QA.

## Non vérifié
Expiration réelle contre le backend en service.

## Suites de la première revue QA (2026-12-25)
- **BLOQUANT corrigé.** Déconnecter « cet appareil » relisait la liste avec l'accès révoqué, d'où « Votre session a expiré ». La liste n'est plus relue dans ce cas (`devicesApi.ts`) ; elle l'est toujours pour un autre appareil ou après une erreur. Rouge : `Tests 1 failed | 76 passed (77)`.
- **Garde contre un double renouvellement** : testée (« 401 arrivé après un renouvellement réussi ») ; sans la garde, ce test échoue.
- **`npm audit`** : alertes dans des outils de test, antérieures et hors de ce correctif ; à traiter à part.
- Directive d'environnement de `client.test.ts` remise en première ligne. Le test du contrat dépend bien du texte de la description : le schéma n'énumère pas ces codes ailleurs.
- **`main` intégré** (BE-025, FE-022) : les tests de FE-022 répondent eux aussi le code réel. Résultats après intégration : 1372 tests unitaires (99,23 % des lignes, 94,61 % des branches), 244 parcours Playwright, lint et typage sans erreur.
