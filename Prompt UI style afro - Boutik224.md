# Construire l'interface de Boutik224 dans un style afro contemporain

Tu es designer produit et développeur frontend senior. Conçois et code l'interface web de **Boutik224**, une plateforme guinéenne où les commerçants et artisans publient leurs annonces, montrent leur savoir-faire et fidélisent leurs clients.

« Boutik224 » est un nom provisoire : mets-le dans une seule constante.

## 1. Pour qui

- **Clients** de Conakry qui cherchent un produit ou un artisan près de chez eux.
- **Commerçants et artisans** (couture, coiffure, mécanique, électricité, restauration…), parfois peu à l'aise avec l'écrit.
- **Équipe interne** (ambassadeurs, modérateurs, administrateurs) dans un back-office.

La plupart utilisent un téléphone Android d'entrée de gamme, en 3G, souvent en plein soleil. Conçois d'abord pour un écran de 360 px, puis adapte à 768 px et 1280 px.

## 2. Direction artistique

L'idée : **un marché de Conakry bien tenu**. Chaleureux, coloré, direct. Les photos des produits et des artisans sont les vedettes ; le style les encadre sans les concurrencer.

Inspire-toi de références guinéennes précises, pas d'une « Afrique » générique :

- **Le léppi**, tissu du Fouta Djallon, souvent teint à l'indigo avec des plantes, aux motifs géométriques : il donne l'indigo de la marque et le motif principal.
- **Le marché** : enseignes peintes à la main, étals, terre rouge. Ils donnent les couleurs chaudes et les titres au caractère affirmé.

Le motif est une **création originale** en SVG, faite de losanges, de chevrons et de traits répétés. Ne copie pas un tissu existant, ne lui invente pas de signification et n'écris pas que c'est du « léppi » : ce nom est protégé par une indication géographique.

**Où placer le motif :** une bande de 8 à 12 px sous l'en-tête, le fond de la carte de fidélité, les états vides, l'écran de bienvenue et l'image de remplacement d'une photo absente. Un seul emplacement par écran, jamais derrière du texte courant.

**À éviter :** masques, animaux de safari, silhouettes de baobab au coucher du soleil, carte de l'Afrique, police « tribale », motifs sur toute la page, dégradés violets, cartes de verre flou, emojis à la place des icônes.

## 3. Couleurs

Déclare-les en variables CSS et n'écris aucune couleur en dur dans les composants.

| Rôle | Variable | Clair | Sombre |
| --- | --- | --- | --- |
| Fond | `--bg` | `#FBF5EA` | `#171110` |
| Carte | `--surface` | `#FFFFFF` | `#251C18` |
| Zone secondaire | `--surface-2` | `#EFE2CC` | `#33271F` |
| Texte | `--text` | `#1C1512` | `#F7EDE0` |
| Texte secondaire | `--text-muted` | `#6A5A4F` | `#C9B8A8` |
| Bordure de champ | `--border-input` | `#8A7768` | `#A08C7C` |
| Action principale (terre rouge) | `--primary` | `#A63D1E` | `#F08A5D` |
| Texte sur action principale | `--on-primary` | `#FFFFFF` | `#171110` |
| Marque, liens (indigo) | `--brand` | `#1F2A5C` | `#A9B4F0` |
| Fidélité, boost (or) | `--accent` | `#F2A91C` | `#F7BE4F` |
| Texte sur or | `--on-accent` | `#1C1512` | `#171110` |
| Succès, vérifié (vert) | `--success` | `#1E6B45` | `#7CCBA0` |
| Erreur | `--danger` | `#B3261E` | `#FF9C92` |

Règles :
- Une seule action principale en terre rouge par écran.
- L'or sert de fond ou de forme, jamais de couleur de texte sur fond clair (contraste insuffisant).
- L'état n'est jamais indiqué par la couleur seule : ajoute une icône et un mot.
- La terre rouge et le rouge d'erreur sont proches : une erreur a toujours son icône et son message.

## 4. Typographie, formes et icônes

- **Titres :** Bricolage Grotesque, graisse 700. **Texte :** Noto Sans, 400 et 600. Héberge les polices dans le projet, en WOFF2, réduites aux caractères utiles, avec `font-display: swap`.
- Garde les caractères `ɓ ɗ ŋ ɲ ƴ` pour les futures langues nationales. S'ils manquent dans la police de titre, ces textes passent en Noto Sans.
- Texte courant à 16 px minimum. Titres d'écran à 24-28 px sur mobile. Prix en gras, chiffres à largeur fixe.
- Espacements en multiples de 4 px. Coins de 12 px pour les cartes et de 8 px pour les champs. Bordures fines plutôt que grandes ombres.
- Boutons de 48 px de haut au minimum, avec icône **et** mot.
- Une seule famille d'icônes au trait (Lucide), complétée par des pictogrammes de métiers dessinés dans le même style : ciseaux, clé, prise, marmite, peigne, téléphone.
- Animations de 150 à 200 ms, sobres. Une seule animation festive : le tampon de fidélité qui se pose. Respecte `prefers-reduced-motion`.

## 5. Composants

