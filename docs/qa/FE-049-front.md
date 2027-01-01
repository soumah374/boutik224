# Rapport QA FE-049 – front

**Date :** 2027-01-01
**Commit examiné :** 602a564 (seconde contre-vérification)
**VERDICT : APPROUVÉ** (seconde contre-vérification du 2027-01-01, dernière section)
BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 5

## Première revue (ae4860c, base 897fdf8) : REJETÉ, 1 BLOQUANT · 3 MAJEUR · 9 MINEUR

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

## Contre-revue du 2027-01-01, commit 372df68

Corrections `865fc77..710f828` et fusion de `origin/main` (FE-042). Copie `/opt/repo` identique au
commit (0 écart). **APPROUVÉ : 0 BLOQUANT · 0 MAJEUR · 8 MINEUR.**

### Résultats
| Vérification | Résultat |
|---|---|
| ESLint, Prettier, `tsc`, `vite build` | sans erreur |
| Client régénéré | identique |
| Vitest complet avec couverture | 1877 passés, 90 fichiers ; 99,26 % lignes, 94,68 % branches ; aucun avertissement `act` |
| Playwright complet | 363 passés |
| Bundle initial | 119,80 Ko gzip (118,81 à ae4860c, FE-042 comprise) |
| Rouge rejoué sur 0d8f76c | 27 échecs, 87 passés (conforme) |
| Fusion de `fr.json` | 589 clés, aucune perdue, doublée ou écrasée |

Aucun test affaibli (assertions ajoutées ; un délai de 15 s et une attente de 5 s supprimés).
`test` (0d8f76c) précède `fix` (830e385).

### État des points de la première revue
| Point | État | Preuve |
|---|---|---|
| BLOQUANT 1 | **levé** | « à vérifier » sans affirmation ; relecture au retour du réseau, sur « Vérifier », au retour sur l'écran et à la réouverture ; un seul envoi ; aucune lecture pendant 15 s de doute |
| MAJEUR 1 (QR) | **levé** | ni code ni feuille pendant le doute, même après avoir quitté la page ; 0 lecture en 8 s ; résolu par « Vérifier » |
| MAJEUR 2 (photo) | **levé** | envoi caché pendant le doute ; arrivée : 1 photo, 1 envoi ; non arrivée : « Réessayer » avec le même média ; jamais de doublon |
| MAJEUR 3 | **levé** | un texte par état, aucune promesse de mise en ligne si suspendue ou sans photo |
| MINEUR 1 (retrait) | levé | plus d'« Annuler » sur un état inconnu ; résultat juste après relecture, appliqué ou non |
| MINEUR 2 | levé | |
| MINEUR 3 (saut) | levé, voir nouveau point 1 | ancienne copie sans nombre : comme avant, sans erreur |
| MINEUR 4 (historique) | levé | retour ferme ; avance rouvre ; rechargement garde la vue, « Fermer » reste sur la vitrine ; adresse partagée inchangée ; défilement et focus conservés ; aucun signal de fréquentation en plus |
| MINEUR 5, 7 | levés | tests du lot ; mutants N15 et N16 tués |
| MINEUR 6 | levé | relecture au retour sur la page (tests du lot, non rejouée avec deux onglets réels) |
| MINEUR 8 | levé | M3 et M18 désormais tués |
| MINEUR 9 (§9) | partiel | voir nouveau point 2 |

**Relecture manquée sur « Ma vitrine »** : ne cache pas les cas graves. 404 : « pas encore de
vitrine » ; 403 : page de refus ; autre compte : cache neuf ; 500 : dernière vitrine lue, sans alerte
(même règle que les autres écrans).

Mutations sur le code nouveau : doutes (N1 à N5, N7), page conservée (N8), photo et retrait
reconnus (N10, N11), nombre en copie (N13), confirmation (N14) : tués. N12 (double « Fermer ») tué
par Playwright. **Survivent** N6 (relecture au retour sur l'écran, sans test) et N9 (403 avec vitrine
déjà lue, sans test) ; les deux comportements sont justes aux sondes.

### Nouveaux points, tous MINEUR
1. `ShopDetails.tsx:101` : copie du téléphone et serveur en échec, les carrés gris restent sans fin
   sous « Photos de la vitrine », sans bouton ; le message d'erreur est seulement en haut.
