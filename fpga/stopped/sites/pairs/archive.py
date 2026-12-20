"""Store simulator bytes as a lossless dictionary of repeated 65,536-byte columns."""

import argparse
import gzip
import io
import json
import re
import zlib
from hashlib import sha256
from pathlib import Path

from .. import storage
from ..check import MODES, formatted, need, sha
from . import oracle
from . import simulate as s

HERE = s.HERE
FOLDER = HERE / "recordings"
STORE = "columns.bin.gz"
LIMIT = len(s.CASES) * s.WIDTH


def controls(mode):
    root = HERE.parent / "inversions"
    index = (root / "index.json").read_bytes()
    need(
        sha(index)
        == "80f3ab8a8e742f63c3e578f0e4f1627a194064151b6232e71952130f7f1220cb",
        "single intervention index",
    )
    data = (root / STORE).read_bytes()
    need(sha(data) == json.loads(index)["compressed"], "single intervention data")
    cols = storage.restore(data)
    rows = json.loads(index)["table"][mode]
    return [storage.expand(cols, row) for row in rows]


def collect(mode, src):
    # The simulator is the only source of membership indices and raw column data.
    record = s.review(mode, src)
    ids = {}
    rows = []
    h = sha256()
    with (src / "samples.bin").open("rb") as stream:
        for i, pair in enumerate(s.CASES):
            sample = stream.read(s.SIZE)
            need(len(sample) == s.SIZE, "incomplete response")
            h.update(sample)
            columns = [ids.setdefault(sample[j::10], len(ids)) for j in range(10)]
            rows.append([*pair, *columns])
        need(
            not stream.read(1) and h.hexdigest() == record["outputs"]["samples.bin"],
            "unbound response",
        )
    return list(ids), rows, record


def compress(cols):
    f = io.BytesIO()
    with gzip.GzipFile(
        fileobj=f, filename="", mode="wb", mtime=0, compresslevel=9
    ) as stream:
        for col in cols:
            stream.write(col)
    return f.getvalue()


def expand(payload, count):
    need(type(count) is int and 1 <= count <= LIMIT, "column count")
    size = count * s.COUNT
    stream = zlib.decompressobj(31)
    try:
        data = stream.decompress(payload, size + 1)
    except zlib.error as error:
        raise ValueError("damaged gzip") from error
    need(
        len(data) == size
        and stream.eof
        and not stream.unconsumed_tail
        and not stream.unused_data,
        "wrong column store",
    )
    result = [data[i : i + s.COUNT] for i in range(0, len(data), s.COUNT)]
    need(len(set(result)) == count, "duplicate column")
    return result


def serial_order(cols, rows):
    need(len(rows) == len(s.CASES), "case count")
    latest = -1
    for item, pair in zip(rows, s.CASES, strict=True):
        need(
            len(item) == 12
            and all(type(v) is int for v in item)
            and item[:2] == list(pair),
            "case order",
        )
        for k in item[2:]:
            need(0 <= k <= min(latest + 1, len(cols) - 1), "noncanonical index")
            latest = max(latest, k)
    need(latest + 1 == len(cols), "unused column")


def verify(mode, cols, rows, record, full=False, expected=None):
    serial_order(cols, rows)
    baseline = controls(mode)
    stream = sha256()
    reference = iter(oracle.columns(mode)) if full else None
    altered = None
    for i, row in enumerate(rows):
        actual = oracle.interleave([cols[k] for k in row[2:]])
        stream.update(actual)
        if i < 43:
            need(actual == baseline[i], "earlier controls disagree")
        if i == 43:
            need(
                sha(baseline[1]) == record["outputs"]["second-disabled.bin"],
                "unexpected mutant",
            )
            try:
                oracle.check_pair(baseline[1], actual, i)
            except ValueError as fault:
                altered = str(fault)
            need(altered and "input" in altered, "masked second intervention")
        if reference is not None:
            oracle.check_pair(actual, oracle.interleave(next(reference)), i)
        if expected is not None:
            need(sha(actual) == expected["checks"][i], "prediction disagreement")
    if reference is not None:
        need(next(reference, None) is None, "extra prediction")
    need(stream.hexdigest() == record["outputs"]["samples.bin"], "row corruption")
    if expected is not None:
        need(
            len(expected["checks"]) == len(rows)
            and expected["mode"] == mode
            and stream.hexdigest() == expected["concatenated"],
            "wrong oracle",
        )
    return altered


