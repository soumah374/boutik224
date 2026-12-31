"""Référentiels publics : géographie de Conakry, catégories de produits, métiers.

Les `code` sont des identifiants stables (slugs) que les autres modules et les clients peuvent
mémoriser ; les libellés (`name`) sont en français et peuvent être corrigés sans migration.
"""

from django.contrib.gis.db import models as gis_models
from django.core.exceptions import ValidationError
from django.db import models


class ReferenceModel(models.Model):
    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=100)
    position = models.PositiveSmallIntegerField(default=0, help_text="Ordre d'affichage.")
    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True
        ordering = ["position", "code"]

    def __str__(self) -> str:
        return self.name


class Commune(ReferenceModel):
    centroid = gis_models.PointField(geography=False, srid=4326, null=True, blank=True)


class Quartier(ReferenceModel):
    commune = models.ForeignKey(Commune, on_delete=models.PROTECT, related_name="quartiers")
    centroid = gis_models.PointField(geography=False, srid=4326, null=True, blank=True)

    class Meta(ReferenceModel.Meta):
        verbose_name_plural = "quartiers"
        indexes = [models.Index(fields=["commune", "position"], name="quartier_commune_pos_idx")]


class Category(ReferenceModel):
    """Catégorie de produits, arbre à deux niveaux (racine -> sous-catégorie)."""

    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )

    class Meta(ReferenceModel.Meta):
        verbose_name_plural = "categories"

    def clean(self) -> None:
        super().clean()
        if self.parent_id and self.parent is not None and self.parent.parent_id:
            raise ValidationError({"parent": "Les catégories sont limitées à deux niveaux."})


class Trade(ReferenceModel):
    """Métier (savoir-faire) d'un artisan ou commerçant."""

    # Noms de personnes de métier et appellations courantes, pour la recherche ; non publiés.
    # `db_default` : la version précédente, encore en service pendant un déploiement, insère sans.
    synonyms = models.TextField(
        blank=True, default="", db_default="", help_text="Séparés par des virgules."
    )


class AdminManagedCode(models.Model):
    """Élément créé, corrigé ou supprimé au back-office (BE-062) : `load_referentials` ne le
    réécrit ni ne le recrée. La désactivation seule ne l'inscrit pas."""

    kind = models.CharField(max_length=8)
    code = models.SlugField(max_length=60, db_index=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["kind", "code"], name="adminmanagedcode_unique")
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.code}"
