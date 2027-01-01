# Suivi des tâches backend

Statuts : À faire · En cours · En revue QA · Rejeté QA · Bloqué · Terminé (uniquement après un verdict QA APPROUVÉ).
Règles de mise à jour : skill `boutik224-backend-tasks`. Détail des tâches : `.claude/skills/boutik224-backend-tasks/references/taches-backend.md`.

## S0 – Socle technique

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-001 | Initialiser le projet Django | En revue QA | — | — | `docs/handoffs/SETUP-01.md` (couverture partielle, pas de rapport QA propre à la tâche) |
| BE-001-a | Correctif : démarrage sûr en production (validation des clés et du proxy, test `DEBUG`, `.env.example` complet) | Terminé | APPROUVÉ (0 BLOQUANT · 2 MAJEUR · 3 MINEUR) | 2026-12-22 | `docs/handoffs/BE-001-a.md` · `docs/qa/BE-001-a-backend.md` (branche `fix/BE-001-a-demarrage-prod`) ; issu des revues BE-001, BE-010, BE-011 et BE-012 ; **`TRUSTED_PROXY_COUNT` devient obligatoire en production** |
| BE-001-b | Correctif de BE-001-a : tests aux bornes des seuils de clés, hôtes vides, validation de `TRUSTED_PROXY_COUNT` hors production, `config/celery.py` sans repli vers dev | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR) | 2026-12-22 | `docs/handoffs/BE-001-b.md` · `docs/qa/BE-001-b-backend.md` ; suite de `docs/qa/BE-001-a-backend.md` (M1, M2, m1) ; branche `fix/BE-001-b-bornes-demarrage-prod` |
| BE-002 | Outillage qualité et tests | Rejeté QA | REJETÉ (2 bloquants, 3 majeurs, 7 mineurs) | 2026-12-21 | `docs/handoffs/SETUP-01.md` ; `docs/qa/BE-002-backend.md` ; correctif BE-002-a |
| BE-002-a | Correctif : hooks pre-commit, factories de test, seuil de couverture de 90 % dans `make check`, blocage des appels réseau dans les tests | Terminé | APPROUVÉ (0 bloquant, 1 majeur reporté, 5 mineurs) | 2026-12-22 | `docs/handoffs/BE-002-a.md` ; `docs/qa/BE-002-a-backend.md` |
| BE-002-b | Correctif : CI de `main` au vert (schéma OpenAPI, environnement S3 des tests de production, `.env.example`, factories `listings`, exception Pillow) | Terminé | APPROUVÉ (0 bloquant, 0 majeur, 4 mineurs) | 2026-12-22 | `docs/handoffs/BE-002-b.md` ; `docs/qa/BE-002-b-backend.md` |
| BE-003 | Format d'erreur, pagination et conventions d'API | Rejeté QA | REJETÉ (2 bloquants, 4 majeurs, 6 mineurs) | 2026-12-21 | `docs/handoffs/SETUP-01.md` ; `docs/qa/BE-003-backend.md` ; correctif BE-003-a |
| BE-003-a | Correctif : limitation de débit par défaut, erreurs 404/500 au format JSON commun, tests de pagination et de préfixe renforcés | Terminé | APPROUVÉ (0 bloquant, 0 majeur, 3 mineurs) | 2026-12-22 | `docs/handoffs/BE-003-a.md` ; `docs/qa/BE-003-a-backend.md` |
| BE-004 | Contrat OpenAPI | Terminé | APPROUVÉ (0 bloquant, 1 majeur, 4 mineurs) | 2026-12-21 | `docs/handoffs/BE-004.md` ; `docs/qa/BE-004-backend.md` |
| BE-005 | Outbox, bus d'événements et Celery | Terminé | APPROUVÉ (0 bloquant, 3 majeurs, 5 mineurs) | 2026-12-21 | `docs/handoffs/BE-005.md` ; `docs/qa/BE-005-backend.md` |
| BE-005-a | Correctif : câblage RabbitMQ/beat/file `events` et reprise des traitements en échec | Terminé | APPROUVÉ | 2026-12-22 | `docs/handoffs/BE-005-a.md` · `docs/qa/BE-005-a-backend.md` (seconde revue ; suivi : journaux Celery, test instable) |
| BE-005-b | Correctif : arguments des tâches Celery absents des logs (M4) et test de masquage stable (M5) | Terminé | APPROUVÉ | 2026-12-22 | `docs/handoffs/BE-005-b.md` · `docs/qa/BE-005-b-backend.md` (0 bloquant, 3 majeurs, 2 mineurs ; suivi : tâche non enregistrée, get_task_logger) |
| BE-006 | Référentiels : communes, quartiers, catégories, métiers | Terminé | APPROUVÉ (0 bloquant, 2 majeurs, 4 mineurs) | 2026-12-21 | `docs/handoffs/BE-006.md` ; `docs/qa/BE-006-backend.md` |
| BE-006-a | Correctif : `load_referentials` ne réactive plus les éléments désactivés | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 1 MINEUR) | 2026-12-21 | `docs/handoffs/BE-006-a.md` · `docs/qa/BE-006-a-backend.md` (branche `fix/BE-006-a-referentiels-inactifs`) |
| BE-007 | Observabilité | Terminé | APPROUVÉ (0 bloquant, 3 majeurs, 4 mineurs) | 2026-12-21 | `docs/handoffs/BE-007.md` ; `docs/qa/BE-007-backend.md` |
| BE-007-a | Correctif : masquage des numéros encodés dans les URL et des logs `get_task_logger` de Celery | Terminé | APPROUVÉ (0 bloquant, 0 majeur, 4 mineurs) | 2026-12-22 | `docs/handoffs/BE-007-a.md` ; `docs/qa/BE-007-a-backend.md` ; suite de `docs/qa/BE-007-backend.md` (M1, M2) ; lancée en parallèle de BE-002-a à la demande |
| BE-008 | Pipeline CI GitLab (partie backend) | Terminé | APPROUVÉ (0 bloquant, 5 majeurs, 4 mineurs) | 2026-12-21 | `docs/handoffs/BE-008.md` ; `docs/qa/BE-008-backend.md` ; protection de `main` à activer |
| BE-008-a | Correctif : `backend-ci-ok` sur toutes les PR, même sans changement backend ; auto-test lancé par la CI ; pip-audit dans `make check` et chaque semaine | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 4 MINEUR) | 2026-12-21 | `docs/handoffs/BE-008-a.md` · `docs/qa/BE-008-a-backend.md` (branche `fix/BE-008-a-ci-toutes-pr`) ; à fusionner avant de protéger `main` |

