"""Contrôle « aucun test perdu » après les parties (BE-078) : `ci.shard_check`."""

import json
import sqlite3

import pytest
from coverage import CoverageData

from ci import shard_check, shards

REFERENCE = ["a.py::test_1", "a.py::test_2", "b.py::test_1", "c.py::test_1"]
SPLIT = (["a.py::test_1", "a.py::test_2"], ["b.py::test_1", "c.py::test_1"])


def write_measure(path, files=("/repo/a.py",)):
    data = CoverageData(basename=str(path))
    data.add_lines({name: [1] for name in files})
    data.write()


def write_part(directory, number, selected, *, total=2, coverage=True, **overrides):
    manifest = {
        "shard": number,
        "shards": total,
        "collected": REFERENCE,
        "selected": selected,
        "executed": selected,
        "exitstatus": 0,
        "durations": {},
        **overrides,
    }
    (directory / f"manifest-{number}.json").write_text(json.dumps(manifest))
    if coverage:
        write_measure(directory / f"coverage.{number}")


def write_both(directory, **second):
    write_part(directory, 1, SPLIT[0])
    write_part(directory, 2, second.pop("selected", SPLIT[1]), **second)


def errors_of(directory, reference=REFERENCE):
    return "\n".join(shard_check.check(directory, reference))


def test_complete_parts_are_accepted(tmp_path):
    write_both(tmp_path)

    assert shard_check.check(tmp_path, REFERENCE) == []


def test_no_part_at_all(tmp_path):
    assert "aucun manifeste" in errors_of(tmp_path)


def test_a_missing_part(tmp_path):
    write_part(tmp_path, 1, SPLIT[0])

    assert "partie 2/2 : manifeste absent" in errors_of(tmp_path)


def test_a_part_that_ran_nothing(tmp_path):
    write_both(tmp_path, executed=[])

    assert "partie 2/2 : aucun test exécuté" in errors_of(tmp_path)


def test_a_test_selected_but_not_executed(tmp_path):
    write_both(tmp_path, executed=SPLIT[1][:1])

    errors = errors_of(tmp_path)

    assert "c.py::test_1" in errors
    assert "3 test(s) exécuté(s) pour 4 collecté(s)" in errors


def test_a_test_nobody_took(tmp_path):
    write_both(tmp_path)

    errors = errors_of(tmp_path, [*REFERENCE, "d.py::test_new"])

    assert "d.py::test_new" in errors
    assert "4 test(s) exécuté(s) pour 5 collecté(s)" in errors


def test_a_test_run_by_two_parts(tmp_path):
    write_both(tmp_path, selected=[*SPLIT[1], "a.py::test_1"])

    assert "plusieurs parties" in errors_of(tmp_path)


def test_a_part_that_collected_something_else(tmp_path):
    write_both(tmp_path, collected=REFERENCE[:3])

    assert "partie 2/2 : collecte différente" in errors_of(tmp_path)


def test_parts_that_disagree_on_their_number(tmp_path):
    write_both(tmp_path, total=3)

    assert "nombre de parties incohérent" in errors_of(tmp_path)


def test_a_failed_part(tmp_path):
    write_both(tmp_path, exitstatus=1)

    assert "partie 2/2 : pytest a terminé en code 1" in errors_of(tmp_path)


@pytest.mark.parametrize("content", [None, b""])
def test_a_missing_or_empty_coverage_measure(tmp_path, content):
    write_both(tmp_path, coverage=False)
    if content is not None:
        (tmp_path / "coverage.2").write_bytes(content)

    assert "partie 2/2 : mesure de couverture absente" in errors_of(tmp_path)


