"""Export a self-contained display of the two dated grids and observed pin bytes."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..space import slots
from . import layout, panel
from .writes import archive, certify

HERE = Path(__file__).resolve().parent
VIEWS = HERE / "view"
PAGE = HERE.parents[2] / "docs/shuttle/index.html"


def inventory(table, dim, disabled):
    w, h = dim
    require(len(table) == w * h, "invalid shape")
    return {
        "rows": ["".join(table[x, y] for x in range(w)) for y in range(h)],
        "inactive": sorted(disabled),
    }


def inputs():
    previous, raw, _ = slots.m.read()
    then = slots.m.orient(raw, *slots.resolve(slots.controls()))
    page, now = layout.read()
    anchors, screen = layout.estimate()
    require(
        formatted(screen) == layout.SCREEN.read_bytes()
        and anchors == layout.ANCHORS.read_bytes(),
        "unexpected screen",
    )
    old = inventory(then, (16, 24), slots.m.MISSING)
    latest = inventory(now, (20, 28), layout.INACTIVE)
    for metadata, record in ((previous, old), (page, latest)):
        record["when"] = metadata["observed_minute_utc"]
        record["free"] = metadata["available"]
        record["pcbs"] = metadata["subsidized_pcbs_available"]
    costs = {str(v[0]): v[4] for v in page["prices_eur"]}
    costs["14"] = costs["8"] + 6 * 80
    return {
        "old": old,
        "latest": latest,
        "costs": costs,
        "panel": panel.ADDRESSES,
        "inputHash": layout.MAP,
        "decision": "HOLD",
        "assigned": False,
        "devices": 0,
    }


def faults():
    archive_data = archive.offline()
    data = archive_data["routed"]["captures.bin"]
    result = {}
    queries = certify.verify_matrix()
    offset = 0
    for step in certify.PASSES:
        is_fault = step.startswith("alias_")
        for (addr, i), ref in certify.original().items():
            if is_fault and addr not in (291, 355):
                continue
            if step in ("complete", "alias_complete"):
                n = 8 if addr not in (291, 355) else 32
            elif step.endswith("minimum"):
                # These spans play no role in the display. We only need their
                # lengths to index the following captures.
                n = len(queries.get((addr, i), ()))
            else:
                n = 0
            start = offset
            offset += 4 + n + 2 * len(ref)
            if not step.endswith("complete") or addr not in (291, 355):
                continue
            command = data[start]
            if command not in (132, 138):
                continue
            sample = result.setdefault(str(i), {}).setdefault(str(addr), {})
            raw = data[start:offset]
            post = raw[n + 4 : n + 4 + len(ref)]
            require(post == raw[-len(ref) :], "unstable read")
            sample["swapped" if is_fault else "clean"] = {
                "offset": start,
                "cmd": command,
                "before": raw[2 : 2 + n].hex(),
                "after": post[:32].hex(),
                "mode": post[37],
            }
    require(offset == len(data) and len(result) == 4, "data length or trial set")
    return {"trials": result, "digest": digest(data)}


def export():
    body = json.dumps({**inputs(), **faults()}, sort_keys=True, separators=(",", ":"))
    require("<" not in body, "unsafe JSON")
    markup = (VIEWS / "page.html").read_text()
    for tag, part in (
        ("DATA", body),
        ("STYLE", (VIEWS / "style.css").read_text()),
        ("CORE", (VIEWS / "logic.js").read_text()),
        ("PAGE", (VIEWS / "page.js").read_text()),
    ):
        mark = "@@" + tag + "@@"
        require(markup.count(mark) == 1 and "</script" not in part, "invalid template")
        markup = markup.replace(mark, part.strip())
    return markup.encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    data = export()
    if args.write:
        PAGE.parent.mkdir(exist_ok=True, parents=True)
        PAGE.write_bytes(data)
    require(PAGE.read_bytes() == data, "stale interactive map")
    print(
        len(data),
        "bytes",
        digest(data),
        "verified offline. No physical sites or assignment. HOLD",
    )
