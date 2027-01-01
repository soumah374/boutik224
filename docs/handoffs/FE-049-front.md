# Handoff FE-049 – Photos de présentation, mise en ligne et QR de la vitrine

**Branche :** feat/FE-049-mise-en-ligne (depuis main 55e5c67)
**Statut :** PRÊT POUR QA
**Règles :** `docs/tasks/FE-049.md`. **Contrat :** `docs/handoffs/BE-077.md` (§7). Aucun changement d'API.

## 1. Écrans et parcours

Parcours : « Ma vitrine » → « Photos de ma vitrine » → mise en ligne → « Mon QR code ».

| Écran | Contenu |
|---|---|
| `/vitrine/photos` | Envoi (rattachement automatique par `media_id`), miniatures, « Couverture » sur la première, ordre à enregistrer, retrait avec confirmation, 10 au plus |
| `/vitrine` | Carte « Mise en ligne » : ce qui manque (un lien par ligne), rappel de ce qui devient public, bouton ; puis confirmation (page publique, partage, QR). États : pas encore en ligne, en ligne, suspendue, fermée |
| `/shops/<id>` et « Ma vitrine » | Couverture en tête, autres photos à la suite, ouvrables en grand (§10) |
| `/vitrine/qr` (nouveau, chargé à la demande) | QR en grand, télécharger (PNG du serveur), imprimer (feuille au nom de la vitrine), renouveler avec confirmation |

## 2. Critères -> tests

`P` = `features/shop-photos/ShopPhotosPage.test.tsx`, `M` = `features/shop/Publication.test.tsx`, `Q` = `features/shop-qr/ShopQrPage.test.tsx`, `E` = `e2e/mise-en-ligne.spec.ts`.

| Critère | Tests |
|---|---|
| 1. Photos | P « la page », « ajouter une photo », « ordre », « retrait » ; E « vitrine, photo, mise en ligne, QR code » ; `e2e/media-upload.spec.ts` |
| 2. Mise en ligne | M « ce qui manque », « mise en ligne » ; E « réponse perdue » |
| 3. Après | M « confirmation », « partage » |
| 4. États | M « états de la vitrine » ; P (dernière photo, remis en client, fermée) |
| 5. QR | Q ; E « feuille imprimée » |
| 6. Textes | `BecomePro.test.tsx`, `ShopDesign.test.tsx`, `ShopPage.test.tsx` |
| 7. Focus | `e2e/gestion-realisations.spec.ts` et E « le focus revient au titre » |
| 8. Réseau lent | P (rattachement repris, réponse perdue), M (double appui), Q (réponse perdue au renouvellement) ; tests d'envoi de FE-004 |
| 9. Rendu | E « écrans de FE-049 » (axe, débordement, mots coupés, cibles, captures) |
| 10. Photos sur la page publique | voir §10 |

## 3. Preuve de l'échec initial (ROUGE)

| Incrément | Avant le code |
|---|---|
| Photos | `25 failed, 3 passed (28)` (les 3 : redirection sans session, limite à 10, lien absent en ligne, déjà vrais) |
| Mise en ligne | `36 failed, 65 passed (101)` sur les quatre fichiers de `features/shop` touchés |
| QR | `16 failed (16)` |
| Focus | test à minuteries immédiates : `1 failed` (`toBeFocused`, « inactive ») ; test d'origine répété 300 fois : `13 failed, 287 passed` |

## 4. Fonctionnement

- **Focus après retrait (cause).** `confirmRemoval` donnait le focus par `setTimeout(…, 0)`, qui pouvait passer avant le nettoyage de `useModal`, donc pendant que la page était encore `inert`. Le focus est maintenant donné dans un effet (`useFocusOnceClosed`) : React exécute les nettoyages d'un rendu avant ses nouveaux effets. Aucune minuterie. Même mécanisme pour les photos.
- **Réponses perdues.** Rattachement : la vitrine est relue, la photo reconnue par `key` (identifiant du média). Mise en ligne : relue, `active` vaut succès (aussi après un 409). Renouvellement du QR : relu, une version plus haute vaut succès, sans second envoi (il périmerait le code à imprimer).
- **Double appui.** Une seule demande, y compris en quittant la page puis en revenant pendant l'envoi.
- **QR.** `qr_url` porte un jeton signé : requête et mutations avec `gcTime: 0`, rien dans le stockage, réponse `no-store`, rien dans le service worker. Le renouvellement révoque les anciens QR (`/q/<jeton>/`) ; le lien court ne change pas (vérifié dans `apps/shops/services.py` et `qr.py`).
- **Liste ordonnable** commune aux photos et aux réalisations (`lib/useReorder.ts`, `components/ui/PhotoList.module.css`). `mayHaveSucceeded` déplacé dans `api/errors.ts`.

## 5. Contrôles (dernier commit de code)

Dernier commit de code : `976a64e`, avec `origin/main` fusionné (129a346 : FE-044, BE-078).

