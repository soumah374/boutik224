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

Dernier commit de code : `47d4ea0`.

| Contrôle | Résultat |
|---|---|
| ESLint, Prettier, `tsc --noEmit` | sans erreur |
| Client d'API régénéré | identique au fichier commité ; aucun changement d'API |
| `vite build` | réussi ; JS initial 117,82 Ko gzip (116,50 avant), CSS 3,47 Ko ; `ShopQrPage` 2,51 Ko et `ShopPhotosPage` 3,23 Ko chargés à la demande |
| Vitest complet avec couverture | `1691 passed (1691)`, 83 fichiers, aucun avertissement `act` ; total 99,2 % des lignes, 94,45 % des branches |
| Playwright complet | `313 passed` |
| Focus après retrait, réalisations | 300 passages sur 300 (avant correctif : 13 échecs sur 300) |
| Focus après retrait, photos | 100 passages sur 100 |

Couverture des lignes des fichiers ajoutés : de 88,88 % (`ShopQrPage.tsx`, le plus bas) à 100 %.

Les 300 passages ont été faits avant les trois derniers commits, qui ne touchent ni la galerie ni la gestion du focus.

**Instabilité constatée.** Quatre passages complets de Vitest avant les derniers ont eu 1, 6, 2 et 1 échecs, sur des tests différents à chaque fois (connexion, client d'API, accueil de démonstration, « Ma vitrine »), alors que la machine était partagée avec d'autres travaux. Les fichiers relancés seuls passaient. Les deux derniers passages complets sont verts. Les tests touchant les écrans de ce lot ont été stabilisés quand la cause était identifiable (écran chargé à la demande, lectures encore en cours pendant axe) ; les autres ne sont pas corrigés ici.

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

- **La page publique ne montre pas encore les photos de présentation** : la fiche affiche toujours le motif, et « couverture » ne se voit nulle part pour le public (`publicShop.ts` ignore `photos`). Hors des critères donnés : à planifier, sinon la promesse faite au professionnel reste invisible.
- Quitter la page pendant l'envoi d'une photo l'interrompt ; une photo envoyée mais non rattachée est perdue si l'on quitte la page (le média inutilisé est purgé par le serveur).
- Une photo à la fois.
- **FE-044** est désormais dans `main` (897fdf8) : la fusion d'essai (`git merge-tree`) ne montre aucun conflit. Ses textes relus (`welcome.soon` ne parle plus de la mise en ligne ; `welcome.prepare` reste juste) ne sont pas à changer. Les tests n'ont pas été lancés sur le résultat de la fusion.

## 8. Non vérifié

- Aucun essai contre le vrai serveur : API et stockage simulés (MSW, Playwright).
- Aucun téléphone réel (appareil photo, partage natif, téléchargement, impression depuis l'application installée), aucun scan du QR imprimé, aucune imprimante, aucun lecteur d'écran, aucun réseau 2G/3G réel, pas de Lighthouse. Chromium seulement.

## 9. Essai complet avec le vrai serveur

1. Depuis le checkout à essayer (le projet compose `backend` est partagé entre worktrees) : `make up`, puis `make migrate load-referentials`.
2. Dans `backend/.env`, vérifier : `PUBLIC_BASE_URL=http://localhost:5173` (adresse encodée dans le QR), `S3_PUBLIC_ENDPOINT_URL` et `MEDIA_PUBLIC_BASE_URL` joignables par le navigateur (`localhost:9000`). Pour scanner avec un téléphone, remplacer `localhost` par l'adresse de la machine sur le réseau local partout et lancer Vite avec `--host`.
3. `cd frontend && VITE_DEV_API_TARGET=http://localhost:8001 npm run dev`.
4. Se connecter avec un numéro neuf ; lire le code : `docker compose exec worker tail -n1 /tmp/boutik224-dev-sms.jsonl` depuis `backend/` (essayer `api` si le fichier n'est pas dans `worker`).
5. Profil → « Présenter mon activité » : créer la vitrine **sans** métier ni quartier.
6. « Ma vitrine » : trois lignes manquent (métier, quartier, photo) ; le bouton est désactivé.
7. « Ajouter une photo de présentation » : envoyer une photo de téléphone, puis une seconde. Attendu : « 2 photos sur 10 », miniatures visibles. Échanger l'ordre et enregistrer ; recharger : l'ordre tient. Si les miniatures n'arrivent pas, vérifier le `worker` et le CORS de MinIO.
8. Compléter métier et quartier, revenir : « Tout est prêt. » → « Mettre ma vitrine en ligne ».
9. « Voir la page publique » dans une fenêtre privée : la vitrine s'affiche (sans les photos de présentation, voir §7).
10. Photos : retirer jusqu'à une seule ; « Retirer » devient indisponible.
11. « Mon QR code » : télécharger, imprimer en PDF, scanner (il doit ouvrir la vitrine). Renouveler, puis rouvrir l'ancienne adresse du QR : 404 ; la nouvelle ouvre la vitrine ; le lien court `/s/<code>/` marche toujours.
12. Couper le réseau (outils du navigateur) pendant la mise en ligne d'une autre vitrine neuve, juste après l'envoi : au retour, l'écran doit dire « en ligne » sans erreur si le serveur a reçu la demande.
13. Dans l'administration, suspendre la vitrine : « Ma vitrine » dit « suspendue ».
