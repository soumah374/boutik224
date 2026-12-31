# FE-024 – Passation : tableau de bord administrateur

**Branche :** `feat/FE-024-tableau-admin` · **Statut :** prêt pour la QA · contrat inchangé (`api:generate` sans différence)

## Livré
- `/administration` : `features/admin/` (`AdminLayout`, `AdminDashboardPage`, `DashboardFigures`, `Metric`, `AdminRefused`), chargé à la demande. Un seul appel, `GET /api/v1/backoffice/dashboard/?days=`, par le client typé.
- Entrée « Admin » dans la navigation et carte « Administration » sur le profil, pour le rôle `admin` seulement.
- Textes : `i18n/fr.admin.json`, ajoutés avec les écrans ; `fr.json` ne reçoit que l'entrée de navigation et la carte du profil.
- `vite.config.ts` : tout ce qui vient de l'administration sort dans `assets/admin/`, exclu de la copie hors ligne.
- `BottomNav` : passe sur deux rangées quand quatre rubriques ne tiennent pas (police à 200 %).

Ajouter un écran : une entrée dans `SECTIONS` (`AdminLayout.tsx`) et une route sous `/administration`.

## Accès
| Compte | Entrée | Écran |
|---|---|---|
| Sans session | non | renvoi à la connexion |
| Client, pro, ambassadeur, modérateur | non | « Réservé aux administrateurs », aucun appel au tableau |
| Rôle `admin`, `is_staff` actif | oui | tableau |
| Rôle `admin` sans `is_staff` | oui | 403 : « Accès refusé », un seul appel, sans nouvel essai |
| Superutilisateur d'un autre rôle (état que la validation refuse) | non | « Réservé » |

Le profil ne donne pas `is_staff` : l'entrée reste visible à un administrateur que le serveur refuse.

## Choix
- **Rôle lu comme ailleurs** : la coquille ne demande pas le profil. Après un rechargement sur une page publique, l'entrée « Admin » n'apparaît qu'après une page qui lit le profil (profil, vitrine, administration).
- **Aucune couleur** pour les évolutions : flèche et mots seulement, donc ni bonne ni mauvaise nouvelle.
- **Pourcentage** seulement depuis une valeur positive vers une valeur positive ou nulle. Sinon « Hausse (pas de pourcentage) » ou « Baisse (pas de pourcentage) » (départ à zéro, net négatif). La note moyenne se compare en points.
- **Rétention** : aucune évolution ; la valeur précédente est donnée avec la mise en garde.
- **Changement de période** : remplace l'entrée d'historique ; « retour » quitte le tableau. Une valeur de `days` autre que 7, 30 ou 90 affiche 30 jours sans réécrire l'adresse.
- **Plateforme vide** : phrase d'annonce, les zéros restent affichés.
- **Aide** : `<details>` natif (inscriptions, pro actif, rétention, encaissé, coût des SMS).

## Critère → test (`AdminDashboardPage.test.tsx`, sauf mention)
| Critère (`docs/tasks/FE-024.md`) | Tests |
|---|---|
| 1. Route à la demande, client typé | bloc « période » ; e2e « le public ne télécharge rien » |
| 2. Accès, 403, stockage, cache | bloc « accès » ; e2e « compte non administrateur », « 403 » |
| 3. Période, URL, dates | bloc « période » ; e2e « du profil au tableau » |
| 4. Indicateurs | « chaque chiffre… » |
| 5. Règles d'affichage | rétention, inconnus, net négatif ; `figures.test.ts` ; e2e « aucune évolution n'est colorée » |
| 6. Aide | « une aide dit… » |
| 7. États | bloc « états », 401, plateforme vide ; e2e « squelette » |
| 8. Mise en page, accessibilité | axe (vitest et e2e) ; e2e 360, 768 et 1280 px, clair et sombre, police 200 % |

## Preuve rouge
- 541ae7d, avant tout code : les deux fichiers échouent sur l'import (`./AdminLayout`, `./figures` absents). Rejoué sans le préchargement des modules : `Tests 30 failed | 1 passed (31)` ; la réussite est « autre compte : rien ».
- Police à 200 % (e2e, avant le correctif de `BottomNav`) : `page: 6`, `LI Accueil`, `LI Admin`…
- Le test « hors ligne après une première lecture » a été écrit avant le code mais n'a pas été vu rouge seul. Le titre « Avis donnés » a changé dans le test (deux titres « Avis » se confondaient).

