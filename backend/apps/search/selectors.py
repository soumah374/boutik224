"""Recherche d'annonces (BE-030, F-30 à F-32). Lecture seule.

Le tri est ramené à trois colonnes croissantes puis `id` décroissant, ce qui donne une seule règle
de pagination par curseur pour tous les tris :
`(search_rank, search_key, -id)` : annonces boostées d'abord, puis la clé du tri demandé, les
valeurs absentes en dernier.

Vie privée : la distance est arrondie à 100 m avant de filtrer, trier et répondre. Une série de
requêtes n'apprend rien de plus que cette distance.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from django.contrib.gis.db.models import PointField
from django.contrib.postgres.search import SearchQuery
from django.db import connection
from django.db.models import (
    BigIntegerField,
    Case,
    Expression,
    F,
    FloatField,
    Func,
    IntegerField,
    Q,
    QuerySet,
    Value,
    When,
)
from django.db.models.functions import Cast, Coalesce, Least, Round

from apps.core.search_text import SEARCH_CONFIG
from apps.listings import listing_services
from apps.referentials import selectors as ref_selectors
from apps.shops import services as shop_services

SORT_DISTANCE = "distance"
SORT_RATING = "rating"
SORT_RECENT = "recent"
SORT_PRICE_ASC = "price_asc"
SORT_PRICE_DESC = "price_desc"
SORTS = (SORT_DISTANCE, SORT_RATING, SORT_RECENT, SORT_PRICE_ASC, SORT_PRICE_DESC)

DISTANCE_STEP_M = 100
MAX_WORDS = 8
MISSING_KEY = 9_000_000_000_000_000_000  # valeur absente : en dernier (sous le maximum d'int8)
_WORD = re.compile(r"[^\W_]+")
# Mots vides absents de la liste française de PostgreSQL, ou saisis sans leurs accents.
_EXTRA_STOPWORDS = frozenset(
    (
        "les",
        "cet",
        "cette",
        "ça",
        "çà",
        "ca",
        "a",
        "meme",
        "etee",
        "etees",
        "etant",
        "etante",
        "etants",
        "etantes",
    )
    + ("etais", "etait", "etions", "etiez", "etaient")
)
# Mots qui se confondent avec un mot vide une fois l'accent perdu : saisie sans accent -> mot voulu.
# La saisie seule décide, jamais les annonces présentes : une publication ne change pas le sens
# d'une recherche, ni d'une page à l'autre.
_AMBIGUOUS_WORDS = {
    "mais": "maïs",
    "des": "dés",
    "ne": "né",
    "ete": "été",
    "etes": "étés",
    "son": "son",
}
_ACCENTED_NOUNS = frozenset(_AMBIGUOUS_WORDS.values()) - {"son"}
# Derrière l'un de ces mots, « mais » et « ete » sont des noms : « farine de mais », « robe d'ete ».
_BEFORE_A_NOUN = frozenset(("de", "d", "du", "des", "en", "l", "le", "cet"))


@dataclass(frozen=True)
class Criteria:
    sort: str
    q: str = ""
    category_ids: list[int] | None = None
    trade: str | None = None
    commune_id: int | None = None
    kind: str | None = None
    position: tuple[float, float] | None = None  # latitude, longitude
    radius_m: int | None = None


@dataclass(frozen=True)
class Position:
    """Place d'un résultat dans l'ordre de la recherche."""

    rank: int
    key: int
    listing_id: int


@dataclass(frozen=True)
class Hit:
    position: Position
    distance_m: int | None
    is_boosted: bool


def _words(text: str) -> list[str]:
    """Mots cherchés : la ponctuation et la syntaxe tsquery disparaissent, puis les mots vides
    (« de », « où »). Un mot ambigu compte s'il porte son accent, s'il suit un article ou une
    préposition, ou s'il est seul à pouvoir désigner quelque chose."""
    found = _WORD.findall(unicodedata.normalize("NFC", text).lower())
    read = [
        _AMBIGUOUS_WORDS[word] if word in ("mais", "ete") and before in _BEFORE_A_NOUN else word
        for before, word in zip(["", *found], found, strict=False)
    ]
    words = _meaningful([word for word in read if word not in _EXTRA_STOPWORDS])
    if words:
        return words
    return _meaningful(
        [_AMBIGUOUS_WORDS[w] for w in found if w in _AMBIGUOUS_WORDS][-1:], keep=True
    )


def _meaningful(words: list[str], *, keep: bool = False) -> list[str]:
    """Sans les mots vides français, reconnus avec ou sans leurs accents (« là », « sûr »).
    `keep` les garde : seuls restent alors écartés les mots que l'index ne connaît pas."""
    unique = list(dict.fromkeys(words))
    if not unique:
        return []
    sql = (
        "SELECT word FROM unnest(%s::text[]) WITH ORDINALITY AS t(word, n) "
        "WHERE (%s OR word = ANY(%s) OR (length(to_tsvector('french', word)) > 0 "
        "AND length(to_tsvector('french', unaccent(word))) > 0)) "
        "AND length(to_tsvector(%s::regconfig, word)) > 0 ORDER BY n LIMIT %s"
    )
    with connection.cursor() as cursor:
        cursor.execute(sql, [unique, keep, list(_ACCENTED_NOUNS), SEARCH_CONFIG, MAX_WORDS])
        return [row[0] for row in cursor.fetchall()]


