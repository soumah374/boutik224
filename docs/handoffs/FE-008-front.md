# Handoff FE-008 – Vitrine publique

**Agent :** frontend-react
**Branche :** feat/FE-008-vitrine-publique (depuis `feat/FE-007-accueil` : à relire et fusionner après elle)
**Statut :** PRÊT POUR QA

## 1. Critères d'acceptation
- [x] `/shops/:shopId` public, sans compte : nom, métiers, quartier et commune, horaires (ouvert ou fermé, heure de Conakry), téléphone, WhatsApp.
- [x] « Appeler » et « WhatsApp » au-dessus de la navigation basse, sans rien recouvrir ; une seule action principale (« Appeler », sinon « WhatsApp »). Numéro absent : pas de bouton.
- [x] Liens construits depuis des valeurs validées : `tel:` pour `+224` suivi de 9 chiffres ; WhatsApp pour `https://wa.me/<chiffres>` seulement.
- [x] Aucun endpoint ajouté ; les clés de photos sont ignorées.
- [x] Chargement, réseau lent (après 5 s), 404, 429, 500, réponse inexploitable, hors ligne avec et sans copie.
- [x] `/s/` et `/q/` au proxy de développement et hors du service worker.
- [x] Titre de page, partage (Web Share, sinon copie, sinon lien affiché).
- [x] « Voir ma vitrine publique » dans l'espace professionnel, pour une vitrine active seulement.
- [x] Aucun appel de compteur.

## 2. Plan de test (écrit avant le code)
| # | Cas | Type | Fichier |
|---|-----|------|---------|
| 1 | Affichage, champs absents, contacts, clavier, états, hors ligne, session périmée, partage, démonstration, axe | composant | `features/shop-public/PublicShopPage.test.tsx` |
| 2 | Ouvert ou fermé, prochaine ouverture | unitaire | `openStatus.test.ts` |
| 3 | Liens hostiles, position hors bornes, copie bornée, datée, corrompue | unitaire | `publicShop.test.ts` |
| 4 | Lecture sans jeton ; PATCH et `/shops/mine/` inchangés | API | `api/client.test.ts` |
| 5 | Lien depuis « Ma vitrine » | composant | `ShopPage.test.tsx` |
| 6 | 360/768/1280, clair et sombre : débordement, cibles, texte, motif unique, barre visible, axe ; hors ligne et liens courts avec service worker actif ; session périmée | e2e | `e2e/public-shop.spec.ts` |

## 3. Preuve de l'échec initial (ROUGE, commit dae2a6f)
```
vitest      : 5 fichiers en échec, 759 tests verts, 2 échecs ; « Failed to resolve import »
              ./PublicShopPage, ./openStatus, ./publicShop
Playwright  : serveur impossible à construire (tsc)
```
Liens courts : exclusion `/s|q/` retirée après coup, le test e2e échoue (titre « Boutik224 » au lieu de la réponse du serveur).

## 4. Résultat final (Node 21.0.0)
```
api:check, lint, typecheck, build, build:demo : OK
vitest --coverage : 49 fichiers, 851 tests ; 98,83 % lignes, 93,41 % branches
                    features/shop-public : 100 % lignes, 98,37 % branches
playwright        : 102 tests
JS initial        : 101,6 Ko gzip -9 (limite 200)
Précache          : 20 entrées, 408 Kio bruts
Première visite, service worker actif et précache terminé (proxy comptant les octets) :
  /        192,8 Ko (limite 300)
  /shops/7 192,4 Ko
```
Mesure devant `vite preview` (compressé) : elle suppose la compression en production.

## 5. Contrat d'API
`GET /api/v1/shops/{shop_id}/` et `GET /api/v1/ref/trades/`. Aucun changement de schéma.