def inputs(mode, root=FOLDER):
    folder = root / mode
    need(
        {p.name for p in folder.iterdir()}
        == {"execution.json", "index.json", "log.txt", STORE},
        "record inventory",
    )
    index = (folder / "index.json").read_bytes()
    receipt = (folder / "execution.json").read_bytes()
    log = (folder / "log.txt").read_bytes()
    payload = (folder / STORE).read_bytes()
    header = json.loads(index)
    record = json.loads(receipt)
    need(
        log == s.expected_log() and sha(log) == record["outputs"]["run.log"],
        "incomplete transcript",
    )
    need(
        set(record["outputs"])
        == {"samples.bin", "second-disabled.bin", "run.log", "compile.log"}
        and set(record["tools"]) == {"compiled_test", "verilator"}
        and all(
            re.fullmatch(r"[0-9a-f]{64}", v)
            for v in (*record["tools"].values(), *record["outputs"].values())
        ),
        "file identities",
    )
    need(
        receipt
        == formatted(
            s.identity(mode, s.inputs(mode), record["outputs"], record["tools"])
        ),
        "wrong case build",
    )
    need(
        index
        == formatted(
            metadata(
                payload, receipt, header["rows"], header["columns"], header["mutation"]
            )
        ),
        "index or payload",
    )
    cols = expand(payload, header["columns"])
    rows = header["rows"]
    serial_order(cols, rows)
    return cols, rows, record, header["mutation"]


def metadata(payload, receipt, rows, count, mutation):
    return {
        "encoding": "case i, case j, addresses 6..13, 0, 5. Input index A + 256 Q",
        "columns": count,
        "rows": rows,
        "gzip": sha(payload),
        "execution": sha(receipt),
        "mutation": mutation,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def store(mode, src, root, expected=None):
    cols, rows, record = collect(mode, src)
    mutation = verify(
        mode, cols, rows, record, full=expected is None, expected=expected
    )
    payload = compress(cols)
    receipt = (src / "run.json").read_bytes()
    need(
        receipt == formatted(record) and expand(payload, len(cols)) == cols,
        "record changed",
    )
    header = metadata(payload, receipt, rows, len(cols), mutation)
    folder = root / mode
    folder.mkdir(parents=True, exist_ok=False)
    for name, buf in {
        "execution.json": receipt,
        "log.txt": (src / "run.log").read_bytes(),
        STORE: payload,
        "index.json": formatted(header),
    }.items():
        with (folder / name).open("xb") as f:
            f.write(buf)
    need(inputs(mode, root) == (cols, rows, record, mutation), "write verification")
    return record


def check(mode, root, *, compare=None, full=False):
    cols, rows, record, mutant = inputs(mode, root)
    need(verify(mode, cols, rows, record, full=full) == mutant, "different mutation")
    if compare:
        fresh, plan, replay = collect(mode, compare)
        need(
            cols == fresh
            and rows == plan
            and all(
                replay["outputs"][k] == v
                for k, v in record["outputs"].items()
                if k != "compile.log"
            ),
            "simulator responses disagree",
        )
        return replay
    return record


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("--root", type=Path, default=FOLDER)
    how = cli.add_mutually_exclusive_group()
    how.add_argument("--record", type=Path, help="verified simulator directory")
    how.add_argument("--compare", type=Path, help="check a new sequential simulation")
    cli.add_argument(
        "--full", action="store_true", help="also repeat the decoded equations"
    )
    cli.add_argument(
        "--prior", type=Path, help="local precomputed oracle during acquisition"
    )
    cli.add_argument("--notice", action="store_true")
    opt = cli.parse_args()
    if opt.record:
        need(not (opt.prior and opt.full), "one oracle")
        obj = store(
            opt.mode,
            opt.record,
            opt.root,
            json.loads(opt.prior.read_bytes()) if opt.prior else None,
        )
    else:
        need(not opt.prior, "no prior oracle on replay")
        obj = check(opt.mode, opt.root, compare=opt.compare, full=opt.full)
    print(
        opt.mode,
        obj["bytes"],
        obj["outputs"]["samples.bin"],
        "functional simulation only. HOLD",
    )
    if opt.notice:
        need(
            (opt.compare or opt.record) and opt.full,
            "fresh simulation and full check required",
        )
        print(
            "::notice title=PairExecution::"
            + json.dumps(obj, separators=(",", ":"), sort_keys=True)
        )
