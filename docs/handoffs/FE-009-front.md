# Handoff FE-009 – Mes cartes de fidélité

**Agent :** frontend-react
**Branche :** feat/FE-009-cartes-fidelite (depuis `feat/FE-008-vitrine-publique`, à fusionner après elle)
**Statut :** PRÊT POUR QA (écran alimenté par des données de démonstration : aucune API de fidélité)

## 1. Critères d'acceptation
- [x] `/cartes`, onglet « Cartes » : liste, tampons gagnés, récompense à venir ou disponible, détail (`/cartes/:cardId`).
- [x] Un seul motif par écran (voir §8, choix 1), texte sur aplat, « 6 sur 10 tampons » écrit, ronds décoratifs.
- [x] Tampon qui se pose (200 ms après 250 ms), coupé par `prefers-reduced-motion`.
- [x] Développement et `build:demo` : cartes fictives signalées « Données de démonstration », chargées à la demande.
- [x] Production : « Vos cartes de fidélité arrivent bientôt », à quoi elles serviront, un seul lien vers l'accueil ; ni fausse carte, ni bouton, ni connexion, aucun appel à l'API.
- [x] Aucun endpoint, champ ni type d'API inventé : `features/loyalty/cards.ts` est un modèle d'affichage local.
- [x] Hors ligne : en démonstration, l'écran s'ouvre sans réseau (service worker actif).
- [x] États : chargement, vide, erreur, hors ligne, une carte, 26 cartes (« Charger plus » par dix), nom long, 5, 10 et 12 tampons, carte complète, carte inconnue.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Ordre des cartes | unitaire | `features/loyalty/cards.test.ts` |
| 2 | Liste, clavier, détail, états, production, démonstration, axe | composant | `features/loyalty/CardsPage.test.tsx` |
| 3 | Cadeau sur la dernière case, 5 et 6 colonnes, lieu et action | composant | `components/ui/loyalty.test.tsx` |
| 4 | 360/768/1280 clair et sombre (débordement, cibles, texte, motif, axe), 320 px, animation réduite, hors ligne | e2e | `e2e/cards.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE, commit 862deff)
```
vitest : 6 échecs, 902 verts, plus 2 fichiers « Failed to resolve import » (./CardsPage, ./cards)
```
Ajusté après le rouge : sélecteur trop large (« Coiffure »), `tradeName` ajouté à la carte de test, résumé affiché à partir de deux récompenses. Le contrôle « action au-dessus de la navigation » a été ajouté ensuite et a échoué (lien à 681 px pour une navigation à 667 px, hors ligne à 360 px) avant d'être corrigé.

## 4. Résultat final (Node 21.0.0)
```
api:check, lint, typecheck, build, build:demo : OK
vitest --coverage : 51 fichiers, 935 tests ; 98,9 % lignes, 93,66 % branches ; features/loyalty 99,63 % lignes
playwright        : 122 tests
JS initial        : 103,6 Ko gzip -9 (limite 200) ; précache 24 entrées, 430 Kio bruts
Première visite, service worker actif et précache terminé (proxy comptant les octets, vite preview) :
  /        202,3 Ko (limite 300)
  /cartes  200,8 Ko
  /shops/7 201,8 Ko