## S1 – Comptes et authentification

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-010 | Modèle utilisateur | Terminé | APPROUVÉ (0 bloquant, 3 majeurs, 8 mineurs) | 2026-12-21 | `docs/handoffs/BE-010.md` ; `docs/qa/BE-010-backend.md` |
| BE-010-a | Correctif : commandes de rotation des clés (rechiffrement, recalcul des empreintes) et remise à zéro fiable de `phone_verified_at` | Terminé | APPROUVÉ (0 bloquant, 0 majeur, 4 mineurs) | 2026-12-22 | `docs/handoffs/BE-010-a.md` (branche `fix/BE-010-a-rotation-cles`) ; `docs/qa/BE-010-a-backend.md` · suite de `docs/qa/BE-010-backend.md` (MAJEUR 2, MINEUR 3) |
| BE-011 | Demande de code OTP | Terminé | APPROUVÉ (0 bloquant, 3 majeurs, 5 mineurs) | 2026-12-21 | `docs/handoffs/BE-011.md` ; `docs/qa/BE-011-backend.md` |
| BE-011-a | Correctif : envoi des SMS en arrière-plan, nombre de workers de l'API, alerte sur les quotas atteints | Terminé | APPROUVÉ | 2026-12-22 | `docs/handoffs/BE-011-a.md` · `docs/qa/BE-011-a-backend.md` (approbation conditionnée à BE-005-a ; 2 majeurs de suivi : métriques multi-processus et worker) ; branche `fix/BE-011-a-sms-arriere-plan`, empilée sur `fix/BE-005-a-bus-evenements` (fusionner après BE-005-a) |
| BE-011-b | Correctif de BE-011-a : métriques multi-processus (API et worker), bornes de gunicorn, TTL du jeton OTP | Terminé | APPROUVÉ (2e revue, 0 bloquant, 0 majeur, 1 mineur) | 2026-12-22 | `docs/handoffs/BE-011-b.md` · `docs/qa/BE-011-b-backend.md` ; suivi : m-4 (3 tests ajoutés après le code, historique non réécrit) ; branche `fix/BE-011-b-metriques-multiprocess`, empilée sur `fix/BE-011-a-sms-arriere-plan` : fusionner après BE-005-a et BE-011-a |
| BE-012 | Vérification OTP et émission des jetons | Terminé | APPROUVÉ (0 bloquant, 3 majeurs, 5 mineurs) | 2026-12-21 | `docs/handoffs/BE-012.md` ; `docs/qa/BE-012-backend.md` |
| BE-012-a | Correctif : compteur d'essais OTP et quota de vérification (ne compter que les échecs) | Terminé | APPROUVÉ (0 bloquant, 2 majeurs, 5 mineurs) | 2026-12-23 | `docs/handoffs/BE-012-a.md` · `docs/qa/BE-012-a-backend.md` (branche `fix/BE-012-a-compteur-essais-otp`) ; suite de `docs/qa/BE-012-backend.md` (MAJEUR 1, 2) ; MAJEUR 1 atténué seulement : suivis : BE-012-b et `docs/tasks/FE-011.md` |
| BE-012-b | Lier le code de connexion à la demande : un tiers ne peut plus détruire le code d'un autre numéro | Terminé | Backend APPROUVÉ (0 BLOQUANT · 2 MAJEUR · 6 MINEUR) ; front APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 4 MINEUR) | 2026-12-29 | `docs/handoffs/BE-012-b.md` · `docs/qa/BE-012-b-backend.md` · `docs/handoffs/BE-012-b-front.md` · `docs/qa/BE-012-b-front.md` ; majeurs backend repris en BE-012-c |
| BE-012-c | Quotas de connexion : ni blocage d'un numéro par un tiers, ni force brute au long cours | Terminé | APPROUVÉ, validation finale sur 12eda63 (0 BLOQUANT · 0 MAJEUR · 10 MINEUR ouverts) | 2026-12-30 | `docs/handoffs/BE-012-c.md` · `docs/qa/BE-012-c-backend.md` ; fiche : `docs/tasks/BE-012-c.md` |
| BE-013 | Rafraîchissement, déconnexion et appareils | Terminé | APPROUVÉ | 2026-12-21 | `docs/handoffs/BE-013.md` · `docs/qa/BE-013-backend.md` |
| BE-013-a | Codes 401 unifiés (`not_authenticated` / `invalid_token`) et exemples OpenAPI | Terminé | APPROUVÉ | 2026-12-22 | `docs/handoffs/BE-013-a.md` · `docs/qa/BE-013-a-backend.md` |
| BE-013-b | Délai de grâce au renouvellement de session : le dernier jeton remplacé reste accepté un court instant (réseau instable) | Terminé | APPROUVÉ (intégration avec `main` : 0 bloquant, 1 majeur côté frontend, 3 mineurs) | 2026-12-23 | `docs/handoffs/BE-013-b.md` · `docs/qa/BE-013-b-backend.md` ; détail : `docs/tasks/BE-013-b.md` ; risque du handoff §7 accepté le 2026-12-24 ; libellé « Dernière connexion » fait côté frontend ; bénéfice effectif avec `docs/tasks/FE-014.md` |
| BE-014 | Interface fournisseur SMS | Terminé | APPROUVÉ | 2026-12-21 | `docs/handoffs/BE-014.md` · `docs/qa/BE-014-backend.md` |
| BE-014-a | Code de connexion par e-mail, second canal | En revue QA | REJETÉ (seconde revue : 1 BLOQUANT · 1 MAJEUR · 3 MINEUR, fca8679) | 2027-01-01 | fiche : `docs/tasks/BE-014-a.md` ; `docs/handoffs/BE-014-a.md` · `docs/qa/BE-014-a-backend.md` ; suite : FE-040, effets sur BE-074 |
| BE-014-b | Code de connexion généré depuis l'admin, alternative au SMS | Terminé | APPROUVÉ (seconde revue : 0 BLOQUANT · 1 MAJEUR · 8 MINEUR) | 2026-12-22 | `docs/handoffs/BE-014-b.md` · `docs/qa/BE-014-b-backend.md` ; mergée dans `main` (PR #35) ; `beat` unique à déployer pour la purge à 12 mois ; M1 (masquage du motif) à corriger avant usage réel |
| BE-014-c | Correctif : numéros collés masqués, réservation libérée après échec, plafond de conservation, tests manquants | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 6 MINEUR) | 2026-12-22 | `docs/handoffs/BE-014-c.md` · `docs/qa/BE-014-c-backend.md` (branche `fix/BE-014-c-masquage-numeros`) ; suivi : M1 (masquage des logs) |
| BE-014-d | Correctif : régression du masquage des logs, coût linéaire, autres écritures de chiffres | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 5 MINEUR) | 2026-12-26 | `docs/handoffs/BE-014-d.md` · `docs/qa/BE-014-d-backend.md` ; suivi : M1 (fin de numéro lue comme un montant, textes publiés) |
| BE-015 | Profil, consentements et suppression du compte | Terminé | APPROUVÉ | 2026-12-21 | `docs/handoffs/BE-015.md` · `docs/qa/BE-015-backend.md` |

