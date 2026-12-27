"""Acquire settled E-series cell ports across the first C1 edge, without editing the netlist."""

import argparse
import base64
import json
import subprocess
import zlib
from pathlib import Path

from asic.carryspan.path import Network
from asic.carrytile import probe
from asic.carrytile.bypass import review
from characterization.library import verify
from manufacturing.records import REPOSITORY, digest, formatted, require

from . import build, endpoints, replay
from . import protocol as wire

HOME = Path(__file__).resolve().parent
PLAN = "30fdad95fc153b51f3385713e27ccd6e619b8341e446c82f06fe2e9eeff83ad1"
FREEZE = "f6e5d5abb2009da4d580a04ca1f2e7b22d1ce850"
NET = "final/nl/tt_um_silicon_verdict.nl.v"


def obtain(modes):
    keys = {review.delivered(m)["pin"]["evidence"] for m in modes}
    keys.update(review.RUNS[wire.order(m)][2] for m in modes)
    missing = [
        k
        for k in sorted(keys)
        if subprocess.run(
            ["git", "cat-file", "-e", k + "^{commit}"], check=False, capture_output=True
        ).returncode
    ]
    if missing:
        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", *missing], check=True
        )


def bound(commit, name, expected):
    raw = subprocess.check_output(["git", "cat-file", "blob", commit + ":" + name])
    require(digest(raw) == expected, "unbound input " + name)
    return raw


def stimulus(mode):
    _, rows = replay.audit(mode, replay.material(mode))
    frames = [[bytes.fromhex(x), bytes.fromhex(y)] for x, y in rows["sessions"]]
    require(
        tuple(tx for tx, _ in frames) == build.requests(mode)[0], "FPGA trial order"
    )
    require(build.PROBES == 7 and len(frames) == 2409, "frozen schedule")
    for _, commands in endpoints.schedule(mode):
        a, x, y, c, s = commands[0]
        require(s == 15, "original mask")
        tx = wire.request(mode, len(frames), a, x, y, c, s | 64)
        frames.append([tx, wire.expected(mode, tx)])
    bus = []
    expected = []
    for tx, rx in frames:
        data = wire.bus(mode, tx)
        require(data[-8:] == bytes((193, tx[18])) * 4, "launch address or count")
        expected.append(rx[19:-1].hex())
        bus.append(f"{len(bus)} {len(data) // 2} {data.hex()} {expected[-1]}\n")
    return "".join(bus).encode("ascii"), expected


def traces(mode, doc, graph):
    order = wire.order(mode)
    pin = json.loads((review.HOME / "timing" / (order + ".json")).read_bytes())
    header = review.check_header(order, pin)
    stored = review.read((review.HOME / "timing/endpoints.csv.z").read_bytes())
    paths = []
    names = set()
    packet = None
    for j, (info, _) in enumerate(endpoints.schedule(mode)):
        corner, carry = info["corner"], info["carry"]
        if packet is None or packet["corner"] != corner:
            key = review.PREFIX + mode + "-" + corner + "-raw.json"
            packet = json.loads(bound(pin["pin"]["commit"], key, header["files"][key]))
            require(
                packet["delivery"] == digest(formatted(doc))
                and packet["mode"] == mode
                and packet["corner"] == corner
                and list(review.independent(doc, packet))
                == [r for r in stored if r[:2] == (mode, corner)],
                "path table changed",
            )
        idx = 7 + 5 * j
        cases = (
            ("original", "arithmetic-0", idx, 2409 + j),
            ("selected", "arithmetic-0", idx + 1, idx + 2),
            ("bypass", "bypass-" + str(info["selector"]), idx + 3, idx + 4),
        )
        for branch, view, active, held in cases:
            for lane, (period, bit, old) in enumerate(info["peaks"]):
                source = doc["registers"]["source"] + "/Q"
                target = doc["registers"]["state"][32 * lane + bit] + "/D"
                column = f"lane_{lane}_{review.SIGNS[carry]}.json"
                packed = packet["views"][view]["reports"][column]
                raw = zlib.decompress(base64.b64decode(packed, validate=True))
                (row,) = (
                    r for r in json.loads(raw)["checks"] if r["endpoint"] == target
                )
                points = row["source_path"]
                edges, side = probe.trace(graph, points)
                initial = (
                    old if branch != "bypass" or mode.endswith("-matched") else carry
                )
                require(
                    points[0]["pin"] == source
                    and points[-1]["pin"] == target
                    and edges[source] == carry
                    and edges[target] == initial,
                    "wrong trajectory",
                )
                names.update(edges)
                names.update(side)
                paths.append(
                    {
                        "branch": branch,
                        "corner": corner,
                        "carry": carry,
                        "lane": lane,
                        "bit": bit,
                        "preload": old,
                        "peak_fs": period,
                        "active": active,
                        "held": held,
                        "view": view,
                        "source": source,
                        "target": target,
                        "initial": initial,
                        "path": [[k, v] for k, v in edges.items()],
                        "side": sorted(side),
                    }
                )
    require(len(paths) == 36, "path total")
    return sorted(names), paths


