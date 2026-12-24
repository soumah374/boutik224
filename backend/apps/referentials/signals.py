from typing import Any

from django.db import models
from django.db.models.signals import post_delete, post_save

from . import cache
from .models import Category, Commune, Quartier, Trade

_AFFECTED: dict[type[models.Model], tuple[str, ...]] = {
    Commune: (cache.COMMUNES,),
    Quartier: (cache.COMMUNES,),
    Category: (cache.CATEGORIES,),
    Trade: (cache.TRADES,),
}


def invalidate_reference_cache(sender: type, **kwargs: Any) -> None:
    names = _AFFECTED.get(sender)
    if names:
        cache.invalidate(*names)


# Branché sur les seuls référentiels : un récepteur sans émetteur obligerait Django à relire puis
# supprimer par paquets les lignes de TOUS les modèles au lieu d'un seul DELETE.
for _model in _AFFECTED:
    post_save.connect(invalidate_reference_cache, sender=_model)
    post_delete.connect(invalidate_reference_cache, sender=_model)
