"""Bind both families of gate experiments to the correct bare netlist and endpoint list."""

import json

from asic.carryspan import path, stimulus, timing
from asic.carrytile import audit, delivery, direct, packet_check, pin_archive, probe
from asic.carrytile.density78 import audit as shared
from asic.carrytile.density82 import audit as record
from asic.carrytile.density82 import delivery as second
from firmware import carrytile
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require, tree

ORIGINAL = "six"
TRANSFER = "transfer"
GROUPS = {
    ORIGINAL: tuple(k for modes in audit.PAIRS.values() for k in modes),
    TRANSFER: tuple(second.stage.MODES),
}
SIGNS = ("rise", "fall")


def source(group, mode, fetch):
    require(group in GROUPS and mode in GROUPS[group], "wrong layout family")
    if group == ORIGINAL:
        return delivery.gates(mode, fetch)
    take, _ = shared.inputs(second, record.PIN, record.SOURCE, False, False)
    doc = take(mode + "-delivery.json")
    pin = second.PINS[mode]
    second.validate(mode, pin)
    files = tree(pin["evidence"], fetch)
    stem = "submission/" + second.stage.TOP + ".v"
    net = files[stem]
    require(
        doc["pin"] == pin
        and digest(files["manifest.json"]) == pin["manifest_sha256"]
        and digest(net)
        == doc["net_sha256"]
        == json.loads(files["manifest.json"])["files"][stem],
        "different new netlist",
    )
    return net


def earlier(mode):
    (pair,) = [group for group, names in audit.PAIRS.items() if mode in names]
    data = direct.load(pair)[mode]
    evidence = pin_archive.read(pair)
    table = {}
    for corner in CORNERS:
        info = evidence[mode + "-" + corner + "-support.json"]
        require(
            data["traces"][corner] == info["trace"]
            and info["net"] == data["net"]
            and info["mode"] == mode,
            "old paths",
        )
        for sign in SIGNS:
            item = info["signs"][sign]
            rows = item["timing"]["rows"]
            support = item["support"]["rows"]
            table[corner + "-" + sign] = [
                [
                    int(row["end"]),
                    row["arithmetic_fs"],
                    int(weight["paired"][1]),
                    weight["equal"],
                ]
                for row, weight in zip(rows, support, strict=True)
            ]
    return {
        **{k: data[k] for k in ("names", "paths", "net", "traces", "banks", "pins")},
        "table": table,
    }


def baseline(mode, net, raw, take):
    """Choose paths from this placement's own OpenSTA reports and solve Boolean support."""
    graph = path.Network(net, 64)
    samples = {c: take(f"{mode}-{c}.rpt") for c in CORNERS}
    doc = take(mode + "-delivery.json")
    traces = {}
    ends = {}
    all_names = set()
    table = {}
    for corner in CORNERS:
        blob = raw[shared.PREFIX + mode + "-" + corner + ".json"]
        data = json.loads(blob)
        require(
            data["report_sha256"] == digest(formatted(doc))
            and doc["net_sha256"] == digest(net)
            and formatted(timing.decode(data, mode, corner, doc))
            == formatted(samples[corner]),
            "wrong view",
        )
        traces[corner] = digest(blob)
        for sign in SIGNS:
            rules = packet_check.constraints(samples, sign)[1][corner]
            groups = stimulus.paths_for(graph, doc["registers"], data, sign, rules, 64)
            supported = stimulus.exact(graph, groups, sign, rules)["rows"]
            key = corner + "-" + sign
            table[key] = [
                [
                    int(row["end_direction"]),
                    row["period_fs"],
                    int(weight["paired"][1]),
                    weight["equal"],
                ]
                for row, weight in zip(
                    samples[corner]["arithmetic"][sign][:64], supported, strict=True
                )
            ]
            for kind, rows in groups.items():
                masks = []
                for row in rows:
                    required, sides = probe.trace(graph, row["source_path"])
                    all_names.update(required)
                    all_names.update(sides)
                    masks.append((required, sides))
                ends[key + "-" + kind] = masks
    names = sorted(all_names)
    where = {k: i for i, k in enumerate(names)}

    def pack(xs):
        return format(sum(1 << where[x] for x in xs), "x")

    paths = {
        key: [[pack(a), pack(k for k, v in a.items() if v), pack(b)] for a, b in rows]
        for key, rows in ends.items()
    }
    return {
        "names": names,
        "net": digest(net),
        "paths": paths,
        "traces": traces,
        "table": table,
    }


def audit_basis(group, mode, base):
    if group == TRANSFER:
        take, _ = shared.inputs(second, record.PIN, record.SOURCE, False, False)
        doc = take(mode + "-delivery.json")
        full = json.loads((second.stage.HERE / "records/receipt.json").read_bytes())[
            "manifest"
        ]["files"]
        require(
            base["net"] == doc["net_sha256"]
            and base["traces"]
            == {c: full[shared.PREFIX + mode + "-" + c + ".json"] for c in CORNERS},
            "transferred baseline",
        )
        for corner in CORNERS:
            sample = take(f"{mode}-{corner}.rpt")
            for sign in SIGNS:
                key = corner + "-" + sign
                need = [
                    [int(z["end_direction"]), z["period_fs"]]
                    for z in sample["arithmetic"][sign][:64]
                ]
                require(
                    [r[:2] for r in base["table"][key]] == need, "transferred timing"
                )
    require(
        len(base["banks"]) == len(base["pins"]) == 792
        and base["banks"] == [case.expected().hex() for case in carrytile.trials()],
        "baseline scan",
    )
    names = base["names"]
    require(names == sorted(set(names)) and len(names) > 64, "probe order")
    all_bits = 0
    for key, rows in base["table"].items():
        require(len(rows) == 64, "selected path count")
        for j, (edge, t, w, equal) in enumerate(rows):
            require(
                edge in (0, 1)
                and t > 0
                and 0 <= w <= 1 << (63 - j % 32)
                and equal is True,
                "invalid support",
            )
        for branch in ("arithmetic", "bypass"):
            items = base["paths"][key + "-" + branch]
            require(len(items) == 64, "mask count")
            for a, b, c in items:
                through, initial, sides = (int(x, 16) for x in (a, b, c))
                require(
                    through > 0
                    and initial >= 0
                    and (initial & through) == initial
                    and sides >= 0
                    and not sides & through,
                    "pin masks",
                )
                all_bits |= through | sides
    require(
        all_bits == (1 << len(names)) - 1
        and set(base["table"]) == {c + "-" + sign for c in CORNERS for sign in SIGNS}
        and len(base["paths"]) == 12,
        "endpoint inventory",
    )
    return base
