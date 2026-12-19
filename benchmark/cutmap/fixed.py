"""Fixed cohort and checked byte expressions for the CPU cost transfer."""

import hashlib
import itertools
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLAN = "bd45d8aa50e8fe3bd08ac1db53f94336481b53fdf84cf2d06aba49ce461deb71"
REV = "9178311d2f2054710aae9ed9b7802131a7d85973"
TRACE = "4b6f5437986e57ada72abc386c2e08776866a7ef"
BINDING = "452f89f9413f82e217f1800d64b358b04cf63da11dcc8a189f802cc4bb5eaddd"
SOURCE = HERE / "upstream"
WORK = ROOT / "build/cutmap"
ISSUE = HERE / "issue.json.gz"
ISSUED = "ba70d7ffe2e6017f9ffd89ebbd646703078ee60bb419b8a10e291124ec3b659b"
LABELS = ("direct", "signed", "joint", "parity", "zero", "float", "quantized")
AI = LABELS[-3:]
HEAD = "module dut(input [7:0] a, b, output [7:0] y);\n"
FRAME = tuple(itertools.combinations(range(65, 128, 2), 2))
CONTROLS = ((1, 1), (1, -1))


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def clean(value):
    return (
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()


def verify_sources():
    check(sha((HERE / "plan.md").read_bytes()) == PLAN, "different plan")
    raw = (SOURCE / "source.json").read_bytes()
    check(sha(raw) == BINDING, "implementation manifest")
    m = json.loads(raw)
    check(m["revision"] == TRACE and m["model"] == "cover", "wrong project version")
    for path, v in m["files"].items():
        if v["stored"]:
            blob = (SOURCE / Path(path).name).read_bytes()
            check(
                sha(blob) == v["sha256"] and len(blob) == v.get("bytes", len(blob)),
                "different upstream file " + path,
            )
    f = json.loads((SOURCE / "policy42.json").read_bytes())["weights"]
    q = json.loads((SOURCE / "int8.json").read_bytes())
    scale = q["scale"]
    check(
        len(f) == len(q["weights"]) == 132
        and all(math.isfinite(t) for t in f)
        and max(map(abs, f)) / 127 == scale
        and [round(t / scale) for t in f] == q["weights"],
        "quantized release",
    )
    return {
        "zero": [0.0] * 132,
        "float": f,
        "quantized": [v * scale for v in q["weights"]],
    }


def task(x, y):
    if (x, y) in CONTROLS:
        return "plus" if y == 1 else "minus"
    check((x, y) in FRAME, "invalid filter")
    return f"k{x}x{y}"


def draw():
    check(len(FRAME) == 496, "frame size")
    candidates = sorted(
        FRAME, key=lambda t: (sha(f"SV-cut-v1|{t[0]}|{t[1]}".encode()), t)
    )
    return candidates[:16], candidates[16:96]


def direct(x, y):
    expr = ("a + b" if y == 1 else "a - b") if x == 1 else f"8'd{x}*a + 8'd{y}*b"
    return HEAD + f"assign y = {expr};\nendmodule\n"


def selection(rows):
    sample, pool = draw()
    check(
        set(rows) == {task(*p) for p in [*sample, *pool, *CONTROLS]},
        "unaccounted screen",
    )

    def key(pair):
        r = rows[task(*pair)]["covers"]
        a = r["quantized"]["units"] - r["zero"]["units"]
        d = r["quantized"]["depth"] - r["zero"]["depth"]
        return (a * d >= 0, -abs(a), -abs(d))

    stress = sorted(pool, key=key)[:8]
    return {
        group: [task(*p) for p in pairs]
        for group, pairs in (
            ("sample", sample),
            ("stress", stress),
            ("controls", CONTROLS),
        )
    }, sum(key(p)[0] is False for p in pool)
