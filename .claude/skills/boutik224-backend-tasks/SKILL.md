---
name: boutik224-backend-tasks
description: Liste des 58 tâches backend Django de Boutik224 (sprints S0 à S6 et V1), avec dépendances, critères d'acceptation et tests à écrire en premier. À utiliser pour choisir la prochaine tâche backend, réaliser une tâche par son ID (BE-xxx) ou mettre à jour son statut.
---

# Tâches backend Boutik224

La liste complète est dans `references/taches-backend.md` (un bloc par tâche : module, priorité, estimation, dépendances, référence au cahier des charges ou aux diagrammes UML, description, critères d'acceptation, tests à écrire en premier). Le suivi des statuts est dans le dépôt : `docs/tasks/backend-status.md`.

## Choisir la prochaine tâche

Quand on te demande « la tâche suivante » ou sans ID précis :

1. Lis `docs/tasks/backend-status.md`. S'il manque, crée-le à partir des ID et titres de `references/taches-backend.md`, tous au statut « À faire ».
2. Prends la première tâche « Rejeté QA » s'il y en a une (elle passe avant tout le reste), sinon la première tâche « À faire » dans l'ordre des sprints (S0, S1, … S6, puis V1) dont toutes les dépendances sont « Terminé ».
3. Si aucune tâche n'est disponible parce que des dépendances ne sont pas terminées, dis lesquelles bloquent et arrête-toi.
4. Ne commence jamais une tâche V1 tant qu'il reste des tâches MVP non terminées, sauf demande explicite.

## Réaliser une tâche BE-xxx

1. Lis le bloc de la tâche dans `references/taches-backend.md` et les documents cités dans « Référence » (`docs/specs/`).
2. Vérifie que ses dépendances sont « Terminé » dans `docs/tasks/backend-status.md`. Sinon, signale-le et arrête-toi.
3. Passe son statut à « En cours » et crée la branche `feat/BE-xxx-<slug>`.
4. Applique la méthode TDD de l'agent backend-django : commence par les tests de la ligne « Tests à écrire en premier », complétés par ceux qu'exigent les critères d'acceptation ; prouve leur échec, puis implémente.
5. Remplis `docs/handoffs/BE-xxx.md` et reprends chaque critère d'acceptation avec le test qui le couvre.
6. Passe le statut à « En revue QA » et indique le chemin du handoff dans la dernière colonne.

Une tâche trop grosse pour un seul passage (estimation ≥ 3 jours) peut être découpée en sous-tâches BE-xxx-a, BE-xxx-b… ; ajoute-les au fichier de suivi sous la tâche mère.

## Mettre à jour le suivi

- L'agent backend-django ne met jamais une tâche à « Terminé » : seul un verdict APPROUVÉ de l'agent qa le permet.
- Après la revue, l'agent qa renseigne Verdict QA, la date (AAAA-MM-JJ) et le chemin du rapport, puis met le statut à « Terminé » ou « Rejeté QA ».
- « Bloqué » s'accompagne toujours d'une phrase qui explique le blocage dans la colonne Handoff / rapport.
- Ne modifie pas `references/taches-backend.md` pour changer une tâche : signale le changement souhaité à l'utilisateur.
