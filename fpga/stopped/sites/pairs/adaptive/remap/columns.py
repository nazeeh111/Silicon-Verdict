"""Archive every returned sample by repeated columns and prove its reconstruction."""

import argparse
import json
import zlib
from hashlib import sha256
from pathlib import Path

from ....check import MODES, formatted, need, sha
from ... import archive, oracle
from . import acquire, model, synthesis

WIDTH = 10
SIZE = 65536 * WIDTH


def unpack(root, trial):
    blob = (root / "columns.bin.gz").read_bytes()
    header = (root / "index.json").read_bytes()
    info = json.loads(header)
    need(
        formatted(info) == header
        and info["image"] == trial.image
        and info["mode"] == trial.mode
        and info["gzip"] == sha(blob)
        and info["cases"] == len(trial.cases) == len(info["rows"])
        and info["sites"] == trial.panel
        and info["decision"] == "HOLD"
        and info["physical"] is info["approved"] is False,
        "archive header",
    )
    cols = archive.expand(blob, info["columns"])
    next_id = 0
    for fields, (a, b) in zip(info["rows"], trial.cases, strict=True):
        need(len(fields) == 12 and fields[:2] == [a, b], "case order")
        for k in fields[2:]:
            need(type(k) is int and 0 <= k < len(cols) and k <= next_id, "column index")
            if k == next_id:
                next_id += 1
    need(next_id == len(cols), "unreferenced column")
    return info, cols


def gather(mode, pins, cap, out, *, origin="macos"):
    trial = model.Trial(mode, pins, origin=origin)
    receipt = acquire.verify(trial, cap)
    rows = []
    seen = {}
    with (cap / "samples.bin").open("rb") as stream:
        for a, b in trial.cases:
            block = stream.read(SIZE)
            need(len(block) == SIZE, "truncated case")
            rows.append(
                [a, b, *(seen.setdefault(block[i::10], len(seen)) for i in range(10))]
            )
        need(not stream.read(1), "extra case")
    columns = archive.compress(list(seen))
    record = {
        "mode": mode,
        "image": trial.image,
        "logic": sha(trial.source),
        "sites": trial.panel,
        "cases": len(rows),
        "columns": len(seen),
        "rows": rows,
        "gzip": sha(columns),
        "receipt": receipt,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    out.mkdir(parents=True, exist_ok=False)
    synthesis.put(out, "columns.bin.gz", columns)
    synthesis.put(out, "index.json", formatted(record))
    synthesis.put(
        out,
        "second-disabled.bin.z",
        zlib.compress((cap / "second-disabled.bin").read_bytes(), 9),
    )
    return verify(trial, out, cap=cap)


def verify(trial, root, *, cap=None, sink=None):
    info, cols = unpack(root, trial)
    receipt = info["receipt"]
    mode = trial.mode
    need(
        receipt["inputs"] == acquire.base.hashes(acquire.fixture(trial))
        and receipt["netlist"] == info["logic"] == trial.logic
        and receipt["mode"] == mode
        and receipt["plan"] == synthesis.PLAN
        and receipt["policies"] == synthesis.FREEZE
        and receipt["sites"] == len(trial.panel)
        and receipt["cases"] == len(info["rows"])
        and receipt["version"] == acquire.base.VERSION
        and receipt["commands"] == [acquire.base.BUILD, ["./test"]]
        and receipt["physical"] is receipt["approved"] is receipt["submitted"] is False
        and receipt["decision"] == "HOLD",
        "acquisition receipt",
    )
    expectation = trial.verify()
    raw_hash = sha256()
    digest = sha256()
    controls = sha256()
    control_bytes = bytearray()
    control_decoder = zlib.decompressobj()
    suppressed = control_decoder.decompress(
        (root / "second-disabled.bin.z").read_bytes(), SIZE + 1
    )
    need(
        control_decoder.eof
        and len(suppressed) == SIZE
        and not control_decoder.unused_data
        and not control_decoder.unconsumed_tail,
        "control size",
    )
    need(
        sha(suppressed) == receipt["outputs"]["second-disabled.bin"],
        "second-site control",
    )
    raw = (cap / "samples.bin").open("rb") if cap is not None else None
    try:
        for j, (row, expected) in enumerate(
            zip(info["rows"], model.responses(trial), strict=True)
        ):
            a, b, *ids = row
            data = oracle.interleave([cols[k] for k in ids])
            predicted = oracle.interleave(expected)
            if data != predicted:
                pos = next(k for k in range(len(data)) if data[k] != predicted[k])
                raise ValueError(
                    f"case {j} at input {pos // 10} field {pos % 10}: {data[pos]} vs {predicted[pos]}"
                )
            if raw:
                need(raw.read(SIZE) == data, "roundtrip disagreement")
            if sink:
                sink.write(data)
            if (a, b) == (1, 0):
                need(data == suppressed, "single-site equivalence")
            if (a, b) == (1, 2):
                control_bytes.extend(data)
                controls.update(data)
            digest.update(predicted)
            raw_hash.update(data)
    finally:
        if raw:
            raw.close()
    pairs = len(trial.cases)
    log = (
        "".join(
            f"COMPLETE {j} {a} {b} 655360\n" for j, (a, b) in enumerate(trial.cases)
        )
        + "CONTROL 1 2 SECOND DISABLED 655360\n"
    ).encode("ascii")
    need(
        raw_hash.hexdigest() == digest.hexdigest() == receipt["outputs"]["samples.bin"]
        and sha(log) == receipt["outputs"]["run.log"]
        and pairs * SIZE == receipt["bytes"]
        and len(control_bytes) == len(suppressed) == SIZE,
        "return identity",
    )
    difference = sum(
        suppressed[i : i + 10] != control_bytes[i : i + 10] for i in range(0, SIZE, 10)
    )
    return {
        "commands": expectation,
        "cases": pairs,
        "sites": len(trial.panel),
        "bytes": pairs * SIZE,
        "responses_sha256": raw_hash.hexdigest(),
        "oracle_sha256": digest.hexdigest(),
        "first_pair": controls.hexdigest(),
        "second_disabled_sha256": sha(suppressed),
        "changed_inputs_in_control": difference,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("pins", type=Path)
    ap.add_argument("cap", type=Path)
    ap.add_argument("out", type=Path)
    opt = ap.parse_args()
    result = gather(opt.mode, opt.pins, opt.cap, opt.out)
    synthesis.put(opt.out, "readback.json", formatted(result))
    print(formatted(result).decode("ascii"))
