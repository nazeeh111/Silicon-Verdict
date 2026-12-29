"""Exercise every supported schedule witness at RTL and at actual register pins.

All clock edges are functional. No numerical period from the model is driven.
"""

import argparse
import json
import subprocess
import tempfile
import zlib
from collections import defaultdict
from pathlib import Path

from asic.carrytile.bypass.design import write
from asic.carrytile.encoded import pins
from asic.carrytile.encoded import visibility as v
from asic.carrytile.encoded.layout import delivery, process, stage
from bench.carrytile.targets.drive import terminals
from manufacturing.records import digest, formatted, require

from . import positions, solver
from . import schedule as s

STORE = s.ROOT / "demo"
PHASES = ("rtl", "mapped", "routed")


def programs():
    """Select one instance per positive policy and every winning component."""
    primary = json.loads((s.ROOT / "results.json").read_bytes())
    extra = json.loads((s.ROOT / "positions.json").read_bytes())
    inputs = s.read()
    require(
        primary["plan"] == s.PLAN
        and extra["results_sha256"] == digest((s.ROOT / "results.json").read_bytes()),
        "record identity",
    )
    selected = {}
    for name, doc in primary["panels"].items():
        width, t, policy = name.split("/")
        _, cases, examples = s.count(int(width), t, policy, inputs)
        for rule in ("common", "separate"):
            for floor in positions.FLOORS if policy == "encode" else (0,):
                if floor == 0:
                    result = doc["tolerances_fs"]["25000"][rule]
                    volume = result["count"]
                else:
                    result = extra["observed"][name][str(floor)][rule]
                    volume = result["whole_count"]
                points = result["requests_ps"]
                if not volume:
                    require(not points, "nonempty zero solution")
                    continue
                hits = positions.chosen(cases, points)
                active = [i for i in hits if positions.minimum(examples[i]) >= floor]
                require(sum(cases[i][1] for i in active) == volume, "coverage mismatch")
                if not floor:
                    require(
                        doc["witnesses"][rule]
                        == {"case": examples[active[0]], "requests_ps": points},
                        "witness",
                    )
                tag = name + "/" + rule + "/" + str(floor)
                selected[tag] = [
                    {"ticks_ps": points, "case": examples[i]} for i in active
                ]
    return selected


def independent(case, arm, lane, phase, ticks):
    """Direct sums, decoding, direction and threshold inequalities."""
    a, q, c = case["a"], case["q"], case["c"]
    width = int(arm["mode"].split("-f")[1])
    require(0 <= a <= s.WORD and 0 <= q <= s.WORD and c in (0, 1), "operands")
    x = (a ^ q) & s.WORD
    length = ((x + 1) & -(x + 1)).bit_length() - 1
    require(
        length == case["k"]
        and case["before"] == (a + q + c) % 2**32
        and case["after"] == (a + q + (1 - c)) % 2**32,
        "integer sum",
    )
    bit = arm["targets"][lane]
    cfg = arm["setting"]
    stored = arm["registers"][lane]
    decoded = stored ^ (0 if cfg & (4 << lane) else 2**width - 1)
    expected_old = (case["before"] >> bit) & 1
    expected_new = (case["after"] >> bit) & 1
    require(
        decoded == q
        and cfg & 3 == 3
        and cfg & 0xC0 == 0
        and expected_old != expected_new
        and (stored >> bit) & 1 == expected_old == (c ^ int(bool(cfg & (16 << lane)))),
        "wrong decode or invisible fault",
    )
    require(solver.hit(arm["periods_fs"], ticks, 25_000), "window")
    advance = c ^ int(not phase.endswith("_held"))
    if phase.startswith("bypass"):
        return s.WORD * (advance ^ int(bool(cfg & (16 << lane))))
    return (a + decoded + advance) % 2**32


def requests(selection):
    """Share one logic trace across identical commands with different labels."""
    output = defaultdict(dict)
    for group, records in selection.items():
        for index, record in enumerate(records):
            case = record["case"]
            orders = case["orders"]
            require(
                len(orders) == 2 and orders[0]["gap_fs"] * orders[1]["gap_fs"] < 0,
                "order split",
            )
            for i, arm in enumerate(orders):
                trial = v.Trial(
                    case["a"],
                    case["q"],
                    case["c"],
                    tuple(arm["targets"]),
                    tuple(arm["registers"]),
                    arm["setting"],
                )
                require(trial.visible == (1, 1), "held word visible")
                for phase in v.ARMS:
                    words = [
                        independent(case, arm, lane, phase, record["ticks_ps"][i])
                        for lane in (0, 1)
                    ]
                    steps, reply = trial.transaction(phase)
                    require(
                        reply[54:62]
                        == b"".join(x.to_bytes(4, "little") for x in words),
                        "independent expectation",
                    )
                    cmd = (
                        f"{trial.indices[0]} {trial.indices[1]}\n"
                        + "".join(f"{v:05x}\n" for v in steps)
                    ).encode()
                    label = f"{group}/{index}/{phase}"
                    tag = output[arm["mode"]].setdefault(
                        cmd, {"expected": reply, "bits": trial.indices, "labels": []}
                    )
                    require(
                        tag["expected"] == reply, "same program, different response"
                    )
                    tag["labels"].append(label)
    require(set(output) == set(stage.MODES), "missing arm")
    return output


