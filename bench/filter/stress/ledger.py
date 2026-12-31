"""Verify the two extractions against the old reports and recover every envelope."""

import argparse
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as cat
import extract
import packed
import sdf

need = cat.need
SOURCES = "19daeb6e375e8e8b2880b1f81762aa4a3cd42a9219e9e81e304ed0dc28b18e09"
LOCK = {
    "rtl": (
        "b7bbc44c474d5afe54698ff57ae8783ae4cd9a69a8ba1b44cff63e5ddb98d4ba",
        "1ab02682c953a8283c6865fa1810861ce50d52f88bd41a8effddb7be213ef718",
    ),
    "smoothing": (
        "ff88ed3de30b3d7ccaed8123600bd40131e26ee51ef98c8af4bbc315e076db58",
        "c364da42c33c008553a1bb21b883c6358f4dba50ac6c6819f053dbf81608feb8",
    ),
    "panel": (
        "af5d0c21714ea2981e34718b7fe38663aeea5ff3eeecc930f570da8bc11bd3a3",
        "770e7325de446fae99b3a5cd01f81d989fe0b74a9555dd70a45a5ef4ca3c1b4f",
    ),
}


def files(group):
    graphs = cat.archive(HERE / (group + ".json.z"))
    shapes = cat.archive(HERE / (group + "-pins.json.z"))
    need(
        set(graphs) == set(shapes) and len(shapes) == cat.TOTAL[group], "graph coverage"
    )
    need(
        tuple(cat.digest(cat.encode(x)) for x in (graphs, shapes)) == LOCK[group],
        "graph archive changed",
    )
    return graphs, shapes


def linked(key, original, row, second):
    text = row["sdf"]
    cells = second["cells"]
    request = row["request"]
    need("22c5adf4" in request["tool"], "tool revision")
    need(
        request
        == {
            "name": cat.job(key),
            "argv": extract.invoke(key[-1]),
            "map": original["map"],
            "pins": cat.digest(cat.pins()),
            "tool": request["tool"],
            "expected": original["portable"],
        },
        "request drift",
    )
    first = {k: v for k, v in row.items() if k != "sdf"}
    need(
        first
        == {
            "request": request,
            "raw_sha256": original["raw"],
            "original_bytes_equal": True,
            "text_sha256": original["portable"],
            "sdf_sha256": cat.digest(text.encode("ascii")),
        },
        "old report mismatch",
    )
    need(
        second["first_sha256"] == cat.digest(cat.encode(first))
        and second["argv"] == [*request["argv"], "--write", "placed.json"]
        and second["compact_sha256"] == cat.digest(cat.encode(cells)),
        "placement identity",
    )
    return text, cells


def reduce_job(text, cells, report, first):
    primary, full = sdf.analyze(text, report, cells)
    dead = packed.expect(cells)[-1]
    return {
        "initial": first,
        "nominal": list(primary),
        "segments": [list(k) for k in full],
        "idle": dict(Counter(pin for _, pin in dead)),
    }


def build():
    rows = cat.original()
    need(cat.summary(rows) == SOURCES, "timing manifest")
    out = {}
    for group in cat.TOTAL:
        graphs, shapes = files(group)
        by_task = {}
        counts = Counter()
        starts = Counter()
        for key in sorted(k for k in rows if k[0] == group):
            rec = rows[key]
            tag = cat.job(key)
            _, task, name, seed = key
            try:
                text, cells = linked(key, rec, graphs[tag], shapes[tag])
                item = reduce_job(text, cells, rec["text"], rec["first"])
            except (ValueError, KeyError, IndexError, TypeError) as e:
                raise ValueError("Hold " + tag + " - " + str(e)) from e
            by_task.setdefault(task, {}).setdefault(name, {})[str(seed)] = item
            counts[len(item["segments"])] += 1
            starts.update(item["idle"])
        print(
            group,
            len(by_task),
            "tasks, segments",
            dict(sorted(counts.items())),
            "inactive pins",
            dict(starts),
            flush=True,
        )
        out[group] = by_task
    return out


def same(name, data, first):
    raw = cat.encode(data)
    dest = HERE / name
    if first:
        with dest.open("xb") as stream:
            stream.write(raw)
    need(dest.read_bytes() == raw, "changed " + name)
    print("Checked", name, cat.digest(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--first", action="store_true")
    opts = cli.parse_args()
    matrix = build()
    same("paths.json", matrix, opts.first)
