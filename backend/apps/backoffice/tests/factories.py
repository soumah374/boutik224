"""Factories du back-office (BE-063)."""

import factory
from factory.django import DjangoModelFactory

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.backoffice.models import ModerationAction


class ModerationActionFactory(DjangoModelFactory):
    """Trace seule : pour changer l'état d'un contenu, passer par `services.moderate`."""

    class Meta:
        model = ModerationAction

    moderator = factory.SubFactory(UserFactory, role=User.Role.MODERATOR, is_staff=True)
    target = ModerationAction.Target.SHOP
    target_id = factory.Sequence(lambda n: n + 1)
    action = ModerationAction.Action.KEEP
    note = "Rien à signaler."
