"""Greffon pytest : ne lancer qu'une partie de la suite (BE-078).

Sans la variable `BOUTIK_TEST_SHARD`, ce greffon ne fait rien : toute la suite tourne.
Avec `BOUTIK_TEST_SHARD=k/n`, pytest collecte tout comme d'habitude, puis ne garde que la
partie k. Le partage porte donc sur ce que pytest collecte réellement, par fichier entier,
sans aucune liste à tenir à jour. Dans `BOUTIK_TEST_SHARD_DIR`, la partie écrit un manifeste
(collectés, retenus, exécutés) que `ci.shard_check` recoupe ensuite.
"""

import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pytest

ENV_SHARD = "BOUTIK_TEST_SHARD"
ENV_DIR = "BOUTIK_TEST_SHARD_DIR"

# Poids relatifs d'un test, pour équilibrer les parties (1 = sans base). Ordres de grandeur
# mesurés sur la suite (BE-078) : un test avec base coûte bien plus qu'un test pur, et un test
# qui écrit réellement (transaction=True, tables vidées après lui) bien plus encore.
DB_WEIGHT = 10
TRANSACTIONAL_WEIGHT = 30


def parse_shard(spec: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)/(\d+)", spec)
    if match:
        number, total = int(match[1]), int(match[2])
        if 1 <= number <= total:
            return number, total
    raise pytest.UsageError(f"{ENV_SHARD} attend « k/n » avec 1 <= k <= n, reçu : {spec!r}")


def assign_files(weights: dict[str, int], total: int) -> dict[str, int]:
    """Les plus lourds d'abord, chacun dans la partie la moins chargée. Déterministe."""
    loads = [0] * total
    assignment = {}
    for path in sorted(weights, key=lambda path: (-weights[path], path)):
        lightest = loads.index(min(loads))
        loads[lightest] += weights[path]
        assignment[path] = lightest + 1
    return assignment


def item_weight(item: pytest.Item) -> int:
    marker = item.get_closest_marker("django_db")
    transactional = marker is not None and (
        bool(marker.kwargs.get("transaction")) or (bool(marker.args) and bool(marker.args[0]))
    )
    fixtures = getattr(item, "fixturenames", ())
    if transactional or "transactional_db" in fixtures or "live_server" in fixtures:
        return TRANSACTIONAL_WEIGHT
    return DB_WEIGHT if marker is not None or "db" in fixtures else 1


def _file_of(nodeid: str) -> str:
    return nodeid.split("::", 1)[0]


def _escape(value: str, *, in_property: bool = False) -> str:
    """Échappement des commandes de workflow GitHub."""
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return value.replace(":", "%3A").replace(",", "%2C") if in_property else value


class ShardPlugin:
    def __init__(self, number: int, total: int, directory: Path | None) -> None:
        self.number = number
        self.total = total
        self.directory = directory
        self.collected: list[str] = []
        self.selected: list[str] = []
        self.executed: list[str] = []
        self.durations: dict[str, float] = defaultdict(float)

    @property
    def name(self) -> str:
        return f"Partie {self.number}/{self.total}"

    # trylast : après les désélections de pytest (-k, -m).
    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(
        self, config: pytest.Config, items: list[pytest.Item]
    ) -> None:
        weights: Counter[str] = Counter()
        for item in items:
            weights[_file_of(item.nodeid)] += item_weight(item)
        assignment = assign_files(weights, self.total)
        kept: list[pytest.Item] = []
        dropped: list[pytest.Item] = []
        for item in items:
            mine = assignment[_file_of(item.nodeid)] == self.number
            (kept if mine else dropped).append(item)
        self.collected = [item.nodeid for item in items]
        self.selected = [item.nodeid for item in kept]
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept

    def pytest_runtest_logfinish(self, nodeid: str) -> None:
        self.executed.append(nodeid)

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self.durations[_file_of(report.nodeid)] += report.duration

    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        if self.directory is None:
            return
        manifest = {
            "shard": self.number,
            "shards": self.total,
            "collected": self.collected,
            "selected": self.selected,
            "executed": self.executed,
            "exitstatus": int(exitstatus),
            "durations": {path: round(value, 3) for path, value in self.durations.items()},
        }
        self.directory.mkdir(parents=True, exist_ok=True)
        (self.directory / f"manifest-{self.number}.json").write_text(json.dumps(manifest))

    def pytest_terminal_summary(self, terminalreporter: Any) -> None:
        terminalreporter.write_line(
            f"{self.name} : {len(self.selected)} test(s) retenu(s) sur {len(self.collected)}"
        )
        if os.environ.get("GITHUB_ACTIONS") != "true":
            return
        reports = [
            report
            for category in ("failed", "error")
            for report in terminalreporter.stats.get(category, [])
        ]
        for report in reports:
            path = _escape(f"backend/{_file_of(report.nodeid)}", in_property=True)
            title = _escape(self.name, in_property=True)
            terminalreporter.write_line(
                f"::error file={path},title={title}::{_escape(report.nodeid)}"
            )
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary and reports:
            lines = "".join(f"{report.nodeid}\n" for report in reports)
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write(f"### {self.name} : tests en échec\n\n```text\n{lines}```\n")


def pytest_configure(config: pytest.Config) -> None:
    spec = os.environ.get(ENV_SHARD)
    if not spec:
        return
    number, total = parse_shard(spec)
    directory = os.environ.get(ENV_DIR)
    plugin = ShardPlugin(number, total, Path(directory) if directory else None)
    config.pluginmanager.register(plugin, "boutik-shard")
