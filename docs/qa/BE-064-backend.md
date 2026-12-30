# Rapport QA BE-064 – backend

**Date :** 2026-12-29
**Commit examiné :** 6e8d0cc (diff `origin/main...HEAD`)
**VERDICT : REJETÉ** (première revue ; la contre-revue et la validation finale, en fin de rapport, concluent APPROUVÉ)
BLOQUANT : 1 · MAJEUR : 5 · MINEUR : 3

Périmètre : revue fonctionnelle et de sécurité (droits, données personnelles, commissions). `docs/specs/` est absent : revue faite sur la fiche BE-064, le handoff et le code.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Profil et rattachement | 7401148 | 64f290c | oui |
| Commission | f6b5bd8 | 1621fa5 | oui |
| Visite et badge | a742df7 | 1afcd31 | oui |
| API de l'ambassadeur | a473d90 | b24f728 | oui |
| Suppression de compte, back-office | eb6a7b1 | c6924fc | oui |
| Position identique | 1af8372 | 12fce5b | oui |
| Verrou du rattachement | 1af8372 | 64f290c | non (test écrit après, déclaré) |

Preuve d'échec initiale présente et cohérente : oui. Rouge rejoué sur les commits de test : modules absents (7401148, f6b5bd8, a742df7), 11 échecs (a473d90), 10 échecs plus le test des consommateurs (eb6a7b1), 1 échec (1af8372). Aucun test existant affaibli, aucun `skip`/`xfail` ajouté.

### Mutations manuelles (32, `apps/ambassadors` seul ; `mutmut` non lancé)
Tuées : interdiction après activation, pas à soi-même, rôle pro, date et barème de la commission, montant figé, annulation réservée à l'admin, propriété et profil actif pour la visite, compte ambassadeur actif, verrou de la vitrine au rattachement, cloisonnement des commissions, effacements RGPD, vitrine fermée, barème non modifiable.

