# Rapport QA FE-004 – front (envoi de photos par URL présignée, page /vitrine/photos)

**Date :** 2026-12-22
**Commits examinés :** ed9997e/b49831b (validation, compression, XHR), f4cd283/ad82719 (composant et hook), 5ed9b78/8d15933 (page des photos), 6746854 (e2e, handoff), contre `origin/feat/FE-001-initialisation-frontend`
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 4 · MINEUR : 6 · Dépendance backend : 1 (rattachement)

Le périmètre d'envoi est complet et conforme au contrat. Le rattachement à la vitrine est impossible par construction du contrat (section 5) : il est hors de portée du frontend et n'entraîne pas le rejet. Les MAJEUR de FE-001 (M1 à M8) et de FE-002 restent ouverts et ne sont pas re-signalés ; FE-004 n'en aggrave aucun (M4 de FE-001, absence d'ErrorBoundary, s'applique à la nouvelle route lazy, sans aggravation).

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre |
|---|---|---|---|
| Validation, réduction, XHR | ed9997e | b49831b | oui |
| Composant et hook d'envoi | f4cd283 | ad82719 | oui |
| Page des photos, retrait, adaptateur | 5ed9b78 | 8d15933 | oui |
| e2e, handoff | 6746854 | n/a | n/a |

Échecs rejoués dans des copies jetables (`git archive` de chaque commit rouge) :
- ed9997e : 3 fichiers en échec (`Failed to resolve import "./compressImage"`, `./uploadToStorage`, `./validateImage`) ; 56 tests hérités verts.
- f4cd283 : 1 fichier en échec (`Failed to resolve import "./ImageUploader"`) ; 77 verts.
- 5ed9b78 : `9 failed | 104 passed`, plus `photoAttachment.test.ts` non résolu.

Identique au handoff. Aucun `skip`/`only`/`todo`. Entre f4cd283 et ad82719, le seul changement de test est un retypage d'un mock (`UploadOptions` au lieu d'un type en ligne, 6+/7-), sans effet sur les assertions (m5).

