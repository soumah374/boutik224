"""Factories des comptes (BE-002-a).

Passent par `User.objects.create_user` : le numéro est normalisé, chiffré et empreinté comme en
production. Numéros de test uniquement (+224 622 xxx xxx), distincts d'une instance à l'autre.
"""

import factory
from django.utils import timezone

from apps.accounts.models import User


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    phone = factory.Sequence(lambda n: f"+224622{n % 1_000_000:06d}")
    role = User.Role.CLIENT
    full_name = ""
    password = None

    class Params:
        verified = factory.Trait(phone_verified_at=factory.LazyFunction(timezone.now))

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        phone = kwargs.pop("phone")
        password = kwargs.pop("password", None)
        verified_at = kwargs.pop("phone_verified_at", None)
        user = model_class.objects.create_user(phone, password, **kwargs)
        if verified_at is not None:
            user.phone_verified_at = verified_at
            user.save(update_fields=["phone_verified_at"])
        return user


class ProUserFactory(UserFactory):
    role = User.Role.PRO


class AmbassadorFactory(UserFactory):
    role = User.Role.AMBASSADOR


class ModeratorFactory(UserFactory):
    role = User.Role.MODERATOR
