"""Préparation des textes cherchés : plein texte français sans accents, et noms.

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


class NameKey(Func):
    """Nom tel qu'on le compare (`shops/0011`) : minuscules, sans accents, mots séparés par un
    blanc, apostrophes, traits d'union et ponctuation compris."""

    function = "boutik_name_key"
    output_field = TextField()


class NameSearch(Func):
    """Texte indexé d'un nom : ses mots précédés d'un blanc, puis le nom d'un seul tenant."""

    function = "boutik_name_search"
    output_field = TextField()
