"""The three released cohorts. Return each original report in full."""

import json
import sys
import zlib
from collections import Counter
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "rtl")]
import design
import readback
import verify

RULE = "c6f4a70f9360764e1adafa9332a7b8a7991b9a95"
PLAN = "51ccc053a30c61242956508e9a5272e53b2ea1f80699a1b899e5af4e363288d4"
TOTAL = {"rtl": 27, "smoothing": 72, "panel": 216}
SEEDS = (17, 53, 97)
FILTERS = ("Direct", "Fold", "Delta", "Butterfly")
need = verify.need


def digest(raw):
    return sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
        "ascii"
    )


def decode(data):
    return json.loads(data, object_pairs_hook=verify.pairs)


def record(report):
    return {
        "map": report["map_sha256"],
        "portable": report["sha256"],
        "raw": report.get("raw_sha256") or report["original_sha256"],
        "period": report["period"],
        "text": report["text"],
    }


def order(group, case):
    return readback.NAMED[case] if group == "rtl" else FILTERS


def original():
    need(digest((HERE / "plan.md").read_bytes()) == PLAN, "protocol")
    result = {}

    def add(key, report, selected):
        group, case, name, seed = key
        need(key not in result and name in order(group, case) and seed in SEEDS, "job")
        need(digest(report["text"].encode("ascii")) == report["sha256"], "report drift")
        result[key] = {**record(report), "first": selected}

    readback.public(True)
    for is_first, src in [(True, "choices.json.z"), (False, "audit.json.z")]:
        for task, block in readback.public_file(src).items():
            for item in block["reports"]:
                a = item["answer"]
                add(("rtl", task, a["design"], a["seed"]), a, is_first)
    for group, graph, files in [
        ("smoothing", "symmetric", [("selective", True), ("deferred", False)]),
        ("panel", "mapped", [("train", None), ("held", None)]),
    ]:
        maps = verify.read(graph + ".json.z")
        for name, first in files:
            for key, rep in verify.read(name + ".json.z").items():
                ident, s = key.rsplit("-", 1)
                pair, layout = ident.rsplit("-", 1)
                need(maps[ident]["map_sha256"] == rep["map_sha256"], "unmatched map")
                verify.inspect(rep)
                add((group, pair, layout, int(s)), rep, first)
    need(
        Counter(k[0] for k in result) == TOTAL
        and sum(r["first"] is True for r in result.values()) == 53,
        "cohort",
    )
    for group, case in {k[:2] for k in result}:
        for m in order(group, case):
            for s in SEEDS:
                need((group, case, m, s) in result, "partial panel")
    return result


def job(key):
    return "-".join(map(str, key))


def archive(filename, limit=180_000_000):
    z = zlib.decompressobj()
    data = z.decompress(filename.read_bytes(), limit)
    need(z.eof and not z.unused_data, "bad compression")
    return decode(data)


def summary(rows):
    return digest(
        encode(
            {
                job(key): {k: v for k, v in rec.items() if k != "text"}
                for key, rec in rows.items()
            }
        )
    )


def pins():
    return design.pcf().encode("ascii")


if __name__ == "__main__":
    records = original()
    print(len(records), "timing reports", summary(records))