Le client lit la vitrine **sans jeton** (`api/client.ts`) : une session périmée ne bloque rien et n'est ni renouvelée ni fermée. Conséquence : le propriétaire voit sur `/shops/:id` ce que voit le public, donc « introuvable » tant que la vitrine n'est pas active. « Ma vitrine » reste son écran.

## 6. Copie hors ligne
`localStorage`, clé `boutik224.shops` : 10 vitrines au plus, 7 jours au plus, datées, revalidées à la lecture.
- **Gardé** : identifiant, nom, codes de métiers, quartier, commune, horaires, **numéro professionnel public** et lien WhatsApp.
- **Jamais** : position, photos ou clés, statut, jeton, donnée sur la personne qui consulte.
- **Effacé** : réellement, au démarrage de l'application, dès qu'une copie est périmée (`purgeShops`) ; sur 404 (ou statut autre qu'`active`) ; quand 10 vitrines plus récentes l'ont chassée. La purge réécrit aussi les copies d'une ancienne version sans leur position.

Une vitrine retirée reste lisible hors ligne jusqu'à la prochaine consultation en ligne ou 7 jours.

### Exception à la règle « aucune donnée personnelle dans `localStorage` » : à valider par l'utilisateur
Proposition : « coordonnées professionnelles publiées (numéro d'appel et WhatsApp), 10 vitrines, 7 jours ». Raisons : le commerçant publie ce numéro pour être appelé, il est lisible sans compte, et la consultation hors ligne est demandée. Un artisan peut y publier son numéro personnel. `CLAUDE.md` n'a pas été modifié. Si l'exception est refusée : ne garder que nom, lieu et horaires.

## 7. Demandes au backend
- **BE-020-a, URL des variantes de photos.** `Shop.photos` ne donne que `{id, key}` ; l'écran ne construit aucune adresse à partir de la clé et n'affiche aucune photo. Demande : pour chaque photo, les URL publiques des variantes (miniature et grande, WebP) avec leurs dimensions, pour `src` et `srcset`.
- Plus tard, à la charge des tâches concernées : réalisations, annonces d'une vitrine, avis et note, badges.
- Facultatif : aperçu de partage par vitrine (balises Open Graph). Une application rendue dans le navigateur ne peut pas les fournir aux messageries.

## 8. Choix faits par défaut (réversibles)
1. Itinéraire : lien Google Maps (`dir/?api=1&destination=lat,lng`) dans un nouvel onglet ; rien n'est chargé avant l'appui. Le contrat ne dit rien de la précision : « elle peut être approximative ».
2. Aucun horaire renseigné : ni « ouvert » ni « fermé ».
3. Code de métier sans nom connu : non affiché.
4. Production : réalisations, avis et badges absents, sans « bientôt ». Développement et `build:demo` : exemples signalés.
5. La barre de contact est rangée dans la zone basse de la coquille (`contactSlot.ts`), avec la navigation.

## 9. Points d'attention / dette connue
- En production, `/s/*` et `/q/*` doivent être routés vers le backend par le reverse proxy (BE-023, hypothèse 2) : non vérifiable ici. Les tests simulent la réponse du serveur, pas la redirection 302 réelle.
- Barre et navigation occupent environ 130 px : serré sur un écran très bas (paysage non testé).
- La mention « Version enregistrée… » apparaît brièvement à une nouvelle visite, le temps d'actualiser.
- Avertissements `act(...)` sur la liste des métiers dans quelques tests.
- Non vérifié : Node 22, vrai téléphone (appel, WhatsApp, partage natif, itinéraire, scan d'un QR), vraie 3G, Firefox, Safari, lecteur d'écran réel, plein soleil, Lighthouse, backend réel. Aucune revue par un agent de relecture.

## 10. Commits
- dae2a6f test(vitrine): vitrine publique, états, copie hors ligne, liens sûrs et service worker (rouge)
- 3f691dc feat(api): la vitrine publique se lit sans jeton
- bd46c04 fix(pwa): les liens courts et les QR codes vont au serveur
- 1e31a28 feat(vitrine): vitrine publique avec contacts, horaires, partage et copie hors ligne
- docs(front): handoff FE-008

## 11. Corrections après le rapport QA (`docs/qa/FE-008-front.md`, approuvé avec réserves)

| Réserve | Correctif | Test |
|---------|-----------|------|
| MAJEUR 1, copies périmées jamais effacées | `purgeShops` appelé par `createServices` | `publicShop.test.ts`, `PublicShopPage.test.tsx` (lecture du stockage) |
| MAJEUR 2, UTC sans protection | Les cas d'horaires tournent sous `Asia/Tokyo` et `Pacific/Pago_Pago` | `openStatus.test.ts` |
| MAJEUR 3, position conservée | Plus enregistrée, retirée des copies existantes ; « Itinéraire » absent hors ligne | idem |
| MINEUR 1, plages contiguës et minuit | Plages qui se touchent fusionnées ; « … – 23:59 » suivi de « 00:00 – … » recollé ; « 24 h sur 24 » ; « Ferme demain », « Ferme vendredi », « Ouvre mercredi prochain » | `openStatus.test.ts`, `PublicShopPage.test.tsx` |
| MINEUR 2, débordement à 320 px | Coupure du quartier long | `public-shop.spec.ts` |
| MINEUR 3, gardes sans test | Tests ajoutés | voir ci-dessous |
| MINEUR 4, écran bas | Paysage (hauteur 500 px au plus, largeur 600 px au moins) : contacts et navigation sur une ligne (80 px au plus), deux colonnes | `public-shop.spec.ts` |
| MINEUR 5, emplacement de photo | Pictogramme du premier métier sur aplat, sans motif (le motif reste dans l'en-tête), sans squelette ni appareil photo | `PublicShopPage.test.tsx` |
| MINEUR 6, plages par jour | 3 au plus à la lecture | `publicShop.test.ts` |

Rendu : emplacement de photo en « étal », nom en enseigne peinte (comme le titre de l'accueil), informations en carte, horaires du jour puis « Voir tous les horaires », itinéraire en bouton secondaire, deux colonnes dès 768 px.

Démonstration (`build:demo` seulement, propriété `fictitious`) : numéro `+224 6XX XX XX XX`, « Appeler » et « WhatsApp » sont des boutons sans lien qui disent « Numéro fictif ». En développement, les liens réels restent (backend local).

Mutations rejouées (11, toutes tuées) : heure locale (12 échecs), jour local (6), longitude, 10 métiers, 100 caractères, 3 plages, rafraîchissement 30 s, seuil « réseau lent », titre rendu, purge au démarrage, formulaire conservé.

Preuve du rouge : `ee80fb6` (28 échecs, 876 verts), `4a4272c` (Playwright : 320 px et paysage en échec).

### Résultats (Node 21.0.0)
`api:check`, lint, typage, build : OK ; vitest 49 fichiers, 905 tests ; 98,85 % lignes, 93,56 % branches ; Playwright 105 tests ; JS initial 103,2 Ko gzip ; précache 19 entrées ; première visite, précache terminé : `/` 194,3 Ko, `/shops/7` 193,8 Ko.

Non vérifié : Node 22, vrai téléphone, vraie 3G, Firefox, Safari, lecteur d'écran réel, Lighthouse.

## 12. Après la seconde revue QA (vitrine approuvée)
- MINEUR 2 : « Ouvre mercredi prochain » a son test à l'écran (`PublicShopPage.test.tsx` ; mutant `inDays === 99` tué).
- Toujours ouverts : l'exception `localStorage` à trancher par l'utilisateur (MAJEUR 1), Node 22 (MAJEUR 2). Le MINEUR 1 (test et code dans un même commit) reste dans l'historique.
- Écran non modifié. Résultats du lot et corrections de l'accueil : `FE-007-front.md` §13.
