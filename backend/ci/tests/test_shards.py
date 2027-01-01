"""Partage de la suite en parties (BE-078) : greffon `ci.shards`."""

import json
from pathlib import Path

import pytest

from ci import shards

PLUGIN = ("-p", "ci.shards", "-p", "no:django", "-p", "no:cacheprovider")
FILES = ("test_a", "test_b", "test_c", "test_d", "test_e")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    # La suite peut elle-même tourner en parties, sur GitHub : rien ne doit fuiter ici.
    for name in (shards.ENV_SHARD, shards.ENV_DIR, "GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(name, raising=False)


def write_tests(pytester, names=FILES, tests_per_file=2):
    for name in names:
        body = "".join(f"def test_{i}():\n    pass\n\n" for i in range(tests_per_file))
        pytester.makepyfile(**{name: body})


def run_part(pytester, monkeypatch, tmp_path, spec, *args):
    monkeypatch.setenv(shards.ENV_SHARD, spec)
    monkeypatch.setenv(shards.ENV_DIR, str(tmp_path))
    result = pytester.runpytest_inprocess(*PLUGIN, *args)
    number = spec.split("/")[0]
    path = tmp_path / f"manifest-{number}.json"
    return result, json.loads(path.read_text()) if path.exists() else None


def test_without_variable_everything_runs_and_nothing_is_written(pytester, tmp_path, monkeypatch):
    write_tests(pytester)
    monkeypatch.setenv(shards.ENV_DIR, str(tmp_path))

    result = pytester.runpytest_inprocess(*PLUGIN)

    result.assert_outcomes(passed=10)
    assert list(tmp_path.glob("manifest-*")) == []


def test_parts_cover_everything_once_without_splitting_a_file(pytester, tmp_path, monkeypatch):
    write_tests(pytester)

    manifests = [run_part(pytester, monkeypatch, tmp_path, f"{k}/3")[1] for k in (1, 2, 3)]

    collected = manifests[0]["collected"]
    assert len(collected) == 10
    assert all(m["collected"] == collected for m in manifests)
    selected = [nodeid for m in manifests for nodeid in m["selected"]]
    assert sorted(selected) == sorted(collected)
    files = [{n.split("::")[0] for n in m["selected"]} for m in manifests]
    assert sum(len(f) for f in files) == len(FILES)
    assert all(m["executed"] == m["selected"] for m in manifests)
    assert [(m["shard"], m["shards"], m["exitstatus"]) for m in manifests] == [
        (1, 3, 0),
        (2, 3, 0),
        (3, 3, 0),
    ]
    assert set(manifests[0]["durations"]) == files[0]


def test_a_new_file_is_picked_up_without_changing_anything(pytester, tmp_path, monkeypatch):
    write_tests(pytester)
    pytester.makepyfile(test_brand_new="def test_new():\n    pass\n")

    selected = [
        nodeid
        for k in (1, 2)
        for nodeid in run_part(pytester, monkeypatch, tmp_path, f"{k}/2")[1]["selected"]
    ]

    assert "test_brand_new.py::test_new" in selected
    assert len(selected) == 11


def test_an_interrupted_part_does_not_claim_the_tests_it_did_not_run(
    pytester, tmp_path, monkeypatch
):
    pytester.makepyfile(test_x="def test_ko():\n    assert False\n\ndef test_after():\n    pass\n")

    result, manifest = run_part(pytester, monkeypatch, tmp_path, "1/1", "-x")

    assert result.ret == 1
    assert manifest["executed"] == ["test_x.py::test_ko"]
    assert len(manifest["selected"]) == 2
    assert manifest["exitstatus"] == 1


def test_a_part_with_nothing_to_run_fails(pytester, tmp_path, monkeypatch):
    write_tests(pytester, names=("test_only",))

    first, _ = run_part(pytester, monkeypatch, tmp_path, "1/2")
    second, manifest = run_part(pytester, monkeypatch, tmp_path, "2/2")

    assert first.ret == 0
    assert second.ret == pytest.ExitCode.NO_TESTS_COLLECTED
    assert manifest["executed"] == []


@pytest.mark.parametrize("spec", ["0/4", "5/4", "1/0", "1", "a/b", "1/4/2", "-1/4"])
def test_an_invalid_shard_is_refused(pytester, tmp_path, monkeypatch, spec):
    write_tests(pytester, names=("test_only",))
    monkeypatch.setenv(shards.ENV_SHARD, spec)
    monkeypatch.setenv(shards.ENV_DIR, str(tmp_path))

    result = pytester.runpytest_inprocess(*PLUGIN)

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines([f"*{shards.ENV_SHARD}*"])


def test_assignment_is_balanced_and_independent_of_the_input_order():
    weights = {"a.py": 8, "b.py": 7, "c.py": 6, "d.py": 5, "e.py": 4, "f.py": 2}

    first = shards.assign_files(weights, 2)
    second = shards.assign_files(dict(reversed(list(weights.items()))), 2)

    assert first == second
    loads = [sum(w for f, w in weights.items() if first[f] == k) for k in (1, 2)]
    assert sorted(loads) == [15, 17]


def test_database_tests_weigh_more_and_committing_ones_most(pytester):
    items = pytester.getitems(
        """
        import pytest

        def test_pure():
            pass

        @pytest.mark.django_db
        def test_rolled_back():
            pass

        def test_rolled_back_by_fixture(db):
            pass

        @pytest.mark.django_db(transaction=True)
        def test_committed():
            pass

        def test_committed_by_fixture(transactional_db):
            pass
        """
    )

    pure, *weights = [shards.item_weight(item) for item in items]

    assert pure == 1
    assert weights == [shards.DB_WEIGHT] * 2 + [shards.TRANSACTIONAL_WEIGHT] * 2
    assert 1 < shards.DB_WEIGHT < shards.TRANSACTIONAL_WEIGHT


def test_on_github_a_failure_names_the_part_and_the_test(pytester, tmp_path, monkeypatch):
    backend = tmp_path / "out"
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    pytester.makepyfile(
        test_x="""
        import pytest

        @pytest.mark.parametrize("v", ["50%"])
        def test_ko(v):
            assert False, "boum"
        """
    )

    result, _ = run_part(pytester, monkeypatch, backend, "1/1")

    result.stdout.fnmatch_lines(
        ["::error file=backend/test_x.py,title=Partie 1/1::test_x.py::test_ko?50%25?"]
    )
    assert "Partie 1/1" in summary.read_text()
    assert "test_x.py::test_ko[50%]" in summary.read_text()


def test_on_github_a_collection_error_is_reported_too(pytester, tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    pytester.makepyfile(test_broken="import module_inexistant_be078\n")

    result, _ = run_part(pytester, monkeypatch, tmp_path, "1/1")

    result.stdout.fnmatch_lines(["::error file=backend/test_broken.py,title=Partie 1/1::*"])


def test_outside_github_no_annotation(pytester, tmp_path, monkeypatch):
    pytester.makepyfile(test_x="def test_ko():\n    assert False\n")

    result, _ = run_part(pytester, monkeypatch, tmp_path, "1/1")

    result.stdout.no_fnmatch_line("::error*")


def test_the_root_conftest_loads_the_plugin():
    conftest = (Path(__file__).resolve().parents[2] / "conftest.py").read_text()

    assert "ci.shards" in conftest
