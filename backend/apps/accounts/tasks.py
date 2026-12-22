"""Tâches Celery des comptes."""

from celery import shared_task

from . import services


@shared_task(name="apps.accounts.tasks.purge_admin_otp_traces")
def purge_admin_otp_traces() -> int:
    """Purge quotidienne (beat) des traces de génération de code trop anciennes."""
    return services.purge_admin_otp_traces()
