# Rapport QA BE-015 – backend

**Date :** 2026-12-21
**Commit examiné :** 214f4e4 (branche feat/BE-015-profil-consentements-suppression)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 3 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Profil /me, consentement, anonymisation | a2f078b (2 fichiers de tests uniquement) | 5c3457e | oui |

Preuve d'échec initiale cohérente : oui. Checkout de a2f078b puis `make test-fresh` sur les deux fichiers : 51 failed, 1 passed (identique au handoff). Retour sur la branche effectué.
Le commit unique test/feat regroupe tous les comportements (pas un cycle par comportement) : toléré. Le test_admin.py modifié l'est dans le commit feat (11 lignes, ajout, pas d'affaiblissement).
La modification de test déclarée (freeze_time) est légitime (jeton émis hors de la fenêtre gelée) ; le comportement testé n'a pas changé.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests | `make test-fresh` | 782 passed |
| Lint / format | `make lint format-check` | OK |
| Typage | `make typecheck` | OK (241 fichiers) |
| Sécurité | `make security` (bandit) | aucune alerte |
| Migrations | `makemigrations --check` ; migrate 0005 puis retour 0006 | aucun changement ; réversible (aucun compte anonymisé) |
| OpenAPI | `make schema` puis `git status` | aucun écart, schéma à jour |
| mutmut / schemathesis | non exécutés | outils non lancés ; mutation mentale ci-dessous |

Mutation mentale : retirer la révocation des Device, la purge OTP, le `set_unusable_password`, la stricte exclusion de champs ou la vérification `!=` de l'horodatage ferait échouer un test nommé de test_account_deletion.py / test_profile_api.py (33 tests, assertions sur valeurs, pas seulement sur le statut).

## 3. Couverture des critères d'acceptation
| Critère / test exigé | Test qui le couvre | OK |
|----------------------|--------------------|----|
| L'utilisateur modifie son profil ; PATCH partiel | test_profile_api.py (nom seul, langue seule, corps vide, trim, effacement) | oui |
| Consentement faux par défaut | test_profile_api.py (modèle + compte créé par OTP) | oui |
| Suppression : téléphone et nom effacés | test_account_deletion.py::test_delete_returns_204_and_erases_phone_and_name | oui |
| Jetons révoqués (access et refresh) | test_delete_revokes_every_device..., test_existing_tokens_no_longer_give_access... | oui |
| Un autre utilisateur ne peut pas modifier ce profil | test_profile_api.py (pas de route par id, `id` dans le corps -> 400, isolation) | oui |
| Champs protégés (phone, role, is_staff...) | test_profile_api.py : 400, rien appliqué | oui |
| Non authentifié | test_profile_api.py (401) | oui |

## 4. Revue anonymisation et sécurité
- Effacé : phone (NULL), full_name, phone_verified_at, consentement, mot de passe inutilisable, is_active faux, noms d'appareils, refresh_jti, OTP Redis en attente. Idempotent (verrou `select_for_update` + garde `is_anonymized`).
- Jetons : access refusé car appareil révoqué et compte inactif ; refresh refusé (jti vidé). Vérifié par les tests.
- Pas de cascade : ligne User conservée, donc aucune suppression en cascade ; seule Device est en CASCADE. Consigne PROTECT pour les futures FK notée.
- Unicité : phone_hash devient HMAC("anonymized:<id>"), libère le numéro (testé : nouveau compte vierge, deux anonymes sans collision).
- Mass assignment : serializer en liste blanche (`full_name`, `language`), tout champ inconnu -> 400 ; vue sans identifiant client ; `http_method_names` restreint.
- Outbox `account.anonymized` : `{"user_id"}` seul, publié dans la même transaction. Pas de PII.
- Journaux : aucun log contenant le numéro dans le code ajouté.

## 5. Problèmes
### [MAJEUR] SmsLog conserve l'empreinte et l'indice du numéro après anonymisation
- **Où :** backend/apps/core/models.py:65-66 ; backend/apps/accounts/services.py:318-344 (`anonymize_account` ne touche pas SmsLog)
- **Observé :** `recipient_hash` (HMAC déterministe du numéro) et `recipient_hint` (« **56 ») subsistent. Ce sont des données pseudonymisées qui relient encore les envois passés au numéro, y compris au nouveau compte qui réutilise ce numéro. Non testé.
- **Attendu :** soit purge/neutralisation de ces champs pour le numéro (`recipient_hash` de l'ancien `phone_hash`), soit décision documentée de conservation (durée limitée, finalité anti-abus) ; dans tous les cas, un test.
- **Reproduire :** créer un compte par OTP, DELETE /me, `SmsLog.objects.values('recipient_hash','recipient_hint')` : valeurs inchangées.
- **Suivi :** non bloquant car la spec exige téléphone et nom effacés et le numéro en clair n'est pas dans SmsLog ; à traiter avant la mise en production (RGPD/loi guinéenne).

### [MAJEUR] Aucun consommateur de `account.anonymized`
- **Où :** backend/apps/accounts/services.py:342
- **Observé :** événement publié sans handler. Acceptable aujourd'hui (aucune autre app ne stocke de donnée personnelle liée à User, aucune FK vers User hors Device). Risque : les futures tâches (shops, loyalty, avis, campagnes) pourraient oublier de s'y abonner.
- **Attendu :** tâche de suivi explicite dans chaque tâche concernée (critère d'acceptation « effacement sur account.anonymized ») et FK en PROTECT.

### [MAJEUR] DELETE /me sans ré-authentification récente
- **Où :** backend/apps/accounts/api/views.py (MeView.delete)
- **Observé :** un jeton volé suffit à détruire irréversiblement le compte. Non bloquant : la spec ne l'exige pas, c'est une décision produit signalée dans le handoff.
- **Attendu :** décision produit (OTP récent ou délai de grâce) ; tâche de suivi.

### [MINEUR] Pas de limitation de débit sur /me (`throttle_classes = []`)
- **Où :** backend/apps/accounts/api/views.py (MeView, ConsentsView). Endpoints authentifiés, risque faible.

### [MINEUR] Un compte admin/modérateur peut s'auto-anonymiser (aucune garde du dernier admin)
- **Où :** backend/apps/accounts/services.py:318. À cadrer avec le back-office.

### [MINEUR] Restauration de migration impossible après une anonymisation
- **Où :** backend/apps/accounts/migrations/0006_profile_consent_anonymization.py (retour arrière rétablit phone NOT NULL, échoue si des comptes anonymisés existent). Documenté dans le handoff ; ajouter un avertissement dans la migration.

## 6. Points ouverts du handoff
- Pas de ré-authentification avant DELETE : acceptable (MAJEUR de suivi, non bloquant).
- Pas de consommateur de `account.anonymized` : acceptable à ce stade, vérifié qu'aucune donnée personnelle liée n'existe encore ailleurs, sauf SmsLog (voir ci-dessus).

## 7. Tâches de suivi proposées
- Décider et tester le traitement de SmsLog à l'anonymisation (purge ou rétention bornée).
- Ajouter l'abonnement à `account.anonymized` dans les futures tâches shops/loyalty/trust/campaigns, FK en PROTECT.
- Décision produit sur la ré-authentification OTP et le délai de grâce pour DELETE /me.
- Throttle sur /me ; garde du dernier administrateur.