## S2 – Vitrines, médias et annonces

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-020 | Vitrine professionnelle | Terminé | APPROUVÉ | 2026-12-21 | `docs/handoffs/BE-020.md` · `docs/qa/BE-020-backend.md` |
| BE-020-b | Description de la vitrine (avec FE-020) | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR soldé · 3 MINEUR) | 2026-12-25 | `docs/handoffs/BE-020-b.md` · `docs/qa/BE-020-b-backend.md` (branche `feat/BE-020-b-description-vitrine`) ; limite de 500 caractères à confirmer |
| BE-021 | Médias : envoi direct et miniatures | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 4 MINEUR ; 1re revue REJETÉ : 1 BLOQUANT · 4 MAJEUR · 7 MINEUR) | 2026-12-22 | `docs/handoffs/BE-021.md` · `docs/qa/BE-021-backend.md` (branche `feat/BE-021-medias-miniatures`) |
| BE-021-a | Correctif : application des choix produit sur les médias (copie maîtresse, sRGB, envoi réservé aux pros, cycle de vie `uploads/`, reprise `storage_error`) | Terminé | APPROUVÉ (0 BLOQUANT · 2 MAJEUR · 6 MINEUR) | 2026-12-22 | `docs/handoffs/BE-021-a.md` · `docs/qa/BE-021-a-backend.md` (branche `fix/BE-021-a-choix-medias`) |
| BE-021-b | Correctif de BE-021-a : purge sûre du stockage (échecs par objet, préfixes valides, garde du modèle) | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 3 MINEUR) | 2026-12-22 | `docs/handoffs/BE-021-b.md` · `docs/qa/BE-021-b-backend.md` (branche `fix/BE-021-b-purge-sure`) |
| BE-021-c | Correctif de BE-021-b : purge RGPD isolée par média (échecs repris, abandon avec décompte, validation d'identifiant harmonisée) | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR) | 2026-12-22 | `docs/handoffs/BE-021-c.md` · `docs/qa/BE-021-c-backend.md` (branche `fix/BE-021-c-purge-isolee`, empilée sur `fix/BE-021-b-purge-sure`) |
| BE-021-d | Nettoyer les médias qui ne servent plus (photo retirée encore lisible à son adresse) | Terminé | APPROUVÉ (validation finale sur `f502955` : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR ; 1re revue : 0 · 4 MAJEUR · 4 MINEUR) | 2026-12-30 | `docs/handoffs/BE-021-d.md` · `docs/qa/BE-021-d-backend.md` ; fiche : `docs/tasks/BE-021-d.md` (branche `feat/BE-021-d-nettoyage-medias`) |
| BE-021-e | Reprise des purges de médias abandonnées et alertes sur l'outbox et les `FailedEvent` | Terminé | APPROUVÉ (validation finale : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR ; 1re revue : 3 MAJEUR · 6 MINEUR, soldés) | 2026-12-30 | `docs/handoffs/BE-021-e.md` ; fiche : `docs/tasks/BE-021-e.md` · `docs/qa/BE-021-e-backend.md` (branche `fix/BE-021-e-reprise-purges-alertes`, empilée sur BE-021-d) |
| BE-022 | Galerie de réalisations | Terminé | APPROUVÉ (0 BLOQUANT · 3 MAJEUR · 4 MINEUR) | 2026-12-24 | `docs/handoffs/BE-022.md` · `docs/qa/BE-022-backend.md` (branche `feat/BE-022-galerie-realisations`) ; suivi prioritaire : M1 préexistant (vitrine d'un compte supprimé restée publique), bloquant avant mise en production |
| BE-015-a | Fermer et vider la vitrine d'un compte supprimé (données personnelles restées publiques) | Terminé | APPROUVÉ (contre-revue : 0 BLOQUANT · 1 MAJEUR reporté en BE-021-e · 4 MINEUR) | 2026-12-24 | `docs/handoffs/BE-015-a.md` · `docs/qa/BE-015-a-backend.md` (branche `fix/BE-015-a-vitrine-compte-supprime`) ; reprise en production à lancer par le responsable du projet |
| BE-023 | QR code et lien court de la vitrine | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR ; 1re revue REJETÉ) | 2026-12-21 | `docs/handoffs/BE-023.md` · `docs/qa/BE-023-backend.md` |
| BE-024 | Annonces et cycle de vie | Terminé | APPROUVÉ (contre-revue de `a8c9e15` : 0 BLOQUANT · 2 MAJEUR reportés en BE-024-a · 3 MINEUR) | 2026-12-24 | `docs/handoffs/BE-024.md` · `docs/qa/BE-024-backend.md` (branche `feat/BE-024-annonces-cycle-de-vie`) ; suivi : quota et contenu suspendu (BE-024-a), 404 qui masque une erreur, ordre des verrous non prouvé ; hypothèses P1, P2, P4 à trancher avant fusion |
| BE-024-a | Abus et modération des annonces avant l'ouverture au public (quota, suspension contournable, compte désactivé) | Terminé | APPROUVÉ (contre-revue de `7cfa635` : 0 BLOQUANT · 0 MAJEUR · 3 MINEUR ; 1re revue REJETÉ) | 2026-12-30 | `docs/handoffs/BE-024-a.md` · `docs/qa/BE-024-a-backend.md` ; suivi : coût de la recherche à grande échelle, publication en attente à la désactivation, quota consommé par une publication échouée ; fiche : `docs/tasks/BE-024-a.md` |
| BE-025 | Expiration et archivage automatiques | Terminé | APPROUVÉ (0 BLOQUANT · 4 MAJEUR dont 1 corrigé · 5 MINEUR) | 2026-12-25 | `docs/handoffs/BE-025.md` · `docs/qa/BE-025-backend.md` ; avant la production : notification du propriétaire (BE-061) et archivage à la réactivation d'une vitrine, à décider |

## S3 – Recherche, transactions et avis

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-030 | Recherche géographique | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR) | 2026-12-29 | `docs/handoffs/BE-030.md` · `docs/qa/BE-030-backend.md` ; suivi : confusions rares « dés »/« né », « farine de son », tableau du handoff §14 (BE-089 pour le moteur) |
| BE-031 | Vitrine publique et compteurs | Terminé | APPROUVÉ (validation finale sur `81422ac` : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR ; 1re revue REJETÉ) | 2026-12-30 | `docs/handoffs/BE-031.md` · `docs/qa/BE-031-backend.md` ; plafond de 50 visiteurs non connectés par adresse, jour et compteur, à ajuster selon l’usage |
| BE-032 | Transaction confirmée par scan du QR | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 3 MINEUR) | 2026-12-28 | `docs/handoffs/BE-032.md` · `docs/qa/BE-032-backend.md` ; suivi en BE-033 : test du verrou contre la suppression de compte, jour occupé par une transaction en attente ou expirée |
| BE-033 | Transaction confirmée par code SMS | Terminé | APPROUVÉ (contre-revue : 0 BLOQUANT · 0 MAJEUR · 4 MINEUR) | 2026-12-28 | `docs/handoffs/BE-033.md` · `docs/qa/BE-033-backend.md` ; mettre à jour les workers avant l’API au déploiement |
| BE-034 | Avis vérifiés | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 6 MINEUR) | 2026-12-30 | `docs/handoffs/BE-034.md` · `docs/qa/BE-034-backend.md` ; lancement sans photo ; suivi : tests des verrous et des refus de réponse ; fusion après approbation de BE-031 |
| BE-035 | Signalements et modération des avis | Terminé | APPROUVÉ (0 BLOQUANT · 2 MAJEUR · 3 MINEUR) | 2026-12-30 | `docs/handoffs/BE-035.md` · `docs/qa/BE-035-backend.md` ; traitement par l’équipe : BE-063 ; suivi : refuser `review` dans `settle_reports` avant BE-063, tests des gardes ; fusion après BE-034 |