| Contrôle | Résultat |
|---|---|
| ESLint, Prettier, `tsc --noEmit` | sans erreur |
| Client d'API régénéré | identique au fichier commité ; aucun changement d'API |
| `vite build` | réussi ; JS initial 118,81 Ko gzip |
| Vitest complet avec couverture | `1757 passed (1757)`, 86 fichiers, aucun avertissement `act` ; 99,23 % des lignes, 94,54 % des branches |
| Playwright complet | `350 passed` |

Fichiers ajoutés pour la page publique : 100 % des lignes (`PhotoSlot`, `PhotoViewer`, `ShopPhotos`, `thumbnails`).

Répétitions du focus après retrait, faites avant l'ajout de la page publique (galeries non modifiées depuis, hors lecture des miniatures) : réalisations 300 sur 300 (13 échecs sur 300 avant correctif), photos 100 sur 100.

**Instabilité constatée avant la fusion.** Quatre passages complets de Vitest ont eu 1, 6, 2 et 1 échecs, sur des tests différents (connexion, client d'API, accueil de démonstration, « Ma vitrine »), la machine étant partagée avec d'autres travaux ; les fichiers relancés seuls passaient. Les passages suivants sont verts.

## 6. Choix à confirmer

1. La photo envoyée est **ajoutée aussitôt**, sans bouton « Ajouter ».
2. L'ordre s'enregistre par un bouton, comme pour les réalisations ; « Couverture » suit l'ordre affiché avant l'enregistrement.
3. Sur une vitrine en ligne à une seule photo, « Retirer » est désactivé (et non masqué), avec l'explication.
4. « Mettre ma vitrine en ligne » est désactivé tant que la vitrine lue est incomplète. Après un refus du serveur, il reste actif.
5. Le partage envoie l'adresse de la page (`/shops/<id>`), comme le bouton existant, et non le lien court `/s/<code>/`.
6. Le QR est proposé avant la mise en ligne et pendant une suspension, avec la mention qu'il n'ouvre rien.
7. Statuts renommés : « Inscrite » et « Numéro vérifié » deviennent « Pas encore en ligne », « Active » devient « En ligne ».
8. Aucun contact de l'équipe n'existe dans l'application : « adressez-vous à l'équipe » (suspension, photo impossible).
9. Le bandeau d'après création mène désormais aux photos de présentation, plus aux réalisations.
10. La carte au-dessus de la fiche annonce la mise en ligne juste après l'action. Aux visites suivantes, « Tout le monde peut la voir. » est dans la fiche, qui garde la place du modèle.

## 7. Limites et points hors périmètre

- Les **listes** de vitrines n'ont pas la photo : `SearchShop` (`GET /search/`) n'en donne aucune, et le front n'appelle pas encore la recherche. À demander au backend avant les écrans de recherche (aucun changement d'API fait ici).
- Quitter la page pendant l'envoi d'une photo l'interrompt ; une photo envoyée mais non rattachée est perdue si l'on quitte la page (le média inutilisé est purgé par le serveur).
- Une photo à la fois.
- **FE-044** est fusionné dans la branche (129a346), sans conflit ; ses textes ne sont pas à changer.

## 8. Non vérifié

