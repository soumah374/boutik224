"""apps.shops.selectors : lectures."""

import re
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from django.contrib.postgres.search import (
    SearchQuery,
    TrigramSimilarity,
    TrigramStrictWordSimilarity,
)
from django.db import connection
from django.db.models import (
    BigIntegerField,
    BooleanField,
    Case,
    Count,
    Exists,
    Expression,
    ExpressionWrapper,
    F,
    Func,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    TextField,
    Value,
    When,
)
from django.db.models.functions import Cast, Replace, Round

from apps.core.db import after_position, epoch_us
from apps.core.search_text import NameSearch
from apps.referentials import selectors as ref_selectors

from .models import Shop, ShopPhoto, ShopRealization


def shops_with_relations() -> QuerySet[Shop]:
    """Vitrines avec leurs relations d'affichage (pas de N+1)."""
    rows = Shop.objects.select_related("quartier__commune", "owner").defer(*Shop.OWNER_DEFERRED)
    return rows.prefetch_related("trades", "photos")


def public_shops() -> QuerySet[Shop]:
    """La règle de `Shop.is_public`, exprimée en requête."""
    return Shop.objects.filter(status=Shop.Status.ACTIVE, owner__is_active=True)


def get_shop(shop_id: int) -> Shop | None:
    return shops_with_relations().filter(pk=shop_id).first()


def get_shop_of(owner_id: int) -> Shop | None:
    return shops_with_relations().filter(owner_id=owner_id).first()


def get_shop_row(shop_id: int) -> Shop | None:
    """La vitrine seule, sans relations (galerie)."""
    rows = Shop.objects.select_related("owner").defer(*Shop.OWNER_DEFERRED)
    return rows.filter(pk=shop_id).first()


def summary_shops(shop_ids: Sequence[int]) -> QuerySet[Shop]:
    return (
        Shop.objects.filter(pk__in=shop_ids)
        .select_related("quartier__commune")
        .prefetch_related("trades")
    )


def matching_shop_ids(query: SearchQuery) -> list[int]:
    """Vitrines publiques dont le nom ou un métier répond à la recherche (deux branches réunies :
    celle du nom garde son index)."""
    active = public_shops().values_list("pk", flat=True)
    by_name = active.filter(search_vector=query)
    by_trade = active.filter(trades__in=ref_selectors.matching_trade_ids(query))
    return list(by_name.union(by_trade))


# ------------------------------------------------------------------- recherche par nom (BE-076)
MAX_NAME_WORDS = 8
MAX_NAME_KEY_LENGTH = 100
MAX_NAME_KEY_WORDS = 16  # mots vides compris
# Tolérance aux fautes : à partir de quatre lettres (« Bah » n'est pas « Bar »). Le seuil est aussi
# celui de l'opérateur qui passe par l'index (défaut de `pg_trgm`).
FUZZY_MIN_LENGTH = 4
FUZZY_THRESHOLD = 0.5
# Mots vides d'une enseigne : ignorés s'il reste un autre mot.
_NAME_STOPWORDS = frozenset(("chez", "le", "la", "les", "l", "de", "du", "des", "d"))
_NAME_STOPWORDS |= frozenset(("et", "a", "au", "aux"))
# « Chez Fatou » répond au nom exact « Fatou » : l'article de tête ne compte pas pour le rang.
_LEADING_ARTICLE = r"^((chez|le|la|les|l) )+(?=.)"
_SCORE_SCALE = 1_000_000


def _big(expression: Expression) -> Expression:
    """Clé sur 64 bits : sans type déclaré, Django la croit sur 32 et supprime la condition de
    page suivante quand la valeur en sort."""
    return ExpressionWrapper(expression, output_field=BigIntegerField())


