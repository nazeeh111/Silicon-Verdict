"""Compare a native Linux implementation with a separately specified archive."""

import argparse
import base64
import json
import platform
import re
from pathlib import Path

from ....check import MODES, formatted, need, sha
from . import record, synthesis

PLAN = "2d69d25e29893b34a47ba8b6b1b18da9eb798b09e0f9967ceee1f06e6fcf461f"
LINUX = {
    "four": "7f838ad834ac1ffbe8c6286b741387d70c0314be64657a453005aa3b024fa4e4",
    "exchange4": "54759a77440c2f86eba29a8154d1ee1b606108cabf97ef863e636b3ee24cf8bb",
}
ROUTES = {
    "four": (1634, "31.11678", "41.74320"),
    "exchange4": (1657, "32.73429", "43.32380"),
}


def validate(mode, files):
    need(sha((synthesis.HERE / "platform-plan.md").read_bytes()) == PLAN, "host plan")
    pin = json.loads(files["mapped-record.json"])
    f = pin["timing"]["clock_estimates_mhz"]
    need(
        pin["mode"] == mode
        and sha(files["image.bin"]) == pin["image"] == LINUX[mode]
        and pin["decoded"] == sha(files["post.v"])
        and (pin["timing"]["cells"], format(f["CLK"], ".5f"), format(f["BURST"], ".5f"))
        == ROUTES[mode],
        "unexpected Linux route",
    )
    return pin


def produce(mode, work):
    need(platform.system() == "Linux" and platform.machine() == "x86_64", "native host")
    root = work / "mapping"
    synthesis.hardware(mode, root)
    validate(
        mode,
        {
            k: (root / k).read_bytes()
            for k in ("image.bin", "post.v", "mapped-record.json")
        },
    )
    synthesis.observe(mode, root)
    raw = {name: (root / name).read_bytes() for name in record.OBSERVED}
    raw["route.json"] = record.safe_route((root / "route.json").read_bytes())
    doc = validate(mode, raw)
    blob = record.archive(raw, observations=True)
    need(record.read(blob, observations=True) == raw, "Linux transport")
    synthesis.put(work, "observed.tar.gz", blob)
    print(formatted(doc).decode("ascii"), flush=True)
    return blob


def lines(mode, blob):
    """Allow reassembly via the public job log when the artifact expires."""
    data = base64.b64encode(blob).decode("ascii")
    pieces = [data[k : k + 3456] for k in range(0, len(data), 3456)]
    digest = sha(blob)
    return [
        f"RouteObservation {mode} {digest} {j} {len(pieces)} {part}"
        for j, part in enumerate(pieces, 1)
    ]


def restore(mode, content):
    chunks = {}
    for row in content.splitlines():
        if "RouteObservation " not in row:
            continue
        key = row[row.index("RouteObservation ") :]
        m = re.fullmatch(
            r"RouteObservation (four|exchange4) ([0-9a-f]{64}) (\d+) (\d+) ([a-zA-Z0-9+/=]{1,3456})",
            key,
        )
        need(m and m[1] == mode and int(m[3]) not in chunks, "bad or repeated part")
        chunks[int(m[3])] = key
    ordered = [chunks.get(j) for j in range(1, len(chunks) + 1)]
    need(ordered and all(ordered) and len(ordered) < 80, "missing part")
    data = base64.b64decode("".join(k.split()[-1] for k in ordered), validate=True)
    need(ordered == lines(mode, data), "corrupt part")
    raw = record.read(data, observations=True)
    validate(mode, raw)
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--restore", type=Path)
    ap.add_argument("--emit", action="store_true")
    args = ap.parse_args()
    args.dest.mkdir(parents=True, exist_ok=False)
    if args.restore is not None:
        result = restore(args.mode, args.restore.read_text())
        synthesis.put(args.dest, "observed.tar.gz", result)
        folder = args.dest / "mapping"
        folder.mkdir()
        for k, v in record.read(result, observations=True).items():
            synthesis.put(folder, k, v)
    else:
        result = produce(args.mode, args.dest)
    if args.emit:
        print("\n".join(lines(args.mode, result)), flush=True)
    print(
        args.mode, "observed", len(result), sha(result), "simulation only", flush=True
    )