## S4 – Fidélité et paiements

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-040 | Programme de fidélité | Terminé | APPROUVÉ (0 BLOQUANT · 2 MAJEUR · 4 MINEUR) | 2026-12-28 | `docs/handoffs/BE-040.md` · `docs/qa/BE-040-backend.md` ; suivi en BE-041 : tests des conditions publiées et du verrou du compte (M1, M2), interblocage à la suppression d’un client, quota d’écriture |
| BE-041 | Crédit automatique et récompenses | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 4 MINEUR, validation finale sur 87de58f) | 2026-12-30 | `docs/handoffs/BE-041.md` · `docs/qa/BE-041-backend.md` ; suivi : récompense abandonnée à la fusion ou différée après annulation (BE-042), carte par numéro (reprise, conservation), test de l'arrondi du coût |
| BE-042 | Utilisation et expiration des récompenses | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR, validation finale sur 842c3de) | 2026-12-30 | `docs/handoffs/BE-042.md` · `docs/qa/BE-042-backend.md` ; à trancher : remise des récompenses par une vitrine suspendue ou fermée et sans preuve de présence du client |
| BE-042-c | Récompenses prolongées de la durée de la suspension du commerçant | À faire | — | — | décision du responsable produit du 2026-12-31 (BE-067, M2) : compte ou vitrine suspendus, suspensions cumulées, pas une vitrine fermée par le commerçant |
| BE-043 | Solde de fidélité par SMS | Terminé | APPROUVÉ (0 BLOQUANT · 1 MAJEUR · 3 MINEUR, contre-revue sur 947eac2) | 2026-12-30 | `docs/handoffs/BE-043.md` · `docs/qa/BE-043-backend.md` ; N1 et N3 corrigés après la revue ; suivi : tests (N4) |
| BE-043-a | Commande SMS « SOLDE » | Bloqué | — | — | fiche : `docs/tasks/BE-043-a.md` ; attend le choix d'un fournisseur capable de recevoir des SMS |
| BE-044 | Fichier clients du professionnel | Terminé | APPROUVÉ (0 BLOQUANT · 3 MAJEUR · 6 MINEUR, sur eb02c6b) | 2026-12-30 | `docs/handoffs/BE-044.md` · `docs/qa/BE-044-backend.md` ; suivi : numéro saisi dans le nom (M1), cartes sans passage valide à trancher (M2), test de la récompense utilisée (M3) |
| BE-045 | Commandes de paiement | Terminé | APPROUVÉ (0 BLOQUANT · 2 MAJEUR · 5 MINEUR) | 2026-12-28 | `docs/handoffs/BE-045.md` · `docs/qa/BE-045-backend.md` ; suivi en BE-046 : tests des verrous (M1), référence d’initiation distincte de celle du paiement (M2), mineurs ; tarifs à saisir (BE-065) |
| BE-046 | Adaptateur Orange Money | Terminé | APPROUVÉ (contre-revue : 0 BLOQUANT · 0 MAJEUR · 4 MINEUR) | 2026-12-29 | `docs/handoffs/BE-046.md` · `docs/qa/BE-046-backend.md` ; protocole à confirmer avant toute configuration réelle ; avant la production : BE-049 et limite sur les notifications refusées (m4) |
| BE-047 | Adaptateur MTN MoMo | Terminé | APPROUVÉ (contre-revue sur 8181c81 : 0 BLOQUANT · 1 MAJEUR · 2 MINEUR) | 2026-12-30 | `docs/handoffs/BE-047.md` · `docs/qa/BE-047-backend.md` ; suivi : tester le quota sur deux écritures d’un même numéro (M2) ; protocole à confirmer avec MTN ; avant la production : BE-049, masquage chez le mandataire frontal, limite sur les notifications refusées |
| BE-048 | Activation et expiration du boost | Terminé | APPROUVÉ (sur 48e4108 : 0 BLOQUANT · 3 MAJEUR · 6 MINEUR) | 2026-12-31 | `docs/handoffs/BE-048.md` · `docs/qa/BE-048-backend.md` ; à arbitrer : prolongation non servie perdue à l’archivage (M1) ; suivi : tester le refus de rembourser une commande en attente (M2), alléger `process_boosts` (M3) |
| BE-049 | Interrogation de secours et rapprochement | Terminé | APPROUVÉ (contre-revue sur 02f3a32 : 0 BLOQUANT · 0 MAJEUR · 7 MINEUR) | 2026-12-30 | `docs/handoffs/BE-049.md` · `docs/qa/BE-049-backend.md` ; protocoles et format réel des relevés à confirmer ; suivi : tracer un refus général de l’opérateur (n1), tester le classement du jeton refusé (n2) |

