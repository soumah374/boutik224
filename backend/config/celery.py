import os

from celery import Celery

# Même choix que wsgi/asgi : sans réglage explicite, production (donc tous les contrôles de
# démarrage). Le développement le demande explicitement (compose.yaml, .env).
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

app = Celery("boutik224")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