def verify(raw, programs_for_mode, phase):
    span = 108 if phase == "rtl" else 324
    require(len(raw) == span * len(programs_for_mode), "byte count")
    detected = 0
    for n, entry in enumerate(programs_for_mode.values()):
        row = raw[n * span : (n + 1) * span]
        require(row[:108] == entry["expected"], "wrong ordinary scan")
        if phase == "rtl":
            continue
        # Force a single register back to its initial value, read in both
        # directions, release the fault, then check both directions again.
        for lane, bit in enumerate(entry["bits"]):
            j = 4 * lane + bit // 8
            changed = bytearray(row[54:81])
            mask = 1 << (bit % 8)
            changed[j] = (changed[j] & ~mask) | (row[j] & mask)
            upset = bytes(changed + changed[::-1])
            base = 108 + 108 * lane
            require(
                row[base : base + 108] == upset + row[54:108],
                "bad forced or restored scan",
            )
            if upset != row[54:108]:
                detected += 1
            for tag in entry["labels"]:
                require(
                    (upset == row[54:108]) == tag.endswith("_held"), "wrong visibility"
                )
    return detected


def compile_one(mode, phase, n):
    base, width = stage.split(mode)
    form = "mapped" if phase == "routed" else phase
    files, cmd = pins.compile_inputs(base, width, form, n)
    if phase == "routed":
        (doc, *_), sources = process.project(mode)
        files["dut.v"] = sources[delivery.NET]
        files["terminals.vh"] = terminals(doc["registers"]["state"][:64])
        require(digest(files["dut.v"]) == doc["net_sha256"], "not the routed circuit")
    return files, cmd


def run(mode, phase, commands, n):
    files, cmd = compile_one(mode, phase, n)
    files["commands.txt"] = commands
    inputs = {k: digest(v) for k, v in files.items()}
    with tempfile.TemporaryDirectory(prefix="sv-f-demo-") as directory:
        root = Path(directory).resolve()
        write(root, files)
        compiled = subprocess.run(
            cmd, cwd=root, check=False, capture_output=True, timeout=1200
        )
        require(
            compiled.returncode == 0,
            "compilation " + compiled.stderr[-720:].decode(errors="replace"),
        )
        test = subprocess.run(
            ["vvp", "sim.vvp"], cwd=root, check=False, capture_output=True, timeout=3600
        )
        signature = f"PASS shots={n} clocks={20 * n} injections={0 if phase == 'rtl' else 2 * n}".encode()
        require(
            test.returncode == 0
            and test.stdout.splitlines().count(signature) == 1
            and all((root / k).read_bytes() == v for k, v in files.items()),
            "simulator failure "
            + (test.stdout + test.stderr)[-300:].decode(errors="replace"),
        )
        raw = (root / "pins.bin").read_bytes()
    return raw, inputs


def exercise(mode, batch, folder, *, generate, simulate):
    sizes = {}
    response = {}
    hashes = {}
    commands = b"".join(batch)
    for phase in PHASES:
        output = folder / mode
        path = output / (phase + ".bin.z")
        length = len(batch) * (108 if phase == "rtl" else 324)
        if generate or simulate:
            raw, sources = run(mode, phase, commands, len(batch))
            hashes[phase] = sources
        if not generate:
            saved = pins.readback(path, length)
            if simulate:
                require(raw == saved, "simulation differs from archive")
            raw = saved
        n = verify(raw, batch, phase)
        sizes[phase] = {
            "uncompressed": len(raw),
            "digest": digest(raw),
            "injected": 0 if phase == "rtl" else 2 * len(batch),
            "visible": n,
        }
        response[phase] = raw
    require(response["routed"] == response["mapped"], "pin simulation tiers")
    meta = {
        "schema": "sv-f-order-demo-1",
        "mode": mode,
        "plan": s.PLAN,
        "evidence": "digital_simulation",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "measurements": 0,
        "commands": digest(commands),
        "unique": len(batch),
        "cases": [entry["labels"] for entry in batch.values()],
        "responses": sizes,
    }
    if generate:
        tool = {
            "iverilog": pins.tool(["iverilog", "-V"]),
            "vvp": pins.tool(["vvp", "-V"]),
        }
        meta["tools"] = tool
        meta["files"] = hashes
        write(
            folder / mode,
            {
                "record.json": formatted(meta),
                **{k + ".bin.z": zlib.compress(v, 9) for k, v in response.items()},
            },
        )
    else:
        info = json.loads((folder / mode / "record.json").read_bytes())
        require(
            {k: v for k, v in info.items() if k not in ("files", "tools")} == meta,
            "record",
        )
        if simulate:
            require(hashes == info["files"], "simulation inputs changed")
    print(mode, len(batch), "transactions per tier", sizes["routed"], flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=stage.MODES)
    cli.add_argument("--out", type=Path, help="generate new raw pin responses")
    cli.add_argument(
        "--simulate",
        action="store_true",
        help="compare a fresh simulation with saved responses",
    )
    args = cli.parse_args()
    require(not (args.out and args.simulate), "choose generation or comparison")
    selected = programs()
    operations = requests(selected)
    print(
        len(selected),
        "solutions",
        sum(map(len, selected.values())),
        "paired components",
        flush=True,
    )
    for mode in (args.mode,) if args.mode else stage.MODES:
        exercise(
            mode,
            operations[mode],
            args.out or STORE,
            generate=bool(args.out),
            simulate=args.simulate,
        )


if __name__ == "__main__":
    main()