## S5 – Tableaux de bord et back-office

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-060 | Tableau de bord du professionnel | Terminé | APPROUVÉ (sur a447aaf : 0 BLOQUANT · 0 MAJEUR · 7 MINEUR) | 2026-12-31 | `docs/handoffs/BE-060.md` · `docs/qa/BE-060-backend.md` ; à valider : définition de « client fidèle », `null` sans programme |
| BE-061 | Notifications push et repli SMS | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR) | 2026-12-29 | branche `feat/BE-061-notifications` (`docs/qa/BE-061-backend.md`) ; en production : worker dédié à la file `notifications` ; dette : purge des jetons de sessions expirées, plafond SMS avant tout SMS |
| BE-062 | API back-office : référentiels | Terminé | APPROUVÉ (contre-revue : 0 BLOQUANT · 1 MAJEUR · 5 MINEUR) | 2026-12-31 | `docs/handoffs/BE-062.md` ; `docs/qa/BE-062-backend.md` ; paiement sur commune désactivée : à rembourser ; consigne : ne pas déplacer un quartier qui porte des boosts (M2) |
| BE-062-a | Métier désactivé : toujours affiché sur les vitrines qui l’ont | Terminé | API : APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR) ; écrans : APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 5 MINEUR) | 2026-12-31 | fiche : `docs/tasks/BE-062-a.md` ; `docs/handoffs/BE-062-a.md` ; `docs/handoffs/BE-062-a-front.md` ; `docs/qa/BE-062-a-backend.md` ; `docs/qa/BE-062-a-front.md` ; suivis : `is_active` sur quartier et commune, tests front manquants (m2, m3), assertion d’activation, `client.test.ts` instable, PATCH simultanés ; déployer l’API avant le front |
| BE-063 | Modération | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 2 MINEUR, contre-revue sur cacfc7f) | 2026-12-30 | `docs/handoffs/BE-063.md` · `docs/qa/BE-063-backend.md` ; suivi : temps de boost d’une annonce rétablie (BE-048), factory inutilisée |
| BE-064 | Ambassadeurs et inscription assistée | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 3 MINEUR) | 2026-12-30 | `docs/handoffs/BE-064.md` · `docs/qa/BE-064-backend.md` ; suivi : proximité de la visite, rôle modifiable dans l’admin (BE-067), interblocage rare entre visite et scan du QR par l’ambassadeur |
| BE-064-a | Preuve de présence à la visite de l'ambassadeur | Terminé | APPROUVÉ (validation finale sur 79d7290 : 0 BLOQUANT · 1 MAJEUR · 6 MINEUR) | 2026-12-31 | `docs/handoffs/BE-064-a.md` · `docs/qa/BE-064-a-backend.md` ; suivi : preuve déclarative, distance et refus à montrer à l’équipe (BE-067), rejeu après minuit, professionnel complice, types de contenu du schéma, test du superutilisateur sur sa propre inscription, passation (§2, §11, en-tête), commissions propres d’un ambassadeur devenu administrateur |
| BE-065 | Paramétrage des tarifs et durées | Terminé | APPROUVÉ (contre-revue sur bf569cd : 0 BLOQUANT · 0 MAJEUR · 2 MINEUR) | 2026-12-31 | `docs/handoffs/BE-065.md` · `docs/qa/BE-065-backend.md` ; suivi : valeur hors bornes en base (m4), requêtes par élément des tâches (m5, avec BE-048 M3) ; règles du handoff §9 à valider |
| BE-066 | Tableaux de bord administrateur | Terminé | APPROUVÉ (contre-revue sur c60e5f4 : 0 BLOQUANT · 0 MAJEUR · 6 MINEUR) | 2026-12-31 | fiche : `docs/tasks/BE-066.md` ; `docs/handoffs/BE-066.md` ; `docs/qa/BE-066-backend.md` ; suivis : avis et revenus de l’équipe à dire au contrat (m2), index non concurrent (m4), SMS en échec sur réponse 2xx (m5), purge future de l’outbox (m6), compte désactivé à nommer au contrat (n1), chiffres anciens dans la passation (n2) ; en production : régler `SMS_UNIT_PRICES_GNF` |
| BE-067 | Comptes internes, suspension et audit | Terminé | APPROUVÉ (contre-revue sur 6d18184 : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR, corrigé) | 2026-12-31 | fiche : `docs/tasks/BE-067.md` ; `docs/handoffs/BE-067.md` · `docs/qa/BE-067-backend.md` ; récompenses pendant une suspension : BE-042-c |
| BE-067-a | Visites d’ambassadeur pour l’équipe (distance, refus) et correction d’un code saisi par erreur | À faire (proposée) | — | — | suivis de BE-064 et BE-064-a ; il faut d’abord enregistrer les refus, aujourd’hui au seul journal technique |
| BE-067-b | Fiche périmée de l'admin Django : ne réactive ni ne suspend un compte dont l'état a changé entre-temps | Terminé | APPROUVÉ (contre-revue sur b07a903 : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR antérieur) | 2026-12-31 | fiche : `docs/tasks/BE-067-b.md` ; `docs/handoffs/BE-067-b.md` · `docs/qa/BE-067-b-backend.md` ; suivi : avertir quand un rôle ou des droits choisis ne sont pas appliqués (m3, à traiter avec FE-025) |
| BE-068 | Devenir professionnel en créant sa vitrine | Terminé | APPROUVÉ (contre-revue sur 2c0df1d : 0 BLOQUANT · 1 MAJEUR antérieur · 3 MINEUR) | 2026-12-31 | fiche : `docs/tasks/BE-068.md` ; `docs/handoffs/BE-068.md` · `docs/qa/BE-068-backend.md` ; suivis : BE-067-b (n1, n2), FE-030 (m4, n3) ; risque accepté par le responsable produit le 2026-12-31 : une réinscription efface la remise en client et le quota |
| BE-076 | Recherche des vitrines par nom | En revue QA | — | 2027-01-01 | fiche : `docs/tasks/BE-076.md` ; `docs/handoffs/BE-076.md` |
| BE-077 | Photos de vitrine réellement envoyées | Terminé | APPROUVÉ (contre-vérification sur 4b6276f : 0 BLOQUANT · 0 MAJEUR · 2 MINEUR) | 2027-01-01 | fiche : `docs/tasks/BE-077.md` ; `docs/handoffs/BE-077.md` · `docs/qa/BE-077-backend.md` ; suivis : message de refus de la galerie (FE-049), trois garde-fous sans test |

