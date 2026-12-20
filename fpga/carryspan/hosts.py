"""Preserve host differences while testing the same wire contracts.

The two local images were packed on macOS. The public Linux replay must
decode the stored bytes again. No physical source is inferred.
"""

import argparse
import json
import re
from pathlib import Path

from firmware import carryspan as wire
from manufacturing.records import digest, formatted, require

from . import build, check, signed

ROOT = build.HERE / "mac"
IMAGES = {
    "carryspan": "278912befe8afd110da0292a9bd051f63f043fc19fc31fdca6e9aeadb154c63b",
    "carryflipspan": "516d9e7256a116493a14dea6787d3d1b0662151343ac8fb347a8076173da7e96",
}


def normalize(mode, folder):
    """Read prior Mac mapping and session logs. Keep all routed timing numbers."""
    raw = (folder / "route.json").read_bytes()
    cleaned, n = re.subn(
        rb'/Users/[^/"\s]+/[^" \n]+?/share/yosys/', b"share/yosys/", raw
    )
    require(
        n == {"carryspan": 24, "carryflipspan": 27}[mode] and b"/Users/" not in cleaned,
        "tool paths",
    )
    route = json.loads(cleaned)
    require(build.timing(json.loads(raw)) == build.timing(route), "clock change")
    image = (folder / "controller.bin").read_bytes()
    require(
        image == (folder / "again.bin").read_bytes() and digest(image) == IMAGES[mode],
        "local image drift",
    )
    sources = build.sources(mode)
    require(
        all((folder / name).read_bytes() == v for name, v in sources.items()),
        "source change",
    )
    clock = build.inspect_top(
        json.loads((folder / "mapped.json").read_bytes())["modules"][build.TOP]
    )
    sessions, pins = build.requests(mode)

    def read(name, expected, signature):
        return build.parsed((folder / name).read_text(), expected, signature)

    rows = read(
        "session.log", build.responses(mode, sessions), "PASS session=544 controls=9"
    )
    expected = build.responses(mode, [*pins, pins[-1]])
    rtl = read("test-rtl.log", expected, "PASS pins=10 controls=5")
    canon = json.loads((check.ROOT / mode / "frames.json").read_bytes())
    require(
        rows == canon["sessions"] and rtl == canon["logic"], "different host replies"
    )
    partial = (folder / "test-decoded.log").read_bytes()
    seen = False
    if partial and b"PASS pins=10 controls=5" in partial:
        require(
            read("test-decoded.log", expected, "PASS pins=10 controls=5") == rtl,
            "decoded pin test",
        )
        seen = True
    data = {
        "schema": "sv-mac-board-1",
        "layout": mode,
        "source_host": "macOS",
        "physical": False,
        "approved": False,
        "image": digest(image),
        "top": clock,
        "estimates": build.timing(route),
        "raw_route": digest(raw),
        "redacted": n,
        "route": digest(cleaned),
        "sources": {s: digest(v) for s, v in sources.items()},
        "session_rows": digest(formatted(rows)),
        "rtl_rows": digest(formatted(rtl)),
        "original_decoded_test_complete": seen,
    }
    return {
        "controller.bin": image,
        "route.json": cleaned,
        "summary.json": formatted(data),
    }


def inspect(mode):
    folder = ROOT / mode
    blob = (folder / "controller.bin").read_bytes()
    r = json.loads((folder / "summary.json").read_bytes())
    route = (folder / "route.json").read_bytes()
    origin = {k: (check.ROOT / mode / k).read_bytes() for k in build.ARTIFACTS}
    linux = check.audit(mode, origin)
    logged = json.loads(origin["frames.json"])
    require(
        r["layout"] == mode
        and r["physical"] is r["approved"] is False
        and r["source_host"] == "macOS"
        and r["original_decoded_test_complete"] is (mode == "carryspan")
        and r["image"]
        == digest(blob)
        == IMAGES[mode]
        != linux["files"]["controller.bin"]
        and r["route"] == digest(route)
        and r["sources"] == linux["sources"]
        and r["top"] == linux["top"]
        and r["session_rows"] == digest(formatted(logged["sessions"]))
        and r["rtl_rows"] == digest(formatted(logged["logic"]))
        and r["estimates"] == build.timing(json.loads(route))
        and r["estimates"]["cells"] == linux["route"]["cells"]
        and b"/Users/" not in route,
        "local report change",
    )
    print(
        mode,
        "clock estimates",
        linux["route"]["clock_estimate_mhz"],
        r["estimates"]["clock_estimate_mhz"],
        flush=True,
    )
    return blob


def bank(mode):
    rows = signed.vectors(mode)
    _, pins = build.requests(mode)
    return [*build.responses(mode, pins), *rows]


def report(mode, observed):
    expected = bank(mode)
    require(observed == expected + [expected[-1]], "changed response")
    for a, b in observed:
        wire.verify(mode, bytes.fromhex(a), bytes.fromhex(b))
    return {
        "schema": "sv-other-host-pins-1",
        "mode": mode,
        "physical": False,
        "approved": False,
        "image_host": "macOS",
        "image": IMAGES[mode],
        "simulation": "decoded UP5K",
        "control_count": 5,
        "after_reset": 1,
        "replies": observed,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=IMAGES)
    parser.add_argument("--local", type=Path, help="recheck a previous build directory")
    parser.add_argument("--collect", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    m = args.mode
    if args.local:
        for filename, value in normalize(m, args.local / m).items():
            path = ROOT / m / filename
            if args.collect and not path.exists():
                path.parent.mkdir(exist_ok=True, parents=True)
                with path.open("xb") as f:
                    f.write(value)
            require(value == path.read_bytes(), "different host records")
    stored = inspect(m)
    if args.test:
        out = signed.timing.REPORTS
        folder = Path("build/replay-mac") / m
        replies = signed.replay_image(m, folder, bank(m), stored)
        out.mkdir(parents=True, exist_ok=True)
        with (out / (m + "-mac.json")).open("xb") as f:
            f.write(formatted(report(m, replies)))
        print("::notice title=Mac image pin replay::", m, len(replies))
