# Handoff FE-049 – Photos de présentation, mise en ligne et QR de la vitrine

**Branche :** feat/FE-049-mise-en-ligne (depuis main 55e5c67)
**Statut :** PRÊT POUR QA (seconde passe, après le rejet de la première revue : §12)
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

Dernier commit de code : `45f1e54` (retouches après la contre-revue, §13).

| Contrôle | Résultat |
|---|---|
| ESLint, Prettier, `tsc --noEmit` | sans erreur |
| Client d'API régénéré | identique au fichier commité ; aucun changement d'API |
| `vite build` | réussi ; JS initial 120,03 Ko gzip (119,80 à la contre-revue) |
| Vitest complet avec couverture | `1908 passed (1908)`, 90 fichiers, aucun avertissement `act` ; 99,23 % des lignes, 94,67 % des branches |
| Playwright complet | `363 passed` |

L'échec intermittent de `client.test.ts` (« 401 arrivé après l'échec du refresh »), vu après la première revue, venait de l'arrondi corrigé au §13.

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
2. Dans `backend/.env`, vérifier : `PUBLIC_BASE_URL=http://localhost:5173` (adresse encodée dans le QR), `S3_PUBLIC_ENDPOINT_URL` et `MEDIA_PUBLIC_BASE_URL` joignables par le navigateur (`localhost:9000`). Pour scanner avec un téléphone, remplacer `localhost` par l'adresse de la machine sur le réseau local partout et lancer Vite avec `--host`. En HTTP sur le réseau local, le partage natif et la copie du lien ne sont **pas représentatifs** (le navigateur les réserve aux contextes sûrs).
3. `cd frontend && VITE_DEV_API_TARGET=http://localhost:8001 npm run dev`.
4. Se connecter avec un numéro neuf ; lire le code : `docker compose exec worker tail -n1 /tmp/boutik224-dev-sms.jsonl` depuis `backend/` (essayer `api` si le fichier n'est pas dans `worker`).
5. Profil → « Présenter mon activité » : créer la vitrine **sans** métier ni quartier.
6. « Ma vitrine » : trois lignes manquent (métier, quartier, photo) ; le bouton est désactivé.
7. « Ajouter une photo de présentation » : envoyer une photo de téléphone, puis une seconde. Attendu : « 2 photos sur 10 », miniatures visibles. Échanger l'ordre et enregistrer ; recharger : l'ordre tient. Si les miniatures n'arrivent pas, vérifier le `worker` et le CORS de MinIO.
8. Compléter métier et quartier, revenir : « Tout est prêt. » → « Mettre ma vitrine en ligne ».
9. « Voir la page publique » dans une fenêtre privée : la première photo est en tête, les autres suivent et s'ouvrent en grand ; le bouton retour ferme la vue en grand sans quitter la vitrine. Vérifier dans les outils du navigateur que le service de médias répond (`MEDIA_PUBLIC_BASE_URL`).
10. Photos : retirer jusqu'à une seule ; « Retirer » devient indisponible. Dernière photo avec deux onglets : avec deux photos, ouvrir `/vitrine/photos` dans deux onglets, retirer la photo 1 dans le premier, puis la photo 2 dans le second. Attendu : refus expliqué, la photo 2 reste.
11. « Mon QR code » : télécharger, imprimer en PDF, scanner (il doit ouvrir la vitrine). Renouveler, puis rouvrir l'ancienne adresse du QR : 404 ; la nouvelle ouvre la vitrine ; le lien court `/s/<code>/` marche toujours. Avec deux onglets sur « Mon QR code » : renouveler dans l'un, revenir sur l'autre, le nouveau code s'affiche.
12. Réponse perdue : avec une autre vitrine neuve et complète, mettre le réseau en « 3G lent » (outils du navigateur), appuyer sur « Mettre ma vitrine en ligne », puis passer « Hors connexion » pendant « Mise en ligne… ». Attendu, après quelques secondes : « Mise en ligne à vérifier », **jamais** « pas encore en ligne » affirmé ni bouton de mise en ligne. Remettre le réseau : l'écran relit seul et dit ce que le serveur a réellement (en ligne, ou le bouton revient). Même essai pour le renouvellement du QR (l'ancien code disparaît), l'ajout et le retrait d'une photo. Selon le navigateur, passer hors connexion peut ne pas couper la requête déjà partie : elle aboutit alors normalement.
13. Suspension. Aucun écran ne suspend encore une vitrine (ni l'application, ni `/admin/`) : créer un administrateur avec `make superuser` (à la racine), puis obtenir un jeton par code :
    - `curl -s localhost:8001/api/v1/auth/otp/ -H 'Content-Type: application/json' -d '{"phone":"<numéro admin>"}'` (noter `challenge_id`) ;
    - lire le code comme à l'étape 4 ;
    - `curl -s localhost:8001/api/v1/auth/verify/ -H 'Content-Type: application/json' -d '{"phone":"<numéro admin>","code":"<code>","challenge_id":"<id>","device_id":"<uuidgen>"}'` (noter `access`) ;
    - `curl -s localhost:8001/api/v1/backoffice/moderation/actions/ -H 'Authorization: Bearer <access>' -H 'Content-Type: application/json' -d '{"target":"shop","target_id":<id de la vitrine>,"action":"suspend","reason":"other","note":"essai"}'`.

    « Ma vitrine » dit alors « suspendue ».
14. Compte remis en client (administration `/admin/`, rôle du compte à « client », motif obligatoire) : sur « Ma vitrine », le texte « n'est pas professionnel » correspond à l'état de la vitrine (pas encore en ligne avec ou sans photo, en ligne, suspendue, fermée).
15. Application construite et installée : `cd frontend && npm run build && VITE_DEV_API_TARGET=http://localhost:8001 npm run preview` (port **4173** ; sans la variable, le proxy vise le port 8000). Dans `backend/.env`, mettre alors `PUBLIC_BASE_URL=http://localhost:4173` et redémarrer l'API, sinon le QR mène au serveur de développement ; si l'envoi d'une photo est refusé, vérifier que le CORS du stockage admet l'origine `http://localhost:4173`. Installer l'application depuis le navigateur, puis refaire 9 et 11 : service worker (vitrine déjà vue consultable hors ligne) et impression de la feuille du QR depuis l'application installée.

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


## 12. Réponse à la revue QA (`docs/qa/FE-049-front.md`)

Commits : `0d8f76c` (`test`), `830e385` (`fix`).

**Mécanisme commun (BLOQUANT 1, MAJEUR 1 et 2, MINEUR 1)** : `lib/useDoubt.ts` et `components/ui/DoubtNotice.tsx`. Quand la réponse d'une écriture puis la relecture sont perdues, un « doute » est posé dans le cache de la session (il suit d'une page à l'autre). Il est levé par la prochaine lecture réussie. L'écran relit au retour du réseau, au retour sur l'écran, en revenant sur la page et par « Vérifier » ; aucune répétition automatique (test : nombre de lectures stable).

| Écriture | Pendant le doute |
|---|---|
| Mise en ligne | « Mise en ligne à vérifier », statut « À vérifier », ni bouton de mise en ligne, ni « pas encore en ligne », ni partage ; la page du QR dit la même chose |
| Renouvellement du QR | Ni code, ni feuille d'impression, ni « Télécharger », « Imprimer » ou « Renouveler » |
| Ajout de photo | Ni compte ni « aucune photo », champ d'envoi caché ; si la photo n'est pas arrivée, « Réessayer l'ajout » renvoie le même média |
| Retrait, ordre | Fenêtre fermée, boutons des photos désactivés, plus d'« Annuler » sur un état inconnu |

Quand la relecture réussit, le retrait et l'ordre perdus sont aussi reconnus (succès si la photo a disparu, ou si l'ordre est celui demandé).