def observer(names):
    text = probe.bench(names).decode()
    changes = (
        (
            "    integer fd,",
            f"    reg [{len(names) - 1}:0] prelaunch;\n    integer fd,",
        ),
        (
            "                    data=ops[16*i+:8];",
            """                    data=ops[16*i+:8];
                    if(i==3) begin
                        #12;
                        prelaunch=observed;
                    end""",
        ),
        ("if(command!==8'hc1 || data!==8'had)", "if(command!==8'hc1)"),
        ('"PORTS %0d %h",id,observed', '"PORTS %0d %b",id,{prelaunch,observed}'),
    )
    for old, new in changes:
        require(text.count(old) == 1, "testbench source changed")
        text = text.replace(old, new)
    return text.encode()


def prepare(mode):
    require(digest((HOME / "internal.md").read_bytes()) == PLAN, "protocol changed")
    doc = review.delivered(mode)
    pin = doc["pin"]
    net = bound(pin["evidence"], NET, doc["net_sha256"])
    ports, paths = traces(mode, doc, Network(net, 64))
    sv = observer(ports)
    bus, expected = stimulus(mode)
    require(len(expected) == 2415, "capture count")
    record = {
        "layout": mode,
        "plan": PLAN,
        "freeze": FREEZE,
        "evidence": "asic_gate_simulation",
        "physical": False,
        "approved": False,
        "delay_annotation": False,
        "net_sha256": digest(net),
        "observer_sha256": digest(sv),
        "input_sha256": digest(bus),
        "ports": ports,
        "paths": paths,
    }
    return record, net, sv, bus, expected


def reconstruct(mode, captured):
    """Recreate every routed edge, side input, stimulus and expected bank."""
    meta, net, _, program, banks = prepare(mode)
    require(
        {k: v for k, v in captured.items() if k not in ("samples", "banks")} == meta
        and captured["banks"] == banks,
        "changed path, side pin, circuit, program or bank",
    )
    return Network(net, 64), program


def collect(mode, out):
    root = out / mode
    require(not root.exists() and root.absolute() == root.resolve(), "use a fresh path")
    row, net, sv, bus, expected = prepare(mode)
    print(
        mode, len(row["ports"]), "distinct pins", len(row["paths"]), "paths", flush=True
    )
    root.mkdir(parents=True, exist_ok=False)
    captured = probe.execute(root, net, sv, bus, expected)
    row["banks"] = captured["BANK"]
    row["samples"] = captured["PORTS"]
    blob = zlib.compress(formatted(row), 9)
    with (root / "ports.json.z").open("xb") as f:
        f.write(blob)
    require(row["banks"] == expected, "bank mismatch, retain raw record")
    require(
        all(
            len(s) == 2 * len(row["ports"]) and set(s) <= {"0", "1"}
            for s in row["samples"]
        ),
        "nonbinary capture, retain raw record",
    )
    print(
        mode, len(expected), "matching gate banks", digest(formatted(row)), flush=True
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", choices=(*wire.LAYOUTS, "all"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--out", type=Path, default=Path("build/dualpol-gates"))
    args = p.parse_args()
    keys = tuple(wire.LAYOUTS) if args.layout == "all" else (args.layout,)
    verify(args.fetch)
    if args.fetch:
        obtain(keys)
    for key in keys:
        collect(key, args.out)
