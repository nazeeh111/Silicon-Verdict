"""Bind each simulation to the registered program, pin harness and actual UART bytes."""

import argparse
import json
from pathlib import Path

from bench.fourway.identity import reader as chip
from manufacturing.records import digest, formatted, require

from . import program as p
from . import reader, run

STORE = p.HERE / "records"
DECODED = {
    "four": "f829cd586fbea6faac5341769bd643e4e10efef6d1ce117b33447aa6052be916",
    "exchange4": "a709f88fc87121a53221da03c374d75b890338fe4f67d9a41556742c7a28e3ab",
}


def compare(name, receipt, blob, folder=None):
    mode, kind = name.split("-")
    expected = p.pairing(mode, kind)
    code, _ = p.assets(mode)
    if expected != mode:
        code["core.v"] = p.assets(expected)[0]["core.v"]
    bench = p.fixture(code["pins_tb.sv"])
    vectors = p.stimulus(mode, expected)
    input_hash = receipt["inputs"]
    if kind == "decoded":
        require(
            input_hash == {"post.v": DECODED[mode]},
            "decoded source",
        )
    else:
        require(
            input_hash
            == {k: digest(code[k]) for k in ("core.v", "uart.v", "session.v")},
            "source controller or bank",
        )
    wanted = {
        "case": name,
        "bank": expected,
        "controller": mode,
        "plan": p.PLAN,
        "controller_build": p.BUILD[mode],
        "bank_build": p.BUILD[expected],
        "image": p.IMAGES[mode] if kind == "decoded" else None,
        "inputs": input_hash,
        "fixture": digest(bench),
        "stimulus": digest(vectors),
        "uart": digest(blob),
        "controls": run.PULSE,
        "frames": 288,
        "evidence": "fpga_simulation",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
    }
    require(formatted(receipt) == formatted(wanted), "incorrect simulation receipt")
    if folder is not None:
        for key, sha in input_hash.items():
            require(digest((folder / key).read_bytes()) == sha, "changed input " + key)
        if kind == "decoded":
            require(
                (folder / "burst.pcf").read_bytes() == code["burst.pcf"]
                and digest((folder / "repacked.bin").read_bytes()) == p.IMAGES[mode]
                and digest((folder / p.build.IMAGE).read_bytes()) == p.IMAGES[mode]
                and p.build.header((folder / "image.v").read_text())
                == (folder / "post.v").read_text(),
                "image record",
            )
        require(
            (folder / "pins.txt").read_bytes() == vectors
            and (folder / "pins_tb.sv").read_bytes() == bench
            and run.parse((folder / "pin.log").read_text()) == blob,
            "pin output changed",
        )
    actual, reads = reader.analyze(blob, mode)
    require(actual["effective"] == expected, "wrong assignment at pins")
    reader.compare_scans(reads, chip.replies(expected))
    # The transport status and all reference and monitor bytes still have
    # to match. Check the entire stimulus file against the archived output.
    issued = b"".join(t + a + s + o for t, a, s, o, *_ in p.issue(mode, expected))
    require(issued == blob, "different output than expected at the pins")
    for claim in ("first_difference", "changed_snapshots", "changed_payload_bytes"):
        if kind == "crossed":
            require(
                actual[claim]
                == {
                    "first_difference": 136,
                    "changed_snapshots": 16,
                    "changed_payload_bytes": 128,
                }[claim],
                "forecast failed " + claim,
            )
        else:
            require(actual[claim] in (None, 0), "clean mismatch")
    if kind == "crossed":
        require(
            not actual["assignment_agrees"]
            and actual["frames_with_changed_lanes"]
            == {str(x): list(range(6, 14)) for x in range(136, 257, 8)},
            "control scope",
        )
    else:
        require(actual["assignment_agrees"], "unexpected assignment")
    return {
        **actual,
        "presented": mode,
        "snapshot_sha256": digest(reads),
        "uart_sha256": digest(blob),
    }


def read(folder, name, fresh):
    case = folder / name
    body = (case / "run.json").read_bytes()
    record = json.loads(body)
    require(formatted(record) == body, "unexpected JSON")
    raw = (case / "uart.bin").read_bytes()
    score = compare(name, record, raw, case if fresh else None)
    return body, raw, score


def inspect(root, fresh):
    cases = {}
    archive = {}
    for name in run.RUNS:
        meta, raw, row = read(root, name, fresh)
        cases[name] = row
        archive[name] = (meta, raw)
    return combine(archive, cases)


def combine(archive, cases):
    require(set(archive) == set(cases) == set(run.RUNS), "missing case")
    for mode in p.MODES:
        actual = archive[mode + "-source"][1]
        require(archive[mode + "-decoded"][1] == actual, "RTL and bitstream differ")
        other = archive[mode + "-crossed"][1]
        require(actual != other, "control invisible")
        changes = []
        for n in range(288):
            offset = n * 37
            a = actual[offset : offset + 37]
            b = other[offset : offset + 37]
            require(a[:20] == b[:20], "controller, echo or pulse changed")
            if a != b:
                changes.append(n + 1)
        require(changes == list(range(136, 257, 8)), "control response numbers")
    summary = {
        "cases": cases,
        "plan": p.PLAN,
        "hardware_tests": 0,
        "approved": False,
        "decision": "HOLD",
        "counts": {
            "serial_exchanges": 1728,
            "simulations": 6,
            "unaltered_designs": 2,
            "negative_controls": 2,
            "fpga_packed_images": 2,
        },
    }
    return archive, formatted(summary)


def persist(files, summary, target):
    require(set(files) == set(run.RUNS), "incomplete archive")
    target.mkdir(exist_ok=False)
    for name, (meta, raw) in files.items():
        out = target / name
        out.mkdir()
        (out / "run.json").write_bytes(meta)
        (out / "uart.bin").write_bytes(raw)
    (target / "summary.json").write_bytes(summary)


def verify(directory=None, record=False):
    files, summary = inspect(directory or STORE, directory is not None)
    if record:
        require(directory is not None, "raw Icarus folder required")
        persist(files, summary, STORE)
    require(
        (STORE / "summary.json").read_bytes() == summary, "different pin simulation"
    )
    if directory is not None:
        reference, report = inspect(STORE, False)
        require(
            summary == report and all(files[n][1] == reference[n][1] for n in run.RUNS),
            "archived output mismatch",
        )
    print(
        digest(summary),
        "6 digital runs, 1728 UART exchanges, 2 wrong banks rejected. No device. HOLD",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    op = cli.add_mutually_exclusive_group()
    op.add_argument(
        "--record", type=Path, help="new receipt from all simulation directories"
    )
    op.add_argument(
        "--compare",
        type=Path,
        help="compare a second complete set of simulation directories",
    )
    op.add_argument(
        "--one", nargs=2, metavar=("CASE", "DIRECTORY"), help="one fresh directory"
    )
    args = cli.parse_args()
    if args.one:
        case, folder = args.one
        path = Path(folder)
        require(case in run.RUNS and path.name == case, "simulation name")
        _, payload, result = read(path.parent, case, True)
        if STORE.exists():
            require(
                (STORE / case / "uart.bin").read_bytes() == payload,
                "different wire trace",
            )
        print(
            case,
            result["effective"],
            result["first_difference"],
            digest(payload),
            "HOLD",
        )
    else:
        verify(args.record or args.compare, args.record is not None)