def _require(queryset: QuerySet, words: list[str]) -> QuerySet:
    """Chaque mot doit se trouver quelque part : titre ou description, nom ou métier de la
    vitrine, catégorie."""
    for word in words:
        query = SearchQuery(word, config=SEARCH_CONFIG, search_type="plain")
        queryset = queryset.filter(
            Q(search_vector=query)
            | Q(shop_id__in=shop_services.matching_shop_ids(query))
            | Q(category_id__in=ref_selectors.matching_category_ids(query))
        )
    return queryset


def _match_text(queryset: QuerySet, text: str) -> QuerySet:
    words = _words(text)
    return _require(queryset, words) if words else queryset.none()


def _distance(position: tuple[float, float]) -> Expression:
    """Mètres, arrondis à `DISTANCE_STEP_M`, depuis la position de la vitrine ou, à défaut, le
    centre de son quartier. Nul si les deux sont inconnus."""
    lat, lng = position
    place = Coalesce("shop__location", "shop__quartier__centroid", output_field=PointField())
    origin = Func(
        Func(Value(lng), Value(lat), function="ST_MakePoint"),
        Value(4326),
        function="ST_SetSRID",
        output_field=PointField(),
    )
    meters = Func(place, origin, function="ST_DistanceSphere", output_field=FloatField())
    return Cast(Round(meters / DISTANCE_STEP_M) * DISTANCE_STEP_M, BigIntegerField())


def _epoch_us(*fields: str) -> Func:
    return Func(
        Coalesce(*fields),
        template="(EXTRACT(EPOCH FROM %(expressions)s) * 1000000)::bigint",
        output_field=BigIntegerField(),
    )


def _sort_key(sort: str) -> Expression:
    """Clé croissante du tri (les tris décroissants sont inversés)."""
    if sort == SORT_DISTANCE:
        key: Expression | F = F("distance_m")
    elif sort == SORT_RATING:
        # Note, puis nombre d'avis, les deux décroissants.
        average = Cast(F("shop__rating_average") * 100, BigIntegerField())
        count = Least(F("shop__rating_count"), Value(9_999_999_999))
        key = -(average * Value(10_000_000_000, BigIntegerField()) + count)
    elif sort == SORT_PRICE_ASC:
        key = F("price")
    elif sort == SORT_PRICE_DESC:
        key = -F("price")
    else:
        key = -_epoch_us("published_at", "created_at")
    return Coalesce(key, Value(MISSING_KEY), output_field=BigIntegerField())


def _boost_rank(zone: int | None, at: datetime) -> Expression:
    """0 pour une annonce boostée dans la zone cherchée à l'instant `at`, 1 sinon."""
    if zone is None:
        return Value(1, IntegerField())
    boosted = Q(boost_commune_id=zone, boosted_until__gt=at)
    return Case(When(boosted, then=Value(0)), default=Value(1), output_field=IntegerField())


def _filtered(criteria: Criteria) -> QuerySet:
    queryset = listing_services.public_listings()
    if criteria.kind:
        queryset = queryset.filter(kind=criteria.kind)
    if criteria.category_ids is not None:
        queryset = queryset.filter(category_id__in=criteria.category_ids)
    if criteria.trade:
        queryset = queryset.filter(shop__trades__code=criteria.trade)
    if criteria.commune_id is not None:
        queryset = queryset.filter(shop__quartier__commune_id=criteria.commune_id)
    if criteria.q:
        queryset = _match_text(queryset, criteria.q)
    return queryset


def _boost_zone(criteria: Criteria) -> int | None:
    """Commune cherchée ; à défaut, la plus proche de la position."""
    if criteria.commune_id is not None or criteria.position is None:
        return criteria.commune_id
    return ref_selectors.nearest_commune_id(*criteria.position)


def search(criteria: Criteria, *, at: datetime, after: Position | None, limit: int) -> list[Hit]:
    """Au plus `limit` résultats après `after`. `at` fige les boosts d'une page à l'autre."""
    distance: Expression = Value(None, BigIntegerField())
    if criteria.position is not None:
        distance = _distance(criteria.position)
    queryset = _filtered(criteria).annotate(distance_m=distance)
    if criteria.radius_m is not None:
        queryset = queryset.filter(distance_m__lte=criteria.radius_m)
    queryset = queryset.annotate(
        search_rank=_boost_rank(_boost_zone(criteria), at),
        search_key=_sort_key(criteria.sort),
    )
    if after is not None:
        queryset = queryset.filter(
            Q(search_rank__gt=after.rank)
            | Q(search_rank=after.rank, search_key__gt=after.key)
            | Q(search_rank=after.rank, search_key=after.key, pk__lt=after.listing_id)
        )
    rows = queryset.order_by("search_rank", "search_key", "-pk").values_list(
        "pk", "search_rank", "search_key", "distance_m"
    )
    return [
        Hit(Position(rank, key, pk), distance_m, rank == 0)
        for pk, rank, key, distance_m in rows[:limit]
    ]
