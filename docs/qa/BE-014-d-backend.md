# Rapport QA BE-014-d – backend

**Date :** 2026-12-25
**Commit examiné :** 0ba676d (branche `fix/BE-014-d-masquage-logs`, comparé à `origin/main` dbe345c)
**VERDICT : REJETÉ**
BLOQUANT : 2 · MAJEUR : 2 · MINEUR : 6

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Contextes, coût, écritures, empreintes, numéro précédé d'un nombre (logs, motif) | 7823545 (repris par 3b5d67c) | 67b7065 | oui |
| Numéro précédé d'un nombre (texte publié), prix et cotes | 56f902b | 67b7065 | oui |

Preuve d'échec initiale : le handoff donne un nombre (68), pas la sortie. Rejouée avec le `log_filters.py` de `main` sur les fichiers `regression` et `glued_phones`, sans les tests de coût : 68 échecs, 1039 réussis.

Deux attentes existantes ont changé : « tailles 612 345 678 901 » n'est plus lisible (7823545, justifié dans le message) et l'empreinte de `test_log_redaction_glued_phones.py:44` a été raccourcie (56f902b, non mentionné, conséquence des tailles usuelles).

## 2. Résultats automatiques
| Vérification | Commande (dans `merge-014d`) | Résultat |
|--------------|------------------------------|----------|
| Tests `apps/core` | `pytest apps/core` | 1975 réussis |
| Tests `apps/accounts` | `pytest apps/accounts` | 717 réussis |
| Autres apps | `pytest apps/shops ... apps/backoffice` | 1228 réussis, 1 échec : `test_simultaneous_additions_never_exceed_thirty`, sous charge. Il passe seul (4/4), puis `apps/shops` entier : 452 réussis |
| Couverture | les trois parties cumulées | 98,63 % ; `log_filters.py` 97 % |
| Lint, format | `ci_checks.sh lint` | OK |
| Typage | `ci_checks.sh typecheck` | OK (391 fichiers, dont mes scripts temporaires alors présents) |
| Bandit, audit | `ci_checks.sh bandit`, `audit` | OK ; aucune vulnérabilité (1 ignorée) |
| Migrations, schéma | `ci_checks.sh migrations`, `schema` | OK, contrat inchangé |

## 3. Critères
| Critère | Vérification | OK |
|---------|--------------|----|
| M1 de BE-014-c : numéro suivi d'un nombre masqué | tests de contextes | oui |
| Aucune régression par rapport à `main` | comparaison des deux versions, tirages aléatoires | **non** (B1, B2) |
| Coût linéaire | chaînes hostiles, 4 000 puis 16 000 caractères, trois fonctions | oui pour `redact_text`, `mask_free_text`, `redact_value` ; voir n1 |
| Chiffres d'autres écritures | tests et mutation | oui (couverture partielle, M2) |
| Secrets masqués | tests existants et ajoutés | oui, voir n3 |
| Idempotence | tirages aléatoires | non, mais antérieur (n3) |
| Prix et cotes lisibles dans les textes publiés | tirages aléatoires | **non** (B2) |

## 4. Problèmes

### [BLOQUANT] B1 – Logs et motif : un numéro masqué par `main` reste en partie visible
- **Où :** `backend/apps/core/log_filters.py:76-77` (`_TRIPLETS`, `_PHONE_TRIPLETS`), effet aussi sur `mask_free_text` (ligne 224).
- **Observé :** avec la suppression de `_NOT_A_LIST`, un groupe « 6XX XXX » placé avant le numéro est pris avec le premier groupe de celui-ci pour un numéro. Le vrai numéro perd son début et ses six derniers chiffres restent lisibles. Dans le motif, `redact_text` passe d'abord et détruit la suite de chiffres que `_number_spans` aurait masquée.

| Entrée | `main` (logs et motif) | Branche (logs et motif) |
|--------|------------------------|--------------------------|
| `total 600 000 - 622 123 456` | `total 600 000 - [PHONE]` | `total [PHONE] 123 456` |
| `600 000, 600 000 622 123 456` (motif) | numéro masqué | `600 000, [PHONE] 123 456` |

- **Fréquence :** sur 500 tirages « total 6XX XXX<séparateur>6XX XXX XXX », avec « - », « . », espace, « / » ou saut de ligne : 499 à 500 fuites dans les logs, contre 44 à 61 avec `main`. Avec « , » : aucune.
- **Attendu :** le numéro entier est masqué, au moins aussi bien que sur `main`, sans réintroduire M1.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import redact_text as r, mask_free_text as m; t=\"total 600 000 - 622 123 456\"; print(r(t)); print(m(t))"'`

