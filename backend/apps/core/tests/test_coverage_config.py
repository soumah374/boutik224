"""Le seuil de couverture est dans la configuration du projet (BE-002-a, M1)."""

import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[3] / "pyproject.toml"


def _coverage() -> dict:
    return tomllib.loads(PYPROJECT.read_text())["tool"]["coverage"]


def test_coverage_threshold_is_at_least_90_percent():
    assert _coverage()["report"]["fail_under"] >= 90


def test_branch_coverage_is_measured():
    assert _coverage()["run"]["branch"] is True
