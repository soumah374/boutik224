# Handoff FE-021 – Les réalisations sur la vitrine

**Branche :** `feat/FE-021-realisations-vitrine` · **Statut :** PRÊT POUR QA

## Écrans
| Écran | Ajout | États |
|---|---|---|
| `/shops/:id` (public) | section « Réalisations » sous la fiche | aucune : rien ; chargement : squelette ; panne : message et « Réessayer » ; hors ligne : « Les réalisations s’affichent avec le réseau. » ; 404 : rien |
| `/vitrine` (professionnel) | la même, à tout statut | les mêmes ; note : « L’ajout de photos arrive bientôt. » |

Données : `GET /shops/{shop_id}/realizations/`, une page (30 au plus). Relues par `useRealizations.ts` : adresse `http(s)` seulement, largeurs réelles pour `srcset`, légende bornée à 200 caractères, élément inexploitable ignoré.

## Choix
- `client.ts` : un GET avec `credentials: 'omit'` part sans jeton ni renouvellement. La même adresse sert au public et au propriétaire ; seul l'appelant sait lequel il est.
- `RealizationCards.tsx` sert aussi à la vitrine d'exemple : les cotes du modèle restent vérifiées au même endroit.
- Nom de l'image « Réalisation 1 » : la légende, écrite dessous, n'est pas lue deux fois.
- Pas d'agrandissement de la photo au toucher : le modèle n'en a pas.

## Preuve rouge
2d0b0c3 : 13 échecs, 251 réussites (`src/features/shop-public`, `src/features/shop`). La lecture en visiteur a eu son propre rouge (1 échec : un renouvellement au lieu de zéro). Les parcours Playwright ont été écrits avant le code mais n'ont pas été lancés sur le rouge.

## Résultats
`npx vitest run --coverage` 1281 verts (99,11 % des lignes, 92,38 % des branches) ; `npx playwright test` 225 verts ; `lint` et `typecheck` sans erreur ; JS initial 112 Ko gzip. Schéma inchangé. Exécuté sous Node 21. Lighthouse et un vrai backend n'ont pas été essayés.