def name_key(text: str) -> str:
    """Le texte saisi, dans la forme des noms indexés."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT boutik_name_key(%s)", [text])
        key = cursor.fetchone()[0]
    # Un seul caractère peut en donner dix-huit une fois décomposé, et chaque mot coûte une
    # condition : la forme comparée et ses mots sont bornés.
    return " ".join(key[:MAX_NAME_KEY_LENGTH].split()[:MAX_NAME_KEY_WORDS])


def _name_matches(queryset: QuerySet[Shop], key: str) -> QuerySet[Shop]:
    """Chaque mot porteur de sens commence un mot du nom ou, à une faute près, lui ressemble ;
    ou le tout est écrit d'un seul tenant."""
    words = list(dict.fromkeys(key.split()))
    words = [w for w in words if w not in _NAME_STOPWORDS][:MAX_NAME_WORDS] or words[
        :MAX_NAME_WORDS
    ]
    queryset = queryset.alias(name_search=NameSearch("name_key"))
    all_words = Q()
    for index, word in enumerate(words):
        found = Q(name_search__contains=f" {word}")
        if len(word) >= FUZZY_MIN_LENGTH:
            likeness = f"likeness{index}"
            queryset = queryset.alias(
                **{likeness: TrigramStrictWordSimilarity(word, "name_search")}
            )
            found |= Q(
                name_search__trigram_strict_word_similar=word,
                **{f"{likeness}__gte": FUZZY_THRESHOLD},
            )
        all_words &= found
    return queryset.filter(all_words | Q(name_search__contains=f" {key.replace(' ', '')}"))


def _name_order(queryset: QuerySet[Shop], key: str) -> QuerySet[Shop]:
    """Rang : 0 nom exact, 1 début du nom, 2 tous les mots, 3 ressemblance. Puis le nom le plus
    proche de la saisie."""
    compact = key.replace(" ", "")
    core = re.sub(_LEADING_ARTICLE, "", key)
    queryset = queryset.alias(
        name_compact=Replace("name_key", Value(" "), Value(""), output_field=TextField()),
        name_core=Func(
            F("name_key"),
            Value(_LEADING_ARTICLE),
            Value(""),
            function="regexp_replace",
            output_field=TextField(),
        ),
    )
    exact = Q(name_key=key) | Q(name_compact=compact)
    starts = (
        Q(name_core__startswith=core)
        | Q(name_key__startswith=key)
        | Q(name_compact__startswith=compact)
    )
    words = Q()
    for word in key.split():
        if word not in _NAME_STOPWORDS:
            words &= Q(name_search__contains=f" {word}")
    words = (words if words else Q(name_search__contains=f" {key}")) | Q(
        name_search__contains=f" {compact}"
    )
    rank = Case(
        When(exact, then=Value(0)),
        When(starts, then=Value(1)),
        When(words, then=Value(2)),
        default=Value(3),
        output_field=IntegerField(),
    )
    score: Expression = Case(
        When(search_rank=3, then=TrigramStrictWordSimilarity(core, "name_search")),
        default=TrigramSimilarity("name_core", core),
    )
    scaled = Cast(Round(score * _SCORE_SCALE), BigIntegerField())
    return queryset.annotate(search_rank=rank).annotate(search_key=_big(-scaled))


def search_public_shops(
    *,
    key: str,
    trade: str | None,
    commune_id: int | None,
    quartier_id: int | None,
    after: tuple[int, int, int] | None,
    limit: int,
) -> list[tuple[int, int, int]]:
    """`(rang, clé, identifiant)` des vitrines publiques, au plus `limit` après `after`.
    `key` : résultat de `name_key`, vide sans nom (les dernières activées d'abord)."""
    queryset: Any = public_shops()  # annotations conditionnelles, que django-stubs ne suit pas
    if trade:
        queryset = queryset.filter(trades__code=trade)
    if commune_id is not None:
        queryset = queryset.filter(quartier__commune_id=commune_id)
    if quartier_id is not None:
        queryset = queryset.filter(quartier_id=quartier_id)
    if key:
        queryset = _name_order(_name_matches(queryset, key), key)
    else:
        queryset = queryset.annotate(
            search_rank=Value(0, IntegerField()), search_key=_big(-epoch_us("activated_at"))
        )
    if after is not None:
        queryset = queryset.filter(after_position(*after))
    rows = queryset.order_by("search_rank", "search_key", "-pk")
    return list(rows.values_list("search_rank", "search_key", "pk")[:limit])


