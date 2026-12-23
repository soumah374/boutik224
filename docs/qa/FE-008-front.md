# Rapport QA FE-008 – front

**Date :** 2026-12-23
**Commits examinés :** dae2a6f à a474a56 (`feat/FE-008-vitrine-publique`)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 6

Worktrees temporaires, Node 21.0.0. À fusionner après FE-007.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat / fix | Ordre |
|--------------|-------------|-------------------|-------|
| Lecture sans jeton | dae2a6f | 3f691dc | oui |
| `/s/`, `/q/` hors service worker | dae2a6f | bd46c04 | oui |
| Vitrine publique | dae2a6f | 1e31a28 | oui |

Rouge rejoué sur dae2a6f : 2 échecs, 759 verts, 3 imports introuvables, comme annoncé. Playwright ne pouvait pas construire à ce stade ; le test des liens courts a été prouvé par mutation (rejouée : échec, titre « Boutik224 »). Une retouche de test dans 1e31a28 (simulation du partage en échec), sans affaiblissement.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Contrat | `npm run api:check` | OK, aucun diff |
| Lint, format, typage | `npm run lint`, `npm run typecheck` | OK |
| Tests + couverture | `npm run test:cov` | 49 fichiers, 851 verts ; 98,88 % lignes, 93,46 % branches ; `shop-public` 100 % / 98,37 % |
| Aussi sous `TZ=Asia/Tokyo` | `vitest run` | 851 verts |
| Playwright | `npx playwright test` | 102 verts |
| Build | `build`, `build:demo` | OK ; JS initial 101,7 Ko gzip ; précache 20 entrées |
| Première visite, précache terminé | proxy comptant les octets | `/` 192,8 Ko ; `/shops/7` 192,4 Ko (< 300) |
| Démonstration en production | recherche dans `dist/` | absente |
| Audit | `npm audit` | 12 alertes (2 critiques, 2 hautes, outillage) ; `--omit=dev` : 1 modérée |
| Lighthouse, Stryker | non installés | non lancés |

### Mutations manuelles (vitest)
39 mutants (FE-007 compris). Survivants : bornes de position, bornes des listes et des textes, heure locale et jour local (MAJEUR 2), message « réseau lent », titre restauré, rafraîchissement de l'heure, `/s/` (tué par Playwright), filtre `from` (mutant équivalent), classe des métiers.

## 3. Critères d'acceptation
| Critère | Test / contrôle QA | OK |
|---------|--------------------|----|
| Public, sans compte | `PublicShopPage.test.tsx` ; e2e session périmée (0 rafraîchissement) | oui |
| 404, 429, 500, lenteur, hors ligne | tests ; QA navigateur : aussi 503, HTML en 500, portail captif, coupure, `{}` | oui, aucune erreur de page |
| Horaires et bornes | `openStatus.test.ts` ; QA : 07:59, 08:00, 17:59, 18:00, 23:59, 00:00 sous Conakry, Tokyo, Pago Pago | code juste ; test insuffisant (MAJEUR 2) ; voir MINEUR 1 |
| Champs absents | test « ni bouton mort ni section vide » | oui |
| Liens `tel:`, WhatsApp, itinéraire | `publicShop.test.ts` ; QA : retour à la ligne, `1e308`, balises, `__proto__` | oui : aucun lien forgé, aucun HTML injecté |
| Identifiants invalides | test ; QA : 11 adresses, aucun appel à l'API | oui |
| Boutons du bas, une action principale | tests, e2e, QA clavier et 320 à 640 px | oui, rien de masqué |
| `/s/`, `/q/` | e2e + mutation | oui |
| Aucun endpoint inventé, aucune URL de photo | lecture, `api:check`, test | oui |
| Copie hors ligne | tests ; QA navigateur | partiel (MAJEUR 1 et 3) |

## 4. Avis sur `localStorage` (numéro et position)
**Contenu exact** (`boutik224.shops`) : `name`, `quartier`, `commune`, `location` (7 décimales), `phone`, `whatsapp`, `id`, `trades`, `hours`, et la date `at`. Ni photo, ni statut, ni jeton, ni donnée sur le visiteur. Bornes : 10 vitrines. Contenu relu et revalidé ; données corrompues ignorées ; purge sur 404 confirmée.

