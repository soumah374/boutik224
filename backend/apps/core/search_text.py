"""Recherche plein texte PostgreSQL : français, sans accents.

`search/0001` crée la configuration et la fonction de préparation du texte. Les colonnes
`search_vector` des modules et les requêtes de `search` doivent employer les deux.
"""

from django.db.models import Func, TextField

SEARCH_CONFIG = "french_unaccent"


class SearchText(Func):
    """Texte à indexer : Unicode recomposé (NFC), ponctuation ASCII remplacée par des espaces,
    pour que « Sacs/chaussures » ou « Neuf.Occasion » ne soient pas lus comme un chemin ou un
    hôte ; « de », « des » et « ne » retirés, pour ne pas être confondus avec « dés » et « né »."""

    function = "boutik_search_text"
    output_field = TextField()
