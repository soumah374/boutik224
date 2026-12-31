"""Logique métier de la fidélité : programme, cartes, effacement (F-60).

Les écritures du propriétaire verrouillent son compte (comme la suppression du compte), puis le
programme : une modification ne peut pas passer après l'effacement.
"""

from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.core.log_filters import mask_phone_numbers
from apps.core.public_text import clean_public_text
from apps.shops import services as shop_services

from . import cards, selectors
from .errors import (
    AccountUnavailableError,
    InvalidTermsError,
    NoActiveProgramError,
    NotShopOwnerError,
    ProgramExistsError,
    ProgramNotProfessionalError,
    ShopClosedError,
    ShopNotFoundError,
)
from .models import (
    MAX_POINT_GOAL,
    MAX_STAMP_GOAL,
    MIN_GOAL,
    REWARD_MAX_LENGTH,
    Card,
    Program,
    ProgramVersion,
)


def _clean_reward(reward: str) -> str:
    cleaned = mask_phone_numbers(clean_public_text(reward))[:REWARD_MAX_LENGTH].strip()
    if not cleaned:
        raise InvalidTermsError("reward", "Décrivez la récompense.")
    return cleaned


def _check_terms(kind: str, goal: int, points_per_visit: int, *, ratio_field: str) -> None:
    """`ratio_field` : champ désigné quand points par passage et objectif sont incompatibles."""
    max_goal = MAX_STAMP_GOAL if kind == Program.Kind.STAMPS else MAX_POINT_GOAL
    if not MIN_GOAL <= goal <= max_goal:
        raise InvalidTermsError("goal", f"L'objectif va de {MIN_GOAL} à {max_goal}.")
    if kind == Program.Kind.STAMPS and points_per_visit != 1:
        raise InvalidTermsError("points_per_visit", "Un passage donne un seul tampon.")
    if points_per_visit < 1:
        raise InvalidTermsError("points_per_visit", "Il faut au moins un point par passage.")
    if points_per_visit >= goal:
        raise InvalidTermsError(
            ratio_field, "Les points par passage restent inférieurs à l'objectif."
        )


def lock_managed_shop(actor: User, shop_id: int) -> shop_services.ShopRef:
    """Verrou du compte puis contrôle d'accès. Un tiers n'apprend rien d'une vitrine non
    publique."""
    live = User.objects.select_for_update().filter(pk=actor.pk, anonymized_at__isnull=True)
    if live.first() is None:
        raise AccountUnavailableError()
    return check_managed_shop(actor, shop_id)


def _require_professional(actor: User) -> None:
    """Rôle relu en base, compte verrouillé par `lock_managed_shop` (BE-068). Arrêter un programme
    et servir les cartes ouvertes restent permis."""
    if not User.objects.filter(pk=actor.pk, role=User.Role.PRO).exists():
        raise ProgramNotProfessionalError()


def check_managed_shop(actor: User, shop_id: int) -> shop_services.ShopRef:
    """Contrôle d'accès seul, pour une lecture."""
    shop = shop_services.shop_ref(shop_id)
    if shop is None:
        raise ShopNotFoundError()
    if shop.owner_id != actor.pk:
        if not shop.is_public:
            raise ShopNotFoundError()
        raise NotShopOwnerError()
    return shop


def _lock_active_program(shop_id: int) -> Program | None:
    return (
        Program.objects.select_for_update()
        .filter(shop_id=shop_id, status=Program.Status.ACTIVE)
        .first()
    )


