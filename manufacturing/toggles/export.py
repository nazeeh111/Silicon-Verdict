"""Build the input atlas. Decisions and thresholds use integers before display rounding."""

import argparse
import base64
import csv
import gzip
import io
import itertools
import json
import struct
from pathlib import Path

from .shift import recount as r
from .shift.recount import require, sha

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[1] / "docs" / "toggles"
HISTORICAL = {"exchange4": ("prior", "revised"), "four": ("210", "285", "325")}
N = 65536
PPB = tuple(10**k for k in range(8))
WIDTH = struct.Struct("<9fH6B")
LABELS = (
    "incident",
    "diagonal",
    "ground",
    "lower",
    "upper",
    "midpoint",
    "seven",
    "full",
)
IDS = {
    "exchange4": ["exchange"],
    "four": ["primary-a", "primary-b", "primary-c"],
    "mixed": ["mixed"],
    "swapped": ["swapped"],
}
SCHEMA = "signed-choice/1"
PREFIX = "globalThis.signedChoiceData ??= {};globalThis.signedChoiceData."


def method_box(boxes):
    a, b = boxes[3], boxes[4]
    return (
        *boxes[:5],
        tuple((x + y) for x, y in zip(a, b, strict=True)),
        tuple(9 * x + 7 * y for x, y in zip(a, b, strict=True)),
        boxes[5],
    )


def point(first, second, scale, flips, phase, certificate, global_winner):
    moving = bool(flips)
    disp = []
    unsure = 0
    for k, (l, u) in enumerate(zip(method_box(first), method_box(second), strict=True)):
        lo, hi = l[0] - u[1], l[1] - u[0]
        require(lo <= hi, "invalid endpoints")
        if lo <= 0 <= hi:
            if lo != hi:
                unsure |= 1 << k
            disp.append(0.0)
        else:
            disp.append(
                (lo + hi) / (2 * scale * (2 if k == 5 else 16 if k == 6 else 1))
            )
    require(bool(disp[-1]) == moving and not (unsure & 130), "ambiguous decision")
    goal = 2 if disp[-1] > 0 else 0 if disp[-1] < 0 else 1
    require(
        len(certificate) == 11
        and certificate[-1] == goal
        and set(certificate) <= {goal, 1},
        "incorrect signed proof",
    )
    mask = sum(1 << i for i, v in enumerate(certificate) if v != 1)
    radius_ppm = 0
    solid = possible = 0
    if moving:
        (a, b), (c, d) = sorted((first[-1], second[-1]))
        require(0 < a <= b < c <= d, "uncertified reference")
        radius_ppm = 1e6 * ((c - b) / (c + b) + (d - a) / (d + a)) / 2
        solid = sum((c - b) * 10**9 > k * (c + b) for k in PPB)
        possible = sum((d - a) * 10**9 > k * (d + a) for k in PPB)
        require(0 <= solid <= possible <= 8, "invalid comparison radius")
    else:
        require(not any(disp) and not mask and not unsure, "incorrect unchanged word")
    return (
        *disp,
        radius_ppm,
        mask,
        solid,
        possible,
        phase,
        unsure,
        flips,
        global_winner,
    )


def emit(code, labels, records, mode, files, write):
    full = bytes(records)
    meta = {
        "schema": SCHEMA,
        "pair": code,
        "assignment": mode,
        "options": labels,
        "methods": LABELS,
        "stages": r.STAGES,
        "threshold_ppb": PPB,
        "row_bytes": WIDTH.size,
        "n": N,
        "data_sha256": sha(full),
        "inputs": files,
    }
    prefix = PREFIX.replace("Data.", "Data[") + json.dumps(code) + "]="
    output = SITE / (code + ".js")
    if write:
        block = base64.b64encode(gzip.compress(full, compresslevel=5, mtime=0)).decode()
        js = (
            prefix
            + json.dumps(
                {**meta, "payload": block}, separators=(",", ":"), sort_keys=True
            )
            + ";\n"
        )
        if not output.exists():
            with output.open("x") as fp:
                fp.write(js)
    text = output.read_text()
    require(text.startswith(prefix) and text.endswith(";\n"), "bad envelope")
    doc = json.loads(text[len(prefix) : -2])
    stream = doc.pop("payload")
    require(
        gzip.decompress(base64.b64decode(stream, validate=True)) == full
        and doc == json.loads(json.dumps(meta)),
        "different site projection",
    )
    print(code, labels, sha(full), len(text), flush=True)