def realizations_of(shop_id: int) -> QuerySet[ShopRealization]:
    return ShopRealization.objects.filter(shop_id=shop_id).order_by("position", "id")


def media_ids_in_use(media_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Médias d'une réalisation ou d'une photo de vitrine."""
    used = ShopRealization.objects.filter(media_id__in=media_ids)
    photos = ShopPhoto.objects.filter(media_id__in=media_ids)
    return set(
        used.values_list("media_id", flat=True).union(photos.values_list("media_id", flat=True))
    )


def shops_left_to_erase() -> QuerySet[Shop]:
    """Vitrines d'un compte anonymisé qui ne sont pas fermées ou gardent une donnée (BE-015-a)."""
    leftover = (
        ~Q(status=Shop.Status.CLOSED)
        | ~Q(name="")
        | ~Q(description="")
        | ~Q(phone="")
        | ~Q(whatsapp_phone="")
        | ~Q(opening_hours={})
        | Q(quartier__isnull=False)
        | Q(location__isnull=False)
        | Q(Exists(Shop.trades.through.objects.filter(shop_id=OuterRef("pk"))))
        | Q(Exists(ShopPhoto.objects.filter(shop_id=OuterRef("pk"))))
        | Q(Exists(ShopRealization.objects.filter(shop_id=OuterRef("pk"))))
    )
    return Shop.objects.filter(leftover, owner__anonymized_at__isnull=False)


@dataclass(frozen=True)
class ProActivity:
    active_pros: int
    retained: int  # actifs de la période précédente encore actifs sur celle-ci
    active_before: int  # actifs de la période précédente

    @property
    def retention(self) -> float | None:
        return round(self.retained / self.active_before, 4) if self.active_before else None


def pro_activity(
    activity: Sequence[Sequence[QuerySet[Any, int]]],
) -> tuple[int, list[ProActivity]]:
    """Vitrines actives aujourd'hui, et pros actifs par période. En une requête.

    `activity` : de la période affichée à la plus ancienne, les sous-requêtes d'identifiants des
    vitrines qui ont eu une activité ; une de plus que de périodes rendues, pour la rétention.
    Même règle pour toutes les périodes : l'activité prouve que la vitrine était ouverte alors,
    même fermée, suspendue ou désactivée depuis. Elle est en revanche perdue pour la rétention
    de la période affichée, qui ne retient que les vitrines encore publiques. L'équipe interne
    est à part.
    """
    public = Q(status=Shop.Status.ACTIVE, owner__is_active=True)
    flags = {"public": ExpressionWrapper(public, output_field=BooleanField())}
    for index, sources in enumerate(activity):
        found = Q(pk__in=sources[0])
        for source in sources[1:]:
            found |= Q(pk__in=source)
        flags[f"active{index}"] = ExpressionWrapper(found, output_field=BooleanField())
    # Un drapeau par vitrine, puis un compte des drapeaux. La tranche n'écarte aucune ligne : elle
    # empêche PostgreSQL de recopier chaque sous-requête dans chacun des comptes, qui la
    # reliraient à chaque fois (mesuré : 14 lectures au lieu de 6).
    counts = {"total_public": Count("pk", filter=Q(public=True))}
    for index in range(len(activity)):
        counts[f"total_active{index}"] = Count("pk", filter=Q(**{f"active{index}": True}))
    for index, (after, before) in enumerate(pairwise(range(len(activity)))):
        retained = Q(**{f"active{after}": True, f"active{before}": True})
        if index == 0:
            retained &= Q(public=True)
        counts[f"total_retained{index}"] = Count("pk", filter=retained)
    platform = Shop.objects.filter(owner__is_staff=False, owner__is_superuser=False)
    rows = platform.annotate(**flags).values(*flags)
    totals = rows[: sys.maxsize].aggregate(**counts)
    return totals["total_public"], [
        ProActivity(
            totals[f"total_active{i}"],
            totals[f"total_retained{i}"],
            totals[f"total_active{i + 1}"],
        )
        for i in range(len(activity) - 1)
    ]