| Réserve | Correction |
|---|---|
| MAJEUR 3 | `shop.notPro` a un texte par état (`pending`, `pendingNoPhoto`, `active`, `suspended`, fermée) |
| MINEUR 2 | Ponctuation (`shop.present.hidden` : le rapport le nomme `shop.becomePro.hidden`) |
| MINEUR 3 | La copie du téléphone garde le **nombre** de photos (aucune photo) : les places sont prises avant la réponse |
| MINEUR 4 | La vue en grand est une entrée d'historique : « retour » la ferme ; « Fermer » appuyé deux fois ne recule qu'une fois |
| MINEUR 5 | « Se reconnecter » sur la mise en ligne et « Télécharger » |
| MINEUR 6 | QR relu au retour sur la page et au retour du réseau |
| MINEUR 7 | Page quittée : le jeton n'est pas réécrit dans le cache ; un nouveau choix de fichier retire l'ancienne alerte |
| MINEUR 8 | Deux tests ; chacun échoue quand on retire sa garde (vérifié par mutation) |
| MINEUR 9 | §9 réécrit |
| Test « double appui » | Cause : 1,5 s de réponse simulée et des écrans chargés à la demande, contre une attente de 1 s. La réponse est désormais libérée par le test et les écrans chargés d'avance ; aucun délai allongé (`test` à 15 s et attente à 5 s supprimés) |

