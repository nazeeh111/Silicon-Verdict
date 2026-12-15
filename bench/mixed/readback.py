"""Decode every stopped scan and verify the stimulus, masks and simulator receipts."""

import argparse
import gzip
from pathlib import Path

from ..model import digest, dumps, loads, names, require
from . import catalog, model, wires

STORE = wires.HERE / "readback"
PINS = {
    "swapped": "a56d12341d1998ca0f6311bc2039dcc453cb49193061c73c7f32cf886232fb59",
    "mixed": "c3d7e2fe65105d554f9149787a120deb2834e86cc9e8a22c556352f72998f201",
}


def parse(mode, raw):
    """Parse the byte stream by independent logical state, without using vectors()."""
    rows = iter(raw.splitlines())
    count = 0
    for key, arm, mask in wires.trials(mode):
        row = next(rows, b"").split()
        require(
            len(row) == 3
            and row[:2] == [b"SCAN", str(count).encode()]
            and len(row[2]) == 512,
            "wrong index or length",
        )
        observed = bytes.fromhex(row[2].decode())
        payload = model.packet(arm, mask)
        require(
            payload[3] == mask and model.mixed.decode(payload)[0] == 2, "mask or burst"
        )
        sequence = [0, 0, 1, 1, 0, 0, 2, 2, 0, 0, 3, 3, 0, 0, 2, 2]
        expected = b"".join(bytes(model.expected(mode, arm, mask, n)) for n in sequence)
        require(observed == expected, "scan mismatch " + key)
        count += 1
    expected = f"DONE {count} {count * 297} {count * 256} {count * 40}".encode()
    require(
        next(rows, None) == expected and next(rows, None) is None,
        "missing or wrong footer",
    )
    return count


def verify(mode, replay=None, admit=False):
    dest = STORE / mode
    require(
        mode in catalog.LAYOUTS
        and (not admit or (mode not in PINS and replay is not None)),
        "existing or unrecognized record",
    )
    source = replay if replay is not None else dest
    raw = (source / "result.json").read_bytes()
    require(admit or digest(raw) == PINS.get(mode), "unrecognized run")
    data = loads(raw)
    stimuli, expected, meta = wires.vectors(mode)
    names(
        data,
        "evidence physical approved layout stimulus readback faults cells netlist source "
        + " ".join(meta),
    )
    trace = gzip.decompress((source / "scans.txt.gz").read_bytes())
    menu = catalog.read(mode)
    require(
        dumps({k: data[k] for k in meta}) == dumps(meta)
        and data["layout"] == mode
        and data["evidence"] == "logic_simulation"
        and data["physical"] is False
        and data["approved"] is False
        and data["faults"] == list(wires.FAULTS)
        and data["netlist"] == menu["netlist"]
        and set(data["cells"]) == set(wires.LIBRARY)
        and data["stimulus"] == digest(stimuli)
        and trace == expected
        and data["readback"] == dict.fromkeys(("source", "routed"), digest(trace))
        and parse(mode, trace) == meta["tests"],
        "driver or logic differs",
    )
    if wires.ROOT.name != "operator":
        from characterization import library

        receipt = loads(
            (
                wires.ROOT / "asic/mixed/records/launch" / (mode + "-report.json")
            ).read_bytes()
        )
        require(
            receipt["rtl_sha256"] == data["source"]
            and all(
                library.FIVE["files"]["verilog/" + k] == v
                for k, v in data["cells"].items()
            ),
            "source files",
        )
    else:
        models = wires.ROOT.parent / "models"
        source_file = wires.ROOT.parent / "source/src/project.v"
        require(
            digest(source_file.read_bytes()) == data["source"]
            and all(
                digest((models / k).read_bytes()) == v for k, v in data["cells"].items()
            ),
            "package variants",
        )
    if admit:
        dest.mkdir(parents=True, exist_ok=False)
        for key in ("result.json", "scans.txt.gz"):
            with (dest / key).open("xb") as out:
                out.write((source / key).read_bytes())
    if replay:
        require(
            (dest / "result.json").read_bytes() == raw
            and gzip.decompress((dest / "scans.txt.gz").read_bytes()) == trace,
            "different replay",
        )
    print("VERIFIED", mode, digest(raw), meta["tests"], meta["read_bytes"], flush=True)
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=catalog.LAYOUTS)
    cli.add_argument("--replay", type=Path)
    cli.add_argument("--admit", action="store_true")
    args = cli.parse_args()
    verify(args.layout, args.replay, args.admit)
