# Rapport QA FE-049 – front

**Date :** 2027-01-01
**Commit examiné :** ae4860c (base 897fdf8), branche `feat/FE-049-mise-en-ligne`
**VERDICT : REJETÉ**
BLOQUANT : 1 · MAJEUR : 3 · MINEUR : 9

Les contrôles automatiques sont verts. Le rejet tient à un seul cas : réponse **et** relecture
perdues à la mise en ligne, ce qui arrive dès qu'une coupure dure plus de quelques secondes.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat / fix | Ordre | Rouge rejoué (passation) |
|---|---|---|---|---|
| Photos | 7a92cd1 | dd715b8 | oui | 25 échecs, 3 passés (conforme) |
| Focus après retrait | a7b2091 | a37b530 | oui | non rejoué (mutation M17 : tué) |
| Mise en ligne | 734e071 | ba21af5 | oui | 35 échecs, 88 passés sur 5 fichiers (passation : 36 / 65 sur 4, liste non donnée) |
| QR | 0ed8c37 | cf12ee7 | oui | 16 échecs (conforme) |
| Photos publiques | 05fb98e, 83c5d28 | 7ba90df | oui | 11 échecs, 200 passés sur `shop-public` (passation : 12 / 217) |
| Correctifs visuels | 5e7a9c5, 531cd9d, a77fed4 | 9500665, 47d4ea0, c608701 | oui | non rejoué |

Tests existants : aucun affaiblissement constaté. Les attentes modifiées suivent les nouveaux
textes et la présence des photos. `photoAttachment.test.ts` disparaît avec l'adaptateur.
`ShopRealizationsPage.test.tsx` gagne seulement un chargement anticipé. Aucun `skip`.

## 2. Résultats automatiques
Copie `/opt/repo` de `fe049-node`, vérifiée identique à ae4860c (`frontend/`, `openapi/`, 0 écart).

| Vérification | Résultat |
|---|---|
| ESLint, Prettier, `tsc --noEmit`, `vite build` | sans erreur |
| Client régénéré | identique au fichier commité ; aucun changement d'API |
| Vitest complet avec couverture | 1757 passés, 86 fichiers ; 99,24 % lignes, 94,6 % branches ; aucun avertissement `act` |
| Second Vitest complet (charge machine ~23) | 1757 passés |
| Playwright complet | 350 passés (2,7 min) |
| Focus après retrait, répété | Playwright 100/100 (réalisations et photos) ; Vitest 5 × 75 |
| Bundle initial | 118,81 Ko gzip ; QR 2,52 Ko et photos 3,22 Ko différés ; `ShopDetails` 5,74 Ko |
| Stockage | aucune clé ajoutée ; ni photo ni jeton de QR (test et mutations M12, M13) |

