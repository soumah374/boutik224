# Rapport QA BE-010 – backend (modèle utilisateur)

**Date :** 2026-12-21 (revue rétroactive : la tâche est déjà dans `main`, PR #7 et #10)
**Commit examiné :** 1a31384 (code actuel) ; commits d'origine 983a625, ad2b852 (tests), 4244c97, 16285b7, 03420bd (feat), aa97987 (handoff)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 8

Les 3 MAJEUR et les 8 MINEUR deviennent des tâches de suivi (section 5). Aucun critère d'acceptation n'est en défaut.

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Normalisation E.164, validation mobile guinéen | 983a625 | 16285b7 | oui |
| Chiffrement Fernet, rotation, empreinte HMAC | 983a625 | 4244c97 | oui |
| Modèle utilisateur, unicité, rôles, admin, migration de données | ad2b852 | 03420bd | oui |

Preuve d'échec initiale présente et cohérente : oui, avec trois réserves (MINEUR).
- Le commit 983a625 contient déjà des squelettes de `phone.py` et de `crypto.py` : le « rouge » est un échec par assertion sur du code inerte, pas une API absente. Le commit n'est donc pas « test seul ».
- Le handoff dit que la fixture de `test_phone_migration.py` a été corrigée « sans toucher aux assertions ». C'est inexact. Entre ad2b852 et 03420bd, les assertions de `test_usernames_that_are_phone_numbers_become_encrypted_phones` ont été réécrites : elles passent par du SQL brut et vérifient que le numéro n'apparaît ni dans le chiffré ni dans l'empreinte. Elles sont plus strictes, donc pas de test affaibli, mais la déclaration du handoff est fausse.
- Les chiffres du handoff (50 failed, 36 failed + 4 errors) n'ont pas été rejoués. Je n'ai pas refait tourner les commits d'origine.

## 2. Résultats automatiques (code 1a31384, pile Docker isolée)
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests + couverture | `pytest apps/accounts apps/core --cov=apps.accounts --cov=apps.core` | 731 passed, 0 échec ; couverture 99 % (1833 instructions, 27 non couvertes). Fichiers de la tâche : models 99 %, fields 96 %, admin 94 %, phone 93 %, crypto 93 % |
| Lint / format | `ruff check .` ; `ruff format --check .` | « All checks passed » ; 247 fichiers déjà formatés |
| Typage | `mypy apps/accounts apps/core config` | Success : no issues found in 110 source files |
| Sécurité | `bandit -r apps config -q -x '*/tests/*'` | aucune alerte (seul avertissement GDAL de Django) |
| Audit des dépendances | `pip-audit` | non vérifié : `pip-audit` absent de l'image |
| Migrations | `makemigrations --check --dry-run` | No changes detected |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn`, puis diff avec `openapi/schema.yml` | code retour 0 ; schéma généré identique à celui du dépôt |
| schemathesis, bundle, Playwright | sans objet / non lancé | aucun endpoint dans BE-010 |

La suite complète (880 tests) n'a pas été relancée : elle avait déjà passé sur ce code lors de la revue BE-006.

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| `622 12 34 56` donne `+224622123456` ; autres formats usuels | `test_phone.py::test_valid_guinean_mobile_numbers_are_normalized_to_e164` (11 saisies : `00224`, `224…`, `(+224)`…) | oui |
| Un numéro invalide est refusé (français, sans écho) | `test_phone.py::test_invalid_numbers_are_rejected_with_french_message`, `test_error_message_does_not_leak_the_number`, `test_user_model.py::test_create_user_refuses_invalid_numbers` | oui |
| Un même numéro ne crée pas deux comptes | `test_manager_refuses_same_number_typed_in_two_formats`, `test_database_refuses_duplicate_even_when_python_checks_are_bypassed`, `test_full_clean_refuses_duplicate_with_validation_error` | oui |
| Le numéro est chiffré en base | `test_phone_is_encrypted_at_rest` (SQL brut), `test_two_encryptions_differ_while_fingerprint_is_stable` | oui |
| Rôles (client, pro, ambassadeur, modérateur, admin), langue | `test_role_choices_and_default`, `test_back_office_roles_get_is_staff_automatically`, `test_unknown_role_or_language_is_refused` | oui |
| Horodatage de vérification | `test_mark_phone_verified_sets_utc_timestamp`, `test_changing_phone_updates_fingerprint_and_resets_verification` | oui |
| Recherche par empreinte, filtre sur le champ chiffré interdit | `test_get_by_natural_key_uses_the_fingerprint`, `test_clear_text_lookups_on_the_encrypted_column_are_forbidden` | oui |
| Migration de données (conversion, abandon sans perte, retour arrière) | `test_phone_migration.py` (4 tests) | oui |

Non vérifiable : `docs/specs/` n'existe pas dans ce dépôt, donc F-01 et F-02 n'ont pas pu être relus. Les hypothèses du développeur (mobiles guinéens uniquement, liste des préfixes, langue `fr` seule) restent « à confirmer » avec le produit, comme le dit le handoff.

### Mutations ciblées (18, faites à la main, sans mutmut ; fichiers restaurés ensuite)
Tests lancés à chaque mutation : `test_user_model`, `test_admin`, `test_phone`, `test_phone_migration`, `test_crypto`.

Détectées par un test (15) : suppression de `exclude(pk=self.pk)` ; hash sans normalisation préalable ; absence de réinitialisation de `phone_verified_at` ; rôle staff sans `is_staff` ; superutilisateur non admin ; fixe accepté ; masque à 3 chiffres ; pays non vérifié ; `reencrypt` sans rotation ; ordre des clés inversé ; longueur minimale de `BLIND_INDEX_KEY` supprimée ; recherche admin sans normalisation ; numéro stocké en clair ; doublons non détectés par la migration 0003 ; normalisation retirée dans `get_by_natural_key`.

Survivantes (3) :
- Altération de la clé HMAC : mutation équivalente (cohérente partout), non significative.
- `UserCreationForm.clean` sans l'activation automatique de `is_staff` (`admin.py:33-34`) : aucun test ne l'observe, car `User.clean` produit alors une erreur. Voir MINEUR 7.
- `phone_hash` non unique dans le modèle : la base de test est construite par les migrations, qui portent la contrainte, et `makemigrations --check` signale cette dérive. Pas un défaut de test.

## 4. Problèmes

### [MAJEUR] M1 – Clés de développement acceptées en production
- **Où :** `backend/config/settings/prod.py` (aucun contrôle) ; `backend/apps/core/crypto.py:64-81` (`check_configuration` contrôle forme et longueur, pas la provenance) ; `backend/compose.yaml:35-36` (clés de développement versionnées).
- **Observé :** avec `DJANGO_SETTINGS_MODULE=config.settings.prod`, le démarrage réussit si les clés de développement publiées dans `compose.yaml` sont fournies, avec des valeurs factices pour le reste. Absente (`BLIND_INDEX_KEY` vide), trop courte ou invalide (`FIELD_ENCRYPTION_KEYS`), la clé fait échouer le démarrage, comme voulu. La distinction `BLIND_INDEX_KEY` / `OTP_HASH_KEY` est imposée (message `OTP_HASH_KEY doit être distincte de BLIND_INDEX_KEY`).
- **Attendu :** refus au démarrage en production d'une clé connue (clés de développement, clés de test), et plus généralement de toute clé publiée dans le dépôt.
- **Reproduire :** lancer `python -c "import django;django.setup()"` avec `config.settings.prod`, les variables SMS d'un fournisseur réel factice et les clés de `compose.yaml`. Résultat : `DEMARRAGE_OK`.
- **Suivi :** tâche corrective BE-001-a déjà au suivi.

### [MAJEUR] M2 – Rotation des clés non outillée, changement de `BLIND_INDEX_KEY` sans garde-fou
- **Où :** `backend/apps/core/crypto.py:51-56` (`reencrypt` sans commande de gestion), `crypto.py:59-61`, `backend/apps/accounts/fields.py:24-25`.
- **Observé (test jetable) :**
  - La rotation fonctionne au niveau de la bibliothèque : ajout d'une clé en tête, relecture, `reencrypt`, puis retrait de l'ancienne clé. Si la clé de chiffrement d'origine est retirée trop tôt, `list(User.objects.all())` lève `DecryptionError` pour l'ensemble de la requête, car une ligne illisible casse tout.
  - Si `BLIND_INDEX_KEY` change, `get_by_natural_key` ne retrouve plus les comptes existants, et `create_user` accepte alors le même numéro : deux comptes pour un numéro, donc le critère « un même numéro ne crée pas deux comptes » est violé tant que les empreintes ne sont pas recalculées. Aucun contrôle de cohérence ni commande de recalcul n'existe.
- **Attendu :** commande de gestion de rechiffrement et de recalcul des empreintes (par lots), contrôle de cohérence au démarrage ou en déploiement, procédure d'exploitation. Le handoff le reconnaît comme point ouvert (§7 et §9), mais ce n'est pas outillé.
- **Reproduire :** `override_settings(BLIND_INDEX_KEY=...)` autour de `create_user` avec un numéro déjà existant.

### [MAJEUR] M3 – Migration de données 0003 couplée au code vivant et non traitée par lots
- **Où :** `backend/apps/accounts/migrations/0003_migrate_username_to_phone.py:11-12` (imports de `apps.accounts.phone` et `apps.core.crypto`), `:20` et `:35-36` (`values_list` en mémoire et un `UPDATE` par ligne).
- **Observé :** la migration importe des règles de validation qui évolueront. Un changement de `phone.py` modifierait le comportement d'une migration déjà écrite. Elle exige aussi les clés d'environnement au moment de `migrate`. La conversion est tout-ou-rien et sans écho des valeurs (testé : abandon sans perte, doublons, retour arrière), ce qui est correct. Les comptes dont le `username` n'est pas un téléphone (ex. `admin`) bloquent le déploiement, ce que le handoff documente. Aucun test sur un grand volume ; le test à 20 000 lignes n'a pas été lancé.
- **Attendu :** règles figées dans la migration (copie locale), traitement par lots (`iterator`, `bulk_update` ou `UPDATE` par paquet), journalisation sans valeurs.
- **Reproduire :** lecture du fichier ; test de volume non exécuté.
- **Atténuation :** la migration a déjà été appliquée. Le risque porte sur les nouveaux environnements et les comptes hérités.

### [MINEUR] 1 – Conflit de création concurrente : `IntegrityError` brute hors du service OTP
- **Où :** `backend/apps/accounts/models.py:47-55` (`_create` : `exists()` puis `save`).
- **Observé :** deux créations simultanées du même numéro (deux threads, `transaction=True`) donnent un seul compte et une `IntegrityError`, pas une `ValidationError` `phone_taken`. L'intégrité est assurée par la contrainte UNIQUE. `services._get_or_create_user` (`services.py:162-176`) intercepte l'exception, mais tout autre appelant de `create_user` la reçoit brute.
- **Attendu :** convertir l'erreur d'unicité en `phone_taken`.

### [MINEUR] 2 – Chiffres Unicode et espaces larges acceptés, sans test
- **Où :** `backend/apps/accounts/phone.py:18` (`\d`, `\s`).
- **Observé (test jetable) :** les chiffres arabo-indiques et pleine largeur (`６２２…`) sont acceptés et normalisés en `+224622123456` ; `622123456\n` aussi. Les tabulations, extensions (`ext 1`), `+` interne, `0622123456`, `+2240622123456` et le zéro-width space sont refusés. Une saisie de 300 chiffres est refusée proprement. Aucun de ces cas n'est dans les tests.
- **Attendu :** décision documentée et test ; comportement acceptable car la sortie est toujours en E.164 ASCII.

### [MINEUR] 3 – Reset de `phone_verified_at` raté avec un chargement partiel
- **Où :** `backend/apps/accounts/models.py:117`, `:162`, `:180-181`.
- **Observé (test jetable) :** avec `User.objects.only("id", "phone", "phone_verified_at")`, `_persisted_phone_hash` vaut `""`. Changer le numéro puis `save()` conserve `phone_verified_at` : un numéro non vérifié reste marqué vérifié.
- **Attendu :** recharger l'empreinte ou refuser le changement de numéro sans l'empreinte chargée.

### [MINEUR] 4 – Couverture : branches de sécurité non testées
- **Où :** `backend/apps/accounts/phone.py:40-41` (`NumberParseException`), `backend/apps/core/crypto.py:36` (clés vides), `:55-56` (`reencrypt` sur jeton illisible), `backend/apps/accounts/fields.py:29` (`to_python(None)`).
- **Attendu :** un test par branche.

### [MINEUR] 5 – Régression de version du contrat sans justification forte
- **Où :** `openapi/schema.yml`, commit 03420bd (`version: 1.0.1` puis `1.0.0`).
- **Observé :** le schéma généré est identique au schéma versionné (vérifié). La version recule parce que la 1.0.1 venait de la démonstration CI de BE-008. Aucun autre changement de contrat.
- **Attendu :** consigner le choix de version dans la gouvernance de l'API.

### [MINEUR] 6 – Version de `phonenumbers` non bornée
- **Où :** `backend/pyproject.toml:19` (`phonenumbers>=8.13`).
- **Observé :** le plan de numérotation guinéen évolue avec les versions ; la validité d'un préfixe peut changer entre deux mises à jour sans que rien ne le signale.
- **Attendu :** borne supérieure ou test de non-régression sur les préfixes usuels (déjà partiellement présent : 11 préfixes).

### [MINEUR] 7 – Activation automatique de `is_staff` du formulaire d'ajout non observée
- **Où :** `backend/apps/accounts/admin.py:33-34` (lignes non couvertes 34, 36, 43, 47).
- **Observé :** retirer l'activation automatique ne fait échouer aucun test. Les erreurs de mots de passe différents et le chemin de sauvegarde avec mot de passe ne sont pas non plus testés.
- **Attendu :** un test sur la création d'un modérateur par le formulaire.

### [MINEUR] 8 – Attribution et information du handoff
- **Où :** `docs/handoffs/BE-010.md` §3, §5.
- **Observé :** voir section 1 (assertions modifiées malgré la déclaration, commit « test » avec squelettes, régression de version expliquée comme « périmée »).
- **Attendu :** handoff aligné sur les commits.

### Points vérifiés sans défaut
- Numéro chiffré au repos (SQL brut), nonce aléatoire, jeton authentifié, rotation MultiFernet, empreinte HMAC-SHA256 hexadécimale (64 caractères) sur le numéro normalisé, clé distincte de la clé de chiffrement et de `OTP_HASH_KEY`.
- Démarrage refusé si les clés sont absentes, invalides ou si `BLIND_INDEX_KEY` fait moins de 32 caractères (`CoreConfig.ready`).
- Aucune élévation de rôle par l'API : `ProfileUpdateSerializer` refuse les champs inconnus, `role` est en lecture seule, pas de `ModelSerializer` sur le modèle utilisateur. Via l'admin, `is_staff` est auto-activé pour modérateur/admin, et `User.clean` refuse un rôle de back-office sans `is_staff` et un superutilisateur non admin. `create_user` ne peut créer ni staff ni superutilisateur par défaut ; `create_superuser` impose le rôle `admin`.
- Comptes anonymisés (BE-015) : `phone_hash` devient un HMAC de `anonymized:<id>` (hors format E.164), deux comptes anonymisés ont des empreintes distinctes (testé), le numéro d'origine est libéré et peut être réutilisé ; `str()` et `repr()` d'un compte anonymisé ne plantent pas (`<User: >`).
- `str`, `repr`, liste admin et message d'erreur sans numéro en clair ; les logs ont été revus avec BE-007 (voir `docs/qa/BE-007-backend.md`), non répétés ici.

## 5. Tâches de suivi proposées
1. BE-001-a (déjà au suivi) : refuser en production les clés de développement et de test (M1).
2. Commande de rechiffrement et de recalcul des empreintes par lots, avec procédure d'exploitation et contrôle de cohérence (M2).
3. Migration 0003 : règles figées localement, traitement par lots, test de volume (M3).
4. Convertir l'`IntegrityError` d'unicité en `phone_taken` dans `UserManager._create` (MINEUR 1).
5. Tests : chiffres Unicode, `\n`, branches non couvertes de `phone.py`/`crypto.py`/`fields.py`, formulaire d'ajout admin (MINEUR 2, 4, 7).
6. Protéger `phone_verified_at` contre un chargement partiel (MINEUR 3).
7. Borner `phonenumbers` ou ajouter un test de préfixes (MINEUR 6).
8. Décider et consigner la gestion de version du contrat (MINEUR 5).

## 6. Non vérifié
- F-01 et F-02 (cahier des charges absent de ce dépôt) et la règle « mobiles guinéens uniquement ».
- `pip-audit` (absent de l'image) ; chiffres du handoff sur les commits rouges ; test de volume de la migration 0003 ; schemathesis (aucun endpoint).
- `mutmut` non utilisé : 18 mutations manuelles.
