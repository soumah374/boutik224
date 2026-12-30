"""Un consommateur dont le module n'est pas chargé au démarrage perd ses événements en silence."""

import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "module",
    sorted(
        f"apps.{path.parent.name}.events"
        for path in Path(__file__).parents[2].glob("*/events.py")
        if "@register_handler" in path.read_text() and path.parent.name != "core"
    ),
)
def test_every_consumer_is_loaded_at_startup(module):
    """Dans un processus neuf : ici, un autre test a pu charger le module."""
    code = f"import django, sys; django.setup(); sys.exit({module!r} not in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603
