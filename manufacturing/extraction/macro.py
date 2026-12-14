"""Extract three bound macro pairs and drawing controls. Do not modify the kits."""

import argparse
import json
from collections import Counter
from pathlib import Path
from struct import iter_unpack, pack_into

from manufacturing.density.compute import HERE as DENSITY
from manufacturing.density.place import BASE, LEVELS
from manufacturing.records import REV, TOP, digest, formatted, require

from .probe import BUILD, HERE, MAGIC, PINS, probe, setup

CASES = {
    "sv1": "diagnostics",
    "toggle_area": "diagnostics",
    "accumulator_area": "refined",
}
PINS_CASE = {
    "sv1": "78339a97e96840ffcd7b185952155eb0ddd11890b9aa0fb8ab19f2c0da86d7d4",
    "toggle_area": "4ca0e514f3300fcc1bb045263b9380ec4b55d3a2866d7d8858e11d3e3e1168f7",
    "accumulator_area": "68717a1adfb8351f45db31879ac739ea30befc60243d93688e15847b441e0bbf",
}


def reference(key):
    data = (DENSITY / CASES[key] / (key + ".json")).read_bytes()
    require(digest(data) == PINS_CASE[key], "unbound copy")
    return json.loads(data)


def controls(archived, original, filled):
    """Validate every added byte and create a third entirely in-memory view."""
    require(
        digest(original) == archived["original"]
        and digest(filled) == archived["diagnostic"],
        "source mismatch",
    )
    proof = archived["insert"]
    p, n = proof["position"], proof["length"]
    require(
        p > 0
        and n > 0
        and not n % 64
        and p + n < len(filled)
        and filled[:p] + filled[p + n :] == original,
        "non-additive copy",
    )
    extra = filled[p : p + n]
    require(digest(extra) == proof["sha256"], "different insert")
    control = bytearray(filled)
    shapes = {name: [] for name in LEVELS}
    names = {v: k for k, v in LEVELS.items()}
    for i, r in enumerate(iter_unpack(">10H10i2H", extra)):
        layer = r[4]
        require(
            layer in names
            and r[:10] == (4, 0x800, 6, 0xD02, layer, 6, 0xE02, 22, 44, 0x1003)
            and r[-2:] == (4, 0x1100),
            "invalid element",
        )
        x, y, u, v = r[10], r[11], r[14], r[15]
        require(
            x < u and y < v and r[10:20] == (x, y, x, v, u, v, u, y, x, y),
            "nonrectangular",
        )
        shapes[names[layer]].append((x, y, u, v))
        pack_into(">H", control, p + 64 * i + 14, 0)
    for layer, items in shapes.items():
        record = archived["layers"][layer]
        require(
            len(items) == record["count"]
            and digest(formatted(sorted(items))) == record["rectangles_sha256"],
            "polygon identity",
        )
    require(
        sum(a != b for a, b in zip(filled, control)) == n // 64,
        "control changed layout",
    )
    return {"bare": original, "filler": filled, "drawing": bytes(control)}


def inputs(key):
    root = BASE / "refined" if CASES[key] == "refined" else BASE
    record = reference(key)
    bare = {k: v for k, v in record.items() if k not in ("rules", "lvs")}
    require(
        (root / "receipts" / (key + ".json")).read_bytes() == formatted(bare),
        "different layout trial",
    )
    return controls(
        record,
        (root / key / "as_delivered.gds").read_bytes(),
        (root / key / "layout.gds").read_bytes(),
    )


def record(rows):
    return {
        "mode": "macro_sensitivity",
        "decision": "HOLD",
        "physical": False,
        "authorization": False,
        "tool": MAGIC,
        "technology": PINS,
        "revision": REV,
        "inputs": PINS_CASE,
        "plan": digest((HERE / "macro.md").read_bytes()),
        "stack_plan": digest((HERE / "stack.md").read_bytes()),
        "result": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk", type=Path, default=Path("build/ihp"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rc = setup(args.pdk)
    results = {}
    for key in CASES:
        results[key] = {}
        for kind, raw in inputs(key).items():
            dest = BUILD / key / kind
            row = probe(rc, raw, dest, TOP)
            counts = Counter(
                line[0]
                for line in (dest / "circuit.spice").read_text().splitlines()
                if line and line[0].isalpha()
            )
            row["elements"] = dict(counts)
            warnings = [
                s
                for s in (dest / "run.log").read_text().splitlines()
                if "error" in s.lower() or "warning" in s.lower()
            ]
            print("Signals", key, kind, warnings[:12], flush=True)
            print(
                "MACRO",
                key,
                kind,
                json.dumps(row, sort_keys=True, separators=(",", ":")),
                flush=True,
            )
            require(
                row["capacitors"] > 0
                and counts["C"] == row["capacitors"]
                and row["ext_counts"].get("node", 0) > 0,
                "empty or incomplete",
            )
            results[key][kind] = row
            (dest / "receipt.json").write_bytes(formatted(row))
    data = formatted(record(results))
    (BUILD / "macro.json").write_bytes(data)
    print("MACRO-DIGEST", digest(data), flush=True)
    if args.check:
        require(data == (HERE / "macro.json").read_bytes(), "different macro response")


if __name__ == "__main__":
    main()
