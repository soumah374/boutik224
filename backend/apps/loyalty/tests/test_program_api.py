"""Programme de fidélité : création, lecture, modification, arrêt (BE-040, F-60)."""

import pytest

from apps.shops import services as shop_services

from .helpers import (
    POINTS,
    STAMPS,
    assert_error,
    client_for,
    create,
    make_client,
    make_hidden_shop,
    make_program,
    make_shop,
    models,
    url,
)

pytestmark = pytest.mark.django_db

STAMPS_VIEW = {**STAMPS, "points_per_visit": 1}


def test_owner_creates_a_stamp_program_visible_on_the_shop():
    shop = make_shop()

    response = create(shop)

    assert response.status_code == 201, response.content
    assert response.json() == STAMPS_VIEW
    assert client_for().get(url(shop.pk)).json() == STAMPS_VIEW


def test_owner_creates_a_points_program():
    response = create(make_shop(), POINTS)

    assert response.status_code == 201, response.content
    assert response.json() == POINTS


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({**STAMPS, "goal": 1}, "goal"),
        ({**STAMPS, "goal": 51}, "goal"),
        ({**STAMPS, "points_per_visit": 2}, "points_per_visit"),
        ({**POINTS, "goal": 100_001}, "goal"),
        ({**POINTS, "points_per_visit": None}, "points_per_visit"),
        ({**POINTS, "points_per_visit": 0}, "points_per_visit"),
        ({**POINTS, "points_per_visit": 500}, "points_per_visit"),
        ({**STAMPS, "kind": "cashback"}, "kind"),
        ({**STAMPS, "reward": "\u200b \u2800"}, "reward"),
        ({**STAMPS, "reward": "a" * 201}, "reward"),
        ({"kind": "stamps", "goal": 10}, "reward"),
    ],
)
def test_invalid_terms_are_refused(payload, field):
    response = create(make_shop(), payload)

    assert_error(response, 400, "validation_error")
    assert field in response.json()["details"]
    assert models().Program.objects.count() == 0


@pytest.mark.parametrize("goal", [2, 50])
def test_stamp_goal_bounds_are_accepted(goal):
    assert create(make_shop(), {**STAMPS, "goal": goal}).status_code == 201


def test_reward_follows_the_rules_of_published_texts():
    reward = "  Une coupe\u200b offerte\n appelez le 622 12 34 56 "

    response = create(make_shop(), {**STAMPS, "reward": reward})

    published = response.json()["reward"]
    assert published.startswith("Une coupe offerte appelez le")
    assert "622 12 34 56" not in published


def test_second_active_program_is_refused():
    shop = make_shop()
    create(shop)

    response = create(shop, POINTS)

    assert_error(response, 409, "loyalty_program_exists")
    assert client_for().get(url(shop.pk)).json()["kind"] == "stamps"


def test_owner_stops_then_creates_a_new_program():
    shop = make_shop()
    create(shop)
    owner = client_for(shop.owner)

    assert owner.delete(url(shop.pk)).status_code == 204
    assert_error(client_for().get(url(shop.pk)), 404, "no_loyalty_program")
    assert_error(owner.delete(url(shop.pk)), 404, "no_loyalty_program")
    assert create(shop, POINTS).status_code == 201
    assert models().Program.objects.filter(shop=shop).count() == 2


def test_change_creates_a_new_version_and_keeps_the_old_one():
    shop = make_shop()
    create(shop)

    response = client_for(shop.owner).patch(url(shop.pk), {"goal": 8}, format="json")

    assert response.status_code == 200, response.content
    assert response.json() == {**STAMPS_VIEW, "goal": 8}
    versions = models().ProgramVersion.objects.order_by("number")
    assert [(v.number, v.goal, v.reward) for v in versions] == [
        (1, 10, STAMPS["reward"]),
        (2, 8, STAMPS["reward"]),
    ]


