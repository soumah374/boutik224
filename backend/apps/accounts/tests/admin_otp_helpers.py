"""Aides de test de la génération de codes depuis le back-office (BE-014-b)."""

from django.contrib.auth.models import Permission

from .factories import UserFactory

REASON = "La personne a appelé, pas de SMS reçu"


def grant(user, *codenames):
    user.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="accounts", codename__in=codenames)
    )
    # Le cache des permissions vit sur l'instance : on la relit.
    return type(user).objects.get(pk=user.pk)


def make_staff(*codenames, **extra):
    user = UserFactory(is_staff=True, **extra)
    return grant(user, *codenames) if codenames else user


def make_issuer(**extra):
    return make_staff("generate_admin_otp", **extra)