2. Passation §9, étape 13 : le `curl` de suspension omet `note`, obligatoire
   (`ModerationActionWriteRequest`), d'où un 400. Ajouter `"note":"essai"` **avant l'essai réel**.
   Étape 15 : préciser `VITE_DEV_API_TARGET` et le port 4173 (adresse du QR, CORS du stockage).
   (Lu, non exécuté.)
3. Refus « adressez-vous à l'équipe » de FE-049 (`shop.publish.suspended`, `photoRefused`,
   `Publication.tsx`) sans lien vers `/aide`, contrairement à la règle de FE-042. Non suivi dans
   `docs/tasks/FE-042-a.md` : l'y ajouter. Les réponses d'aide actuelles ne disent rien de faux.
4. Hors ligne déclaré, « Vérifier » ne fait rien et ne le dit pas (0 lecture) ; la relecture part
   seule au retour. `lib/useDoubt.ts:45`.
5. Doute levé sur les écrans photos et QR : le focus tombe sur la page et le résultat d'un retrait
   n'est pas annoncé (`DoubtNotice.tsx`).
6. Relecture réussie avant que le serveur ait appliqué l'écriture : « pas encore en ligne » reste
   affiché jusqu'à un second appui (qui confirme). Fenêtre étroite, limite dite en passation §12.
7. Gardes sans test : `useDoubt.ts` (`visibilitychange`), `ShopPage.tsx` (403 avec données).
8. Rafraîchissement de session, **antérieur au lot (FE-014)** : voir ci-dessous.

### `client.test.ts`, « 401 arrivé après l'échec du refresh »
Cause dans le code, pas seulement la charge. `client.ts` arrondit au plus proche le temps écoulé
(`recordSend`) puis compare l'attente à `MAX_AUTO_WAIT_MS` (3000), égale à l'écart prévu
(`SPACING_MS[1]`). Si le 2e envoi échoue en moins d'une fraction de milliseconde, ou si l'horloge
murale recule de quelques millisecondes, l'attente dépasse 3000 et le 3e envoi automatique est sauté.
- Reproduit : 1 passage sur 1500 (2 envois) ; 6000 sur 6000 à 3 envois avec `Math.floor` au lieu de
  `Math.round` ; 0 à 3 sur 1500 en remettant `round`. Horloge reculée de 50 ms : 2 envois.
- Effet : **aucune déconnexion** par lui-même (session conservée, erreur « à reprendre ») ; une
  tentative automatique de moins, donc à la marge une reconnexion si la personne ne réessaie pas
  dans les 35 s. Sur un appareil, un échec sous la milliseconde est improbable (non mesuré).
- Correctif proposé (tâche à part) : `Math.floor`, ou une tolérance sur la comparaison ; test avec
  horloges simulées.

### Contrôles non faits
Vrai serveur, stockage et miniatures ; `curl` du §9 non exécuté ; téléphone réel (geste retour
Android, veille, partage), scan, imprimante, lecteur d'écran, réseau 2G/3G ; deux onglets réels ;
Lighthouse, `npm audit`, Stryker, `schemathesis`, backend.

## Seconde contre-vérification du 2027-01-01, commit 602a564

Périmètre : `e150cda..9f0a17c` (388c78c, 45f1e54, 9f0a17c), puis la fusion de main (BE-075).

### Contrôles exécutés

Copie `/opt/repo` identique à 602a564 (0 écart, 396 fichiers sous `src` et `e2e`). Vitest et Playwright complets non relancés en local, à la demande : la CI de la PR s'en charge (non consultée ici).

| Contrôle | Résultat |
|---|---|
| Vitest ciblé (`api`, aide, vitrine, photos, QR, page publique) | 27 fichiers, 781 passés, 1 échec sur 782 : `ShopRealizationsPage`, titre non trouvé à temps pendant que lint et typage tournaient. Fichier non touché, relancé seul : 47/47 |
| Lint et format, typage | verts |
| `npm run api:generate` | client identique |
| `openapi/` et `api/generated` contre main | aucun écart |
| Build, JS initial | 120,03 Ko gzip (Vite), sous 200 Ko |
| Rouge rejoué sur 388c78c | 22 échecs, 242 passés sur 264 (annoncé : 21 sur 263, plus un vu à part) |
| Avertissements `act` | aucun |
| Mutants | 14 tués sur 15, le survivant est le n1 ci-dessous |