Mutations manuelles sur les fichiers modifiés (copie jetable, tests `src/features/media`) :
| Mutation | Résultat |
|---|---|
| `file` placé avant les `fields` | tué |
| suppression de la garde `!renewed` (boucle 403) | tué |
| seuil 5 Mo `>` en `>=` | tué |
| plus grand côté 2048 en 4096 | tué |
| suppression de `xhr.onabort` | tué |
| suppression de l'abort au démontage (`useImageUpload.ts:128`) | **survit** (M3) |
| intervalles d'interrogation constants au lieu de croissants | **survit** (M3) |
| `result.size >= file.size` en `>` | survit (cas d'égalité, négligeable) |
| `bitmap.close()` retiré, orientation | **aucun test** (M4) |

## 2. Résultats automatiques
| Vérification | Résultat |
|---|---|
| `npm ci` | OK (vulnérabilités signalées, identiques à FE-001 M6) |
| `npm run lint` | OK |
| `npm run typecheck` | OK |
| `npm run test:cov` | 11 fichiers, 118 tests verts ; 96,4 % lignes, 90,8 % branches ; `compressImage.ts` 58,1 % (lignes 25-43 non couvertes, M4) |
| `npm run build` | OK ; JS initial 91,1 Ko gzip (< 200 Ko) ; `ShopPhotosPage` (+ `ImageUploader`) 4,4 Ko gzip, chargé à la demande |
| `npm run api:check` | OK, aucun diff du client généré |
| `npx playwright test` | 2 verts (login, envoi de photo). Au premier essai, le `webServer` (build puis preview) a dépassé 120 s dans ma copie ; relancé avec un `vite preview` séparé, tout passe : problème d'environnement, pas du produit |
| Lighthouse mobile | non lancé (pas de serveur de prévisualisation mobile configuré) ; à faire |
| Fichiers partagés | `AppRoutes` (+2 lignes), `fr.json` (+53), `styles.css` (+54, ajouts en fin), `render.tsx` (+15, fonction ajoutée), `vite.config.ts` (+1) : aucune régression, les 56 tests hérités restent verts |

Exclusion `src/**/*Mocks.ts` de la couverture : sans risque. `mediaMocks.ts` ne contient que des exemples du schéma et des handlers MSW utilisés par les tests ; aucun code de production n'y est caché. Le trou de couverture réel est ailleurs (`browserResize`, M4).

## 3. Critères → tests
| Critère | Test | OK |
|---|---|---|
| Ordre upload-url, POST stockage, complete, interrogation | `ImageUploader.test.tsx` « envoie la photo en 4 étapes » (`calls` ordonné) | oui |
| `fields` puis `file` en dernier, sans `Authorization`, hors client API | idem + `uploadToStorage.test.ts` ; mutation « file en premier » tuée | oui |
| 409 `upload_missing` relancé puis erreur | `ImageUploader.test.tsx` étape 3 | oui |
| 422, 400, 403 : messages dédiés, « autre photo » | idem | oui |
| URL expirée redemandée, 403 stockage : une fois | idem étape 2 ; mutation « boucle » tuée ; le 2e 403 est laissé à l'utilisateur (Réessayer), pas de boucle automatique (`useImageUpload.ts:190-202`) | oui |
| Intervalle croissant, plafond | non testé avec les délais réels (tests avec `TIMING` forcé) | non (M3) |
| Abandon après 90 s, coupure passagère | idem étape 4 | oui |
| Arrêt au démontage | test présent, mais la mutation survit (M3) ; mon test exploratoire confirme que le signal est bien avorté (`ABORTED_ON_UNMOUNT true`) : le code est correct | partiel |
| Annulation XHR | `uploadToStorage.test.ts` + `ImageUploader.test.tsx` (signal avorté) | oui |
| Réduction : plus gros, échec, type refusé | `compressImage.test.ts` | oui |
| Réduction réelle (canvas, `close`, EXIF) | aucun test | non (M4) |
| 5 Mo exact, vide, HEIC | `validateImage.test.ts` | oui |
| aria-live, progressbar, focus de l'alerte, axe | `ImageUploader.test.tsx`, `ShopPhotosPage.test.tsx` | oui |
| Page : liste, compteur, limite 10, retrait, 422, 404, 500 | `ShopPhotosPage.test.tsx` (10 tests) | oui |
| Aucun POST `/shops/{id}/photos/` émis, aucune clé fabriquée | aucun appelant de production de `attachPhotoByKey`/`attachMediaToShop` (`grep` sur `src`) ; test « explique que le rattachement n'est pas encore possible » ; `photoAttachment.test.ts` | oui |

## 4. Problèmes

### [MAJEUR] M1 – Une erreur inattendue pendant l'envoi au stockage fige l'écran sur « Envoi en cours… »
- **Où :** `frontend/src/features/media/useImageUpload.ts:194-196` (`throw new Cancelled()` pour toute erreur qui n'est pas une `StorageUploadError`), avec `uploadToStorage.ts:41-55` (`xhr.open`/`xhr.send` lèvent dans l'exécuteur de la promesse, par exemple URL invalide, `SyntaxError` ou `InvalidStateError`).
- **Observé :** test exploratoire (copie jetable, supprimé) : un `uploader` qui rejette `new TypeError('Failed to execute open')` laisse `ALERT? undefined | STATUS: Envoi en cours… | cancel btn: true` après 500 ms. Aucune erreur affichée, aucun « Réessayer » ; seule l'annulation reste.
- **Attendu :** toute erreur autre qu'une annulation volontaire (signal avorté) doit aboutir à `StepFailure('storage', true)` et à une alerte avec « Réessayer ». Ne traiter en `Cancelled` que `kind === 'aborted'` ou `signal.aborted`.
- **Reproduire :** test Vitest avec `options={{ uploader: () => Promise.reject(new TypeError('x')) }}`, puis attendre ; `screen.queryByRole('alert')` est nul.

### [MAJEUR] M2 – Le contrôle des 5 Mo sur le fichier brut refuse les photos que la réduction rendrait acceptables (question posée au développeur)
- **Où :** `validateImage.ts:18` (appelée par `useImageUpload.ts:243` avant `prepare`) ; handoff §2 et §8-1.
- **Observé :** le handoff justifie la compression par « une photo de téléphone fait 3 à 8 Mo » et dit qu'elle « garantit de rester sous 5 Mo ». Or une photo de 6 Mo est refusée avant toute réduction : la compression ne sert qu'aux photos de 300 Ko à 5 Mo. Le cas qui motive la fonction est donc refusé.
- **Attendu :** ma réponse à la question : oui, assouplir. Garder le contrôle de type et de fichier vide sur le brut ; accepter le brut jusqu'à un plafond défensif (par exemple 20 Mo, pour borner la mémoire du décodage) ; appliquer les 5 Mo au fichier **après** réduction (`prepared`), et refuser avec le message « plus de 5 Mo » seulement si la réduction a échoué ou reste au-dessus. Le serveur reste l'autorité (400 `file_too_large`). À valider avec le produit.
- **Reproduire :** `validateImage(new File([new Uint8Array(6_000_000)], 'a.jpg', {type:'image/jpeg'}))` retourne `{ok:false, reason:'size'}`.

### [MAJEUR] M3 – Deux exigences ne sont pas protégées par les tests (mutations survivantes)
- **Où :** `useImageUpload.ts:32-36` (`DEFAULT_TIMING`) et `:128` (abort au démontage).
- **Observé :** les tests forcent `TIMING = { pollDelaysMs: [1, 1, 2], … }` ; rendre les intervalles par défaut constants (`[1000,1000,1000,1000,1000]`) ne casse aucun des 47 tests de `features/media`. Retirer `controller.current?.abort()` du nettoyage de démontage ne casse rien non plus (le garde `mounted` masque l'absence : timers d'attente et XHR continuent jusqu'à la prochaine étape). Le comportement actuel est correct (vérifié), mais une régression passerait.
- **Attendu :** un test avec timers simulés (`vi.useFakeTimers`) qui vérifie la suite 1 s, 1,5 s, 2,25 s, 3,4 s, 5 s, 5 s ; un test qui, après démontage en cours d'envoi, vérifie `signal.aborted` et l'absence de nouvel appel réseau.
- **Reproduire :** appliquer l'une des deux mutations ci-dessus, puis `npx vitest run src/features/media` (47 verts).

### [MAJEUR] M4 – `browserResize` (la compression réelle) n'est exécutée par aucun test
- **Où :** `compressImage.ts:25-43` (couverture 58,1 %, lignes 25-43 non couvertes) ; la couverture globale à 96,4 % masque ce trou.
- **Observé :** les tests injectent un faux `resize`. Rien ne vérifie `bitmap.close()` (présent dans le `finally`, lecture OK), le calcul d'échelle, le repli sur `null` sans canvas 2D, ni l'orientation EXIF. Lecture du code : `createImageBitmap(file)` sans option applique `imageOrientation: 'from-image'` dans les navigateurs récents, et le serveur applique `ImageOps.exif_transpose` (`backend/apps/listings/imaging.py:112`) : l'orientation est donc correcte dans les deux cas (original envoyé ou réduit). Non vérifié sur appareil (handoff §8-2). Pas de `createObjectURL` dans le code : aucune fuite d'URL d'objet.
- **Attendu :** un test unitaire avec `createImageBitmap`, `document.createElement('canvas')` et `toBlob` simulés qui vérifie : `close` appelé en cas de succès, d'absence de contexte et d'exception de `toBlob`, échelle 2048 pour une image 4096×3000, absence d'agrandissement pour une image plus petite ; plus un contrôle manuel Android/iOS pour l'orientation.
- **Reproduire :** `npm run test:cov`, ligne `compressImage.ts | 58.13 | … | 25-43`.

### [MINEUR] m1 – Perte du focus clavier au démarrage, à l'annulation et à la fin
`ImageUploader.tsx:56,60-78` : le sélecteur disparaît dès le démarrage (`picker` faux) ; l'élément focalisé est retiré et le focus tombe sur `body`. Même chose quand « Annuler » ou « Changer de photo » disparaît. Seule l'alerte d'erreur reçoit le focus. Donner le focus au bouton « Annuler » au démarrage, et à la région de statut ou au bouton « Changer de photo » à la fin.

### [MINEUR] m2 – Code mort `attachPhotoByKey`
`photoAttachment.ts:23` : exportée et testée, jamais appelée en production. C'est voulu (contrat), mais elle encode un format de clé `shops/<id>/…` que le front ne peut pas produire ; la supprimer ou la marquer clairement tant que le backend n'a pas tranché, pour éviter qu'on l'utilise avec une clé fabriquée.

### [MINEUR] m3 – L'utilisateur apprend que la photo ne sera pas rattachée après l'envoi
`ShopPhotosPage.tsx:122-123` : le composant d'envoi est proposé normalement, et la note `photos.attachUnavailable` n'apparaît qu'une fois la photo envoyée (plusieurs Mo consommés, objet stocké puis purgé par la règle `uploads/`). Afficher la note avant l'envoi, ou désactiver l'envoi tant que la dépendance backend n'est pas levée.

### [MINEUR] m4 – L'annulation n'interrompt pas les requêtes API en cours
`useImageUpload.ts:166,213,230` : `requestUploadUrl`, `completeMedia`, `fetchMedia` ne reçoivent pas le signal ; seuls l'envoi XHR et les attentes sont avortés. Après « Annuler », un `complete` déjà parti aboutit côté serveur (média créé puis non utilisé). Pas de fuite d'état côté interface (garde `Cancelled`), mais des requêtes inutiles sur réseau lent. Passer le signal à openapi-fetch.

### [MINEUR] m5 – Texte en dur et retypage d'un test entre rouge et vert
`mediaApi.ts:16,24,32`, `photoAttachment.ts:32`, `ShopPhotosPage.tsx:18` : `new Error('Réponse vide.')` hors `fr.json` (motif hérité de FE-001) ; à centraliser avec le suivi de `errors.ts`. Par ailleurs `ImageUploader.test.tsx` a été retypé dans le commit feat (ad82719) : sans effet sur les assertions, mais à éviter.

### [MINEUR] m6 – Réseau lent : pas de parcours mesuré
Aucun audit Lighthouse ni test Playwright avec réseau bridé. La taille du bundle (91,1 Ko, page 4,4 Ko) et la reprise par étape sont correctes par lecture et par tests ; la mesure reste à faire à l'intégration de FE-003/FE-005.

## 5. Dépendance backend : rattachement d'une photo à la vitrine (hors portée du frontend)
**Confirmé dans le code backend.**
- `backend/apps/shops/validators.py:17-19` : `PHOTO_KEY = ^shops/(?P<shop_id>\d+)/[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(jpg|jpeg|png|webp)$`.
- `backend/apps/shops/models.py:111-123` : `ShopPhoto` ne stocke que `storage_key`, sans lien vers un média.
- `backend/apps/listings/services.py:80` : clé d'envoi `uploads/<user_id>/<media_id>` ; `models.py:29` : variantes `media/<media_id>/<largeur>.webp`. Aucun format ne peut satisfaire `PHOTO_KEY`.
- `openapi/schema.yml:1310-1318` : « `key` = `shops/<id>/<fichier>`. Le téléversement du fichier lui-même est hors périmètre de cette tâche. »
- Côté front : aucun appelant de production du POST `/shops/{id}/photos/` ; `attachMediaToShop` rejette `AttachmentUnsupportedError` ; aucune clé n'est fabriquée. Conforme.

**Classement de la demande de changement de contrat :** MAJEUR côté backend (bloque le critère « photo visible sur la vitrine » de bout en bout, sans bloquer FE-004). À créer comme tâche de suivi backend avec les trois points du handoff §7.1 :
1. `PhotoCreateRequest.media_id` (uuid) accepté à la place de `key` : propriété du média, statut `ready`, 400 `photo_limit` inchangé, 404/422 pour média inconnu ou non prêt ; changement de schéma compatible (champ ajouté, `key` conservé) ou nouvelle version.
2. `Photo` (lecture, aussi dans `Shop.photos`) expose `media_id` et `variants` pour afficher les photos (la page n'affiche aujourd'hui que « Photo n »).
3. Documenter dans le schéma `photo_limit` (400), `shop_incomplete` (422), `not_owner`.

Côté front après livraison : seul `attachMediaToShop` et un bouton « Ajouter à ma vitrine » après `onReady` changent.

Autre point à suivre côté infrastructure : CORS du bucket pour la requête préalable `OPTIONS` du POST XHR (handoff §7.2), et `S3_PUBLIC_ENDPOINT` accessible au navigateur ; non vérifiable sans stockage réel.

## 6. Sécurité, accessibilité, contrat
- **Journalisation et stockage :** aucun `console.*`, `innerHTML`, `dangerouslySetInnerHTML`, `createObjectURL` ni `localStorage` dans `features/media` et `features/shop-photos`. `StorageUploadError` ne contient ni URL ni champs de politique. Le POST de stockage est hors client API : pas d'`Authorization` (vérifié par test).
- **Type MIME :** liste blanche JPEG/PNG/WebP avec rejet HEIC dédié, sur le type déclaré ; le serveur contrôle le type réel (BE-021). Le nom de fichier d'origine est envoyé dans le multipart (`file.name`) : il peut contenir des informations personnelles ; envisager un nom générique.
- **Accessibilité :** zone `role="status" aria-live="polite"` toujours montée ; `progressbar` avec `aria-valuenow/min/max` ; alerte focalisée en cas d'erreur ; tests axe sur l'uploader et la page ; textes dans `fr.json` (`media.*`, `photos.*`). Reste m1 (focus).
- **Contrat :** `api:check` sans diff ; seules les opérations du client généré sont appelées ; aucun champ inventé.

## 7. Tâches de suivi proposées
- M1 : traiter toute erreur d'envoi non annulée en échec « storage » relançable (test d'abord).
- M2 : décision produit sur le plafond brut ; déplacer le contrôle des 5 Mo après réduction.
- M3, M4 : tests des intervalles par défaut, de l'abort au démontage et de `browserResize` ; contrôle manuel EXIF sur Android et iOS.
- Backend : demande `media_id` + `variants` sur `Photo` + documentation des codes (section 5).
- m1 à m6 : lot de finition de l'interface.

VERDICT : APPROUVÉ — 0 BLOQUANT / 4 MAJEUR / 6 MINEUR — docs/qa/FE-004-front.md
