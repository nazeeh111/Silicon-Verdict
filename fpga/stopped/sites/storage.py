"""Lossless raw Verilator readout with identical byte columns stored once.

A scalar row for input A + 256 Q contains 8 next arithmetic bytes followed
by both echo bytes. No reference function is used to reconstruct a sample.
"""

import argparse
import gzip
import io
import json
import zlib
from pathlib import Path

from . import diagnosis, intervene, sequential
from .check import HERE, MODES, formatted, need, sha

ROOT = HERE / "inversions"
WIDTH = 65536
LIMIT = 44
MAX = WIDTH * LIMIT
TOTAL = 56360960


def restore(blob):
    f = zlib.decompressobj(31)
    try:
        data = f.decompress(blob, MAX + 1)
    except zlib.error as exc:
        raise ValueError("damaged columns") from exc
    need(
        len(data) == MAX and f.eof and not f.unused_data and not f.unconsumed_tail,
        "wrong column store",
    )
    values = [data[j : j + WIDTH] for j in range(0, MAX, WIDTH)]
    need(len(set(values)) == LIMIT, "duplicated columns")
    return values


def columnize(records):
    codes = {}
    plans = {}
    for mode in MODES:
        plan = plans[mode] = []
        for blob in records[mode]:
            need(len(blob) == WIDTH * 10, "response length")
            plan.append([codes.setdefault(blob[k::10], len(codes)) for k in range(10)])
        need(len(plan) == 43, "missing run")
    need(len(codes) == LIMIT, "unexpected number of distinct columns")
    return list(codes), plans


def expand(cols, ids):
    need(
        len(ids) == 10 and all(type(i) is int and 0 <= i < len(cols) for i in ids),
        "column lookup",
    )
    out = bytearray(WIDTH * 10)
    for j, i in enumerate(ids):
        out[j::10] = cols[i]
    return bytes(out)


def metadata(cols, plans, payload):
    sizes = {}
    for mode in MODES:
        sources = sequential.bundle(mode)
        sizes[mode] = {k: sha(v) for k, v in sources.items()}
    return {
        "column_hashes": [sha(v) for v in cols],
        "source_hashes": sizes,
        "table": plans,
        "compressed": sha(payload),
        "uncompressed_bytes": TOTAL,
        "format": "input A + 256 Q, addresses 6 through 13 then 0 and 5",
        "tool": "Verilator 5.053 devel rev v5.052-586-g1838b6ed0 (mod)",
        "type": "digital simulation",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def regenerate(mode, cols, plan):
    details = []
    for j, (row, data) in enumerate(intervene.challenge(mode)):
        need(
            j == row["index"] and expand(cols, plan[j]) == data,
            f"simulator disagreement {mode} case {j}",
        )
        details.append(row)
    return {"mode": mode, "cases": details, "totals": intervene.total(details)}


def record(source):
    # All canonical data comes from simulator output, before any comparisons
    # with the independently evaluated gate expressions.
    cols, plans = columnize({m: sequential.responses(m, source / m) for m in MODES})
    stream = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", mtime=0, fileobj=stream, compresslevel=9
    ) as f:
        f.write(b"".join(cols))
    compressed = stream.getvalue()
    need(restore(compressed) == cols, "compression")
    files = {
        "columns.bin.gz": compressed,
        "index.json": formatted(metadata(cols, plans, compressed)),
    }
    for m in MODES:
        files[m + ".json"] = formatted(regenerate(m, cols, plans[m]))
    files["selection.json"] = formatted(diagnosis.analyze(cols, plans))
    ROOT.mkdir(exist_ok=False)
    for name, data in files.items():
        with (ROOT / name).open("xb") as f:
            f.write(data)


def open_store(root=ROOT):
    raw = (root / "index.json").read_bytes()
    compressed = (root / "columns.bin.gz").read_bytes()
    cols = restore(compressed)
    plans = json.loads(raw)["table"]
    need(
        set(plans) == set(MODES) and all(len(plan) == 43 for plan in plans.values()),
        "run count",
    )
    need(
        formatted(metadata(cols, plans, compressed)) == raw,
        "metadata or simulation source changed",
    )
    total = 0
    results = {}
    for m in MODES:
        result = results[m] = json.loads((root / (m + ".json")).read_bytes())
        need(
            result["mode"] == m
            and result["totals"] == intervene.total(result["cases"]),
            "aggregate",
        )
        targets = json.loads(sequential.bundle(m)["sites.json"])
        for j, (case, ids) in enumerate(zip(result["cases"], plans[m], strict=True)):
            blob = expand(cols, ids)
            need(
                case["index"] == j
                and case["sha256"] == sha(blob)
                and case["target"] == (None if j == 0 else targets[j - 1]),
                "wrong data or intervention",
            )
            total += len(blob)
    need(total == TOTAL, "volume")
    return cols, plans, results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_mutually_exclusive_group()
    actions.add_argument("--record", type=Path)
    actions.add_argument("--compare", type=Path)
    actions.add_argument("--extract", type=Path)
    actions.add_argument(
        "--evaluate", action="store_true", help="recompute all inversions using Python"
    )
    args = cli.parse_args()
    if args.record:
        record(args.record)
    cols, plans, results = open_store()
    if args.extract:
        args.extract.mkdir(exist_ok=False, parents=True)
    for m in MODES:
        if args.compare:
            for ids, blob in zip(
                plans[m], sequential.responses(m, args.compare / m), strict=True
            ):
                need(expand(cols, ids) == blob, "different machine response")
        if args.extract:
            folder = args.extract / m
            folder.mkdir()
            for j, ids in enumerate(plans[m]):
                (folder / f"responses-{j}.bin").write_bytes(expand(cols, ids))
        if args.evaluate:
            need(
                formatted(regenerate(m, cols, plans[m])) == formatted(results[m]),
                "different gate results",
            )
        print(m, results[m]["totals"], flush=True)
    choice = diagnosis.analyze(cols, plans)
    need(
        formatted(choice) == (ROOT / "selection.json").read_bytes(), "selection changed"
    )
    for name, item in choice["objectives"].items():
        print(name, item["minimum"], item["inputs"])
    print(TOTAL, "restored simulation bytes. No hardware. HOLD")


if __name__ == "__main__":
    main()
