from typing import Any

from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from . import cache
from .models import Category, Commune, Quartier, Trade

_AFFECTED: dict[type[models.Model], tuple[str, ...]] = {
    Commune: (cache.COMMUNES,),
    Quartier: (cache.COMMUNES,),
    Category: (cache.CATEGORIES,),
    Trade: (cache.TRADES,),
}


@receiver([post_save, post_delete])
def invalidate_reference_cache(sender: type, **kwargs: Any) -> None:
    names = _AFFECTED.get(sender)
    if names:
        cache.invalidate(*names)
