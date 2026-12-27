"""Bind four layout archives, run structural proof, and time the changed control.

The capture is a public workflow archive, never a lab reading. Local mode
requires the archived kit and evidence commits. With --fetch, the
reader requests these commits by ID even after branch tips have moved.
"""

import argparse
import functools
import json
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from asic.carryjoint.placement import locate
from asic.carryspan import timing
from asic.carryspan.delivery import isolated
from characterization.library import verify as libraries
from manufacturing.comparison import CORNERS
from manufacturing.records import REPOSITORY, digest, formatted, require

from .. import proof as controls
from . import design, project, verify

LOCK = "8cdaa40565a92c5a0aff37ec83d9c92f1c70c393586829d44aafeecf7983cc20"
SOURCE = "7bec00cc0d159b5f9a0080edc95aabcabddc498c"
VIEWS = (("base", 0), ("arithmetic", 0), *(("bypass", m) for m in range(4)))
HERE = design.HERE
PINS = "5f0044b02ba913853cc5eb91bde104c501c7d734ea864983202594f42af726e2"
ORDERS = ("carrytile", "carryfliptile")


def read_spec():
    current = project.manifest()
    require(
        project.LOCK.read_bytes() == current and digest(current) == LOCK,
        "layout experiment inputs",
    )
    return SimpleNamespace(
        LOCK=project.LOCK,
        manifest=project.manifest,
        files=project.files,
        CHECKS=project.CHECKS,
        CASES=project.CASES,
        SIGNATURE=project.SIGNATURE,
        PLAN=json.loads(current)["plan"],
    )


def selection(order=None):
    """Both lane orders share the same immutable run registry."""
    raw = (HERE / "pins.json").read_bytes()
    require(digest(raw) == PINS, "changed build registry")
    pinned = json.loads(raw)
    require(order is None or order in ORDERS, "unknown assignment")
    require(
        set(pinned) == set(project.MODES)
        and len({pin["run"] for pin in pinned.values()}) == 4
        and len({pin["revision"] for pin in pinned.values()}) == 1
        and all(k == v["mode"] for k, v in pinned.items()),
        "wrong project set",
    )
    return {
        k: pinned[k]
        for k in project.MODES
        if order is None or project.split(k)[0] == order
    }


def obtain(pins):
    ids = [v[k] for v in pins.values() for k in ("evidence", "kit_tree")]
    for key, handle in pins.items():
        require(selection()[key] == handle, "different build")
    missing = [
        i
        for i in ids
        if subprocess.run(
            ["git", "cat-file", "-e", i + "^{commit}"], capture_output=True, check=False
        ).returncode
    ]
    if missing:
        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", *missing], check=True
        )


def relation(text, layout):
    base, variant = project.split(layout)
    net = text.encode("ascii")
    validated = verify.prove(net, base, variant)
    topology = controls.Network(text).structure()
    require(
        digest(formatted(topology)) == validated["topology_sha256"], "topology mismatch"
    )
    return {
        "schema": "sv-bypass-routed-proof-1",
        "mode": layout,
        "net": digest(net),
        "topology": topology,
        "registers": validated["state_functions"],
        **validated,
    }


def load_layout(layout, pin):
    require(
        pin == selection().get(layout) and layout in project.MODES, "crossed layout"
    )
    package, files = isolated(layout, pin, False, read_spec(), LOCK, relation)
    doc = package[0]
    require(
        doc["relation"]["net"] == doc["net_sha256"] == digest(package[1])
        and doc["process"]["PDK"] == "ihp-sg13cmos5l"
        and doc["process"]["FLOW_VERSION"] == "3.1.0rc1"
        and doc["physical"]
        is doc["qualified_for_hardware"]
        is doc["approved_for_submission"]
        is False
        and doc["decision"] == "HOLD",
        "wrong gate project",
    )
    doc.update(mode=layout, applied_max_fanout=10, target_density=project.TARGET)
    doc["placement"] = locate(
        files[f"final/def/{project.TOP}.def"],
        package[1],
        doc["registers"],
        doc["methods"],
    )
    return package, files


def program(census, view, *, setting):
    """Change only the two stable selectors in the held-control query."""
    require(
        (view, setting) in VIEWS and timing.size(census) == 64,
        "unsupported case analysis",
    )
    text = timing.program(census, view)
    for lane in range(2):
        if setting >> lane & 1:
            register = census["state"][102 + lane]
            pin = timing.names([register], "/Q")
            old = "set_case_analysis 0 " + pin
            require(text.splitlines().count(old) == 1, "missing selector constraint")
            text = text.replace(old, "set_case_analysis 1 " + pin)
    return text


