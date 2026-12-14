"""Recover archived circuits and transients. Never execute code from an archive."""

import json

from asic.recurrence import archives
from characterization.library import FIVE, verify
from manufacturing.records import REPOSITORY, REV, digest, formatted, require, tree

from . import capture, cone, simulator

PREFIX = "audit/transient/reports/"
HOME = cone.ARCHIVE
PILOT = digest((HOME / "pilot.json").read_bytes())
VERSIONS = json.loads((HOME / "pilot.json").read_bytes())
CODE = ("ngspice", "osdi", "pdk", "cells", "openvaf", "executable")
STEPS = [
    "Note: Starting dynamic gmin stepping",
    "Warning: Dynamic gmin stepping failed",
    "Note: Starting true gmin stepping",
    "Note: True gmin stepping completed",
]


def protocol(name):
    return digest((cone.HOME / (name + ".md")).read_bytes())


def versions(item):
    require(
        item["ngspice"] == "ebdaf58ec76a06ffaac7e0f138360dd1cf5ee4b6"
        and item["pdk"] == REV
        and FIVE["files"]["spice/sg13cmos5l_stdcell.spice"] == item["cells"]
        and set(item["osdi"]) == {"psp103", "psp103_nqs"}
        and all(item[k] == VERSIONS[k] for k in CODE),
        "build identity",
    )


def bind(body):
    m = body["manifest"]
    pin = body["pin"]
    require(
        digest(formatted(m)) == pin["manifest_sha256"]
        and len(m["artifacts"]) == 1
        and m["artifacts"][0]["selected"] == len(m["files"])
        and m["files"][PREFIX + "pilot.json"] == PILOT,
        "changed manifest or pilot",
    )
    require(
        all(k.startswith(PREFIX) and len(v) == 64 for k, v in m["files"].items()),
        "unexpected report location",
    )
    return {k.removeprefix(PREFIX): v for k, v in m["files"].items()}


def incomplete(raw, fetch):
    """The rejected panel must never acquire the status of a complete run."""
    f = HOME / "incomplete-panel.json"
    body = json.loads(f.read_bytes())
    m = body["manifest"]
    pin = body["pin"]
    require(
        digest(f.read_bytes())
        == "a8a5d93e91f1bf5d419558dfa49711b73957eb23ef2832e52b6ce8db914511f7"
        and m["conclusion"] == "failure"
        and pin["run"] == "49230575883"
        and m["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"]
        and m["artifacts"][0]["name"] == "audit-transient-panel-" + m["head_sha"]
        and body["physical"] is body["approved"] is False,
        "failed run misclassified",
    )
    expected = bind(body)
    require(
        set(expected)
        == {"pilot.json"}
        | {tag + ".json" for c, _, _, _, tag, _ in cone.schedule() if c != "ss"},
        "partial panel scope",
    )
    if raw:
        data = tree(pin["commit"], fetch)
        require(
            digest(data.pop("manifest.json")) == pin["manifest_sha256"],
            "failed run identity",
        )
        data.pop("README.md")
        require(
            {k: digest(v) for k, v in data.items()} == m["files"], "failed run files"
        )
        return {k.removeprefix(PREFIX): v for k, v in data.items()}


def traces(b, columns=None, deck=None, meta=None):
    """Decode the packed samples, checking order and finite values."""
    if columns is not None:
        require(
            b["columns"] == columns
            and digest(deck.encode()) == b["input_sha256"]
            and (meta is None or b["network"] == meta),
            "stimulus or circuit changed",
        )
    if "network" in b:
        require(
            b["physical"] is False
            and b.get("approved", False) is False
            and b["evidence"] == "reduced_circuit_simulation",
            "wrong evidence class",
        )
        if "tools" in b:
            versions(b["tools"])
    require(b.get("solver_messages", []) in ([], STEPS), "unknown DC recovery")
    rows = simulator.parse(simulator.unpack(b["trace"]), b["columns"])
    require(len(rows) == b["rows"] and rows[0][0] == 0, "row count or start time")
    return rows


