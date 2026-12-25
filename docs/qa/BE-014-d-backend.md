# Rapport QA BE-014-d – backend (troisième revue)

**Date :** 2026-12-25
**Commit examiné :** a395b0a (branche `fix/BE-014-d-masquage-logs`, comparé à `origin/main` dbe345c et à 9a89be7, revue précédente)
**VERDICT : REJETÉ**
BLOQUANT : 2 (dont 1 en attente d'une décision) · MAJEUR : 2 · MINEUR : 3

**La limite « espaces simples » (B1) n'est pas le seul point qui bloque : B2 bloque indépendamment de la réponse attendue.**

Les revues précédentes (0ba676d et 9a89be7, REJETÉ) sont dans l'historique git de ce fichier.

## 1. Discipline TDD
| Comportement | Commit test | Commit correctif | Ordre respecté |
|--------------|-------------|------------------|----------------|
| Fin d'un numéro, ce qui le suit | bef6c44, 61258c0 | f15863a | oui |
| Séparateur qui change dans un second numéro | 19c225d | a395b0a | oui |

Preuve rouge rejouée (tests et filtre de chaque commit de test) : 14, 94 et 3 échecs. Le handoff annonce 14, 70 et 3.

## 2. Résultats automatiques
| Vérification | Commande (dans `merge-014d`) | Résultat |
|--------------|------------------------------|----------|
| Tests, une suite à la fois | `apps/core`, `shops`, `listings`, `accounts` | 2526, 452, 715, 717 réussis (4410) |
| Lint, format, typage, bandit, migrations | `ci_checks.sh` | OK |
| Couverture, audit, schéma OpenAPI | non rejoués | dépendances et API inchangées |

## 3. Critères
| Critère | Vérification | OK |
|---------|--------------|----|
| Numéro à séparateur unique puis prix après ponctuation : prix intact (texte publié) | 4 formats, 3 séparateurs, 6 ponctuations, 5 prix, 200 tirages chacun | oui, aucun prix plus abîmé que sur `main` |
| Scénarios M1 et M2 précédents (logs, motif) | rejoués | oui |
| Aucune fuite absente de `main` | tirages ciblés et aléatoires | **non** (B2, M1) |
| Coût linéaire | chaînes hostiles, 4 000 puis 16 000 caractères ; texte de 100 000 | oui, aucun cas quadratique trouvé |
| Idempotence | tirages | aucun cas nouveau |
| Mutations de la nouvelle logique | 13 manuelles, sur copie | 13 détectées |

## 4. Problèmes

### [BLOQUANT] B2 – Texte publié : la fin d'un second numéro est publiée (nouveau dans a395b0a)
- **Où :** `backend/apps/core/log_filters.py:295-307` (`_is_usual`, `_is_sure`), utilisés par `_widest_end` (ligne 309).
- **Observé :** `_is_usual` recompose les groupes avec des espaces sans regarder les vrais séparateurs. Une lecture à cheval sur deux numéros (« 638, 66 35 58 ») est jugée sûre et arrête l'extension. La fin du second numéro reste dans le texte publié, même après une virgule, « / » ou un saut de ligne. `main` et 9a89be7 masquaient ces textes.

| Entrée | `main` | a395b0a |
|--------|--------|---------|
| `62 61 41 638, 66 35 58 697` | `[PHONE], [PHONE]` | `[PHONE] 697` |
| `626 341 685 / 66 78 31 012` | `[PHONE] / [PHONE]` | `[PHONE] 012` |
| `Appelez le 62 62 11 675 / 62 21 23 456` | `Appelez le [PHONE] / [PHONE]` | `Appelez le [PHONE] 456` |
| `620.013.607 66 89 00 831` (cas M1 de la revue précédente) | `[PHONE] [PHONE]` | `[PHONE] 831` |
| `62-98-11-675 / 69-04-16-802` | `[PHONE] / [PHONE]` | `[PHONE]-802` |

- **Fréquence :** deux numéros de même séparateur, le premier en « 3-3-3 » ou « 2-2-2-3 », le second en « 2-2-2-3 » : 7 à 13 % des textes publiés gardent des chiffres visibles (300 tirages par cas ; `main` et 9a89be7 : 0 %). Sur 20 000 textes aléatoires à deux numéros, séparateurs mêlés : 155 fuites absentes de `main`.
- **Attendu :** les deux numéros masqués en entier.
- **Reproduire :** `docker exec merge-014d sh -c 'cd /repo/backend && python -c "from apps.core.log_filters import mask_phone_numbers as m; print(m(\"62 61 41 638, 66 35 58 697\"))"'`

### [BLOQUANT, décision attendue] B1 – Numéro en groupes de trois et prix séparés par de simples espaces
- **Observé :** `622 612 345 150 000 F` donne `[PHONE] 000 F` (`main`, texte publié et motif : `[PHONE] 150 000 F`).
- **Statut :** question posée au responsable du projet, sans réponse à ce jour ; la limite n'est pas considérée comme acceptée. Le texte seul ne permet pas de distinguer à coup sûr la fin du numéro du début du prix. Si elle est acceptée, ce point sort du décompte.

### [MAJEUR] M1 – Logs et motif : fuites absentes de `main` avec des séparateurs mêlés
- **Observé :** 20 000 textes à deux numéros : 8 fuites nouvelles dans les logs, 18 dans le motif. Exemple : `617 717.622 65 74 06.310` donne `[PHONE].310` (`main` : `[PHONE] [PHONE]`). Les écritures relevées sont peu vraisemblables.
- **Attendu :** pas de fuite nouvelle, ou limite déclarée.

### [MAJEUR] M2 – Prix plus abîmés que sur `main`
- **Observé :** textes publiés, 20 000 tirages par série, textes avec un prix entamé (`main` → a395b0a) : deux numéros puis prix, 627 → 849 ; un numéro puis prix, 1085 → 1391. Ces séries mêlent les séparateurs à l'intérieur des numéros et incluent les espaces simples (B1) : elles ne mesurent pas un taux réel. Des cas avec ponctuation devant le prix subsistent quand le numéro mêle ses séparateurs (`627 281.612.600 000` donne `[PHONE]`).
- Le handoff déclare la hausse pour deux numéros seulement. À faire accepter ou corriger avec B1.

### [MINEUR]
- **n1** Logs et motif : début de prix masqué après un numéro même avec « GNF » quand seules des espaces les séparent (cas B1).
- **n2** Handoff : « les deux numéros sont masqués » et « aucune fuite que `main` n'avait pas » sont contredits par B2 ; « 70 échecs » ne se retrouve pas (94).
- **n3** Les tests à deux numéros ne couvrent pas le second en « 2-2-2-3 », d'où B2 non détecté.

## 5. Piste (non vérifiée)
Faire juger `_is_usual` sur les séparateurs réels (un même séparateur dans toute la lecture, aucune virgule, « / » ou saut de ligne), puis rejouer les tirages à deux numéros et les cas « 621 662 421 660-24-25-40 ».

## Non vérifié
`make check` d'un seul tenant ; `mutmut` ; couverture, audit et schéma sur ce commit ; schemathesis ; logs d'une application en fonctionnement ; numéros répartis entre plusieurs champs ; trois numéros à la suite de façon systématique ; chiffres d'écritures non latines dans les nouveaux tirages.