### Instabilité de Vitest signalée
Deux suites lancées **en même temps** (charge ~28) : les deux coupées à 500 s, des dizaines
d'échecs répartis sur 14 à 15 fichiers, surtout hors du lot (connexion, `AppShell`, accueil,
création de vitrine). Dans les fichiers ajoutés par le lot : le test « double appui »
(`Publication.test.tsx`, attente par défaut d'1 s après navigation) les deux fois, et un test de
`ShopPhotosPage.test.tsx` à chaque fois, pas le même (`photo_limit`, redirection sans session).
`photo_limit` répété 61 fois seul : vert. **Conclusion : la charge**, pas un défaut propre au lot.
La base n'a pas été soumise à la même charge.

### Mutations (copie `/opt/mut`)
| Mutant | Résultat |
|---|---|
| M1 relecture après réponse perdue (mise en ligne) ; M16 409 non relu | tués (3 ; 2) |
| M2 garde du double appui | tué (1) |
| M3 pas de relecture sur 422 | **survit** |
| M4 `details.missing` ignoré | tué (1) |
| M5 dernière photo non protégée | tué (2) |
| M6 pas de rattachement après envoi ; M7 sans relecture | tués (9 ; 1) |
| M8 motif de secours | tué (1) |
| M9 QR sans relecture ; M10 version non comparée ; M12 QR en cache | tués (1) |
| M11 404 au retrait ; M13 photos hors ligne ; M14 `invalid_order` | tués (1 ; 2 ; 1) |
| M15 effet de focus sans condition `open` | survit : équivalent |
| M17 focus donné avant la fermeture | tué (2) |
| M18 doublon d'affichage à l'ajout non filtré | **survit** |

## 3. Critères
| # | Critère | Tests | OK |
|---|---|---|---|
| 1 | Photos | `ShopPhotosPage.test.tsx`, `media-upload.spec.ts` | oui, sauf MAJEUR 2 |
| 2 | Mise en ligne | `Publication.test.tsx`, `mise-en-ligne.spec.ts` | **non** (BLOQUANT 1) |
| 3 | Après la mise en ligne | idem (confirmation, partage) | oui |
| 4 | États | idem | oui, sauf MAJEUR 3 |
| 5 | QR | `ShopQrPage.test.tsx`, feuille imprimée | oui, sauf MAJEUR 1 |
| 6 | Textes | `BecomePro`, `ShopDesign`, `ShopPage` | oui (MINEUR 2) ; plus de « bientôt » faux, cohérent avec FE-044 |
| 7 | Focus | deux e2e à minuteries immédiates | oui, cause traitée (nettoyage de `useModal` avant l'effet) |
| 8 | Réseau lent | tests d'envoi, rejeu, réponse perdue | partiel (BLOQUANT 1, MAJEUR 1 et 2) |
| 9 | Rendu | e2e « écrans de FE-049 », captures regardées | oui |
| 10 | Page publique | `ShopPhotoGallery.test.tsx`, `photos-vitrine.spec.ts` | oui, sauf MINEUR 3 |

Regardé sur captures : 360 px clair et sombre, 1280 px, 200 %, feuille imprimée (PNG et PDF A4 :
une page, nom, QR, « Scannez pour voir notre vitrine », marque). La fenêtre de renouvellement à
200 % défile ; elle n'est pas rognée.

**Miniature de 600 sur écran dense** (360 px, densité 3, 978 px physiques affichés) : comparée à la
1200, la différence se voit sur les traits fins et le très petit texte, en regardant côte à côte
pixel à pixel ; elle est très légère. Image de synthèse, pas la chaîne de miniatures du serveur.

## 4. Problèmes

### [BLOQUANT 1] Mise en ligne réussie, réseau coupé : l'écran affirme « pas encore en ligne » et ne relit jamais
- **Où :** `frontend/src/features/shop/usePublish.ts:57-60` (relecture unique) et `:67-73` (`onError` sans invalidation).
- **Observé :** le serveur met la vitrine en ligne, la réponse et la relecture échouent. Huit secondes après le retour du réseau, avec ou sans événement `online`, aucune relecture : « Votre vitrine n'est pas encore en ligne. Vous seul la voyez. » alors que nom, téléphone et position éventuelle sont publics. Constaté sous Chromium et jsdom.
- **Attendu :** ne rien affirmer quand l'état est inconnu (« nous ne savons pas encore »), relire au retour du réseau ou sur un geste, puis dire « en ligne ».
- **Reproduire :** §9 étape 12 de la passation ; son attendu (« au retour, l'écran doit dire en ligne ») est faux aujourd'hui. Sonde : dans `activate`, passer la vitrine à `active` puis couper ; faire échouer `GET mine/` pendant la coupure.
- **Atténuation :** un nouvel appui sur le bouton reçoit 409, relit et affiche la confirmation.
- **Test manquant :** réponse perdue **et** relecture en échec.

### [MAJEUR 1] Renouvellement du QR, même cas : l'ancien code révoqué reste affiché et imprimable
- **Où :** `features/shop-qr/useQr.ts:44-52`.
- **Observé :** serveur en version 2, réponse et relecture perdues, « Annuler » : l'ancien code reste à l'écran et sur la feuille, « Imprimer » actif, aucune alerte, aucune relecture après le retour du réseau.
- **Attendu :** ne plus présenter ce code comme valable tant que la version n'est pas relue. Sinon le commerçant peut imprimer et afficher un QR mort.

### [MAJEUR 2] Rattachement réussi, réseau coupé : « Aucune photo » puis doublon possible
- **Où :** `features/shop-photos/usePhotos.ts:82-85`, `AddPhoto.tsx:76-79`.
- **Observé :** serveur : 1 photo. Après « Changer de photo », réseau revenu : « Aucune photo pour l'instant ». Reprendre la même image crée un second média, donc un doublon.
- **Attendu :** relire la vitrine (au retour du réseau, et avant d'abandonner la photo en attente). « Réessayer l'ajout » seul est correct.
- BLOQUANT 1 et MAJEUR 1 et 2 ont la même cause et peuvent se corriger ensemble.

### [MAJEUR 3] Compte remis en client : promesse fausse sur une vitrine suspendue
- **Où :** `i18n/fr.json`, `shop.notPro` ; `features/shop/ShopPage.tsx` (`NotProNotice`).
- **Observé :** sous « Votre vitrine est suspendue », l'écran dit « Vous pouvez toujours […] la mettre en ligne ». C'est impossible (seul un modérateur lève la suspension). Même phrase quand la photo manque et que la mise en ligne est bloquée.
- **Attendu :** texte selon l'état de la vitrine (critère 4).

### MINEUR
1. Retrait dont la réponse est perdue, puis « Annuler » : la photo retirée reste affichée (2 affichées, 1 sur le serveur) ; `usePhotos.ts:106-117`. Reproduit. Lu seulement : après un ordre enregistré sans réponse, « Annuler l'ordre » annonce « L'ordre enregistré est rétabli » avec l'ancien ordre (`PhotoManager.tsx`).
2. `fr.json`, `shop.becomePro.hidden` : deux « : » dans la même phrase.
3. Visite répétée (copie du téléphone sans photos) : la section « Photos de la vitrine » s'insère après la réponse et pousse la suite (`usePublicShop.ts:15`). Reproduit : hauteur 900 puis 1009 px.
4. Vue en grand : le retour Android quitte la vitrine au lieu de fermer la fenêtre (`PhotoViewer.tsx`). Reproduit avec `goBack`. Pas de balayage ; les boutons en tiennent lieu.
5. (Lu) Session à reconnecter : le bouton de mise en ligne (`Publication.tsx:128-138`) et « Télécharger » (`QrPanel.tsx`) ne deviennent pas « Se reconnecter ».
6. (Lu) QR renouvelé depuis un autre onglet ou appareil : la page ouverte garde et imprime l'ancien (`useQr.ts:33`).
7. (Lu) Page quittée pendant un renouvellement : `setQueryData` recrée l'entrée avec la durée par défaut, le jeton reste 5 minutes en mémoire (`useQr.ts:54-57`). Après `media_failed`, l'ancienne alerte reste pendant l'envoi suivant (`AddPhoto.tsx:45-49`).
8. Deux gardes sans test : relecture sur 422 (`usePublish.ts:69-70`, M3) et filtre du doublon à l'ajout (`usePhotos.ts:87-88`, M18).
9. Passation §9 incomplète : étape 12 fausse (BLOQUANT 1) ; étape 13 sans création du compte d'administration (`make superuser`) ni connexion par code ; aucun essai du compte remis en client, ni de la dernière photo avec deux onglets, ni de l'application construite et installée (service worker, impression) ; sur téléphone en HTTP local, dire que partage natif et copie du lien ne sont pas représentatifs.

## 5. Tâches de suivi
- Contact de l'équipe (FE-042) à relier aux trois « adressez-vous à l'équipe ».
- Photos dans les listes de vitrines : à demander au backend (passation §7).
- Vitrine restée `registered` : « Tout est prêt » puis refus 409 sans issue (lu ; cas rare).

## Contrôles non faits
Vrai serveur, vrai stockage et vraies miniatures (essai à part) ; téléphone réel, scan, imprimante,
lecteur d'écran, réseau 2G/3G ; Lighthouse ; `npm audit` (appel externe) ; Stryker ; `schemathesis`
et backend (aucun changement) ; deux onglets réels (états périmés simulés ou lus).

## Conditions d'exécution
`fe042-node` avait des processus de test au lancement de Playwright et du double Vitest : la consigne
d'attente n'a pas été respectée ces deux fois. Playwright est vert malgré cela. La double suite a
chargé la machine environ 8 minutes ; des échecs de FE-042 sur cette période (vers 04:06-04:15)
seraient à relancer.