## Résultats
Conteneur Node 22 (`fe024-node`).
- vitest avec couverture : 1568 sur 1568, 81 fichiers ; 99,27 % des lignes, 94,88 % des branches ; `features/admin` 100 % des lignes, 97,97 % des branches.
- `lint`, `typecheck`, `build`, `api:generate` : sans erreur.
- Playwright : 274 parcours sur 274, dont les 13 de `admin-dashboard.spec.ts` (3 processus).
- JavaScript et CSS initiaux (gzip -9) : 118 298 octets sur `main`, 118 658 ici (+360 : routes, entrée de navigation, carte du profil). Limite : 200 Ko.
- Copie hors ligne : une entrée de plus, l'icône partagée `arrow-up` (moins de 1 Ko) ; aucun fichier d'administration.
- `helpers.ts` : `hiddenByNav` ignore désormais le contenu non affiché (aide repliée).

## Écarts avec le contrat
Aucun.

## Limites
- Non essayé contre un vrai backend, ni sur un téléphone, ni avec un lecteur d'écran réel, Firefox ou Safari.
- Police à 200 % à 360 px : les très grands montants passent à la ligne au milieu du nombre, et la navigation prend deux rangées.
- Les noms des fournisseurs de SMS sont ceux de l'API (`aggregator`, `operator`).
- Le squelette n'a pas la hauteur exacte des cartes ; le titre et le choix de période ne bougent pas.
- Pas de courbe ni d'export.

## Choix à confirmer
1. Textes d'administration dans `i18n/fr.admin.json` plutôt que `fr.json`, pour ne pas alourdir le public.
2. Libellé court « Admin » dans la navigation (« Administration » ne tient pas à 360 px).
3. Menu des sections affiché avec une seule entrée, « Tableau de bord », qui répète le titre.
4. Entrée absente sur les pages publiques tant que le profil n'a pas été lu.

## Réponse à la revue QA (`docs/qa/FE-024-front.md`)
| Point | Correction | Test |
|---|---|---|
| M1 | Taille des valeurs bornée par la largeur (`min(1.75rem, 11vw)`, rôles `min(1.25rem, 11vw)`) ; seul « GNF » peut passer à la ligne. Inchangé à 100 %. | e2e « aucun nombre n'est coupé » (360 et 320 px, 150 et 200 %) et montant courant négatif |
| M2 | Code déjà correct : test ajouté. | « 403 après une première lecture » |
| m1 | « moins de 0,1 % » sous 0,05 %. | « variation infime » |
| m2 | Code déjà correct : tests ajoutés. | hors ligne sans squelette ; « période vide après une période active » |
| m3 | Dossier de sortie `assets/admin/` (`adminOutput`), exclu en bloc. Vaut pour tout écran sous `features/admin/`, jamais pour le morceau d'entrée. | e2e « les fichiers de l'administration sont à part » |
| m4 | `h1` et titre d'onglet en chargement, erreur et hors ligne du profil ; titre d'onglet pour « Réservé » et « Accès refusé ». | « la page et l'onglet ont un titre » et suivants |
| m5 | La barre finale est ignorée pour marquer la section. | « adresse avec une barre finale » |
| m6 | Rétention : le compte désactivé est nommé. Nouvelle aide sur les inscriptions (rôle actuel, supprimés compris, équipe interne exclue), d'après `accounts/selectors.py` et `shops/selectors.py`. | « l'aide dit qui est compté » |

**Rouge** (4e5cad7, code de 7fd2525) : `Tests 10 failed | 44 passed (54)` ; 4cbbe71 : e2e `5 failed, 14 passed` (« 1 250 000 000 », « -1 250 000 000 »… coupés ; aucun fichier dans `assets/admin/`). Les tests de M2 et m2 portent sur du code déjà correct : éprouvés par mutation, chacune fait échouer un test (M17 avec `!data &&`, M11, M20).

**Résultats après corrections**
- `lint`, `typecheck`, `build`, `api:generate` (sans différence) : sans erreur.
- Vitest avec couverture : 1578 sur 1578, 81 fichiers ; lignes 99,26 %, branches 94,86 % ; `features/admin` : lignes 100 %, branches 98,09 %. Un premier passage a eu un échec (1577 sur 1578) : `ShopPage.test.tsx`, « statut phone_verified », fichier non touché ; le libellé « Numéro vérifié » existe aussi en badge, le test dépend du moment de lecture. Seul : 17 sur 17, trois fois sur la branche et sur `main`. À corriger à part.
- Playwright : 280 sur 280.
- JavaScript et CSS initiaux (gzip -9) : 118 667 octets (118 298 sur `main`). Copie hors ligne : 49 entrées, aucune sous `assets/admin/`.

**Restent** : au-delà de dix chiffres à 320 px et 200 %, un montant peut de nouveau se couper ; à police agrandie, les valeurs grossissent moins que le reste du texte (35 px au lieu de 56 à 320 px et 200 %) ; la mise en garde affichée sous la rétention dit toujours « fermées ou suspendues », sans nommer le compte désactivé (seule l'aide était visée).
