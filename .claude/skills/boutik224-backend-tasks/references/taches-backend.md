# Tâches backend – Boutik224

Source : « Taches agent backend - Boutik224.xlsx ». Estimations en jours de travail d'un développeur, indicatives.

## S0 – Socle technique

### BE-001 – Initialiser le projet Django

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §3.3
- **Dépend de :** —
- **Description :** Projet Django 5 + DRF, une app par module (accounts, shops, listings, search, trust, loyalty, campaigns, payments, ambassadors, backoffice, core), settings par environnement (dev/test/prod) via variables d'environnement, docker compose avec PostgreSQL 16 + PostGIS, Redis et RabbitMQ.
- **Critères d'acceptation :** docker compose up démarre l'API ; GET /health/live répond 200 ; aucune valeur secrète dans le dépôt.
- **Tests à écrire en premier (TDD) :** Test de fumée : le client de test obtient 200 sur /health/live ; test que DEBUG=False en settings prod.

### BE-002 – Outillage qualité et tests

- **Module :** core · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CLAUDE.md
- **Dépend de :** BE-001
- **Description :** pytest, pytest-django, factory_boy, pytest-cov, freezegun, responses ; ruff, mypy (django-stubs), bandit ; hooks pre-commit ; commandes make (test, lint, typecheck).
- **Critères d'acceptation :** make test, make lint, make typecheck passent ; seuil de couverture 90 % configuré.
- **Tests à écrire en premier (TDD) :** Un test volontairement faux échoue puis passe (vérifie la chaîne) ; test d'une factory par module.

### BE-003 – Format d'erreur, pagination et conventions d'API

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §3.3
- **Dépend de :** BE-001
- **Description :** Gestionnaire d'exceptions DRF produisant {code, message, details} ; exceptions métier typées ; pagination par curseur (20 éléments) ; limitation de débit par défaut ; préfixe /api/v1.
- **Critères d'acceptation :** Toute erreur (400, 401, 403, 404, 409, 429, 500) suit le format commun ; les listes sont paginées par curseur.
- **Tests à écrire en premier (TDD) :** Tests API : erreur de validation → code VALIDATION_ERROR et details par champ ; 404 → NOT_FOUND ; exception métier → 409 avec son code ; pagination next/previous.

### BE-004 – Contrat OpenAPI

- **Module :** core · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** Agents – contrat d'API
- **Dépend de :** BE-003
- **Description :** drf-spectacular, schéma exporté dans openapi/schema.yml, Swagger UI en dev uniquement, composant d'erreur commun déclaré.
- **Critères d'acceptation :** python manage.py spectacular produit un schéma valide ; Swagger UI désactivé en prod.
- **Tests à écrire en premier (TDD) :** Test : génération du schéma sans avertissement ; test que /api/docs renvoie 404 avec les settings prod.

### BE-005 – Outbox, bus d'événements et Celery

