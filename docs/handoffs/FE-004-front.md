# Handoff FE-004 – Envoi de photos (médias) et photos de la vitrine

**Agent :** frontend-react
**Branche :** feat/FE-004-medias-photos (depuis `origin/feat/FE-001-initialisation-frontend`)
**Statut :** PRÊT POUR QA (périmètre d'envoi complet) — **rattachement d'un média à la vitrine BLOQUÉ par le contrat** (voir §7, demande au backend)

## 1. Critères d'acceptation
- [x] Composant `ImageUploader` + hook `useImageUpload`, indépendants de l'écran vitrine (`src/features/media/`).
- [x] Sélection de fichier et prise de vue (`accept="image/jpeg,image/png,image/webp"`, `capture="environment"`). Contrôle client : JPEG/PNG/WebP, 5 Mo max, fichier vide ; HEIC/HEIF refusé avec message dédié (le serveur le refuse : BE-021 H3 / BE-021-a).
- [x] Étape 1 `POST /media/upload-url/` ; étape 2 POST multipart direct vers `upload.url` (tous les `fields` dans l'ordre, `file` en dernier, **sans `Authorization`**, hors client API, XHR) avec progression `upload.onprogress` et annulation ; étape 3 `POST /media/{id}/complete/` ; étape 4 `GET /media/{id}/` jusqu'à `ready`/`failed`.
- [x] Erreurs : 409 `upload_missing` (relances automatiques puis erreur + Réessayer), 422 `invalid_image`, 400 `file_too_large`, 403 `not_professional` (messages français, « Choisir une autre photo »), 429/5xx/réseau (Réessayer à l'étape fautive).
- [x] URL présignée expirée : redemandée si `expires_in` (moins 5 s) est dépassé au moment de réessayer, et automatiquement (une fois) sur un 403 du stockage.
- [x] Interrogation à intervalle croissant (1 s, 1,5 s, 2,25 s, 3,4 s, plafond 5 s), abandon après 90 s (erreur + Réessayer), tolérance aux coupures passagères, arrêt au démontage et à l'annulation.
- [x] Miniature : `<img srcset="…/200.webp 200w, …/600.webp 600w" sizes loading="lazy">` avec `width`/`height` du média.
- [x] Page `/vitrine/photos` (route protégée, chargée à la demande) : `GET /shops/mine/`, liste, compteur « n photos sur 10 », retrait avec confirmation (`DELETE`), 422 (dernière photo d'une vitrine active) expliqué, message de limite à 10, squelette, erreur + Réessayer, absence de vitrine (404).
- [x] Accessibilité : libellés, zone `role="status" aria-live="polite"` (progression), `progressbar` avec `aria-valuenow`, focus donné à l'alerte d'erreur, tests vitest-axe.

## 2. Choix : compression côté client = OUI (au mieux)
- Pourquoi : sur réseau lent, une photo de téléphone (3 à 8 Mo) est le principal coût ; et cela garantit de rester sous les 5 Mo du serveur sans refuser l'utilisateur.
- Comment : `createImageBitmap` + canvas, plus grand côté 2048 px (= taille de la copie maîtresse conservée par le serveur, BE-021-a H5 : rien de conservé n'est perdu), WebP qualité 0,85 si le navigateur sait l'encoder. Le `content_type` et la `size` envoyés à l'étape 1 sont ceux du fichier réduit.
- Garde-fous : ignorée sous 300 Ko ; l'original est envoyé si la réduction échoue, n'est pas plus légère ou produit un type non accepté. Limite connue : une photo > 5 Mo que le navigateur ne sait pas réduire est refusée par la validation (message « plus de 5 Mo »)... la validation s'applique au **fichier choisi**, avant réduction : une photo de 6 Mo est donc refusée même si elle serait réduite à 1 Mo. À trancher avec le produit (voir §8).

## 3. Plan de test (écrit avant le code)
| # | Cas | Fichier |
|---|-----|---------|
| 1 | Types acceptés, 5 Mo exact/+1, vide, HEIC (type et extension), types refusés | `validateImage.test.ts` |
| 2 | Petites images intactes, version réduite, original conservé (plus gros / null / exception / type refusé), 2048 px | `compressImage.test.ts` |
| 3 | POST multipart : champs dans l'ordre, `file` dernier, pas d'en-tête ; progression ; refus 403 ; réseau/délai ; annulation | `uploadToStorage.test.ts` |
| 4 | Parcours complet (ordre des appels, corps de l'étape 1, formulaire envoyé au stockage, pas d'`Authorization`, srcset), capture, refus client sans réseau (gif, heic, > 5 Mo), version réduite, progression aria-live + annulation, focus de l'alerte, axe | `ImageUploader.test.tsx` |
| 5 | Étape 1 : 403/429/500 ; Réessayer | idem |
| 6 | Étape 2 : Réessayer sans nouvelle URL, URL expirée (`expires_in`), 403 stockage → nouvelle URL, refus persistant | idem |
| 7 | Étape 3 : 409 relancé, 409 persistant, 422/400/403 | idem |
| 8 | Étape 4 : `failed` + Réessayer, délai maximal, coupure passagère, arrêt au démontage | idem |
| 9 | Contrat actuel : POST `{key}`, 400 `photo_limit`, média non rattachable, DELETE 204 / 422 | `photoAttachment.test.ts` |
| 10 | Page : redirection, squelette + axe, 404, 500 + Réessayer, limite de 10, retrait (confirmation, renoncer, 422, réseau), note de non-rattachement | `ShopPhotosPage.test.tsx` |
| 11 | Parcours navigateur (Pixel 5), API et stockage simulés (`page.route`, y compris la requête préalable CORS) | `e2e/media-upload.spec.ts` |

## 4. Preuve de l'échec initial (ROUGE)
Commit `test(media): validation, compression et envoi vers le stockage` :
```
 FAIL  src/features/media/compressImage.test.ts
 Error: Failed to resolve import "./compressImage" ... Does the file exist?
 FAIL  .../uploadToStorage.test.ts   FAIL  .../validateImage.test.ts
```
Commit `test(media): composant d'envoi d'image…` : `Failed to resolve import "./ImageUploader"`.
Commit `test(shop-photos): …` : `Failed to resolve import "./photoAttachment"` et 9 échecs de la page (route `/vitrine/photos` absente → redirection).

## 5. Résultat final (VERT)
```
npm test          : 118 tests verts (+62 pour FE-004)
npm run test:cov  : 96,6 % lignes, 90,9 % branches (seuils 80 %)
npm run lint / typecheck / api:check : OK (schéma inchangé, aucun diff du client généré)
npm run build     : JS initial 91 Ko gzip ; ShopPhotosPage (+ ImageUploader) 4,4 Ko gzip, chargée à la demande
npx playwright test : 2 verts (login, envoi de photo)
```

## 6. Écrans et fichiers
- `src/features/media/` : `validateImage`, `compressImage`, `uploadToStorage` (XHR), `mediaApi` (client généré), `useImageUpload` (machine à états), `ImageUploader`, `mediaMocks.ts` (exemples du schéma pour MSW).
- `src/features/shop-photos/` : `photoAttachment.ts` (adaptateur isolé), `ShopPhotosPage.tsx`.
- Route `/vitrine/photos`, textes `media.*` et `photos.*` dans `fr.json`.
- **Fichiers partagés modifiés (minimum)** : `src/routes/AppRoutes.tsx` (1 import lazy + 1 route : conflit trivial possible avec FE-002/FE-003), `src/i18n/fr.json` (2 sections ajoutées en fin), `src/styles.css` (classes ajoutées en fin), `src/test/render.tsx` (ajout de `renderWithServices`), `vite.config.ts` (exclusion `*Mocks.ts` de la couverture). Couche API (`src/api/*`) **non modifiée** ; messages propres au parcours (`photo_limit`, `shop_incomplete`, `not_owner`) gardés dans `fr.json`/la page pour ne pas toucher `errors.ts` (à rapatrier plus tard).

## 7. Contrat : écarts et demandes au backend
### 7.1 BLOQUANT — rattacher un média à la vitrine
Vérifié dans le code : `PhotoCreateRequest.key` est validé par `PHOTO_KEY = ^shops/<id>/<fichier>.(jpg|jpeg|png|webp)$` (`apps/shops/validators.py`) et `ShopPhoto` ne stocke que `storage_key`. Les médias BE-021 sont identifiés par `media_id` (clés `uploads/<user>/<id>` puis `media/<uuid>/<w>.webp`) ; **aucun champ ne relie les deux**, et `Photo` (lecture) n'expose qu'une `key`, sans URL affichable. Fabriquer une clé `shops/<id>/<uuid>.webp` passerait la validation mais pointerait vers un objet inexistant : refusé.
Conséquence : l'UI envoie et affiche la photo, puis indique « l'ajout à la vitrine n'est pas encore disponible » (`role="note"`) ; aucun appel `POST /shops/{id}/photos/` n'est fait. `attachMediaToShop` (adaptateur) rejette `AttachmentUnsupportedError`.
**Demande au backend (à ajouter à la section « Demandes au backend ») :**
1. `PhotoCreateRequest` accepte `media_id` (uuid) à la place de `key` : le serveur vérifie que le média appartient à l'utilisateur, est `ready`, puis crée `ShopPhoto` lié au média (FK ou copie des variantes), 400 `photo_limit` inchangé, 404/422 pour un média inconnu/non prêt.
2. `Photo` (lecture, aussi dans `Shop.photos`) expose `media_id` et `variants` (URL 200/600/1200) pour afficher les photos existantes ; aujourd'hui la page ne peut montrer qu'« Photo n » sans image.
3. Documenter dans le schéma les codes `photo_limit` (400) et `shop_incomplete` (422), `not_owner`.
Après régénération du client, seul `attachMediaToShop` (et la page : bouton « Ajouter à ma vitrine » après `onReady`) change.

### 7.2 CORS du stockage
- Le POST navigateur vers le stockage est inter-origine et, parce qu'on écoute `upload.onprogress`, **le navigateur envoie une requête préalable `OPTIONS`**. Le bucket doit donc autoriser l'origine de la PWA, les méthodes `POST` (et `OPTIONS`) et les en-têtes ; exposer `ETag` n'est pas nécessaire. Essai : le MinIO de dev (déjà lancé sur :9000) répond 204 à un `OPTIONS` avec `Access-Control-Allow-Origin` (origine renvoyée) et `Allow-Methods: POST` : OK en développement. **À configurer pour S3/production.** Aucun envoi réel n'a été fait (il demande l'API et un compte pro ; la pile appartient à d'autres tâches).
- Hypothèse du schéma : l'exemple `upload.url` est le bucket (`https://s3.example/boutik224-media`) ; si l'URL de dev pointe un hôte interne (`minio:9000`) inaccessible du navigateur, l'envoi échouera : à vérifier côté configuration (`S3_PUBLIC_ENDPOINT`).

### 7.3 Autres remarques
- Le schéma documente 403 `not_professional` sur `upload-url` et `complete` ; l'UI interdit donc l'envoi aux autres rôles (message). Pas encore de garde de rôle avant d'afficher la page (le profil `role` pourrait masquer le composant) : à décider avec le produit.
- `complete` après un média `failed` : on rappelle `complete` (reprise « failed → uploaded » de BE-021-a n3, `storage_error`). Pour un échec de décodage, le serveur répondra sans doute encore `failed` : l'utilisateur voit l'erreur et peut choisir une autre photo (« Réessayer » le permet seulement en pratique).

## 8. Questions / dette
1. Validation des 5 Mo sur le fichier choisi, avant réduction : voulez-vous accepter jusqu'à ~15 Mo bruts et laisser la réduction faire passer sous 5 Mo ? (plus confortable pour les photos de téléphone ; refuser seulement si la réduction échoue).
2. Vérifier sur appareil réel (Android/iOS) : `capture`, `createImageBitmap` (orientation EXIF des photos portrait : `imageOrientation: 'from-image'` est le défaut moderne ; non testé en jsdom), encodage WebP (iOS Safari < 17 retombe sur PNG → original conservé).
3. Hors ligne : l'envoi nécessite le réseau ; l'erreur réseau le dit (« Pas de connexion… »), pas de file d'attente d'envoi.
4. Pas de compteur « Retry-After » (comme FE-001).

## 9. Commits
- test(media): validation, compression et envoi vers le stockage (rouge)
- feat(media): validation, réduction côté client et envoi XHR vers le stockage
- test(media): composant d'envoi d'image, étapes, erreurs, expiration, interrogation (rouge)
- feat(media): composant et hook d'envoi d'image (URL présignée, progression, confirmation, miniatures)
- test(shop-photos): rattachement par clé, retrait, limite de 10 photos, page des photos (rouge)
- feat(shop-photos): page « Photos de ma vitrine » (/vitrine/photos), retrait, limite, adaptateur de rattachement isolé
- test(e2e) / docs(front) : parcours Playwright d'envoi de photo, handoff FE-004