def results(doc, views):
    census = doc["registers"]
    require(set(views) == set(VIEWS), "incomplete polarity views")
    initial = {view: views[view, 0] for view in ("base", "arithmetic", "bypass")}
    base = timing.summarize(initial, doc)
    names = doc["methods"]
    require(sorted(names) == ["default", "neural"], "wrong method comparison")
    directions = timing.DIRECTIONS
    taps = {d: base["arithmetic"][d][64:] for d in directions}

    def worst(channel):
        return {
            name: max(
                channel[d][j]["period_fs"]
                for d in directions
                for j in range(32 * lane, 32 * (lane + 1))
            )
            for lane, name in enumerate(names)
        }

    costs = worst(base["arithmetic"])
    delta = costs["default"] - costs["neural"]
    signed = delta if names[0] == "neural" else -delta
    per_mask = {}
    tag = doc["mode"].endswith("-tagged")
    for mask in range(4):
        active = timing.directed(views["bypass", mask], census, "bypass")
        flips = []
        for d in directions:
            require(active[d][64:] == taps[d], "timing tap change")
            for j, v in enumerate(active[d][:64]):
                expected = int(d == "fall") ^ (0 if tag else (mask >> (j // 32)) & 1)
                if int(v["end_direction"]) != expected:
                    flips.append([d, j, expected, int(v["end_direction"])])
        per_mask[str(mask)] = {
            "worst_fs": worst(active),
            "contrary_end_directions": flips,
        }
    return {
        "arithmetic_fs": costs,
        "arithmetic_peak": {
            names[lane]: [
                [v["end"] % 32, d]
                for d in directions
                for v in base["arithmetic"][d][32 * lane : 32 * (lane + 1)]
                if v["period_fs"] == costs[names[lane]]
            ]
            for lane in (0, 1)
        },
        "direct_minus_neural_fs": delta,
        "predicted_margin_fs": signed,
        "strict_margin_over_50ps": signed > 50000,
        "bypass": per_mask,
        "unrestricted": base["unrestricted"],
    }


def time_layout(package, corner, sta, root):
    doc = package[0]
    archive = {}
    views = {}
    for branch, setting in VIEWS:
        query = functools.partial(program, setting=setting)
        name = f"{branch}-{setting}"
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            raw = timing.invocation(
                sta, package, Path(tmp) / "view", corner, branch, query=query, count=142
            )
        archive[name] = {
            "query": digest(query(doc["registers"], branch).encode()),
            "reports": {k: timing.pack(v) for k, v in raw.items()},
        }
        views[branch, setting] = raw
    receipt = {
        "schema": "sv-matched-sta-1",
        "mode": doc["mode"],
        "corner": corner,
        "library": digest(timing.library(corner).read_bytes()),
        "delivery": digest(formatted(doc)),
        "evidence": "extracted_model",
        "approved": False,
        "decision": "HOLD",
        "physical": False,
        "views": archive,
    }
    design.write(root, {doc["mode"] + "-" + corner + "-raw.json": formatted(receipt)})
    summary = results(doc, views)
    require(decode(doc, corner, receipt) == summary, "signed replay")
    return summary


def decode(doc, corner, packet):
    require(
        packet["schema"] == "sv-matched-sta-1"
        and packet["physical"] is packet["approved"] is False
        and packet["decision"] == "HOLD"
        and packet["evidence"] == "extracted_model"
        and packet["mode"] == doc["mode"]
        and packet["corner"] == corner
        and packet["delivery"] == digest(formatted(doc))
        and packet["library"] == digest(timing.library(corner).read_bytes()),
        "wrong timing inputs",
    )
    require(set(packet["views"]) == {f"{a}-{b}" for a, b in VIEWS}, "inventory")
    views = {}
    for a, b in VIEWS:
        rec = packet["views"][f"{a}-{b}"]
        require(
            rec["query"] == digest(program(doc["registers"], a, setting=b).encode()),
            "different query",
        )
        views[a, b] = {n: timing.unpack(s) for n, s in rec["reports"].items()}
    return results(doc, views)


def run(options):
    libraries(options.fetch)
    root = options.out
    pins = selection(options.order)
    if options.fetch:
        obtain(pins)
    design.write(root, {"bypass-pins.json": formatted(pins)})
    reports = {}
    failures = {}
    for layout, pin in pins.items():
        try:
            package, _ = load_layout(layout, pin)
            doc = package[0]
            design.write(root, {layout + "-delivery.json": formatted(doc)})
            print(
                "delivery",
                layout,
                doc["gds_sha256"],
                doc["hold_slack_ns"],
                doc["setup_slack_ns"],
                doc["signal_route_um"],
                flush=True,
            )
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            failures[layout] = type(exc).__name__ + ": " + str(exc)[:280]
            print("unverified delivery", layout, failures[layout], flush=True)
            continue
        if options.sta:
            for corner in CORNERS:
                try:
                    record = time_layout(package, corner, options.sta.resolve(), root)
                    reports[layout + "-" + corner] = record
                    print(
                        layout,
                        corner,
                        "direct minus neural fs",
                        record["direct_minus_neural_fs"],
                        "contrary directions",
                        sum(
                            len(v["contrary_end_directions"])
                            for v in record["bypass"].values()
                        ),
                        flush=True,
                    )
                except (
                    ValueError,
                    OSError,
                    KeyError,
                    subprocess.SubprocessError,
                ) as exc:
                    failures[layout + "-" + corner] = (
                        type(exc).__name__ + ": " + str(exc)[:280]
                    )
                    print(
                        "unverified corner",
                        layout,
                        corner,
                        failures[layout + "-" + corner],
                        flush=True,
                    )
    result = {
        "schema": "sv-matched-route-1",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "registration": SOURCE,
        "order": options.order,
        "registry": PINS,
        "projects": LOCK,
        "evidence": "extracted_model" if options.sta else "build_review",
        "pins": pins,
        "timing": reports,
        "failures": failures,
        "all_listed_timing_predictions_met": all(
            reports[m + "-tt"]["strict_margin_over_50ps"] for m in pins
        )
        if len(reports) == len(CORNERS) * len(pins)
        else None,
    }
    design.write(root, {"bypass-review.json": formatted(result)})
    require(not failures, "incomplete review, see bypass-review.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--order", choices=ORDERS)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path)
    run(cli.parse_args())