## S6 – Durcissement avant pilote

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-070 | Tests de charge | À faire | — | — | — |
| BE-071 | Revue de sécurité | À faire | — | — | — |
| BE-072 | Données de démonstration et documentation | À faire | — | — | — |
| BE-078 | Tests backend de la CI en parties parallèles | Terminé | APPROUVÉ (contre-vérification sur e0072ba : 0 BLOQUANT · 0 MAJEUR · 3 MINEUR) | 2027-01-01 | fiche : `docs/tasks/BE-078.md` ; `docs/handoffs/BE-078.md` · `docs/qa/BE-078-backend.md` ; suivis : BE-078-a |
| BE-078-a | CI : message clair sur une mesure endommagée (n1), `tests-combine` protégé contre `\|\| true` dans le workflow (n2), position du verrou admin dans `without_noise` (n3) | Terminé | APPROUVÉ (0 BLOQUANT · 0 MAJEUR · 0 MINEUR, 5f0bad9) | 2027-01-01 | `docs/qa/BE-075-backend.md` § 6 ; `docs/handoffs/BE-075.md` § 9 |
| BE-079 | Traces gardées trop longtemps : visites, échecs de vérification, journal des SMS | À faire | – | – | fiche : `docs/tasks/BE-079.md` ; durée du journal des SMS à fixer par le responsable |
| BE-075 | Acceptation des conditions d'utilisation et de la politique de confidentialité | Terminé | APPROUVÉ (contre-vérification sur 2dec8f3 : 0 BLOQUANT · 0 MAJEUR · 1 MINEUR) | 2027-01-01 | fiche : `docs/tasks/BE-075.md` ; `docs/handoffs/BE-075.md` · `docs/qa/BE-075-backend.md` ; suite : FE-043 (n'envoyer que les textes montrés) |

## V1 – Après le pilote

| ID | Tâche | Statut | Verdict QA | Date | Handoff / rapport |
|----|-------|--------|------------|------|-------------------|
| BE-080 | Badges et abonnement Pro | À faire | — | — | — |
| BE-081 | Crédits SMS et campagnes de relance | À faire | — | — | — |
| BE-082 | Recherche et publication par SMS | À faire | — | — | — |
| BE-083 | Anti-fraude des avis et des OTP | À faire | — | — | — |
| BE-084 | Demandes de devis et rendez-vous | À faire | — | — | — |
| BE-085 | Messagerie interne | À faire | — | — | — |
| BE-086 | Promotions, favoris et alertes | À faire | — | — | — |
| BE-087 | Résumé hebdomadaire par SMS | À faire | — | — | — |
| BE-088 | Parrainage client | À faire | — | — | — |
| BE-089 | Moteur Meilisearch | À faire | — | — | — |
| BE-090 | Notifications WhatsApp Business | À faire | — | — | — |
