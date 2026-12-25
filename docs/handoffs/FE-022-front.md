# FE-022 – Passation : gérer ses réalisations

## Livré
- Page `/vitrine/realisations` (`src/features/shop-realizations/`), sous session, ouverte par « Gérer mes réalisations » sur « Ma vitrine ».
- **Ajouter** : l'envoi existant (`ImageUploader`), puis la légende, puis `POST`. Pendant l'ajout, la photo ne peut pas être changée. En échec, photo et légende restent ; renvoyer la même photo avec la même légende ne crée pas de doublon (200 du serveur).
- **Légende** : 200 caractères au plus, comptés comme le serveur. C'est la réponse du serveur qui s'affiche, numéros masqués compris.
- **Ordre** : boutons « Monter » et « Descendre », puis un seul `PUT` avec « Enregistrer l'ordre ». Le focus suit la photo, la position est annoncée. `invalid_order` : la liste est relue, l'ordre choisi est gardé, les ajouts vont à la fin.
- **Retirer** : après confirmation ; un 404 vaut réussite.
- Vitrine fermée : retrait seulement. Suspendue : tout reste permis, comme dans l'API.
- Hors ligne, une écriture échoue tout de suite (`networkMode: 'always'`) plutôt que de partir plus tard sans qu'on le voie.

## Modifié ailleurs
- `useRealizations.ts` exporte sa clé, sa limite et sa lecture. Après une écriture, la liste du propriétaire est mise à jour et la copie publique est oubliée.
- `ImageUploader` : `onReset`, appelé par « Changer de photo ».
- « Ma vitrine » : « L'ajout de photos arrive bientôt. » disparaît ; pour une vitrine pas encore active, la note ne parle plus que de l'activation.

## À savoir
- Le modèle Lovable n'a pas d'écran de gestion : la présentation reprend celle de « Ma vitrine ».
- `/vitrine/photos` existe toujours, sans lien vers elle : c'est la photo exigée pour l'activation, que l'API n'accepte que par `key`. À décider : la relier ou la retirer.
- Un ordre non enregistré est perdu si l'on quitte la page ; un message l'annonce tant qu'il reste à enregistrer.
- Une photo prête mais jamais ajoutée reste sur le serveur, comme les fichiers d'une réalisation retirée (BE-022, H5).