class Replay:
    """Reconstruct from pinned input bytes only for a full audit."""

    def __init__(self, raw=False, fetch=False):
        require(raw or not fetch, "fetch is only available with raw replay")
        self.raw, self.fetch = raw, fetch
        self.runs = {}
        self.design = {}
        self.shared = {}
        self.rows = 0
        self.waveforms = 0
        self.fallback = []
        if raw:
            verify(fetch)
            source = cone.evidence.record("two", fetch)
            require(
                source[0]["netlist"] == cone.replay.frozen()["two"]["net"],
                "routed source",
            )
            for name, targets, size in (
                ("path", cone.TARGET, (197, 1188)),
                ("monitor", cone.MONITOR, (63, 390)),
                ("capture", capture.ALL, (458, 3296)),
            ):
                circuit = cone.Circuit(source, targets)
                require(
                    tuple(circuit.stats[k] for k in ("cells", "transistor_calls"))
                    == size,
                    "closure",
                )
                self.design[name] = circuit

    def files(self, stage, folder, name):
        root = HOME / folder
        obj, receipt = archives.read(stage, [name], prefix=PREFIX, root=root)
        expected = bind(receipt)
        run = receipt["pin"]["run"]
        require(run not in self.runs, "run counted twice")
        self.runs[run] = {
            "source": receipt["manifest"]["head_sha"],
            "report": expected[name],
            "archive": receipt["pin"]["commit"],
            "stage": stage,
            "folder": folder,
        }
        blobs = {}
        if self.raw:
            blobs = {
                k.removeprefix(PREFIX): v
                for k, v in archives.raw(receipt, stage, self.fetch).items()
            }
            require(
                blobs[name] == (root / name).read_bytes(), "retained report differs"
            )
        return obj[name], expected, blobs

    def recover(self, case, tag, design, *args, **kwargs):
        deck, cols, meta = cone.configuration(self.design[design], *args, **kwargs)
        rows = traces(case, cols, deck, meta)
        self.waveforms += 1
        self.rows += len(rows)
        if "solver_messages" in case:
            self.fallback.append(tag)
        if tag.startswith("original-") and args[0] != "ss":
            key = tag.removeprefix("original-")
            self.shared[key] = {
                k: case[k]
                for k in (
                    "input_sha256",
                    "columns",
                    "network",
                    "rows",
                    "trace",
                    "tools",
                )
            }
        return rows, cols, meta

    def controls(self):
        pilot, checks, _ = self.files("transient-pilot", "", "pilot.json")
        require(
            set(checks) == {"pilot.json"}
            and pilot["evidence"] == "circuit_simulation"
            and pilot["physical"] is pilot["authorized"] is False
            and set(pilot["records"]) == set(simulator.VIEWS),
            "pilot scope",
        )
        versions(pilot)
        results = {}
        for c in simulator.VIEWS:
            tests = pilot["records"][c]
            require(set(tests) == set(simulator.OPTIONS), "missing timestep")
            for q, t in tests.items():
                options = {}
                if self.raw:
                    deck, cols = simulator.pilot(c, q)
                    options = {"columns": cols, "deck": deck}
                score = simulator.score(traces(t, **options), c)
                require(score == t["summary"], "RC or inverter replay")
            changes = [
                abs(a - b)
                for k in ("small_fs", "large_fs")
                for a, b in zip(
                    tests["base"]["summary"][k],
                    tests["fine"]["summary"][k],
                    strict=True,
                )
            ]
            require(max(changes) <= 500, "pilot did not converge")
            results[c] = {
                "largest_change_fs": max(changes),
                "rc_fs": tests["base"]["summary"]["rc_crossing_fs"],
            }
        trial, identity, _ = self.files("transient-trial", "", "trial.json")
        require(
            set(identity) == {"pilot.json", "trial.json"}
            and trial["protocol"] == protocol("protocol")
            and trial["slew"] == protocol("slew"),
            "pilot plans",
        )
        data = (
            self.recover(trial, "trial", "path", "tt", "base")
            if self.raw
            else (traces(trial), trial["columns"], trial["network"])
        )
        require(cone.result(*data) == trial["analysis"], "trial arithmetic")
        return {"checks": results, "trial": trial["analysis"]}

    def partial(self):
        prior = incomplete(self.raw, self.fetch)
        if self.raw:
            require(len(self.shared) == 14, "missing original successful conditions")
            for key, fields in self.shared.items():
                case = json.loads(prior[key + ".json"])
                require(
                    all(fields[k] == case[k] for k in fields)
                    and case["analysis"]
                    == cone.result(traces(case), case["columns"], case["network"]),
                    "failed-panel repeat differs",
                )
        return {
            "conclusion": "failure",
            "run": "49230575883",
            "completed": 14,
            "slow_estimates": 0,
        }
