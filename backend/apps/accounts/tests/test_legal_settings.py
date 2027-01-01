"""BE-075 : versions publiées des textes, cohérence refusée au démarrage."""

import os
import subprocess  # noqa: S404
import sys
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings.prod_checks import legal_version_key, validate_legal_versions

BACKEND = Path(__file__).resolve().parents[3]
NAMES = (
    "LEGAL_TERMS_VERSION",
    "LEGAL_TERMS_REQUIRED_VERSION",
    "LEGAL_PRIVACY_VERSION",
    "LEGAL_PRIVACY_REQUIRED_VERSION",
    "LEGAL_PUBLIC_PROFILE_VERSION",
)


def versions(**overrides: str) -> dict[str, str]:
    return {name: overrides.get(name, "") for name in NAMES}


BOTH = {
    "LEGAL_TERMS_VERSION": "2027-03-01",
    "LEGAL_TERMS_REQUIRED_VERSION": "2027-01-15",
    "LEGAL_PRIVACY_VERSION": "2027-01-15",
    "LEGAL_PRIVACY_REQUIRED_VERSION": "2027-01-15",
}


@pytest.mark.parametrize(
    "published",
    [{}, BOTH, {"LEGAL_PUBLIC_PROFILE_VERSION": "2027-01-15"}],
    ids=["rien", "les deux documents", "accord de la vitrine seul"],
)
def test_coherent_versions_are_accepted(published):
    validate_legal_versions(versions(**published))


@pytest.mark.parametrize("missing", list(BOTH))
def test_the_two_documents_are_published_together_or_not_at_all(missing):
    with pytest.raises(ImproperlyConfigured, match=missing):
        validate_legal_versions(versions(**{**BOTH, missing: ""}))


@pytest.mark.parametrize(
    "value",
    ["v1", "1", "2027-3-1", "2027-02-30", "2027-03-01.0", "2027-03-01.100", " 2027-03-01"],
)
@pytest.mark.parametrize("name", NAMES)
def test_a_malformed_version_is_refused(name, value):
    with pytest.raises(ImproperlyConfigured, match=name):
        validate_legal_versions(versions(**{**BOTH, name: value}))


@pytest.mark.parametrize("document", ["TERMS", "PRIVACY"])
def test_a_required_version_after_the_current_one_is_refused(document):
    published = {**BOTH, f"LEGAL_{document}_REQUIRED_VERSION": "2027-04-01"}

    with pytest.raises(ImproperlyConfigured, match=f"LEGAL_{document}_REQUIRED_VERSION"):
        validate_legal_versions(versions(**published))


def test_versions_are_ordered_by_date_then_by_correction_number():
    ordered = ["2027-01-15", "2027-01-15.1", "2027-01-15.9", "2027-01-15.10", "2027-02-01"]

    assert sorted(ordered[2:] + ordered[:2], key=legal_version_key) == ordered


def load_settings(**env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", "import config.settings.base"],
        cwd=BACKEND,
        env={**os.environ, **versions(), **env},
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_application_starts_with_nothing_published_and_with_coherent_versions():
    assert load_settings().returncode == 0
    assert load_settings(**BOTH).returncode == 0


def test_the_application_refuses_to_start_on_incoherent_versions():
    result = load_settings(**{**BOTH, "LEGAL_TERMS_REQUIRED_VERSION": "2027-04-01"})

    assert result.returncode != 0
    assert "LEGAL_TERMS_REQUIRED_VERSION" in result.stderr


def test_every_legal_setting_is_in_the_example_file():
    example = (BACKEND / ".env.example").read_text()

    for name in (*NAMES, "LEGAL_ACCEPTANCE_LIMIT", "LEGAL_ACCEPTANCE_WINDOW_SECONDS"):
        assert name in example


def test_the_local_stack_passes_every_legal_setting_to_the_containers():
    compose = (BACKEND / "compose.yaml").read_text()

    for name in NAMES:
        assert f"{name}: ${{{name}:-}}" in compose
    # Un entier vide arrêterait le démarrage : les quotas ont leur défaut.
    assert "LEGAL_ACCEPTANCE_LIMIT: ${LEGAL_ACCEPTANCE_LIMIT:-20}" in compose
    assert (
        "LEGAL_ACCEPTANCE_WINDOW_SECONDS: ${LEGAL_ACCEPTANCE_WINDOW_SECONDS:-3600}" in compose
    )