**Preuve de l'échec initial** (avant le code) : `27 failed | 87 passed (114)` sur les quatre fichiers touchés.

**Autre changement nécessaire** : sur « Ma vitrine », une relecture manquée ne remplace plus toute la page par l'erreur quand la vitrine est déjà lue (le 403 continue de le faire). Sans cela, « Vérifier » hors ligne effaçait l'écran.

**Choix à confirmer**
1. Pendant un doute sur la mise en ligne, le partage et l'accès à la vue publique sont retirés.
2. Un doute sur une photo met aussi « Ma vitrine » en « À vérifier » (même vitrine, même lecture).
3. Les places des photos attendues sont des carrés neutres, sans animation.

**Limites**
- Si la relecture réussit alors que le serveur traite encore l'écriture, l'écran montre l'état d'avant, avec l'erreur.
- La galerie des réalisations n'utilise pas ce mécanisme (non demandé).
- La vue en grand reste ouverte après un rechargement de la page.
- Retour du téléphone vérifié avec `goBack` de Chromium, pas avec le geste Android ; coupure réelle non essayée.

## 13. Retouches après la contre-revue

`origin/main` (FE-042) est fusionné (372df68). Commits : `388c78c` (`test`), `45f1e54` (`fix`).

| Point | Correction |
|---|---|
| 1 | §9 : `note` dans la suspension, cible du proxy, port 4173 (étapes 13 et 15). Toujours non exécuté par le développeur |
| 2 | « Aide et contact » (`/aide#contact`, sujet « Ma vitrine ») sur la vitrine suspendue et la photo impossible |
| 3 | Lecture en échec : les places vides des photos sont retirées |
| 4 | « Vérifier » hors ligne : « Pas de connexion… », sans lecture |
| 5 | Doute levé sur les photos : résultat annoncé (retirée ou non, ordre enregistré ou non, ajoutée ou non), focus au titre. Sur le QR : renouvelé ou inchangé, avec le focus |
| 7 | Tests de `visibilitychange` et du 403 ; chacun échoue sans sa garde (mutation) |
| 8 | Voir ci-dessous |
| Aide (FE-042-a) | Fiche `docs/tasks/FE-042-a.md` à jour |
| 6 | Accepté en l'état |

**Renvoi du refresh (FE-014).** `client.ts` arrondit désormais le temps écoulé par défaut, et `createSendClock` (`resend.ts`) ne rend jamais moins qu'à la lecture précédente : l'attente d'un créneau noté ne dépasse plus l'écart prévu. La fenêtre de 35 s, les sept envois et les écarts sont inchangés ; un temps qui ne recule pas ne peut que raccourcir la fenêtre. Tests avec horloges simulées (échec en 0, 0,4, 0,6 et 1,5 ms ; horloge reculée de 50 ms). **Non traité** : après un `Retry-After` de 3 s exactement, l'arrondi supérieur de `afterFailure` (attente imposée par le serveur) peut encore dépasser 3 s d'une fraction et laisser le renvoi à la demande suivante.

**Preuve de l'échec initial** : `21 failed | 242 passed (263)` sur les fichiers touchés, plus le test de redirection vu en échec à part. Les tests des gardes déjà justes (point 7, gardes n1 de l'aide) passaient d'emblée : vérifiés par mutation.

**Tests existants modifiés** : « remis en client sans photo » admet le lien vers l'aide (et lui seul) ; l'aide ne refuse plus le mot « imprimer », le QR existant désormais.