- **Module :** core · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** Architecture §3.4
- **Dépend de :** BE-001
- **Description :** Table core.outbox, fonction publish_event() appelée dans la transaction, relais périodique vers RabbitMQ, Celery + beat, consommation idempotente (id d'événement).
- **Critères d'acceptation :** Un événement n'est publié que si la transaction est validée ; un événement reçu deux fois n'est traité qu'une fois.
- **Tests à écrire en premier (TDD) :** Tests : rollback → aucune ligne outbox ; relais marque published_at ; consommateur idempotent ; nouvelle tentative après échec.

### BE-006 – Référentiels : communes, quartiers, catégories, métiers

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-100
- **Dépend de :** BE-003
- **Description :** Modèles et fixtures : communes et quartiers de Conakry (avec centroïdes), catégories de produits, métiers ; endpoints publics en lecture seule, mis en cache.
- **Critères d'acceptation :** GET /api/v1/ref/communes, /categories, /trades renvoient les listes ; réponses mises en cache.
- **Tests à écrire en premier (TDD) :** Tests API des 3 listes ; test du chargement des fixtures ; test du cache (nombre de requêtes SQL).

### BE-007 – Observabilité

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §6
- **Dépend de :** BE-001
- **Description :** Endpoints /health/live et /health/ready (BD, Redis, bus), logs JSON avec identifiant de requête, filtre qui masque téléphones et jetons, métriques Prometheus (django-prometheus).
- **Critères d'acceptation :** /health/ready échoue si la BD est indisponible ; aucun numéro de téléphone en clair dans les logs.
- **Tests à écrire en premier (TDD) :** Tests : ready → 503 si BD simulée en panne ; filtre de logs masque +224XXXXXXXXX ; /metrics expose des compteurs.

### BE-008 – Pipeline CI GitLab (partie backend)

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §6
- **Dépend de :** BE-002, BE-004
- **Description :** Jobs : lint, typage, tests + couverture, bandit, pip-audit, makemigrations --check, vérification que openapi/schema.yml est à jour.
- **Critères d'acceptation :** Une merge request échoue si un des contrôles échoue.
- **Tests à écrire en premier (TDD) :** Merge request de test avec un test rouge → pipeline rouge ; schéma non régénéré → pipeline rouge.

## S1 – Comptes et authentification

### BE-010 – Modèle utilisateur

- **Module :** accounts · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-01, F-02
- **Dépend de :** BE-005
- **Description :** Utilisateur identifié par téléphone au format E.164 (+224), rôles (client, pro, ambassadeur, modérateur, admin), langue, numéro chiffré au repos + empreinte pour la recherche, horodatage de vérification.
- **Critères d'acceptation :** Un numéro guinéen valide est normalisé ; un numéro invalide est refusé ; un même numéro ne crée pas deux comptes.
- **Tests à écrire en premier (TDD) :** Tests : normalisation 622 12 34 56 → +224622123456 ; refus de numéros invalides ; unicité ; le numéro est chiffré en base.

### BE-011 – Demande de code OTP

- **Module :** accounts · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-01 ; Séquence 3.1
- **Dépend de :** BE-010, BE-014
- **Description :** POST /auth/otp : génère un code à 6 chiffres, stocke son hash (5 min), envoie par l'interface SMS ; quotas Redis 3 / 15 min / numéro et 10 / heure / IP ; réponse identique que le numéro existe ou non.
- **Critères d'acceptation :** Code envoyé par SMS ; 4e demande en 15 min → 429 ; le code en clair n'est jamais stocké ni journalisé.
- **Tests à écrire en premier (TDD) :** Tests : envoi via faux fournisseur SMS ; quota numéro et quota IP → 429 RATE_LIMITED ; hash en Redis ; pas d'énumération (même réponse).

### BE-012 – Vérification OTP et émission des jetons

- **Module :** accounts · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-01, F-04 ; Séquence 3.1
- **Dépend de :** BE-011
- **Description :** POST /auth/verify : vérifie le code (3 essais max), crée ou retrouve l'utilisateur, émet JWT d'accès (15 min) + jeton de rafraîchissement (30 jours) lié à l'appareil.
- **Critères d'acceptation :** Code valide → jetons ; code expiré ou faux → 401 ; après 3 échecs le code est invalidé.
- **Tests à écrire en premier (TDD) :** Tests : code correct ; code faux ; code expiré (freezegun) ; 3 échecs ; création au premier passage, connexion ensuite.

### BE-013 – Rafraîchissement, déconnexion et appareils

- **Module :** accounts · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-04
- **Dépend de :** BE-012
- **Description :** Rotation du jeton de rafraîchissement, détection de réutilisation (révocation de la famille), déconnexion, liste et révocation des appareils.
- **Critères d'acceptation :** Un jeton de rafraîchissement utilisé deux fois révoque la session ; un appareil révoqué ne peut plus rafraîchir.
- **Tests à écrire en premier (TDD) :** Tests : rotation ; réutilisation → 401 + révocation ; déconnexion ; révocation d'un appareil depuis un autre.

### BE-014 – Interface fournisseur SMS

- **Module :** accounts · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §3.6
- **Dépend de :** BE-005
- **Description :** Interface SmsProvider (envoi, statut), adaptateur agrégateur + adaptateur opérateur, faux fournisseur pour les tests, bascule automatique si le principal échoue, journal des envois (sans contenu OTP).
- **Critères d'acceptation :** Si le fournisseur principal répond en erreur, l'envoi passe par le secondaire.
- **Tests à écrire en premier (TDD) :** Tests avec responses : succès ; erreur 5xx → bascule ; délai dépassé → bascule ; journalisation sans le code.

### BE-015 – Profil, consentements et suppression du compte

- **Module :** accounts · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC exigences non fonctionnelles ; loi L/2016/037/AN
- **Dépend de :** BE-012
- **Description :** GET/PATCH /me (nom, langue), consentement marketing distinct, DELETE /me : anonymisation des données personnelles, conservation des données comptables nécessaires.
- **Critères d'acceptation :** L'utilisateur modifie son profil ; le consentement marketing est désactivé par défaut ; la suppression anonymise le compte.
- **Tests à écrire en premier (TDD) :** Tests : PATCH partiel ; consentement par défaut à faux ; suppression → téléphone et nom effacés, jetons révoqués ; un autre utilisateur ne peut pas modifier ce profil.

## S2 – Vitrines, médias et annonces

### BE-020 – Vitrine professionnelle

- **Module :** shops · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** CdC F-02, F-10 ; États 4.2
- **Dépend de :** BE-012, BE-006
- **Description :** Création et modification de la vitrine : nom, métiers, commune/quartier, position (PostGIS), horaires, téléphone, lien WhatsApp ; machine d'états du compte pro (Inscrit → Numéro vérifié → Actif…).
- **Critères d'acceptation :** La vitrine passe Active seulement avec nom, métier, quartier et au moins une photo ; seul le propriétaire peut la modifier.
- **Tests à écrire en premier (TDD) :** Tests : création ; passage Actif conditionnel ; transitions interdites refusées ; modification par un autre utilisateur → 403.

### BE-021 – Médias : envoi direct et miniatures

- **Module :** listings · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** CdC F-11, F-21 ; Séquence 3.2
- **Dépend de :** BE-005
- **Description :** POST /media/upload-url (URL présignée S3, 10 min, types et taille limités) ; enregistrement du média ; worker Celery : miniatures WebP 200/600/1200 px, suppression des métadonnées EXIF.
- **Critères d'acceptation :** Fichier non image ou > 5 Mo refusé ; miniatures créées ; aucune donnée EXIF dans les fichiers produits.
- **Tests à écrire en premier (TDD) :** Tests : URL présignée (S3 simulé avec moto) ; refus type/taille ; worker génère 3 tailles ; EXIF supprimé ; idempotence du worker.

### BE-022 – Galerie de réalisations

- **Module :** shops · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-11
- **Dépend de :** BE-020, BE-021
- **Description :** Ajout, ordre et suppression des photos de réalisations (portfolio) avec légende ; maximum 30 photos.
- **Critères d'acceptation :** Le propriétaire gère sa galerie ; au-delà de 30 photos → erreur.
- **Tests à écrire en premier (TDD) :** Tests : ajout, réordonnancement, suppression ; limite de 30 ; accès d'un tiers refusé.

### BE-023 – QR code et lien court de la vitrine

- **Module :** shops · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-12
- **Dépend de :** BE-020
- **Description :** Lien court public, QR code (PNG/SVG) contenant un jeton signé et renouvelable, servant au partage et à la confirmation des prestations.
- **Critères d'acceptation :** Le QR renvoie vers la vitrine ; un jeton falsifié ou révoqué est refusé.
- **Tests à écrire en premier (TDD) :** Tests : génération ; vérification de signature ; rotation du jeton invalide l'ancien ; lien court résolu.

### BE-024 – Annonces et cycle de vie

- **Module :** listings · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** CdC F-20 ; États 4.1 ; Séquence 3.2
- **Dépend de :** BE-021, BE-020
- **Description :** CRUD annonces (produit ou service, titre, description, prix en GNF entier, catégorie, stock, jusqu'à 5 photos) ; machine d'états Brouillon → En traitement → Publiée → Boostée/Suspendue/Vendue/Expirée → Archivée ; événement listing.published via outbox.
- **Critères d'acceptation :** Une annonce n'est visible que Publiée ou Boostée ; prix négatif refusé ; plus de 5 photos refusé.
- **Tests à écrire en premier (TDD) :** Tests : chaque transition autorisée et interdite ; validation du prix ; publication après miniatures ; événement en outbox ; propriétaire seul autorisé.

### BE-025 – Expiration et archivage automatiques

- **Module :** listings · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** États 4.7
- **Dépend de :** BE-024
- **Description :** Tâche planifiée : expiration après 60 jours sans mise à jour, archivage 90 jours après ; durées paramétrables.
- **Critères d'acceptation :** Les annonces concernées changent d'état et le propriétaire est notifié.
- **Tests à écrire en premier (TDD) :** Tests avec freezegun : J+59 inchangée, J+60 expirée ; archivage à J+150 ; paramètres modifiés pris en compte.

## S3 – Recherche, transactions et avis

### BE-030 – Recherche géographique

- **Module :** search · **Priorité :** MVP · **Estimation :** 4 j
- **Référence :** CdC F-30, F-31, F-32
- **Dépend de :** BE-024, BE-006
- **Description :** GET /search : mot-clé (plein texte PostgreSQL, sans accents), catégorie, métier, commune, rayon autour d'une position ; tri proximité, note, nouveauté, prix ; annonces boostées en tête dans leur zone.
- **Critères d'acceptation :** Résultats corrects selon les filtres ; recherche insensible aux accents ; temps de réponse < 1 s sur 100 000 annonces.
- **Tests à écrire en premier (TDD) :** Tests : chaque filtre ; tri par distance ; « electricien » trouve « électricien » ; boost en tête ; requêtes SQL bornées ; test de performance sur jeu de données généré.

### BE-031 – Vitrine publique et compteurs

- **Module :** shops · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-40, F-80
- **Dépend de :** BE-020
- **Description :** GET vitrine publique (sans données privées), compteurs de vues, clics « appeler » et « WhatsApp » enregistrés de façon asynchrone et dédupliqués.
- **Critères d'acceptation :** La vitrine publique n'expose pas les données privées ; un même visiteur n'est compté qu'une fois par jour.
- **Tests à écrire en premier (TDD) :** Tests : champs exposés ; compteurs incrémentés via le bus ; déduplication ; vitrine suspendue → 404.

### BE-032 – Transaction confirmée par scan du QR

- **Module :** trust · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-50, F-61 ; Séquence 3.3 ; États 4.6
- **Dépend de :** BE-023, BE-005
- **Description :** POST /transactions avec le jeton QR : vérification, anti-doublon (1 par jour, client et boutique), création CONFIRMÉE, événement transaction.confirmed.
- **Critères d'acceptation :** Scan valide → transaction confirmée ; second scan le même jour → refusé ; un pro ne peut pas confirmer sa propre boutique.
- **Tests à écrire en premier (TDD) :** Tests : nominal ; jeton invalide ; doublon ; auto-transaction refusée ; événement en outbox.

### BE-033 – Transaction confirmée par code SMS

- **Module :** trust · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** CdC F-61, F-62 ; États 4.6
- **Dépend de :** BE-032, BE-014
- **Description :** Le pro saisit le numéro du client → code SMS → saisie du code → transaction confirmée ; expiration après 24 h ; contestation par le client sous 7 jours.
- **Critères d'acceptation :** Code correct → confirmée ; sans code en 24 h → expirée ; contestation fondée → annulée avec retrait des points et de l'avis.
- **Tests à écrire en premier (TDD) :** Tests : nominal ; code faux ; expiration (freezegun) ; contestation dans et hors délai ; effets de l'annulation.

### BE-034 – Avis vérifiés

- **Module :** trust · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-50, F-51 ; États 4.4
- **Dépend de :** BE-032
- **Description :** POST /reviews lié à une transaction confirmée (1 avis maximum), note 1–5, texte, photo ; réponse publique du pro ; recalcul de la note moyenne de la vitrine.
- **Critères d'acceptation :** Impossible d'écrire un avis sans transaction confirmée ou deux fois ; la note moyenne est à jour.
- **Tests à écrire en premier (TDD) :** Tests : sans transaction → 403 ; double avis → 409 ; note hors 1–5 refusée ; réponse du pro ; note moyenne recalculée.

### BE-035 – Signalements et modération des avis

- **Module :** trust · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-52 ; États 4.4
- **Dépend de :** BE-034
- **Description :** Signalement d'un avis, d'une annonce ou d'une vitrine ; états de l'avis Soumis → Publié/Quarantaine → Signalé → Masqué/Rejeté.
- **Critères d'acceptation :** Un signalement crée une entrée à modérer ; un avis masqué disparaît de l'affichage public.
- **Tests à écrire en premier (TDD) :** Tests : création de signalement ; transitions de l'avis ; avis masqué absent de l'API publique ; un même utilisateur ne signale pas deux fois.

## S4 – Fidélité et paiements

### BE-040 – Programme de fidélité

- **Module :** loyalty · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-60
- **Dépend de :** BE-020
- **Description :** Le pro crée un programme : tampons (objectif, récompense) ou points ; un programme actif par vitrine ; modification sans léser les cartes en cours.
- **Critères d'acceptation :** Programme créé et visible sur la vitrine ; objectif ≥ 2 ; un seul programme actif.
- **Tests à écrire en premier (TDD) :** Tests : création ; validations ; second programme actif refusé ; changement d'objectif appliqué aux nouvelles cartes seulement.

### BE-041 – Crédit automatique et récompenses

- **Module :** loyalty · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-60, F-61 ; Séquence 3.3 ; États 4.5
- **Dépend de :** BE-040, BE-032
- **Description :** Consommateur de transaction.confirmed : crée ou met à jour la carte du client, ajoute tampon/points, émet loyalty.reward_unlocked à l'objectif.
- **Critères d'acceptation :** Chaque transaction confirmée crédite une fois ; récompense débloquée à l'objectif ; une transaction annulée retire le crédit.
- **Tests à écrire en premier (TDD) :** Tests : crédit ; idempotence (événement reçu 2 fois) ; déblocage ; annulation ; cartes séparées par boutique.

### BE-042 – Utilisation et expiration des récompenses

- **Module :** loyalty · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-60 ; États 4.5
- **Dépend de :** BE-041
- **Description :** Utilisation d'une récompense validée par le pro (remise à zéro du compteur) ; expiration après 60 jours ; carte inactive après 12 mois.
- **Critères d'acceptation :** Récompense utilisable une seule fois ; expirée après 60 jours.
- **Tests à écrire en premier (TDD) :** Tests : utilisation ; double utilisation refusée ; expiration et inactivité (freezegun).

### BE-043 – Solde de fidélité par SMS

- **Module :** loyalty · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-62
- **Dépend de :** BE-041, BE-014
- **Description :** Envoi du solde au client après chaque passage s'il n'a pas l'application ; commande SMS « SOLDE ».
- **Critères d'acceptation :** Le client sans application reçoit un SMS avec son solde après chaque passage.
- **Tests à écrire en premier (TDD) :** Tests : SMS envoyé si pas de jeton push ; pas de SMS si push disponible ; contenu du message.

### BE-044 – Fichier clients du professionnel

- **Module :** loyalty · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-63
- **Dépend de :** BE-041
- **Description :** Liste des clients fidélisés (nom, numéro masqué partiellement, dernière visite, solde) avec filtres ; export réservé à l'abonnement Pro (V1).
- **Critères d'acceptation :** Le pro ne voit que ses propres clients ; les numéros sont partiellement masqués.
- **Tests à écrire en premier (TDD) :** Tests : isolement entre boutiques ; masquage ; filtres et pagination.

### BE-045 – Commandes de paiement

- **Module :** payments · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-70, F-72 ; États 4.3
- **Dépend de :** BE-005
- **Description :** Modèle de commande (produit, montant GNF, opérateur, clé d'idempotence) ; machine d'états Créée → En attente → Payée/Échouée/Expirée → Service activé → Terminée/Remboursée ; reçus.
- **Critères d'acceptation :** Même clé d'idempotence → même commande ; transitions conformes au diagramme ; montant fixé côté serveur.
- **Tests à écrire en premier (TDD) :** Tests : chaque transition autorisée/interdite ; idempotence ; montant imposé par le tarif serveur ; expiration après 15 min.

### BE-046 – Adaptateur Orange Money

- **Module :** payments · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** CdC F-70 ; Séquence 3.4
- **Dépend de :** BE-045
- **Description :** Interface PaymentProvider ; initiation du paiement, webhook signé (vérification de signature, IP, montant), interrogation du statut. Tous les appels simulés en test.
- **Critères d'acceptation :** Webhook valide → commande payée ; signature ou montant faux → rejet et alerte ; webhook dupliqué sans effet.
- **Tests à écrire en premier (TDD) :** Tests avec responses : initiation ; webhook valide ; signature invalide ; montant différent ; doublon ; opérateur indisponible.

### BE-047 – Adaptateur MTN MoMo

- **Module :** payments · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-70
- **Dépend de :** BE-046
- **Description :** Même interface que BE-046 pour MTN MoMo.
- **Critères d'acceptation :** Mêmes critères que BE-046.
- **Tests à écrire en premier (TDD) :** Mêmes familles de tests que BE-046 sur l'adaptateur MoMo.

### BE-048 – Activation et expiration du boost

- **Module :** payments · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-70 ; États 4.1
- **Dépend de :** BE-045, BE-024
- **Description :** Sur paiement confirmé : annonce Boostée jusqu'à la date de fin, dans la zone choisie ; retour automatique à Publiée ; tarifs lus dans le paramétrage.
- **Critères d'acceptation :** Boost actif immédiatement après paiement ; fin automatique ; annonce suspendue non boostable.
- **Tests à écrire en premier (TDD) :** Tests : activation ; expiration (freezegun) ; refus sur annonce suspendue ; prolongation d'un boost en cours.

### BE-049 – Interrogation de secours et rapprochement

- **Module :** payments · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §3.6 ; Séquence 3.4
- **Dépend de :** BE-046, BE-047
- **Description :** Tâche : interroger le statut des commandes en attente depuis 2 min ; rapprochement quotidien avec les relevés des opérateurs et rapport d'écarts.
- **Critères d'acceptation :** Une commande sans webhook est mise à jour par interrogation ; les écarts sont listés.
- **Tests à écrire en premier (TDD) :** Tests : commande en attente → interrogée → payée ; relevé avec écart → rapport ; pas de double activation.

## S5 – Tableaux de bord et back-office

### BE-060 – Tableau de bord du professionnel

- **Module :** shops · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-80
- **Dépend de :** BE-031, BE-041
- **Description :** Statistiques par période : vues, appels, clics WhatsApp, avis, note, clients fidèles, transactions.
- **Critères d'acceptation :** Chiffres corrects par période ; le pro ne voit que ses données.
- **Tests à écrire en premier (TDD) :** Tests : agrégats sur jeu de données connu ; périodes ; isolement entre boutiques.

### BE-061 – Notifications push et repli SMS

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Architecture §3.4
- **Dépend de :** BE-005, BE-014
- **Description :** Enregistrement des jetons FCM ; worker de notifications : push en priorité, SMS si pas d'application ; modèles de messages en français.
- **Critères d'acceptation :** Notification reçue par push si possible, sinon par SMS ; jeton FCM invalide supprimé.
- **Tests à écrire en premier (TDD) :** Tests : choix du canal ; jeton invalide ; nouvelle tentative ; pas d'envoi marketing sans consentement.

### BE-062 – API back-office : référentiels

- **Module :** backoffice · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-100
- **Dépend de :** BE-006
- **Description :** CRUD catégories, métiers, communes et quartiers, réservé aux administrateurs.
- **Critères d'acceptation :** Seul un admin peut modifier ; une catégorie utilisée ne peut pas être supprimée (désactivation).
- **Tests à écrire en premier (TDD) :** Tests de permissions par rôle ; suppression bloquée ; désactivation.

### BE-063 – Modération

- **Module :** backoffice · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-101
- **Dépend de :** BE-035, BE-024
- **Description :** File de modération (annonces, vitrines, avis, signalements), actions valider / suspendre / masquer avec motif, notification à l'auteur.
- **Critères d'acceptation :** Le modérateur traite la file ; chaque action est tracée avec son motif.
- **Tests à écrire en premier (TDD) :** Tests : file filtrée ; chaque action et sa transition d'état ; trace d'audit ; accès refusé à un client.

### BE-064 – Ambassadeurs et inscription assistée

- **Module :** ambassadors · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-03, F-102
- **Dépend de :** BE-020
- **Description :** Code ambassadeur, inscription d'un pro par un ambassadeur (photo de la boutique, position), vérification terrain (badge), calcul des commissions sur inscriptions actives.
- **Critères d'acceptation :** Une inscription est rattachée à l'ambassadeur ; commission due seulement si la vitrine devient active.
- **Tests à écrire en premier (TDD) :** Tests : rattachement ; commission conditionnelle ; vérification terrain → badge ; un ambassadeur ne voit que ses inscriptions.

### BE-065 – Paramétrage des tarifs et durées

- **Module :** backoffice · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** CdC F-103
- **Dépend de :** BE-048
- **Description :** Tarifs des boosts (durée, zone), abonnement, crédits SMS ; durées métier (expiration annonces, récompenses, contestation).
- **Critères d'acceptation :** Un changement de tarif s'applique aux nouvelles commandes seulement.
- **Tests à écrire en premier (TDD) :** Tests : lecture des tarifs par le module paiements ; historique ; commandes existantes inchangées.

### BE-066 – Tableaux de bord administrateur

- **Module :** backoffice · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-104 ; KPI
- **Dépend de :** BE-060
- **Description :** Indicateurs : inscriptions, pros actifs, rétention, avis, revenus, SMS envoyés et coût.
- **Critères d'acceptation :** Indicateurs corrects sur un jeu de données connu.
- **Tests à écrire en premier (TDD) :** Tests d'agrégats ; accès réservé aux admins.

### BE-067 – Comptes internes, suspension et audit

- **Module :** backoffice · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** CdC F-105 ; États 4.2
- **Dépend de :** BE-063
- **Description :** Gestion des rôles internes, suspension/réactivation de comptes, journal d'audit consultable (qui, quoi, quand).
- **Critères d'acceptation :** Toute action d'administration est journalisée ; un compte suspendu ne peut plus se connecter.
- **Tests à écrire en premier (TDD) :** Tests : suspension → jetons révoqués et connexion refusée ; réactivation ; journal complet.

## S6 – Durcissement avant pilote

### BE-070 – Tests de charge

- **Module :** core · **Priorité :** MVP · **Estimation :** 2 j
- **Référence :** Exigences non fonctionnelles
- **Dépend de :** S5 terminé
- **Description :** Scénarios Locust : recherche, vitrine, publication, scan, webhook ; objectif p95 < 500 ms pour 200 utilisateurs simultanés.
- **Critères d'acceptation :** Rapport de charge conforme aux objectifs ; goulots corrigés.
- **Tests à écrire en premier (TDD) :** Scénarios Locust versionnés ; seuils vérifiés automatiquement.

### BE-071 – Revue de sécurité

- **Module :** core · **Priorité :** MVP · **Estimation :** 3 j
- **Référence :** Architecture §7
- **Dépend de :** S5 terminé
- **Description :** OWASP API Top 10 : accès croisés entre comptes, injection, quotas, en-têtes, secrets ; correction des écarts.
- **Critères d'acceptation :** Aucun défaut bloquant ouvert.
- **Tests à écrire en premier (TDD) :** Tests automatisés d'accès croisé pour chaque endpoint (deux comptes) ; schemathesis sur tout le schéma.

### BE-072 – Données de démonstration et documentation

- **Module :** core · **Priorité :** MVP · **Estimation :** 1 j
- **Référence :** Plan de lancement
- **Dépend de :** S5 terminé
- **Description :** Commande seed_demo (vitrines, annonces, avis réalistes), documentation d'exploitation (variables, commandes, reprise).
- **Critères d'acceptation :** Environnement de démo prêt en une commande.
- **Tests à écrire en premier (TDD) :** Test : seed_demo s'exécute deux fois sans doublon.

## V1 – Après le pilote

### BE-080 – Badges et abonnement Pro

- **Module :** shops · **Priorité :** V1 · **Estimation :** 3 j
- **Référence :** CdC F-05, F-71
- **Dépend de :** BE-045
- **Description :** Badges numéro vérifié, Pro, vérifié terrain ; abonnement mensuel payé par mobile money, renouvellement et expiration.
- **Critères d'acceptation :** Badge Pro actif pendant l'abonnement ; retour au statut Actif à l'expiration.
- **Tests à écrire en premier (TDD) :** Tests : souscription, renouvellement, expiration, droits associés.

### BE-081 – Crédits SMS et campagnes de relance

- **Module :** campaigns · **Priorité :** V1 · **Estimation :** 4 j
- **Référence :** CdC F-64, F-71 ; Séquence 3.6
- **Dépend de :** BE-061, BE-044
- **Description :** Achat de crédits, création de campagne ciblant les clients ayant consenti, envoi par lots, statistiques, débit réel.
- **Critères d'acceptation :** Seuls les clients consentants sont ciblés ; crédits insuffisants → 402.
- **Tests à écrire en premier (TDD) :** Tests : ciblage ; réservation et débit des crédits ; envoi par lots ; statistiques.

### BE-082 – Recherche et publication par SMS

- **Module :** search · **Priorité :** V1 · **Estimation :** 3 j
- **Référence :** CdC F-90, F-91 ; Séquence 3.5
- **Dépend de :** BE-030, BE-014
- **Description :** Passerelle SMS : commandes « MÉTIER QUARTIER », « SOLDE », publication simple d'annonce ; messages d'aide.
- **Critères d'acceptation :** Une commande comprise renvoie les 3 meilleurs pros ; une commande incomprise renvoie l'aide.
- **Tests à écrire en premier (TDD) :** Tests : analyse des commandes (accents, fautes courantes) ; réponse ; aucun résultat → quartiers voisins.

### BE-083 – Anti-fraude des avis et des OTP

- **Module :** trust · **Priorité :** V1 · **Estimation :** 3 j
- **Référence :** CdC F-53
- **Dépend de :** BE-035
- **Description :** Règles : rafales d'OTP, avis depuis le même appareil, comptes liés ; mise en quarantaine.
- **Critères d'acceptation :** Les avis suspects passent en quarantaine.
- **Tests à écrire en premier (TDD) :** Tests par règle ; faux positifs sur cas légitimes.

### BE-084 – Demandes de devis et rendez-vous

- **Module :** trust · **Priorité :** V1 · **Estimation :** 3 j
- **Référence :** CdC F-41
- **Dépend de :** BE-020
- **Description :** Le client envoie une demande à un ou plusieurs artisans ; réponses et suivi.
- **Critères d'acceptation :** Demande reçue par les artisans choisis ; statut suivi.
- **Tests à écrire en premier (TDD) :** Tests : envoi multiple ; réponses ; droits d'accès.

### BE-085 – Messagerie interne

- **Module :** trust · **Priorité :** V1 · **Estimation :** 4 j
- **Référence :** CdC F-42
- **Dépend de :** BE-021
- **Description :** Conversations client–pro, photos et notes vocales, signalement.
- **Critères d'acceptation :** Seuls les deux participants lisent la conversation.
- **Tests à écrire en premier (TDD) :** Tests : création, envoi, pagination, droits, signalement.

### BE-086 – Promotions, favoris et alertes

- **Module :** listings · **Priorité :** V1 · **Estimation :** 3 j
- **Référence :** CdC F-22, F-33
- **Dépend de :** BE-030
- **Description :** Promotions à durée limitée (prix barré) ; favoris ; alertes de recherche.
- **Critères d'acceptation :** La promotion s'arrête à sa date de fin ; une alerte notifie les nouvelles annonces correspondantes.
- **Tests à écrire en premier (TDD) :** Tests : fin de promotion ; correspondance des alertes ; fréquence d'envoi.

### BE-087 – Résumé hebdomadaire par SMS

- **Module :** shops · **Priorité :** V1 · **Estimation :** 1 j
- **Référence :** CdC F-81
- **Dépend de :** BE-060
- **Description :** SMS hebdomadaire aux pros : vues, appels, nouveaux avis.
- **Critères d'acceptation :** Envoyé une fois par semaine aux pros actifs ayant accepté.
- **Tests à écrire en premier (TDD) :** Tests : contenu ; planification ; désinscription.

### BE-088 – Parrainage client

- **Module :** campaigns · **Priorité :** V1 · **Estimation :** 2 j
- **Référence :** CdC F-65
- **Dépend de :** BE-041
- **Description :** Code de parrainage ; bonus au parrain quand le filleul fait sa première transaction confirmée.
- **Critères d'acceptation :** Bonus attribué une seule fois, après transaction confirmée du filleul.
- **Tests à écrire en premier (TDD) :** Tests : attribution ; auto-parrainage refusé ; doublons.

### BE-089 – Moteur Meilisearch

- **Module :** search · **Priorité :** V1 · **Estimation :** 3 j
- **Référence :** Architecture §3.5
- **Dépend de :** BE-030
- **Description :** Indexation alimentée par les événements, recherche tolérante aux fautes, bascule depuis PostgreSQL.
- **Critères d'acceptation :** Résultats équivalents ou meilleurs qu'avec PostgreSQL ; index reconstructible.
- **Tests à écrire en premier (TDD) :** Tests d'indexation par événement ; reconstruction complète ; tolérance aux fautes.

### BE-090 – Notifications WhatsApp Business

- **Module :** core · **Priorité :** V1 · **Estimation :** 2 j
- **Référence :** Architecture §3.6
- **Dépend de :** BE-061
- **Description :** Adaptateur WhatsApp Business (modèles de messages approuvés) dans le worker de notifications.
- **Critères d'acceptation :** Message envoyé via WhatsApp si l'utilisateur l'a accepté.
- **Tests à écrire en premier (TDD) :** Tests avec API simulée ; repli SMS en cas d'échec.