@pytest.mark.parametrize("payload", [{}, {"goal": 10}, {"reward": STAMPS["reward"]}])
def test_change_without_difference_creates_no_version(payload):
    shop = make_shop()
    create(shop)

    response = client_for(shop.owner).patch(url(shop.pk), payload, format="json")

    assert response.status_code == 200
    assert models().ProgramVersion.objects.count() == 1


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"kind": "stamps"}, "kind"),
        ({"goal": 40}, "goal"),
        ({"points_per_visit": 500}, "points_per_visit"),
        ({"reward": "  "}, "reward"),
    ],
)
def test_invalid_change_is_refused(payload, field):
    shop = make_shop()
    create(shop, POINTS)

    response = client_for(shop.owner).patch(url(shop.pk), payload, format="json")

    assert_error(response, 400, "validation_error")
    assert field in response.json()["details"]
    assert models().ProgramVersion.objects.count() == 1


def test_change_without_program_is_not_found():
    shop = make_shop()

    response = client_for(shop.owner).patch(url(shop.pk), {"goal": 8}, format="json")

    assert_error(response, 404, "no_loyalty_program")


def test_versions_are_immutable():
    version = make_program(make_shop())
    version.goal = 3

    with pytest.raises(ValueError, match="immuable"):
        version.save()


# ------------------------------------------------------------------ visibilité publique
def test_program_of_a_hidden_shop_is_only_visible_to_its_owner():
    shop = make_hidden_shop()
    assert create(shop).status_code == 201

    for visitor in (None, make_client(), make_shop().owner):
        assert_error(client_for(visitor).get(url(shop.pk)), 404, "not_found")
    assert client_for(shop.owner).get(url(shop.pk)).status_code == 200


def test_suspended_shop_hides_its_program():
    shop = make_shop()
    create(shop)
    shop_services.suspend_shop(shop.pk)

    assert_error(client_for().get(url(shop.pk)), 404, "not_found")


def test_unknown_shop_is_not_found():
    client = client_for(make_client())

    assert_error(client.get(url(999_999)), 404, "not_found")
    assert_error(client.post(url(999_999), STAMPS, format="json"), 404, "not_found")
    assert_error(client.patch(url(999_999), {"goal": 3}, format="json"), 404, "not_found")
    assert_error(client.delete(url(999_999)), 404, "not_found")


def test_closed_shop_cannot_create_a_program():
    shop = make_shop()
    shop.transition_to(shop.Status.CLOSED)

    assert_error(create(shop), 409, "shop_closed")


# ------------------------------------------------------------------ accès croisé
def test_anonymous_cannot_write():
    shop = make_shop()
    create(shop)
    client = client_for()

    assert client.post(url(shop.pk), STAMPS, format="json").status_code == 401
    assert client.patch(url(shop.pk), {"goal": 3}, format="json").status_code == 401
    assert client.delete(url(shop.pk)).status_code == 401


def test_another_owner_cannot_touch_the_program():
    shop, other = make_shop(), make_shop()
    create(shop)
    intruder = client_for(other.owner)

    assert intruder.get(url(shop.pk)).json() == STAMPS_VIEW  # vitrine publique
    assert_error(intruder.post(url(shop.pk), POINTS, format="json"), 403, "not_owner")
    assert_error(intruder.patch(url(shop.pk), {"goal": 3}, format="json"), 403, "not_owner")
    assert_error(intruder.delete(url(shop.pk)), 403, "not_owner")
    assert client_for().get(url(shop.pk)).json() == STAMPS_VIEW
    assert_error(client_for().get(url(other.pk)), 404, "no_loyalty_program")


def test_another_owner_learns_nothing_of_a_hidden_shop():
    shop, intruder = make_hidden_shop(), client_for(make_shop().owner)
    create(shop)

    assert_error(intruder.get(url(shop.pk)), 404, "not_found")
    assert_error(intruder.post(url(shop.pk), STAMPS, format="json"), 404, "not_found")
    assert_error(intruder.patch(url(shop.pk), {"goal": 3}, format="json"), 404, "not_found")
    assert_error(intruder.delete(url(shop.pk)), 404, "not_found")
    assert client_for(shop.owner).get(url(shop.pk)).json() == STAMPS_VIEW


def test_program_transitions():
    program = make_program(make_shop()).program
    errors = models().InvalidProgramTransitionError

    with pytest.raises(errors):
        program.transition_to("active")
    program.transition_to("stopped")
    assert program.stopped_at is not None
    for target in ("active", "stopped"):
        with pytest.raises(errors):
            program.transition_to(target)