```

## 5. Contrat d'API
Aucun changement, aucun appel : la fidélité n'a pas d'endpoint.

## 6. Écrans et parcours
| Adresse | Démonstration | Production |
|---------|---------------|------------|
| `/cartes` | résumé (dès deux récompenses), carte mise en avant, autres cartes, « Charger plus » | « bientôt » |
| `/cartes/:id` | carte, quoi faire, dernier passage | « bientôt » |

Voir : `npm run build:demo && npx vite preview --outDir dist-demo`, puis `/cartes`.
Captures de validation (accueil, vitrine, cartes ; démonstration et production ; 360 et 1280 px ; clair et sombre ; cartes hors ligne) : `/private/tmp/claude-501/s/974462269373/scratchpad/shots/validation/` (dossier temporaire ; `SHOTS_DIR=<dossier> npx playwright test home public-shop cards` les régénère).

## 7. Demandes au backend
**Endpoint client « mes cartes de fidélité »** (absent du suivi : BE-044 est la liste des clients du professionnel). À rattacher à BE-040 et BE-041. Forme à proposer par le backend ; l'écran a besoin, pour le client connecté, avec pagination par curseur :
- identifiant de la carte ;
- vitrine : identifiant, nom, codes et noms des métiers, quartier, statut (vitrine suspendue ou fermée) ;
- type de programme (tampons ou points), nombre acquis, objectif ;
- libellé de la récompense ;
- état de la récompense (aucune, disponible, utilisée, expirée), date de déblocage, date d'expiration (60 jours, BE-042) ;
- date du dernier passage confirmé ; date de mise à jour (pour repérer un nouveau tampon) ;
- état de la carte (active, inactive après 12 mois).

Codes d'erreur communs `{code, message, details}`, dont 401 et 429. Le programme visible sur la vitrine publique (BE-040) serait aussi utile à l'écran 3.

## 8. Choix faits par défaut (réversibles)
1. **Motif avec plusieurs cartes** : une seule carte est montrée en entier avec le fond à motif (récompense disponible d'abord, puis la plus proche du but) ; les autres sont des lignes sobres. La bande de l'en-tête s'efface. Dans le détail, la seule carte porte le motif.
2. Résumé « N récompenses disponibles » à partir de deux seulement : avec une, la grande carte le dit déjà.
3. « Voir la carte » est l'unique action principale de la liste.
4. La dernière case libre montre un cadeau ; 12 tampons sur 6 colonnes, sinon 5.
5. Carte complète : « Montrez cette carte au commerçant : il valide votre récompense » (d'après BE-042 ; à confirmer). Pas de QR code tant que BE-032 n'est pas défini.
6. Détail en route (`/cartes/:cardId`) plutôt qu'en fenêtre : retour du téléphone naturel.
7. Démonstration : le tampon de la carte complète rejoue son animation à chaque ouverture.

## 9. Stockage hors ligne : décrit, non codé
Rien n'est écrit sur le téléphone aujourd'hui : stocker des cartes fictives serait du code sans usage. Quand l'endpoint existera :
- IndexedDB, un magasin `cards`, une entrée par carte : identifiant de carte, boutique (identifiant, nom, métier, quartier), tampons, objectif, récompense et son état, dates ;
- **ni nom ni numéro du client**, ni jeton ;
- effacé à la déconnexion, à la suppression du compte, à l'expiration de la session et au changement de compte (comparer l'identifiant du compte avant de relire) ;
- source injectée par la propriété `source` de `CardsPage` (`load`), déjà en `networkMode: 'always'`.

## 10. Points d'attention / dette connue
- En développement (`npm run dev`), les cartes d'exemple s'affichent aussi face à un vrai backend.
- La version de production précache les fragments des cartes, petits (5,3 Ko gzip pour l'écran).
- Non vérifié : Node 22, vrai téléphone Android, vraie 3G, Firefox, Safari, lecteur d'écran réel, plein soleil, Lighthouse, fluidité de l'animation sur un appareil d'entrée de gamme. Aucune revue par un agent de relecture.

## 11. Commits
- 862deff test(cartes): mes cartes de fidélité, états, détail, production et hors ligne (rouge)
- test(cartes): action visible au-dessus de la navigation, captures stables, résumé à deux récompenses
- feat(cartes): écran « Mes cartes de fidélité »
- docs(front): handoff FE-009

## 12. Corrections après le rapport QA (approuvé avec réserves)

| Réserve | Correctif | Test |
|---------|-----------|------|
| MAJEUR 1, focus et annonce | Détail : focus sur le titre `h1` (l'annonce vient de ce focus, sans région d'annonce). Retour (« Toutes mes cartes » ou retour du téléphone) : focus sur la ligne ou « Voir la carte » d'origine. Une arrivée par la navigation ne déplace rien | `CardsPage.test.tsx`, `cards.spec.ts` |
| MAJEUR 2, « Charger plus » oublié | Nombre de cartes et hauteur gardés en mémoire (rien sur le téléphone, perdus au rechargement) ; quand le bouton disparaît, focus sur la première carte ajoutée | idem |
| MINEUR 1, titre du document | « Mes cartes », nom de la boutique, « Carte introuvable » ou « Cartes de fidélité », suivis de la marque | `CardsPage.test.tsx` |
| MINEUR 2, écrans bas | Hauteur 600 px au plus : « Voir la carte » passe au-dessus des tampons (ordre visuel seulement, unique élément touchable de la carte) | `cards.spec.ts` (320 x 568, 640 x 360) |
| MINEUR 3, gardes | Tests ajoutés ; mutants tués : `networkMode`, `justStamped`, borne des tampons, remontée en haut | `CardsPage.test.tsx` |

Limite : à 640 x 360, l'action est visible mais aucun tampon ne l'est sans défiler.
Non vérifié : lecteur d'écran réel. MAJEUR 3 (Node 22) non levé. Résultats : `FE-007-front.md` §13.