Bouton (principal, secondaire, discret, danger), champ, champ de téléphone avec +224, saisie du code OTP à 6 chiffres, carte d'annonce, carte d'artisan, étiquette de métier, badge (Numéro vérifié, Pro, Vérifié terrain, Sponsorisé), note en étoiles, avis, carte de fidélité à tampons, QR code, barre de navigation basse, filtres en panneau bas, message temporaire, fenêtre de confirmation, squelette de chargement, état vide, bandeau « Hors ligne », tableau de données.

Pour chacun, prévois les états : normal, survol, focus visible, désactivé, chargement, erreur.

## 6. Écrans

### PWA publique et espace professionnel
1. **Accueil :** recherche en haut, choix du quartier, métiers en pictogrammes, « Près de chez moi », annonces récentes.
2. **Résultats :** liste avec filtres (métier, commune, distance, note, prix) et bascule liste / carte. La carte ne se charge qu'à la demande.
3. **Vitrine :** photo, nom, métier, quartier, horaires, badges, note, réalisations, annonces, avis. Boutons « Appeler » et « WhatsApp » toujours visibles en bas.
4. **Détail d'une annonce :** jusqu'à 5 photos, prix en GNF, état, vendeur, contact, partage, signalement.
5. **Connexion :** numéro, puis code OTP, puis choix du profil (client, commerçant, artisan).
6. **Publier une annonce :** 3 étapes au maximum : photo, prix et catégorie, vérification. Objectif : moins de 60 secondes.
7. **Mes cartes de fidélité :** tampons gagnés, récompense à venir, consultable hors ligne. C'est l'écran signature, soigne-le particulièrement.
8. **Confirmer une prestation :** scan du QR code, ou code reçu par SMS, puis invitation à laisser un avis.
9. **Tableau de bord du professionnel :** vues, appels, clics WhatsApp, avis, clients fidélisés, bouton « Mettre en avant ».
10. **Payer un boost :** durée (1, 3 ou 7 jours), Orange Money ou MTN MoMo, attente de confirmation, réussite, échec.

### Back-office
11. **Tableau de bord :** inscriptions, activité, revenus, rétention.
12. **Modération :** file d'annonces, d'avis et de signalements, avec valider / refuser et motif.

Le back-office garde les mêmes couleurs et polices, mais plus dense et sans motif, sauf sur la page de connexion.

Prévois pour chaque écran le chargement, le vide, l'erreur et le hors ligne.

## 7. Textes et données d'exemple

- Interface en français simple, au vouvoiement. Phrases courtes, verbes d'action : « Publier », « Appeler », « Voir mes tampons ». Tous les textes passent par i18next.
- Les messages disent quoi faire : « Pas de réseau. Votre annonce partira dès le retour de la connexion. »
- Prix au format `150 000 GNF`.
- Exemples plausibles : couturière à Madina, mécanicien à Matoto, électricien à Ratoma, coiffeuse à Taouyah. Prix, notes et numéros sont fictifs : signale-les comme données de démonstration et utilise `+224 6XX XX XX XX`.
- N'invente ni témoignage ni chiffre d'utilisateurs présenté comme réel.
- Photos : personnes et lieux de travail guinéens, lumière naturelle, dignes et actuels. En attendant de vraies photos autorisées, utilise des emplacements neutres avec le motif.

## 8. Contraintes techniques

- React 18, TypeScript strict, Vite, React Router, TanStack Query, React Hook Form + Zod, i18next, vite-plugin-pwa. Style en CSS Modules avec les variables ci-dessus, sans grosse bibliothèque de composants.
- JavaScript initial inférieur à 200 Ko gzip. Écran d'accueil inférieur à 300 Ko au total, polices et images comprises.
- Routes chargées à la demande, images WebP avec `srcset` et `loading="lazy"`, liste paginée avec « Charger plus ».
- Accessibilité WCAG 2.2 AA : contraste, focus visible, clavier, libellés, zones tactiles de 48 px. Vérifie avec axe.
- **Si tu travailles dans le dépôt du projet :** lis d'abord `CLAUDE.md`, écris les tests avant le code et utilise uniquement les endpoints de `openapi/schema.yml`. S'il manque un endpoint, signale-le sans l'inventer.
- **Sinon :** produis une maquette navigable avec des données de démonstration séparées des composants.

## 9. Ordre de travail

1. Crée les variables, les polices, le motif SVG et une page `/style` qui montre tous les composants en clair et en sombre.
2. Construis les écrans 1, 3 et 7, puis **arrête-toi et montre-les-moi** à 360 px et à 1280 px.
3. Après ma validation, réalise les autres écrans dans l'ordre de la liste.

## 10. Vérification avant de me montrer un résultat

- [ ] À 360 px, rien ne déborde et l'action principale est visible sans chercher.
- [ ] Le motif apparaît à un seul endroit par écran et ne gêne aucune lecture.
- [ ] Les contrastes sont conformes en clair et en sombre.
- [ ] Les écrans restent compréhensibles sans les photos.
- [ ] Les limites de poids sont respectées : donne-moi les chiffres mesurés.
- [ ] Aucun des clichés de la section 2 n'est présent.
