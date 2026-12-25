# Rapport QA BE-020-b – backend

**Date :** 2026-12-25
**Commit examiné :** 8f66aa9 (feat/BE-020-b-description-vitrine, au-dessus de origin/main e6b15f3)
**VERDICT : APPROUVÉ**
BLOQUANT : 0 · MAJEUR : 1 · MINEUR : 3

## 1. Discipline TDD
| Comportement | Commit test | Commit feat | Ordre respecté |
|--------------|-------------|-------------|----------------|
| Champ, nettoyage, effacement, contrat | e8d62c7 | 8006183 | oui |

Preuve d'échec initiale présente et cohérente : oui. Rejouée sur e8d62c7 : 32 échecs, 26 réussites, comme annoncé. Aucun test modifié entre le rouge et le vert.

## 2. Résultats automatiques
| Vérification | Commande | Résultat |
|--------------|----------|----------|
| Tests | `pytest apps/shops apps/listings` ; `apps/core` ; `apps/accounts apps/referentials` | 1166 + 911 + 779 = 2856 verts |
| Couverture | `--cov` sur shops et listings | `shops/services.py` 99 %. Couverture globale de 99 % **non remesurée** (suite lancée en trois parts) |
| Lint / format | `ruff check .` ; `ruff format --check .` | sans erreur |
| Typage | `mypy .` | 389 fichiers, sans erreur |
| Sécurité | `bandit -r apps config -q -x "*/tests/*"` | sans constat (avertissements `nosec` existants) |
| pip-audit | | non lancé : aucune dépendance changée |
| Migrations | `makemigrations --check` ; `sqlmigrate shops 0004` | aucun écart ; `ADD COLUMN text DEFAULT '' NOT NULL` |
| Contrat OpenAPI | `spectacular --validate --fail-on-warn` puis `diff` | identique au fichier commité |
| schemathesis | | non lancé : pas d'API servie par la pile isolée |

### Vérifications exploratoires
- Numéros coupés par `\n`, `\r\n`, U+2028, lignes vides, espace de largeur nulle, émojis, chiffres arabes, n'ko, « mathématiques » : masqués.
- 200 000 tirages aléatoires : le nettoyage n'allonge jamais le texte et il est idempotent. Le masquage ne peut donc pas faire dépasser 500 caractères.
- Surrogate isolé, `\x0b`, 200 000 caractères : 400 `validation_error`. Visiteur : 401. Autre professionnel : 403.
- Aucun événement d'outbox émis et texte absent des journaux après écriture.
- Annonces : `clean_public_paragraphs` et `PlainTextField` reprennent le code retiré à l'identique ; tests de `listings` verts ; `core.public_text` n'importe que `core.log_filters` (pas de cycle).

### Mutations (tests `test_description`, `test_account_closure`, `test_erase_command`)
Détectées : nettoyage retiré du service, du PATCH, masquage retiré, reprise, effacement (deux formes), `PlainTextField` remplacé, limite retirée, `db_default` retiré. **Survivante :** nettoyage retiré à la création (voir ci-dessous).

## 3. Couverture des critères d'acceptation
| Critère | Test qui le couvre | OK |
|---------|--------------------|----|
| Facultative, multiligne, 500 au plus | `test_it_is_optional_and_empty_by_default`, `test_five_hundred_characters_at_most` | oui |
| Lue avec la vitrine, écrite à la création et en PATCH par le propriétaire | `test_it_is_saved_at_creation_and_read_by_everyone`, `test_the_public_page_shows_it`, `test_another_professional_cannot_change_it` | oui |
| `""` efface, `null` refusé | `test_an_active_shop_may_change_or_clear_it_...`, `test_anything_but_plain_text_is_refused` | oui |
| Nettoyée et numéros masqués | `test_it_is_cleaned_line_by_line`, `test_phone_numbers_are_masked` | oui en PATCH ; création non testée |
| Effacée avec le compte, reprise comprise | `test_account_closure.py`, `test_erase_command.py` | oui |
| Migration compatible | `test_the_previous_version_of_the_api_can_still_create_a_shop` | oui |

## 4. Problèmes
### [MAJEUR] Le nettoyage et le masquage à la création ne sont testés par rien
- **Où :** backend/apps/shops/services.py:139 ; backend/apps/shops/tests/test_description.py:29
- **Observé :** le code est correct, mais en remplaçant `description=_clean_description(description)` par `description=description`, les 451 tests de `apps/shops` restent verts. La seule création testée envoie un texte déjà propre.
- **Attendu :** un test qui échoue si un `POST /shops/` publie un numéro ou des caractères invisibles.
- **Reproduire :** appliquer la substitution puis `pytest apps/shops`.
- **Correction proposée :** `POST` avec `"Appelez\n622123456"`, attendre `"Appelez\n[PHONE]"`. À ajouter de préférence avant la fusion.

### [MINEUR] Des numéros restent publiables (limites héritées des annonces)
- **Où :** backend/apps/core/log_filters.py:202 et :258
- **Observé :** `"Tarif: 622123456"`, `"622123456 GNF"`, `"Prix\n622 123 456"` (pris pour un montant), `"⑥②②①②③④⑤⑥"` et `"⁶²²¹²³⁴⁵⁶"` ne sont pas masqués.
- **Attendu :** conforme au critère (« comme une annonce ») ; à traiter globalement, avec la modération.
- **Reproduire :** `clean_public_paragraphs(texte, 500)`.

### [MINEUR] La réponse ne documente pas la borne
- **Où :** openapi/schema.yml:4581 ; backend/apps/shops/api/serializers.py (`ShopSerializer.description`)
- **Observé :** `Shop.description` est `readOnly` sans `maxLength` (`name` en a un).
- **Attendu :** `maxLength: 500`.

### [MINEUR] Fenêtre de déploiement pour l'effacement
- **Où :** backend/apps/shops/services.py (`_erase`)
- **Observé (par lecture, non reproduit) :** un compte clos par une instance ancienne, après une description écrite par la nouvelle, garde sa description jusqu'à la commande de reprise, qui la voit bien.
- **Attendu :** relancer la commande de reprise après le déploiement.

## 5. Tâches de suivi proposées
- Test du nettoyage à la création.
- Masquage des chiffres cerclés et en exposant ; revoir l'exception « prix » pour les textes publics.
- `max_length` sur le champ de lecture ; relance de la reprise dans la procédure de déploiement.
- Limite de 500 caractères : à confirmer par l'utilisateur.
