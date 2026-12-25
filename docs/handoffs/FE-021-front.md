# Handoff FE-021 – Les réalisations sur la vitrine

**Branche :** `feat/FE-021-realisations-vitrine` · **Statut :** QA APPROUVÉE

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
2d0b0c3 : 13 échecs, 251 réussites (`src/features/shop-public`, `src/features/shop`). La lecture en visiteur a eu son propre rouge (1 échec : un renouvellement au lieu de zéro), constaté avec le code des cartes déjà présent sur le poste ; au commit 97b61ce, qui ne le contient pas, le test échoue plus tôt (« Boubou » introuvable). Les parcours Playwright ont été écrits avant le code mais n'ont pas été lancés sur le rouge.

## Résultats
Sur fb545cd, avant les quatre tests de la revue : `npx vitest run --coverage` 1281 verts (99,11 % des lignes, 92,38 % des branches) ; `npx playwright test` 225 verts ; `lint` et `typecheck` sans erreur ; JS initial 112 Ko gzip. Schéma inchangé. Exécuté sous Node 21. Lighthouse et un vrai backend n'ont pas été essayés.

## Suites de la première revue QA (REJETÉ)
- BLOQUANT : `URL.canParse`, absent des navigateurs d'avant 2023, faisait tomber la galerie. Remplacé par `new URL` sous `try` ; test écrit d'abord (1 échec, 14 réussites).
- MINEUR 1 : trois tests ajoutés (copies public et propriétaire séparées, légende bornée, relecture en échec), verts dès l'écriture ; chacun échoue quand on retire ce qu'il protège.
- MINEUR 3 laissé : le squelette sans titre dit qu'une demande est en cours ; il est en bas de page et ne déplace pas la fiche.
- MAJEUR préexistant (`npm audit`, outils de test) : hors de cette tâche.