@transaction.atomic
def create_program(
    actor: User,
    shop_id: int,
    *,
    kind: str,
    goal: int,
    reward: str,
    points_per_visit: int | None = None,
) -> ProgramVersion:
    shop = lock_managed_shop(actor, shop_id)
    _require_professional(actor)
    if shop.status == shop_services.STATE_CLOSED:
        raise ShopClosedError()
    if points_per_visit is None and kind == Program.Kind.STAMPS:
        points_per_visit = 1
    if points_per_visit is None:
        raise InvalidTermsError("points_per_visit", "Indiquez les points par passage.")
    _check_terms(kind, goal, points_per_visit, ratio_field="points_per_visit")
    reward = _clean_reward(reward)
    try:
        with transaction.atomic():
            program = Program.objects.create(shop_id=shop_id, kind=kind)
    except IntegrityError as exc:
        if "loyalty_one_active_program" not in str(exc):
            raise
        raise ProgramExistsError() from None
    return ProgramVersion.objects.create(
        program=program,
        number=1,
        goal=goal,
        reward=reward,
        points_per_visit=points_per_visit,
    )


@transaction.atomic
def update_program(
    actor: User,
    shop_id: int,
    *,
    goal: int | None = None,
    reward: str | None = None,
    points_per_visit: int | None = None,
) -> ProgramVersion:
    """Nouvelle version des conditions si elles changent ; les cartes existantes gardent la leur."""
    lock_managed_shop(actor, shop_id)
    _require_professional(actor)
    program = _lock_active_program(shop_id)
    if program is None:
        raise NoActiveProgramError()
    current = selectors.latest_version(program.pk)
    new_goal = current.goal if goal is None else goal
    new_reward = current.reward if reward is None else _clean_reward(reward)
    new_ppv = current.points_per_visit if points_per_visit is None else points_per_visit
    if (new_goal, new_reward, new_ppv) == (
        current.goal,
        current.reward,
        current.points_per_visit,
    ):
        current.program = program
        return current
    _check_terms(
        program.kind,
        new_goal,
        new_ppv,
        ratio_field="goal" if points_per_visit is None else "points_per_visit",
    )
    return ProgramVersion.objects.create(
        program=program,
        number=current.number + 1,
        goal=new_goal,
        reward=new_reward,
        points_per_visit=new_ppv,
    )


@transaction.atomic
def stop_program(actor: User, shop_id: int) -> None:
    """Plus aucune nouvelle carte ; les cartes existantes restent honorées."""
    lock_managed_shop(actor, shop_id)
    program = _lock_active_program(shop_id)
    if program is None:
        raise NoActiveProgramError()
    program.transition_to(Program.Status.STOPPED)


@transaction.atomic
def open_card(shop_id: int, *, client_id: int | None = None, phone_hash: str = "") -> Card | None:
    """La carte du client dans la vitrine, ouverte si besoin sous la dernière version du
    programme actif ; `None` sans carte ni programme actif.

    Service pour BE-041 : le client est désigné par son compte OU l'empreinte de son numéro.
    """
    if (client_id is None) == (not phone_hash):
        raise ValueError("Une seule identité : client_id ou phone_hash.")
    identity = {"phone_hash": phone_hash} if client_id is None else {"client_id": client_id}
    card = selectors.find_card(shop_id, **identity)
    if card is not None:
        return card
    # Le verrou du programme sérialise les ouvertures entre elles et avec l'arrêt.
    program = _lock_active_program(shop_id)
    card = selectors.find_card(shop_id, **identity)
    if card is not None or program is None:
        return card
    return Card.objects.create(
        shop_id=shop_id, version=selectors.latest_version(program.pk), **identity
    )


# --------------------------------------------------------------- suppression du compte
@transaction.atomic
def erase_owner_program(user_id: int) -> None:
    """Arrête le programme de la vitrine d'un compte supprimé et efface ses textes. Rejouable."""
    shop = shop_services.owner_shop(user_id)
    if shop is None:
        return
    program = _lock_active_program(shop.id)
    if program is not None:
        program.transition_to(Program.Status.STOPPED)
    ProgramVersion.objects.filter(program__shop_id=shop.id).exclude(reward="").update(reward="")


@transaction.atomic
def erase_client_cards(user_id: int, phone_hash: str) -> None:
    """Retire l'empreinte du numéro d'un compte supprimé : ses cartes ouvertes sans compte sont
    rattachées au compte anonymisé, ou fusionnées avec la sienne. Aucune récompense débloquée."""
    cards.adopt_phone_cards(user_id, phone_hash)
