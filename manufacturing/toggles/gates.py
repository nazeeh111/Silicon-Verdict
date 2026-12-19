"""Check settled terminal changes on every byte pair in the routed feedback macros."""

import argparse
import io
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

from asic.fourway import chains
from asic.recurrence import paths
from bench.panels.wires import LIBRARY
from characterization import library
from manufacturing.devices.sources import PNL
from manufacturing.panels import vault
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "build/toggles"
PLAN = "66cb9ee18a3a9d8f831cee03e393d5b5dced146eee27040b37ea8fb51ab71154"
REVISION = "0af86a13708027e919effa87b535522858944bf0"
COUNTS = {"four": 909, "exchange4": 885}
NET = "submission/tt_um_silicon_verdict.v"
N = 65536


def inputs(mode):
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN and mode in COUNTS,
        "unrecognized launch",
    )
    files = vault.read(mode)
    manifest = json.loads(files["signoff/" + mode + "-manifest.json"])
    with ZipFile(io.BytesIO(files["signoff/records.zip"])) as z:
        net, placed = (z.read(manifest["files"][k]) for k in (NET, PNL))
    require(
        digest(net) == chains.read(mode)["net"] == manifest["files"][NET]
        and digest(placed) == manifest["files"][PNL],
        "netlist binding",
    )
    return net, placed, {k: files["models/" + k] for k in LIBRARY}


def verify_logic(fetch=False):
    """Check the exact Liberty functions used by the bit-parallel evaluator."""
    path = library.LIB["tt"].relative_to(library.PDK).as_posix()
    alt = path.replace("sg13g2", "sg13cmos5l")
    for spec, root, name in (
        (library.SPEC, library.PDK, path),
        (library.FIVE, library.CMOS, alt),
    ):
        subset = {**spec, "files": {name: spec["files"][name]}}
        library.check_files(subset, fetch, root)
    require(
        (library.CMOS / alt).read_bytes().replace(b"sg13cmos5l", b"sg13g2")
        == library.LIB["tt"].read_bytes(),
        "different Liberty models",
    )
    return library.FIVE["files"][alt]


def terminal_data(mode, net):
    verify_logic()
    graph = paths.Network(net)
    signals = {}
    drivers = {}
    owners = {}
    pop = paths.Feedback(21, 25)
    for lane in range(6, 14):
        # evaluate also asserts the exact next state on every D endpoint,
        # before and after this launch, on all 65536 words.
        table = graph.evaluate(lane, graph.cone(lane), pop)
        for name, (before, after, _) in table.items():
            require(
                name not in signals or signals[name] == (before, after),
                "conflicting shared nets",
            )
            signals[name] = (before, after)
            if before == after:
                continue
            inst = graph.source[name]
            pin = graph.out[inst]
            require(
                re.fullmatch(r"\w+", inst)
                and re.fullmatch(r"\w+", pin)
                and graph.pins[inst][pin] == name,
                "unmapped driver " + inst + "/" + pin,
            )
            drivers[name] = inst + "/" + pin
            owners.setdefault(name, []).append(lane)
    require(
        len(drivers) == len(set(drivers.values())) == COUNTS[mode],
        "wrong active-net count",
    )
    names = sorted(drivers)
    require(
        all(0 <= x < 1 << N for name in names for x in signals[name]), "bit plane range"
    )
    return (
        {k: signals[k] for k in names},
        {k: drivers[k] for k in names},
        {k: owners[k] for k in names},
    )


def key(planes):
    body = b"".join(
        x.to_bytes(8192, "little") for k in sorted(planes) for x in planes[k]
    )
    return digest(formatted(sorted(planes)) + body)


def bench(drivers):
    """The simulator sees only pins, expected arithmetic, command order and DUT."""
    taps = ",\n        ".join(
        "dut." + drivers[k].replace("/", ".") for k in sorted(drivers)
    )
    return (
        (HERE / "snapshot.sv")
        .read_text()
        .replace("TAP_LIST", taps)
        .replace("LAST_TAP", str(len(drivers) - 1))
    )


def verify_words(raw, planes, count):
    require(1 <= count <= N, "invalid workload")
    width = len(planes)
    require(
        len(raw) == 2 * count * (width + 1) and not re.search(rb"[^01\n]", raw),
        "format or unknown pin",
    )
    require(raw[width :: width + 1] == b"\n" * (2 * count), "bad row lengths")
    mask = (1 << count) - 1
    for k, name in enumerate(sorted(planes)):
        for which, expected in enumerate(planes[name]):
            column = raw[k + which * (width + 1) :: 2 * (width + 1)]
            require(
                int(column[::-1], 2) == (expected & mask),
                "terminal mismatch " + name + " " + str(which),
            )


def simulated(mode, folder, count):
    net, _, models = inputs(mode)
    planes, drivers, owners = terminal_data(mode, net)
    text = bench(drivers)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "chip.v").write_bytes(net)
    (folder / "tb.sv").write_text(text)
    for name, raw in models.items():
        (folder / name).write_bytes(raw)
    cmd = [
        "iverilog",
        "-g2012",
        "-s",
        "tb",
        "-o",
        "test.vvp",
        *LIBRARY,
        "chip.v",
        "tb.sv",
    ]
    subprocess.run(cmd, check=True, cwd=folder, timeout=300)

    def run(n, variant):
        result = subprocess.run(
            ["vvp", "test.vvp", "+n=" + str(n), "+" + variant],
            cwd=folder,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            # Permit a full replay under host CPU throttling. The pilot still
            # has its own short deadline. Keep incomplete traces out of evidence.
            timeout=360 if n <= 33 else 21600,
        )
        require(
            f"PASS {n} captures {9 * n} guard reads".encode() in result.stdout,
            "bus checks missing",
        )
        return (folder / "rows.bin").read_bytes()

    negative = run(2, "flip")
    try:
        verify_words(negative, planes, 2)
    except ValueError as error:
        require(str(error).startswith("terminal mismatch "), "unintended mutation")
    else:
        raise ValueError("inverted read accepted")
    traces = run(count, "reference")
    verify_words(traces, planes, count)
    result = {
        "mode": mode,
        "net_sha256": digest(net),
        "plan_sha256": PLAN,
        "plan_revision": REVISION,
        "models": {k: digest(v) for k, v in models.items()},
        "bench_sha256": digest(text.encode()),
        "planes_sha256": key(planes),
        "drivers_sha256": digest(formatted(drivers)),
        "owners_sha256": digest(formatted(owners)),
        "method": "settled_gate_simulation",
        "captures": count,
        "terminals": len(planes),
        "checked_states": 2 * len(planes) * count,
        "directed_read_error_rejected": True,
        "guard_reads": 9 * count,
        "output_sha256": digest(traces),
        "physical": False,
        "approval": False,
    }
    print("GATES", json.dumps(result, sort_keys=True), flush=True)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("assignment", choices=COUNTS)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--pilot", action="store_true")
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="fetch only the two pinned typical Liberty views if missing",
    )
    a = cli.parse_args()
    if a.fetch:
        verify_logic(fetch=True)
    simulated(a.assignment, a.out, 33 if a.pilot else N)