- Aucun essai contre le vrai serveur : API et stockage simulés (MSW, Playwright).
- Aucun téléphone réel (appareil photo, partage natif, téléchargement, impression depuis l'application installée), aucun scan du QR imprimé, aucune imprimante, aucun lecteur d'écran, aucun réseau 2G/3G réel, pas de Lighthouse. Chromium seulement.
- Photos de la vitrine publique : jamais essayées avec de vraies miniatures du serveur ; poids et durée sont indicatifs (§10).

## 9. Essai complet avec le vrai serveur

1. Depuis le checkout à essayer (le projet compose `backend` est partagé entre worktrees) : `make up`, puis `make migrate load-referentials`.
2. Dans `backend/.env`, vérifier : `PUBLIC_BASE_URL=http://localhost:5173` (adresse encodée dans le QR), `S3_PUBLIC_ENDPOINT_URL` et `MEDIA_PUBLIC_BASE_URL` joignables par le navigateur (`localhost:9000`). Pour scanner avec un téléphone, remplacer `localhost` par l'adresse de la machine sur le réseau local partout et lancer Vite avec `--host`.
3. `cd frontend && VITE_DEV_API_TARGET=http://localhost:8001 npm run dev`.
4. Se connecter avec un numéro neuf ; lire le code : `docker compose exec worker tail -n1 /tmp/boutik224-dev-sms.jsonl` depuis `backend/` (essayer `api` si le fichier n'est pas dans `worker`).
5. Profil → « Présenter mon activité » : créer la vitrine **sans** métier ni quartier.
6. « Ma vitrine » : trois lignes manquent (métier, quartier, photo) ; le bouton est désactivé.
7. « Ajouter une photo de présentation » : envoyer une photo de téléphone, puis une seconde. Attendu : « 2 photos sur 10 », miniatures visibles. Échanger l'ordre et enregistrer ; recharger : l'ordre tient. Si les miniatures n'arrivent pas, vérifier le `worker` et le CORS de MinIO.
8. Compléter métier et quartier, revenir : « Tout est prêt. » → « Mettre ma vitrine en ligne ».
9. « Voir la page publique » dans une fenêtre privée : la première photo est en tête, les autres suivent et s'ouvrent en grand. Vérifier dans les outils du navigateur que le service de médias répond (`MEDIA_PUBLIC_BASE_URL`).
10. Photos : retirer jusqu'à une seule ; « Retirer » devient indisponible.
11. « Mon QR code » : télécharger, imprimer en PDF, scanner (il doit ouvrir la vitrine). Renouveler, puis rouvrir l'ancienne adresse du QR : 404 ; la nouvelle ouvre la vitrine ; le lien court `/s/<code>/` marche toujours.
12. Couper le réseau (outils du navigateur) pendant la mise en ligne d'une autre vitrine neuve, juste après l'envoi : au retour, l'écran doit dire « en ligne » sans erreur si le serveur a reçu la demande.
13. Dans l'administration, suspendre la vitrine : « Ma vitrine » dit « suspendue ».

## 10. Photos de présentation sur la page publique

Ajout demandé avant la revue, après la fusion de `origin/main` (129a346).

**Ce que voit le public, et « Ma vitrine » (même composant)**
- La couverture (première photo) remplit la place du motif. Les autres suivent dans « Photos de la vitrine », entre la fiche et les réalisations.
- Toutes s'ouvrent en grand : flèches (boutons et clavier), « Fermer », Échap, focus rendu à la photo d'origine.
- Sans photo affichable : le motif et le pictogramme, comme avant, sans section.
- La place de la photo garde sa taille avant, pendant et après le chargement.
- Textes alternatifs : « Photo principale de <nom> », « <nom> : photo n sur N » ; les vignettes sont nommées par leur bouton.

**Tests** : `features/shop-public/ShopPhotoGallery.test.tsx`, `ShopPage.test.tsx` (couverture sur « Ma vitrine »), `e2e/photos-vitrine.spec.ts` (0, 1 et 10 photos à 360 px clair et sombre, 1280 px et 200 % ; absence de saut ; miniatures demandées ; focus).
**Rouge** : `12 failed | 217 passed (229)` avant le code. Quatre anciens tests qui supposaient « aucune photo » sur la vitrine ont été mis à jour dans un commit `test` à part. Deux défauts vus sur les captures ont d'abord été mis sous test (couverture décalée de 16 px, libellés rognés à 200 %), vus en échec, puis corrigés.

**Choix à confirmer**
1. Les réalisations **ne s'ouvrent pas en grand** aujourd'hui : la vue en grand est nouvelle et ne sert qu'aux photos de présentation.
2. Avec une couverture, la pastille du pictogramme disparaît sous la photo.
3. La copie hors ligne **ne garde aucune photo** (règle existante de `shopCache.ts`) : hors ligne, le motif.
4. Sur téléphone, la couverture prend la miniature de 600 px, même sur un écran très dense : moins de données, un peu moins de finesse.
5. Une couverture introuvable laisse le motif ; la photo suivante n'est pas promue.

**Poids ajouté au premier affichage de la page publique**
| Élément | Ajout |
|---|---|
| Code et styles (gzip) | environ 2 Ko : `ShopDetails` 4,49 → 5,74 Ko, son CSS 1,68 → 2,06 Ko, bundle initial 118,37 → 118,81 Ko |
| Couverture (600 px) | 9 à 28 Ko |
| Chaque autre photo (200 px) | 3 à 6 Ko |
| Vitrine à 10 photos | environ 35 à 80 Ko d'images, soit 0,7 à 1,6 s de transfert à 400 kbit/s |

Les poids d'images sont **indicatifs** : quatre images d'exemple, recadrées en 4:3 et encodées en WebP qualité 80 par Chromium, pas par la chaîne de miniatures du serveur. Le temps est un calcul, pas une mesure sur réseau lent. Le texte et les boutons de contact n'attendent pas les images (test : images retenues, titre affiché). Les vignettes sont en `loading="lazy"`, mais Chrome les demande dès le premier affichage à cette hauteur de page.

## 11. Le délai allongé de d633223 : retiré

`test.slow()` avait été ajouté après des dépassements de 30 s dans un passage où des tests non touchés par FE-049 (`style.spec.ts`) dépassaient aussi : machine chargée. Mesure : chaque parcours de rendu prend 3,0 à 3,7 s seul, 9 à 13 s avec 8 navigateurs en parallèle (environ 35 s seulement pour la première vague à froid). Il n'était pas justifié ; il est retiré (2f014d4) et le parcours passe au délai ordinaire dans les passages complets suivants.