Au sens strict, le numéro d'un artisan et la position de son atelier (parfois son domicile) sont des données personnelles ; le rapport BE-020 les nomme ainsi. **Numéro : acceptable**, car publié par le commerçant pour être appelé, lisible sans compte, et la consultation hors ligne des vitrines est demandée ; la règle vise la personne qui utilise le téléphone. **Position : non nécessaire** hors ligne (l'itinéraire ouvre un service en ligne). Le contrat dit seulement « Position WGS84 à l'intérieur de la Guinée » : rien sur la précision, le consentement ou la conservation.

Recommandation, à valider par l'utilisateur : (1) écrire l'exception dans la règle : « coordonnées professionnelles publiées, 10 vitrines, 7 jours » ; (2) ne pas enregistrer `location` et masquer « Itinéraire » sur une copie ; (3) effacer réellement les copies périmées. IndexedDB ou le cache du service worker ne changeraient rien sur le fond. Si l'exception est refusée : ne garder que nom, lieu et horaires.

## 5. Problèmes

### [MAJEUR] 1. Les copies périmées ne sont jamais effacées
- **Où :** `frontend/src/features/shop-public/shopCache.ts:28-42` (lecture seule filtre), `:55-58`.
- **Scénario :** visiter `/shops/7`, avancer l'horloge de 68 jours, ouvrir l'accueil : `localStorage['boutik224.shops']` contient toujours numéro et position. Ils restent jusqu'à une prochaine vitrine consultée avec succès ou un 404.
- **Attendu :** « 7 jours au plus » et « effacé à l'expiration » (handoff §6). Purger au démarrage de l'application, avec un test qui lit le stockage (le test actuel ne contrôle que la lecture).

### [MAJEUR] 2. « Heure de Conakry » n'est protégée par aucun test en UTC
- **Où :** `openStatus.ts:13-19`, `openStatus.test.ts`, `vite.config.ts` (`test`, pas de `TZ`).
- **Scénario :** remplacer `now.toISOString().slice(11, 16)` par `now.toTimeString().slice(0, 5)`, ou `getUTCDay` par `getDay` : 851 verts sur une machine à Conakry (donc aussi sur une CI en UTC). Avec `TZ=Asia/Tokyo` : 9 échecs.
- **Attendu :** fixer un fuseau différent d'UTC pour ces tests.

### [MAJEUR] 3. Exception à la règle « aucune donnée personnelle » non tranchée, position conservée sans besoin
- **Où :** `shopCache.ts:44-55`, `publicShop.ts:52-59`. Voir §4.

### [MINEUR] 1. Plages contiguës et passage de minuit
- **Où :** `openStatus.ts:17-18`.
- `[08:00-12:00],[12:00-18:00]` à 11:00 : « Ferme à 12:00 » (acceptées par le backend).
- Ouvert jusqu'à 02:00, saisi `18:00-23:59` puis `00:00-02:00` : « Ferme à 23:59 » à 22:00 ; à 23:59, « Fermé maintenant, Ouvre demain à 00:00 ». Le contrat interdit de franchir minuit : demande backend à prévoir.
- À sept jours, « Ouvre mercredi » un mercredi est ambigu.

### [MINEUR] 2. Débordement à 320 px avec un quartier long sans espace
`PublicShop.module.css` (`.line span` sans `min-width: 0` ni coupure) : 17 px de défilement horizontal avec 100 caractères (valeur hostile, référentiel maîtrisé).

### [MINEUR] 3. Gardes sans test
Longitude hors bornes (`publicShop.ts:45`), `.slice(0, 10)` et `.slice(0, 100)`, titre restauré, rafraîchissement toutes les 30 s (`ShopHours.tsx:13`), seuil « réseau lent ».

### [MINEUR] 4. Écran bas
La zone collée mesure 137 px : sur 640 x 360 (paysage), il reste peu de contenu. Rien n'est masqué au clavier.

### [MINEUR] 5. Aucun emplacement de photo
§6.3 et §7 : la vitrine commence par la photo, ou par un emplacement neutre avec le motif. Production : ni l'un ni l'autre, en attente de BE-020-a.

### [MINEUR] 6. Bornes des horaires non reprises à la lecture
`publicShop.ts:74` : aucune limite de plages par jour (le contrat en autorise 3).