### [BLOQUANT] B2 – Textes publiés : le prix qui suit un numéro est détruit
- **Où :** `backend/apps/core/log_filters.py:243-254` (`_widest_end`), appelé ligne 293.
- **Observé :** l'extension du masque part de tout groupe intérieur commençant par 6 et avale le début du prix suivant, à travers virgule, point ou saut de ligne. Elle ne tient pas compte de l'exception des prix. Légendes, titres et descriptions sont enregistrés ainsi, sans retour possible.

| Entrée | `main` | Branche |
|--------|--------|---------|
| `Appelez le 622 61 23 45, 150 000 GNF` | `Appelez le [PHONE], 150 000 GNF` | `Appelez le [PHONE] 000 GNF` |
| `622 65 43 21 - 650 000 000 GNF` | `[PHONE] - 650 000 000 GNF` | `[PHONE] 000 000 GNF` |

- **Fréquence :** environ 10 % des numéros « 6XX XX XX XX » tirés au hasard, suivis de 25 000, 50 000, 150 000, 200 000, 1 500 000 ou 650 000 000 GNF (3 000 tirages par prix). Vérifié aussi à travers `clean_public_paragraphs`.
- **Attendu :** le numéro est masqué et le prix reste intact, comme sur `main`, tout en gardant « lot 62 622 12 34 56 » masqué en entier.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import mask_phone_numbers as m; print(m(\"Appelez le 622 61 23 45, 150 000 GNF\"))"'`

### [MAJEUR] M1 – Logs : un numéro précédé d'un nombre et d'une espace reste lisible
- **Où :** `log_filters.py:77` (`(?<!\d\s)`).
- **Observé :** `reponse 503 622 123 456` et `HTTP 200 622 123 456` sortent inchangés. Antérieur à la tâche (même résultat sur `main`), mais de même nature que le défaut à corriger, et absent des « Limites » du handoff.
- **Attendu :** masqué, ou limite déclarée et décidée.

### [MAJEUR] M2 – Tests : des règles de la tâche ne sont pas gardées
Mutations manuelles sur une copie, hors du worktree (`mutmut` non lancé) :

| Mutation | Détectée |
|----------|----------|
| Supprimer `_widest_end` ; rétablir `_NOT_A_LIST` ; chiffres non ASCII dans `_sub_on_digits` ; lookbehind de `_KEY_VALUE` ; frontière après le mot-clé ; `{16,}` pour les empreintes | oui |
| Ancienne règle d'URL ; JWT sans lookbehind (tests de coût) | oui |
| `_widest_end` limité à une seule extension | **non** |
| `mask_free_text` sans `_ascii_digits` | **non** |
| Préfixe du JWT supprimé au remplacement | **non** |
| Tailles 56 ou 128 retirées des empreintes | **non** |

Les contextes de `test_log_redaction_regression.py:62` ne placent jamais un groupe de chiffres **avant** le numéro, d'où B1 non détecté. Aucun test ne place un prix après un numéro publié, d'où B2.

### [MINEUR]
- **n1** `mask_phone_numbers` reste quadratique (`_PRICE_BEFORE.search` depuis le début, ligne 271 ; « prix » ou « GNF » suivi d'espaces : 0,9 s pour 16 000 caractères). Antérieur, et sans effet réel avec les champs bornés à 2 000 caractères et les blancs réunis avant l'appel.
- **n2** Plus de faux positifs dans les logs : identifiant hexadécimal de 16 caractères (`span a1b2c3d621234567`) ou empreinte précédée de `%20`, lisibles sur `main`, masqués ici. Conséquence des tailles usuelles.
- **n3** `redact_text` n'est pas idempotent (antérieur) : `626968371token=abc` et `622 123 456 664 245 114` ne sont entièrement masqués qu'au second passage.
- **n4** Texte publié : `Prix 600 000 622 12 34 56` laisse le numéro entier visible (antérieur).
- **n5** Deux numéros voisins peuvent donner un seul `[PHONE]` dans un texte publié (`622 61 23 45 664 61 23 45`).
- **n6** Handoff : « Prix et cotes des textes publiés restent lisibles (testé) » est contredit par B2.

## 5. Tâches de suivi proposées
- Ajouter des tirages comparant les deux versions, avec nombres avant et prix après le numéro.
- M1, n3, n4 : traiter ou déclarer en limite.

## Non vérifié
`make check` d'un seul tenant ; `mutmut` ; schemathesis (contrat inchangé) ; logs d'une application en fonctionnement ; numéros répartis entre plusieurs champs ; chiffres d'écritures autres que les quatre testées.
