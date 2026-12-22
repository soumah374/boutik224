"""BE-011-b (reprise QA) : m-2 nettoyage restreint, m-3 course avec le nettoyage, m-5 doc."""

import logging
from pathlib import Path

import pytest
from django.conf import settings
from prometheus_client.multiprocess import MultiProcessCollector

from apps.core import prom_multiproc

PROMETHEUS_FILES = [
    "counter_12.db",
    "histogram_12.db",
    "summary_12.db",
    "gauge_all_12.db",
    "gauge_livesum_12.db",
    "gauge_liveall_12.db",
    "gauge_max_12.db",
]


# ------------------------------------------------ m-2 : ne supprimer que les fichiers prometheus


def test_prepare_directory_removes_only_prometheus_file_names(tmp_path):
    for name in PROMETHEUS_FILES:
        (tmp_path / name).write_bytes(b"x")
    foreign = ["data.db", "counter.db", "counter_x.db", "gauge_12.db", "notes.txt"]
    for name in foreign:
        (tmp_path / name).write_bytes(b"x")
    prom_multiproc.prepare_directory(str(tmp_path))
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(foreign)


def test_prepare_directory_ignores_a_folder_named_like_a_metric_file(tmp_path):
    (tmp_path / "counter_5.db").mkdir()
    (tmp_path / "counter_6.db").write_bytes(b"x")
    prom_multiproc.prepare_directory(str(tmp_path))  # ne lève pas IsADirectoryError
    assert [p.name for p in tmp_path.iterdir()] == ["counter_5.db"]


def test_prepare_directory_does_not_follow_a_symlinked_directory(tmp_path):
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "counter_1.db").write_bytes(b"precious")
    link = tmp_path / "link"
    link.symlink_to(victim)
    with pytest.raises(ValueError, match="PROMETHEUS_MULTIPROC_DIR"):
        prom_multiproc.prepare_directory(str(link))
    assert (victim / "counter_1.db").read_bytes() == b"precious"


def test_main_reports_a_symlinked_directory_without_traceback(monkeypatch, tmp_path, capsys):
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path / "link"))
    assert prom_multiproc.main() == 1
    assert "PROMETHEUS_MULTIPROC_DIR" in capsys.readouterr().err


# ------------------------------------- m-3 : un fichier disparaît entre le glob et la lecture


def _write_counter(directory: Path) -> None:
    (directory / "counter_1.db").write_bytes(b"x")


def test_collector_retries_when_a_file_vanishes_during_collection(tmp_path, monkeypatch):
    _write_counter(tmp_path)
    calls = []
    real_merge = MultiProcessCollector.merge

    def flaky(files, accumulate=True):
        calls.append(list(files))
        if len(calls) == 1:
            raise FileNotFoundError("counter_1.db")  # le worker a redémarré : dossier vidé
        return real_merge([], accumulate=accumulate)

    monkeypatch.setattr(MultiProcessCollector, "merge", staticmethod(flaky))
    assert list(prom_multiproc.MultiDirectoryCollector([str(tmp_path)]).collect()) == []
    assert len(calls) == 2  # une nouvelle liste de fichiers est établie au second essai


def test_collector_gives_up_quietly_when_files_keep_vanishing(tmp_path, monkeypatch, caplog):
    _write_counter(tmp_path)

    def always(files, accumulate=True):
        raise FileNotFoundError("counter_1.db")

    monkeypatch.setattr(MultiProcessCollector, "merge", staticmethod(always))
    with caplog.at_level(logging.WARNING, logger="apps.core.prom_multiproc"):
        assert list(prom_multiproc.MultiDirectoryCollector([str(tmp_path)]).collect()) == []
    assert "metrics_files_vanished" in caplog.text


def test_missing_directory_warning_names_the_directory(tmp_path, caplog):
    absent = tmp_path / "absent-worker"
    with caplog.at_level(logging.WARNING, logger="apps.core.prom_multiproc"):
        list(prom_multiproc.MultiDirectoryCollector([str(absent)]).collect())
    record = next(r for r in caplog.records if r.getMessage() == "metrics_directory_missing")
    assert record.directory == str(absent)  # chemin de service, pas une donnée personnelle


# --------------------------------------------------------- m-5 : .env.example décrit le défaut


def test_env_example_states_the_real_default_directory():
    text = (Path(settings.BASE_DIR) / ".env.example").read_text()
    assert "boutik-prometheus-multiproc" in text