## 6. Avis visuel
- Réussi : lisible en plein soleil probable, « Ouvert maintenant » avec icône et mot, numéro en grand, « Appeler » terre rouge évident, un seul motif, clair et sombre propres, 404 soignée.
- En retrait : sans photo, c'est une fiche d'annuaire, loin du « marché bien tenu » du §2 ; tableau de sept lignes identiques qui pousse l'itinéraire sous le pli ; à 1280 px, contenu étroit et grand vide sous « Position ».
- §10 : rien ne déborde sur les captures à 360 px ; action principale visible sans défiler ; compréhensible sans photos ; aucun cliché du §2 ; poids mesurés au §2.

## 7. Non vérifié
Node 22, vrai téléphone (appel, WhatsApp, partage, itinéraire, scan), 3G réelle, Firefox, Safari, lecteur d'écran, backend réel, reverse proxy `/s` et `/q`, compression de production, Lighthouse, Stryker.

## 8. Tâches de suivi
1. (FE, avant fusion de préférence) Purge des copies périmées ; fuseau des tests ; formulaire de création (FE-007).
2. (Utilisateur) Trancher l'exception `localStorage` et la position.
3. (BE) BE-020-a (photos) ; horaires au-delà de minuit.
4. (FE/Ops) Node 22, CI frontend.

---

# Seconde revue

**Date :** 2026-12-23
**Commits examinés :** ee80fb6 à 7b348c5
**VERDICT : APPROUVÉ** (vitrine ; la branche reste bloquée par le BLOQUANT de `FE-007-front.md`, troisième revue)
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 2

## TDD
ee80fb6 (rouge rejoué : 28 échecs, 876 verts) puis a27f0b1 ; 4a4272c puis 3073151.

## Réserves de la première revue
| Réserve | État | Contrôle QA |
|---------|------|-------------|
| Copies périmées jamais effacées | levée | navigateur : copies de 8 jours et datées à +68 jours effacées au démarrage ; mutants tués |
| Position dans les copies | levée | position et clés de photos retirées d'une copie existante au démarrage |
| Fuseau des tests | levée | 935 verts aussi sous `TZ=Asia/Tokyo` |
| Horaires contigus et au-delà de minuit | levée | comparaison aléatoire de 4 000 semaines à une référence à la minute : 0 écart |
| Débordement 320 px, écran bas, plages bornées, emplacement photo | levées | Playwright, captures |
| Démonstration sans vrai numéro | levée | aucun `tel:` ni `wa.me` ; mutant `fictitious = false` tué par Playwright |
| Exception `localStorage` | en attente | voir MAJEUR 1 |

## Problèmes
### [MAJEUR] 1. Exception « numéro public dans `localStorage` » toujours à valider par l'utilisateur
`shopCache.ts` ; handoff §6. `CLAUDE.md` inchangé.

### [MAJEUR] 2. Node 22 non vérifié (reprise)

### [MINEUR] 1. Test et code dans le même commit « fix »
7573246 (texte de démonstration) : pas de commit de test préalable.

### [MINEUR] 2. « Mercredi prochain » sans garde
`ShopHours.tsx` : `inDays === 7` remplacé par `inDays === 99` laisse vitest vert.

## Avis visuel
Appel et WhatsApp évidents, « Ouvert maintenant » avec icône et mot, enseigne réussie. Sans photo, le grand aplat à pictogramme reste un emplacement d'attente. À 1280 px, la barre de contact est loin du contenu. Ces deux points relèvent du goût ou attendent BE-020-a.

---

# Troisième revue (confirmation)

**Date :** 2026-12-23
**Commits examinés :** c242b65 à aa02190
**VERDICT : APPROUVÉ** (confirmé ; la branche n'est plus bloquée par FE-007)
BLOQUANT : 0 · MAJEUR : 2 · MINEUR : 0 nouveau

Écran de la vitrine publique non modifié (seul un test « mercredi prochain » est ajouté, MINEUR 2 levé). Sur aa02190 : 966 tests vitest et 125 Playwright verts, lint, typage, `api:check`, builds OK (détail dans `FE-007-front.md`, quatrième revue).

Restent ouverts : [MAJEUR] 1, exception « numéro public dans `localStorage` » à valider par l'utilisateur ; [MAJEUR] 2, Node 22.
