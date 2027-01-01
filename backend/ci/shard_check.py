"""Aucun test perdu (BE-078) : recoupe les manifestes des parties avec une collecte complète.

Usage (depuis backend/) : python -m ci.shard_check <dossier> [-- <arguments de pytest>]
Le total de référence vient d'une collecte pytest séparée, sans variable de partage : il ne
dépend pas de ce que les parties disent avoir vu.
"""

import json
import os
import re
import sqlite3
import subprocess  # noqa: S404  # nosec B404
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from coverage import CoverageData
from coverage.exceptions import CoverageException

from ci.shards import ENV_DIR, ENV_SHARD

SHOWN = 10


class CollectionError(Exception):
    pass


def parse_collection(output: str) -> list[str]:
    """Lit la sortie de `pytest --collect-only -q` et la recoupe avec son propre total."""
    nodeids = []
    for line in output.splitlines():
        if not line:
            break
        nodeids.append(line)
    total = re.search(r"^(\d+) tests? collected\b", output, re.MULTILINE)
    if not nodeids or total is None or int(total[1]) != len(nodeids):
        raise CollectionError(f"collecte de référence illisible ({len(nodeids)} ligne(s) lue(s))")
    return nodeids


def collect_reference(pytest_args: Sequence[str]) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k not in (ENV_SHARD, ENV_DIR)}
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
    result = subprocess.run(  # noqa: S603  # nosec B603
        [*command, *pytest_args], env=env, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        tail = "\n".join((result.stdout + result.stderr).splitlines()[-30:])
        raise CollectionError(f"la collecte de référence a échoué :\n{tail}")
    return parse_collection(result.stdout)


def load_manifests(directory: Path) -> tuple[list[dict[str, Any]], list[str]]:
    manifests, errors = [], []
    for path in sorted(directory.glob("manifest-*.json")):
        try:
            manifests.append(json.loads(path.read_text()))
        except ValueError:
            errors.append(f"{path.name} : illisible")
    return sorted(manifests, key=lambda m: m["shard"]), errors


def _sample(nodeids: set[str]) -> str:
    shown = sorted(nodeids)[:SHOWN]
    more = f" (et {len(nodeids) - SHOWN} autres)" if len(nodeids) > SHOWN else ""
    return ", ".join(shown) + more


def _readable(measure: Path) -> bool:
    """`coverage combine` écarte une mesure illisible avec un simple avertissement : la lire ici."""
    data = CoverageData(basename=str(measure))
    try:
        data.read()
        return bool(data.measured_files())
    except (CoverageException, sqlite3.Error):  # fichier abîmé : l'un ou l'autre
        return False


def _check_measures(directory: Path, total: int) -> list[str]:
    """Tout `coverage.*` du dossier est combiné : aucun ne doit venir d'un autre découpage."""
    expected = {f"coverage.{number}" for number in range(1, total + 1)}
    return [
        f"{path.name} : mesure d'une exécution précédente, supprimer {directory} et relancer"
        for path in sorted(directory.glob("coverage.[0-9]*"))
        if path.name not in expected
    ]


def _check_part(directory: Path, manifest: dict[str, Any], reference: set[str]) -> list[str]:
    number = manifest["shard"]
    name = f"partie {number}/{manifest['shards']}"
    errors = []
    if manifest["exitstatus"] != 0:
        errors.append(f"{name} : pytest a terminé en code {manifest['exitstatus']}")
    if set(manifest["collected"]) != reference:
        difference = set(manifest["collected"]) ^ reference
        errors.append(f"{name} : collecte différente de la référence : {_sample(difference)}")
    if not manifest["executed"]:
        errors.append(f"{name} : aucun test exécuté")
    elif not_run := set(manifest["selected"]) - set(manifest["executed"]):
        errors.append(f"{name} : tests retenus mais non exécutés : {_sample(not_run)}")
    measure = directory / f"coverage.{number}"
    if not measure.is_file() or measure.stat().st_size == 0:
        errors.append(f"{name} : mesure de couverture absente")
    elif not _readable(measure):
        errors.append(f"{name} : mesure de couverture illisible")
    return errors


def check(directory: Path, reference: Sequence[str]) -> list[str]:
    """Liste des anomalies ; vide si chaque test collecté a été exécuté exactement une fois."""
    manifests, errors = load_manifests(directory)
    if not manifests:
        return [*errors, f"aucun manifeste dans {directory}"]
    totals = {m["shards"] for m in manifests}
    if len(totals) != 1:
        errors.append(f"nombre de parties incohérent : {sorted(totals)}")
    total = max(totals)
    present = {m["shard"] for m in manifests}
    for number in range(1, total + 1):
        if number not in present:
            errors.append(f"partie {number}/{total} : manifeste absent")
    errors += _check_measures(directory, total)
    expected = set(reference)
    for manifest in manifests:
        errors += _check_part(directory, manifest, expected)
    runs = Counter(nodeid for m in manifests for nodeid in m["executed"])
    if twice := {nodeid for nodeid, count in runs.items() if count > 1}:
        errors.append(f"tests exécutés par plusieurs parties : {_sample(twice)}")
    if missing := expected - set(runs):
        errors.append(f"tests jamais exécutés : {_sample(missing)}")
    if unknown := set(runs) - expected:
        errors.append(f"tests exécutés mais non collectés : {_sample(unknown)}")
    if sum(runs.values()) != len(reference):
        errors.append(f"{sum(runs.values())} test(s) exécuté(s) pour {len(reference)} collecté(s)")
    return errors


def main(argv: Sequence[str], out: Any = None) -> int:
    arguments = list(argv)
    pytest_args: list[str] = []
    if "--" in arguments:
        split = arguments.index("--")
        arguments, pytest_args = arguments[:split], arguments[split + 1 :]
    if len(arguments) != 1:
        print("Usage : python -m ci.shard_check <dossier> [-- <args pytest>]", file=sys.stderr)
        return 2
    directory = Path(arguments[0])
    try:
        reference = collect_reference(pytest_args)
    except CollectionError as error:
        print(f"ERREUR : {error}", file=sys.stderr)
        return 1
    manifests, _ = load_manifests(directory)
    for m in manifests:
        print(
            f"partie {m['shard']}/{m['shards']} : {len(m['executed'])} test(s) exécuté(s), "
            f"{len(m['durations'])} fichier(s), {sum(m['durations'].values()):.0f} s de tests"
        )
    errors = check(directory, reference)
    for problem in errors:
        print(f"ERREUR : {problem}", file=sys.stderr)
    if errors:
        return 1
    executed = sum(len(m["executed"]) for m in manifests)
    print(f"OK : {executed} test(s) exécuté(s) pour {len(reference)} collecté(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