Fusion : aucun fichier modifié des deux côtés, aucun conflit à résoudre, rien de perdu. Tests : deux assertions retirées dans 45f1e54, toutes deux justifiées (le QR existe, la carte admet désormais le seul lien vers l'aide). Aucun `skip` ajouté.

### Points de la contre-revue

| # | État | Preuve |
|---|---|---|
| 1 Places grises | corrigé | `failed` transmis à `ShopDetails` ; mutant tué |
| 2 Passation §9 | corrigé | `note` présente, cible du proxy et port 4173 écrits. Procédure non exécutée |
| 3 Lien vers l'aide | corrigé | vitrine suspendue et photo impossible ; mutants tués |
| 4 « Vérifier » hors ligne | corrigé | message, aucune lecture ; mutant tué |
| 5 Focus et annonces | corrigé | photos (ajout, retrait, ordre) et QR ; six mutants tués |
| 6 | accepté en l'état | |
| 7 Gardes non testées | corrigé | mutant `visibilitychange` tué ; test du 403 présent |
| 8 Renvoi du refresh | corrigé | `Math.floor` et horloge qui ne recule plus ; les deux mutants tués |

Aide (FE-042-a) : réponses confrontées aux libellés, au code et au serveur (quatre conditions de mise en ligne, limites de 10 et 30, dernière photo gardée, ancien QR refusé après renouvellement, QR sans effet si la vitrine n'est pas publique). Rien de faux trouvé. Numéro oublié sur toute autre page que l'aide et la connexion, redirection comprise ; mutant tué.

### Renvoi du refresh : sondes

- Simulation aléatoire, 250 sessions, deux onglets, rechargements, veilles, sans recul de l'heure : 7 envois au plus, dernier départ à 34,956 s, aucun après 35 s.
- `Retry-After: 3`, 300 essais à horloges fractionnaires : 1 envoi (101 fois), 2 (101), 3 (98). Jeton gardé 300/300, demande suivante réussie 300/300, aucune déconnexion. **Sans danger** : le client envoie moins, jamais plus ni plus tôt, comme pour un `Retry-After` de 4 s. Comportement voisin avant la correction. Inutile de le corriger maintenant.

### Points ouverts (tous MINEUR)

- **n1. Garde de l'annonce non testée.** `frontend/src/lib/useDoubt.ts`, `useDoubtLifted`. Observé : remplacer `if (previous && !about)` par `if (!about)` laisse verts les tests de vitrine, photos et QR. Attendu : un test qui vérifie qu'aucune annonce ni prise de focus n'a lieu à l'ouverture sans doute. Reproduction : ce remplacement, puis `npx vitest run src/features/shop src/features/shop-photos src/features/shop-qr`. Le code livré est correct.
- **n2. `Retry-After` de 3 s.** `frontend/src/api/client.ts`, boucle de `rotate`. Observé : `slot.wait` dépasse 3000 d'une fraction de milliseconde, le renvoi automatique est parfois sauté. Attendu : deux renvois. Correction possible : comparer `Math.floor(slot.wait)`.
- **n3. Heure reculée puis rechargement (préexistant, FE-014, non introduit ici).** `frontend/src/api/resend.ts`, `createSendClock`. Observé : après un envoi au sort inconnu, heure reculée de 10 s et page rechargée, des envois partent à 38 et 44 s réelles ; jusqu'à 54 s environ en simulation. Résultats identiques sur e150cda. Attendu : aucun envoi après 35 s. Reproduction : sonde à horloges simulées (envoi en échec, +30 s, `Date.now` reculé de 10 s, nouveau client sur le même stockage). Cas étroit. Piste : garder le dernier instant vu et refuser s'il est dépassé en arrière.
- **n4. Annonce négative possiblement prématurée (lecture du code, non reproduit sur serveur réel).** `PhotoManager.tsx`, `outcome` ; `QrPanel.tsx`. Si la relecture arrive avant que le serveur ait appliqué l'écriture (même course que le point 6), l'écran affirme « La photo n'a pas été retirée » ou « Le QR code n'a pas changé ». Attendu : une formule prudente, ou rien d'affirmé.
- **6.** Accepté en l'état.

### Suivi

- FE-049 : n1, n4 ; essai sur serveur réel et application installée (§9 de la passation), toujours non fait.
- FE-014 : n2, n3.
- FE-042-a : terminé, rien à ajouter.