def historic(mode, write):
    names = HISTORICAL[mode]
    base = HERE / "records"
    paired = HERE / "paired"
    prior = json.loads((base / (mode + "-summary.json")).read_bytes())
    signs = json.loads((paired / (mode + "-result.json")).read_bytes())
    raw = gzip.decompress((base / (mode + "-words.csv.gz")).read_bytes())
    mask = gzip.decompress((paired / (mode + "-signs.bin.gz")).read_bytes())
    inputs = [sha(raw), sha(mask)]
    pairs = list(itertools.combinations(range(len(names)), 2))
    require(
        inputs == [prior["word_records_sha256"], signs["signs_sha256"]]
        and prior["physical"] is signs["physical"] is False
        and prior["approved"]
        is prior["timing_or_energy_claim"]
        is signs["approved"]
        is False
        and sum(signs["decision"]["exact"].values()) == signs["changing"] == 65280
        and signs["n"] == N
        and signs["controls"] == 256
        and signs["false_signs"] == signs["false_winners"] == 0
        and signs["stages"] == list(r.STAGES)
        and len(mask) == N * 11 * len(pairs),
        "changed historical data",
    )
    bins = [bytearray(N * WIDTH.size) for _ in pairs]
    rows = csv.reader(io.StringIO(raw.decode()))
    header = next(rows)
    require(
        header[18:]
        == [
            f"{n}_{k}_{tip}" for n in names for tip in ("min", "max") for k in r.METHODS
        ],
        "wrong historical columns",
    )
    seen = set()
    for row in rows:
        word = int(row[0])
        require(
            word not in seen
            and word == int(row[1]) + int(row[2]) * 256
            and 0 <= word < N,
            "wrong address",
        )
        seen.add(word)
        vals = list(map(int, row[18:]))
        boxes = [
            list(zip(vals[i : i + 6], vals[i + 6 : i + 12], strict=True))
            for i in range(0, len(vals), 12)
        ]
        for idx, (i, j) in enumerate(pairs):
            offset = 11 * (word * len(pairs) + idx)
            fields = point(
                boxes[i],
                boxes[j],
                prior["units_per_fF"],
                int(row[3]),
                {"train": 0, "test": 1}[row[4]],
                mask[offset : offset + 11],
                names.index(row[14]),
            )
            WIDTH.pack_into(bins[idx], WIDTH.size * word, *fields)
    require(len(seen) == N, "word coverage")
    for code, (i, j), buf in zip(IDS[mode], pairs, bins, strict=True):
        emit(code, [names[i], names[j]], buf, mode, inputs, write)


def fresh(mode, write):
    doc, raw, _, _ = r.load(mode)
    source = bytearray(N * WIDTH.size)
    rows = csv.reader(io.StringIO(raw.decode()))
    require(next(rows) == r.HEADER, "changed fresh columns")
    counts = [0] * 8
    for i, row in enumerate(rows):
        require(i == int(row[0]), "order")
        v = list(map(int, row[20:]))
        cells = list(zip(v[::2], v[1::2], strict=True))
        signs = bytes({"0": 1, "W": 0, "E": 2}[s] for s in row[8])
        values = point(
            cells[:6],
            cells[6:],
            r.SCALE,
            255 if row[5] == "1" else 0,
            2,
            signs,
            r.SIDES.index(row[19]),
        )
        WIDTH.pack_into(source, WIDTH.size * i, *values)
        for k in range(values[10]):
            counts[k] += 1
    require(
        i == N - 1 and counts == [doc["strict_winners_at_ppb"][str(k)][0] for k in PPB],
        "shifted radius totals",
    )
    emit(
        mode,
        list(r.SIDES),
        source,
        mode,
        [sha(raw), doc["methods"]["paired"]["digest"]],
        write,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--mode", choices=IDS, nargs="+")
    opt = cli.parse_args()
    for k in opt.mode or IDS:
        if k in HISTORICAL:
            historic(k, opt.write)
        else:
            fresh(k, opt.write)