@pytest.mark.parametrize("damage", ["garbage", "truncated", "no file measured"])
def test_an_unreadable_or_hollow_coverage_measure(tmp_path, damage):
    write_both(tmp_path)
    measure = tmp_path / "coverage.2"
    content = measure.read_bytes()
    measure.unlink()
    if damage == "garbage":
        measure.write_bytes(b"garbage")
    elif damage == "truncated":
        measure.write_bytes(content[:200])
    else:
        write_measure(measure, files=())

    assert "partie 2/2 : mesure de couverture illisible" in errors_of(tmp_path)


def test_a_measure_sqlite_rejects_is_reported_like_the_others(tmp_path, monkeypatch):
    """Certaines mesures endommagées font lever sqlite3 et non coverage (n1, revue BE-078)."""
    write_both(tmp_path)

    def malformed(self):
        raise sqlite3.DatabaseError("database disk image is malformed")

    monkeypatch.setattr(CoverageData, "read", malformed)

    assert "partie 2/2 : mesure de couverture illisible" in errors_of(tmp_path)


def test_a_measure_left_over_from_another_split_is_refused(tmp_path):
    write_both(tmp_path)
    write_measure(tmp_path / "coverage.9")

    errors = errors_of(tmp_path)

    assert "coverage.9" in errors
    assert "supprimer" in errors


def test_an_unreadable_manifest(tmp_path):
    write_both(tmp_path)
    (tmp_path / "manifest-2.json").write_text("{tronqu")

    assert "manifest-2.json : illisible" in errors_of(tmp_path)


def test_collection_output_is_parsed():
    output = "a.py::test_1\nb.py::test_2[x y::z]\n\n2 tests collected in 0.10s\n"

    assert shard_check.parse_collection(output) == ["a.py::test_1", "b.py::test_2[x y::z]"]


@pytest.mark.parametrize(
    "output",
    ["", "\nno tests collected in 0.01s\n", "a.py::test_1\n\n2 tests collected in 0.10s\n"],
)
def test_a_doubtful_collection_is_refused(output):
    with pytest.raises(shard_check.CollectionError):
        shard_check.parse_collection(output)


def test_the_reference_is_collected_without_the_shard_variable(tmp_path, monkeypatch):
    (tmp_path / "test_x.py").write_text("def test_1():\n    pass\n\ndef test_2():\n    pass\n")
    monkeypatch.setenv(shards.ENV_SHARD, "1/4")
    monkeypatch.chdir(tmp_path)

    reference = shard_check.collect_reference(["-p", "no:django"])

    assert reference == ["test_x.py::test_1", "test_x.py::test_2"]


def test_a_broken_collection_is_an_error(tmp_path, monkeypatch):
    (tmp_path / "test_x.py").write_text("import module_inexistant_be078\n")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(shard_check.CollectionError):
        shard_check.collect_reference(["-p", "no:django"])


def test_main_succeeds_and_prints_one_line_per_part(tmp_path, monkeypatch, capsys):
    write_both(tmp_path)
    asked = []
    monkeypatch.setattr(
        shard_check, "collect_reference", lambda args: asked.append(args) or REFERENCE
    )

    assert shard_check.main([str(tmp_path), "--", "apps"]) == 0

    out = capsys.readouterr().out
    assert "partie 1/2" in out and "partie 2/2" in out
    assert "4 test(s) exécuté(s) pour 4 collecté(s)" in out
    assert asked == [["apps"]]


def test_main_fails_on_an_error(tmp_path, monkeypatch, capsys):
    write_part(tmp_path, 1, SPLIT[0])
    monkeypatch.setattr(shard_check, "collect_reference", lambda args: REFERENCE)

    assert shard_check.main([str(tmp_path)]) == 1

    assert "partie 2/2 : manifeste absent" in capsys.readouterr().err


def test_main_fails_when_the_collection_fails(tmp_path, monkeypatch, capsys):
    def broken(args):
        raise shard_check.CollectionError("collecte impossible")

    monkeypatch.setattr(shard_check, "collect_reference", broken)

    assert shard_check.main([str(tmp_path)]) == 1

    assert "collecte impossible" in capsys.readouterr().err
