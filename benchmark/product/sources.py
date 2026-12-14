"""Authenticate external Verilog and construct three compressor schedules.

Only the exact published input digests may enter the flow. External generator
packages and upstream test or build scripts are never executed.
"""

import argparse
import json
from dataclasses import dataclass
from hashlib import sha1, sha256
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INPUTS = HERE / "inputs.json"
WORK = ROOT / "build/product"
STORE = WORK / "upstream"
DATA = HERE / "records"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(buf):
    return sha256(buf).hexdigest()


def dump(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()


def put(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as f:
        f.write(data)


def manifest():
    need(
        sha(INPUTS.read_bytes())
        == "338dd90ebd95952ec22ed05b9fd47cff07b8afe943bd6664bc530503144610dd"
        and sha((HERE / "plan.md").read_bytes())
        == "f7fe15e6d0eb7f1c26b4cab406be3a1ae06131039c42a0a45edca3414db61390",
        "source frame drift",
    )
    return json.loads(INPUTS.read_bytes())


def check(raw, pin):
    need(
        len(raw) == pin["bytes"]
        and sha(raw) == pin["sha256"]
        and sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        == pin["blob"],
        "external blob mismatch",
    )


def upstream(cache=STORE, fetch=False):
    result = {}
    for slug, entry in manifest().items():
        base = (
            "https://raw.githubusercontent.com/"
            + entry["repository"]
            + "/"
            + entry["commit"]
            + "/"
        )
        for name, pin in entry["files"].items():
            path = cache / slug / pin["path"]
            if not path.exists() and fetch:
                with urlopen(base + pin["path"], timeout=50) as f:
                    raw = f.read(pin["bytes"] + 1)
                check(raw, pin)
                put(path, raw)
            raw = path.read_bytes()
            check(raw, pin)
            result[name] = raw.decode("ascii")
    need(len(result) == 18, "inputs")
    return result


PUBLISHED = tuple(sorted(manifest()["ariths-gen"]["files"]))
GROUPS = {
    "operator": ("booth", "direct"),
    "published": PUBLISHED,
    "proposed": ("arrival", "locality", "prefix"),
}
LABELS = tuple(sorted(label for names in GROUPS.values() for label in names))
HEAD = "module dut(input [7:0] a, b, output [15:0] y);"


@dataclass(frozen=True, order=True)
class Bit:
    ready: int
    expr: str


ZERO = Bit(0, "1'b0")


class Net:
    def __init__(self):
        self.lines = [HEAD]

    def gate(self, u, op, v):
        if u == ZERO or v == ZERO:
            return ZERO if op == "&" else (v if u == ZERO else u)
        name = f"n{len(self.lines):04}"
        self.lines.append(f"  wire {name} = {u.expr} {op} {v.expr};")
        return Bit(max(u.ready, v.ready) + (2 if op == "^" else 1), name)

    def full(self, a, b, c):
        p = self.gate(a, "^", b)
        return self.gate(p, "^", c), self.gate(
            self.gate(a, "&", b), "|", self.gate(p, "&", c)
        )

    def initial(self, rows):
        cols = [[] for _ in range(16)]
        for y in rows:
            for x in range(8):
                cols[x + y].append(self.gate(Bit(0, f"a[{x}]"), "&", Bit(0, f"b[{y}]")))
        return cols

    def reduce(self, cols):
        # A late carry can occupy the last XOR input without delaying the first.
        for idx, col in enumerate(cols):
            while len(col) > 2:
                col.sort()
                sum_bit, carry = self.full(*col[:3])
                col[:3] = [sum_bit]
                if idx < 15:
                    cols[idx + 1].append(carry)
        return cols

    def finish(self, cols, prefix):
        pairs = [tuple(sorted(c + [ZERO] * (2 - len(c)))) for c in cols]
        if not prefix:
            carry = ZERO
            bits = []
            for x, y in pairs:
                value, carry = self.full(x, y, carry)
                bits.append(value)
            return bits
        # Inclusive group generate/propagate over 2, 4, 8 and 16 positions.
        p = [self.gate(a, "^", b) for a, b in pairs]
        g = [self.gate(a, "&", b) for a, b in pairs]
        orig = list(p)
        for d in [1, 2, 4, 8]:
            g = g[:d] + [
                self.gate(g[i], "|", self.gate(p[i], "&", g[i - d]))
                for i in range(d, 16)
            ]
            p = p[:d] + [self.gate(p[i], "&", p[i - d]) for i in range(d, 16)]
        return [
            self.gate(v, "^", c) for v, c in zip(orig, [ZERO] + g[:-1], strict=True)
        ]

    def render(self, kind):
        need(kind in GROUPS["proposed"], "schedule")
        if kind == "locality":
            first = self.reduce(self.initial(range(4)))
            second = self.reduce(self.initial(range(4, 8)))
            table = [x + y for x, y in zip(first, second, strict=True)]
        else:
            table = self.initial(range(8))
        out = self.finish(self.reduce(table), kind == "prefix")
        return "\n".join(
            [
                *self.lines,
                *(f"  assign y[{i}] = {bit.expr};" for i, bit in enumerate(out)),
                "endmodule",
                "",
            ]
        )


def render(inputs, label):
    need(label in LABELS, "unregistered label")
    if label in PUBLISHED:
        source = inputs[label]
        call = f"{label} impl (.a(a),.b(b),.{label}_out(y));"
    elif label in GROUPS["operator"]:
        source = inputs["mul"]
        call = "mul #(.DW(8),.OW(16)) impl (.a(a),.b(b),.out(y));"
    else:
        return Net().render(label)
    return "\n".join([source, HEAD, "  " + call, "endmodule", ""])


def table(cache=STORE, fetch=False):
    raw = upstream(cache, fetch)
    forms = {name: render(raw, name) for name in LABELS}
    need(
        len(forms) == 22
        and len(set(forms.values())) == 21
        and forms["booth"] == forms["direct"],
        "source identity",
    )
    return forms


def command():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=STORE)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    for k, src in table(args.cache, args.fetch).items():
        buf = src.encode()
        if args.export:
            put(args.export / (k + ".v"), buf)
        print(sha(buf), k)


if __name__ == "__main__":
    command()
