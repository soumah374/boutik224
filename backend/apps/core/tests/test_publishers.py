from unittest import mock

from apps.core.publishers import DISPATCH_TASK, CeleryEventPublisher, get_publisher


def test_celery_publisher_sends_dispatch_task_to_events_queue(settings):
    settings.OUTBOX_EVENTS_QUEUE = "events"
    with mock.patch("config.celery.app.send_task") as send_task:
        CeleryEventPublisher().publish("11111111-1111-1111-1111-111111111111", "a.b", {"x": 1})
    send_task.assert_called_once_with(
        DISPATCH_TASK,
        args=["11111111-1111-1111-1111-111111111111", "a.b", {"x": 1}],
        queue="events",
        task_id="11111111-1111-1111-1111-111111111111",
    )


def test_default_publisher_is_celery(settings):
    settings.OUTBOX_PUBLISHER = "apps.core.publishers.CeleryEventPublisher"
    assert isinstance(get_publisher(), CeleryEventPublisher)