Survivantes : voir MAJEUR 4 et MINEUR 2. Deux sont équivalentes en pratique (portée de la vue de visite, reprise par le service ; compte anonymisé, déjà inactif).

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/ambassadors apps/shops apps/accounts --cov` | 1290 passés ; 98 % (ambassadors/services 94 %, lignes 114-116, panne Redis, non couvertes). Suite complète non relancée (5 254 passés selon l'appelant) |
| Lint / format / typage / bandit | — | non relancés (verts selon l'appelant) |
| Audits | `pip-audit` | non lancé (aucune dépendance modifiée) |
| Migrations | aller, `ambassadors zero` + `shops 0005`, aller ; `makemigrations --check` | OK |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique ; ajouts seulement |
| Schemathesis | — | non lancé |
| Client frontend | `npm run api:generate`, typecheck, lint, build, vitest (copie) | client à jour ; tout vert (1442 tests) |
| Playwright, Lighthouse | — | non lancés (aucun écran modifié) |
| Concurrence réelle | threads, PostgreSQL | rattachement contre activation (30 tours), double rattachement, commission livrée 4 fois en parallèle, 4 visites simultanées, rattachement contre suppression de compte : aucune incohérence |

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Une inscription est rattachée à l'ambassadeur | `test_referral.py::test_attach_links_the_shop_once`, unicité en base | oui |
| Commission seulement si la vitrine devient active | `test_commission.py::test_nothing_is_due_before_the_shop_is_active`, `test_activation_makes_the_commission_due_once` | oui |
| Vérification terrain → badge | `test_field_visit.py` | partiel (BLOQUANT 1) |
| Un ambassadeur ne voit que ses inscriptions | `test_ambassador_api.py::test_an_ambassador_sees_only_their_own`, `test_field_visit.py::test_api_hides_the_registrations_of_others` | oui |
| Inscription avec photo de la boutique et position (description) | aucun | non, voir section 6 |

Vérifié sans défaut : codes inconnu, désactivé ou de compte suspendu indiscernables ; aucune position, aucun numéro ni nom de propriétaire dans l'API de l'ambassadeur ; aucun nouvel événement ; liste lisible après suppression du compte du pro (nom vidé, `closed`) ; positions invalides, code avec octet nul, non textuel ou trop long refusés en 400 ; barème 0, négatif ou géant refusé sans 500 ; aucune requête supplémentaire avec `ShopSummary` (BE-030) ; le rôle `ambassador` n'ouvre aucun droit ailleurs (seul `pro` est testé par les autres modules et le frontend).

## 4. Problèmes

### [BLOQUANT 1] Le retrait du badge « vérifié terrain » est annulé par le rejeu de la visite
- **Où :** `backend/apps/ambassadors/services.py:234-250` (`record_field_visit`), `backend/apps/shops/services.py:454-465` (`mark_field_verified`).
- **Observé :** le badge est posé avant `get_or_create`. (a) Le staff le retire pour visite de complaisance ; le même ambassadeur renvoie `POST .../visits/` : 200 « rejeu », badge de retour. (b) La vitrine déménage, le badge tombe ; le même appel le même jour répond 200, repose le badge, sans nouvelle visite enregistrée (une seule en base, à l'ancienne position). Un autre jour, une visite sans position le repose aussi : le retrait ne laisse aucune mémoire.
- **Attendu :** un rejeu (200) ne change rien ; un retrait par le staff ne peut pas être défait par l'ambassadeur ; après un déménagement, le badge ne revient qu'avec une visite enregistrée et postérieure. C'est la seule parade à la complaisance annoncée au handoff §6.
- **Reproduire :** `record_field_visit(amb.user, shop.pk)`, `revoke_field_verification(admin, shop.pk)`, puis `POST /api/v1/ambassadors/me/registrations/{id}/visits/` `{}` : `200`, `shop.field_verified_at` non nul. Sonde : `scratchpad/qa-064/probes/test_qa_probe.py` (`test_A`, `test_B`).

### [MAJEUR 1] Le badge n'est pas lié à l'endroit vérifié
- **Où :** `backend/apps/shops/services.py:72-76` et `190-196`.
- **Observé :** (a) la distance se compare à la position précédente : 500 modifications de 0,00009° déplacent la vitrine d'environ 5 km en gardant le badge ; (b) une visite sur une vitrine sans position, puis une première position à plus de 100 km de la visite : badge gardé ; (c) visite sur une vitrine sans quartier, puis choix d'un quartier : badge gardé.
- **Attendu :** comparer à la position et au quartier constatés lors de la visite, ou retirer le badge à tout premier renseignement.
- **Reproduire :** sondes `test_C`, `test_D`.

### [MAJEUR 2] Erreur 500 à l'ajout d'un profil par un membre du staff non administrateur
- **Où :** `backend/apps/ambassadors/admin.py:94-99`.
- **Observé :** un modérateur ayant la permission Django `add_ambassadorprofile` valide le formulaire : `AdminRequiredError` non rattrapée, 500. Le docstring du module promet « jamais en 500 ».
- **Attendu :** ajout non proposé (`has_add_permission`) ou message.
- **Reproduire :** sonde `test_E`.

### [MAJEUR 3] Aucune trace de l'auteur des actions sur l'argent et le badge
- **Où :** `backend/apps/ambassadors/services.py:176-206, 253-259`, `models.py` (`Commission`).
- **Observé :** payer, annuler, poser un montant, retirer le badge, activer ou désactiver un code n'enregistrent pas qui ; les actions d'admin ne créent aucun `LogEntry` (vérifié : 0 après « Marquer payée »).
- **Attendu :** auteur et date conservés (au minimum `LogEntry` ou journal avec identifiants).

### [MAJEUR 4] Contrôles d'accès et règles sans test (mutations survivantes)
- **Où :** `backend/apps/ambassadors/tests/`, `backend/apps/shops/`.
- **Observé :** restent verts après suppression de `ensure_admin` dans `price_commission` et dans `set_ambassador_active` ; après remplacement de `quartier is None or quartier.pk != ...` par `quartier is None` (changer de quartier garderait le badge) ; la panne Redis (ouverture du quota) n'est testée nulle part.
- **Attendu :** un test pour chacun.

### [MAJEUR 5] Le quota par IP compte aussi les saisies réussies
- **Où :** `backend/apps/ambassadors/services.py:101-120`.
- **Observé :** même plafond (10/h) par compte et par IP, sans remboursement ni réglage distinct : après 10 rattachements valides depuis la même IP, un code juste reçoit 429 (observé en test de concurrence). Sur le terrain (partage de connexion de l'ambassadeur) ou derrière le NAT d'un opérateur, des professionnels différents se bloquent.
- **Attendu :** ne compter par IP que les échecs (`rate_limit.refund` existe) ou plafond par IP plus large.

### [MINEUR 1] Barème ajouté hors du service
- **Où :** `backend/apps/ambassadors/admin.py:150-160`.
- **Observé :** tout staff ayant `add_commissionrate` (modérateur compris) ajoute un barème, même antidaté (accepté : 999 999 999 GNF au 2020-01-01), qui s'appliquera aux commissions en attente de montant.
- **Attendu :** réservé aux administrateurs, date d'effet non passée.

### [MINEUR 2] Autres bornes non testées
Retrait de la position d'une vitrine vérifiée, seuil de 10 m (un seuil porté à environ 5 km passe), date du premier badge, verrous de la commission, de la visite, du profil et de l’inscription, filtre « vers `active` » de l’événement (les deux derniers couverts par ailleurs par la base et `activated_at`), rôle exigé en plus de `is_staff`.

### [MINEUR 3] Rôle modifiable à côté du profil
L'admin des comptes peut passer un ambassadeur à `pro` (profil et code restent actifs, contrairement à « un pro ne peut pas l'être ») ou poser le rôle `ambassador` sans profil (`/me/` répond `not_ambassador`).

Panne Redis : le quota s'ouvre (30 essais sans 429). Avec 31^6 codes et des comptes `pro` créés par un administrateur, le choix est acceptable ; il reste à le tester (MAJEUR 4).

## 5. Tâches de suivi proposées
- Détacher ou corriger un code saisi par erreur (BE-067).
- Moyen de devenir `pro` sans administrateur, sans quoi l'inscription sur le terrain reste impraticable.
- Purge des positions de visite par ancienneté.
- BE-020 : refuser une photo dont le fichier n'existe pas (activation, donc commission, sans vraie photo).
- Badge absent des résultats de recherche : à décider côté produit.

## 6. Choix du handoff §6 : fiche ou décision de l'utilisateur
| Choix | Avis |
|-------|------|
| Parcours par code | **Ne respecte pas la description de la fiche** (« inscription d'un pro par un ambassadeur (photo de la boutique, position) ») : le pro s'inscrit lui-même, l'ambassadeur ne fournit ni photo ni position à l'inscription ; seule une position facultative à la visite. Les critères d'acceptation restent remplis. **Décision requise.** |
| Commission sans visite | Conforme au critère (« seulement si active »). **Décision requise** (argent). |
| Auto-parrainage avec un second numéro | La fiche n'en dit rien ; seul le même compte est refusé. **Décision requise.** |
| Ambassadeur désactivé ou supprimé | La fiche n'en dit rien. Reproduit : une inscription antérieure activée après la suppression crée une commission due à un compte supprimé. **Décision requise** (distinguer déjà dues et à venir). |
| Barème | Montant figé : cohérent. Repli sur le barème du jour quand aucun n'existait à l'activation, et montant initial : **décision requise**. |
| Badge retiré au déménagement | Règle raisonnable, fiche muette ; mise en œuvre défaillante (BLOQUANT 1, MAJEUR 1). |
| Badge et vitrine suspendue (hors §6) | Une visite est acceptée sur une vitrine suspendue et le badge réapparaît au rétablissement ; fermée : refusée. **Décision requise.** |
| Comptes client devenu `ambassador` | Cohérent ; à confirmer seulement (voir MINEUR 3). |

## 7. Non vérifié
Cahier des charges et diagrammes (absents) ; suite complète, mypy, ruff, bandit (repris de l'appelant) ; schemathesis, pip-audit, npm audit, Playwright, Lighthouse, mutmut ; couverture globale de la CI ; relais réel des événements par beat et worker.

---

## Contre-revue (2026-12-30)

**Commit examiné :** 0e386e1 (diff depuis 6e8d0cc, hors apport de `main`)

### Les points du rejet
| Point | Constat après rejeu des sondes | État |
|-------|--------------------------------|------|
| Bloquant : badge remis par rejeu | rejeu 200 et visite du lendemain 201 après retrait : badge absent | corrigé |
| Majeur 1 : badge sans lien avec le lieu | comparaison au lieu vérifié (100 m), petits pas et changement de quartier retirent le badge, visite refusée sans quartier | corrigé (voir mineur B) |
| Majeur 2 : 500 du modérateur | 403 pour le profil et le barème ; POST de modification sans effet | corrigé |
| Majeur 3 : actions sans auteur | une ligne `LogEntry` par action réussie, sans donnée personnelle | corrigé |
| Majeur 4 : tests manquants | voir mutations ci-dessous | corrigé |
| Majeur 5 : quota par IP | 25 saisies justes depuis une IP : 25 × 201 ; les échecs restent limités à 10 | corrigé |
| Mineur 1 : barème hors droits | réservé aux administrateurs ; une date passée reste acceptée d'un administrateur | corrigé |
| Mineur 3 : rôle changé dans l'admin des comptes | non traité, renvoyé à BE-067 | ouvert |

### Commission : ordre, concurrence, date
Exécuté avec de vrais threads sur PostgreSQL, sans aucun interblocage :
- visite contre activation et événement (60 tours, départs décalés) : toujours une commission, jamais deux ;
- deux visites et deux livraisons simultanées (25 tours) : une commission ;
- retrait du badge contre visite et événement (25 tours) : jamais de badge après un retrait ;
- suppression du compte du pro contre visite (25 tours) : vitrine fermée, badge et lieu vérifié effacés ;
- déménagement contre visite (25 tours) : aucune erreur.

Date et barème : visite postérieure à l'activation, `earned_at` et montant sont ceux de la visite. Visite de l'équipe seule : rien.

### Problèmes restants

#### [MAJEUR] Une visite en cours pendant la suppression du compte crée encore une commission
- **Où :** `backend/apps/ambassadors/services.py` (`_settle_commission`, lecture de `ambassador.is_anonymized` sans verrou).
- **Observé :** la suppression du compte de l'ambassadeur est ouverte mais non validée ; `record_field_visit` lit un compte encore non anonymisé, attend la fin de la suppression, puis valide la visite et la commission. Après coup : 1 commission due à un compte supprimé. En concurrence libre, 12 tours sur 40 donnent une commission datée après `anonymized_at` (cet indicateur seul ne prouve pas l'ordre des validations ; le test déterministe, si).
- **Attendu (décision du 2026-12-30) :** plus aucune commission validée après la suppression.
- **Gravité :** il faut que l'ambassadeur supprime son compte pendant qu'il envoie sa visite ; rien n'est versé automatiquement et la commission reste annulable. Suivi, pas de blocage.
- **Reproduire :** `scratchpad/qa-064/r2/backend/apps/ambassadors/tests/test_qa3.py`, cas `visit`. Correction probable : verrouiller (ou relire sous verrou) le compte dans `_settle_commission`.

#### [MINEUR A] Événement d'activation tardif : commission ouverte sur une vitrine suspendue
Activation, suspension puis visite avant le traitement de l'événement `active` (retard ou nouvelle livraison) : la commission s'ouvre pendant la suspension, contrairement au handoff §10 (« s'ouvre à son rétablissement »). `record_activation` ne vérifie pas l'état courant.

#### [MINEUR B] La position de la visite ne prouve rien
- Une visite déclarée à environ 500 km d'une vitrine qui a une position pose le badge et compte pour la commission.
- Sans aucune position, la première saisie ensuite devient la référence, où qu'elle soit.
- Une visite suivie d'un déménagement avant l'activation : badge retiré, mais la commission s'ouvre quand même.

La visite exigée reste donc déclarative. À faire trancher par le responsable du projet (contrôle de proximité, position obligatoire).

#### [MINEUR C] Rôle modifiable dans l'admin des comptes
Repris de la première revue, non traité, renvoyé à BE-067.

### Choix du développeur (handoff §8 et §10)
| Choix | Avis |
|-------|------|
| Badge retiré avant l'ouverture : pas de commission tant que l'équipe ne l'a pas remis ; une commission ouverte reste | Cohérent. À savoir : après remise par l'équipe, la commission prend la date et le barème de la visite d'origine, pas ceux de la remise (vérifié : remise 19 jours plus tard, ancien barème). |
| Vitrine suspendue à la visite : ouverture au rétablissement | Cohérent, sous réserve du mineur A. |
| Code désactivé : une inscription déjà visitée rapporte encore | Acceptable (un ambassadeur désactivé ne peut plus visiter). En cas de fraude, rien ne bloque ces commissions à venir sinon le retrait du badge, inscription par inscription. À confirmer ; vaut aussi pour un compte seulement suspendu. |
| L'équipe remet un badge le jour même | Cohérent. |
| Visite acceptée sur une vitrine suspendue | Cohérent. |
| Première position comme référence | Faible, voir mineur B. |

### Vérifications
| Vérification | Résultat |
|--------------|----------|
| TDD | 3fa15fd avant 85561f1, 17e8db5 avant d3ce76f ; rouge rejoué : 15 échecs sur 100, puis 5 sur 107, comme annoncé. Les tests modifiés suivent la décision « visite exigée ». `errors.py` (classe d'erreur) ajouté dans un commit de test. |
| Tests | `apps/ambassadors` : 107 passés, couverture 98 % |
| Mutations | 26, 25 tuées ; la survivante (verrou de l'inscription à la visite) ne change pas le résultat observé |
| Contrat | schéma identique à la génération, ajouts seulement ; client TypeScript à jour, typage vert ; `makemigrations --check` sans changement |

Migrations `ambassadors/0001` et `shops/0006` modifiées sur place (jamais fusionnées) : une base locale qui les avait appliquées est à refaire.

Non vérifié : suite complète, lint, mypy, bandit (repris du développeur ; `shops` et `search` encore en cours à la demande de revue), CI, schemathesis, relais réel par beat et worker.

### VERDICT de la contre-revue : APPROUVÉ
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 3

---

## Validation finale (2026-12-30)

**Commit examiné :** 4c538c6 (correctifs 2e50df6 à 056f91b, `main` intégré)

**VERDICT : APPROUVÉ** — BLOQUANT : 0 · MAJEUR : 0 · MINEUR : 3

- **MAJEUR corrigé :** la sonde déterministe (visite et événement) ne donne plus aucune commission ; 40 tours suppression contre visite, aucune.
- **Mineur A corrigé :** l'événement tardif sur une vitrine suspendue n'ouvre rien. Une vitrine fermée avant la livraison de l'événement n'ouvre plus rien non plus.
- **Vérifié :** rouge rejoué sur 2e50df6 (3 échecs, 24 passés) ; `apps/ambassadors` 110 passés ; sondes de concurrence sans interblocage.
- **Interblocage avec la suppression de compte :** non reproduit (visite et événement, contre la suppression de l'ambassadeur, avec ou sans transaction en attente à la vitrine, et contre celle du professionnel). La carte de fidélité de l'ambassadeur à la vitrine n'a pas été essayée.

### [MINEUR D] Interblocage possible entre la visite et une action cliente de l'ambassadeur à la même vitrine
- **Où :** `ambassadors/services.py`, `_settle_commission` (verrou du compte pris après celui de la vitrine).
- **Observé :** en forçant l'entrelacement, l'ambassadeur qui scanne le QR de la vitrine (`trust`, compte puis vitrine par clé étrangère) pendant sa propre visite provoque `deadlock detected` sur l'une des deux requêtes.
- **Gravité :** fenêtre de quelques millisecondes entre deux gestes de la même personne ; la base annule une transaction (500), rien n'est corrompu, la reprise réussit.
- **Reproduire :** `scratchpad/qa-064/r3/backend/apps/ambassadors/tests/test_qa4.py::test_ambassador_scans_the_shop_qr_during_the_visit`.
- **Piste :** prendre le verrou du compte avant celui de la vitrine dans `record_field_visit`.

Restent ouverts : mineurs B (visite déclarative) et C (rôle modifiable dans l'admin). Non vérifié ici : suite complète (en cours chez le développeur), ruff, mypy, CI.
