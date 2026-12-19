"""Independent, two-state arithmetic check of the 261 held-out Verilog texts.

Use only the Python standard library. The accepted syntax is deliberately
closed. Unknown syntax, free variables and redefinitions fail the check.
See bitproof.md for the variable order, recurrence and trust boundary.
"""

import argparse
import base64
import json
import re
import zlib
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREDICTIONS = "de6b6fe4767a60c4037536956075e2250ba77784140b7f9361f137ec60a1292c"
SOURCE = HERE.parents[1] / "docs/carry/sources.js"
TERMINAL = 1000
COEFFICIENT = {"add": 1, "sub": -1, "cin": 1, "addsub": 1, "fir3": 3, "fir5": 5}
CONTROL = {"cin": "cin", "addsub": "sub"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def task(name):
    m = re.fullmatch(r"(add|sub|cin|addsub|fir3|fir5)-([1-9][0-9]?)", name)
    require(m and 2 <= int(m[2]) <= 80, "unknown arithmetic task")
    return m[1], int(m[2])


class Diagram:
    """Reduced ordered binary decision diagrams shared by both sides of a test."""

    def __init__(self):
        self.nodes = [(TERMINAL, 0, 0), (TERMINAL, 1, 1)]
        self.unique = {}
        self.memo = {}

    def node(self, var, lo=0, hi=1):
        if lo == hi:
            return lo
        require(0 <= var < min(self.nodes[lo][0], self.nodes[hi][0]), "variable order")
        key = (var, lo, hi)
        if key not in self.unique:
            require(len(self.nodes) < 1_000_000, "diagram budget")
            self.unique[key] = len(self.nodes)
            self.nodes.append(key)
        return self.unique[key]

    def gate(self, op, x, y):
        # Only the three commutative two-input gates below are used.
        if x > y:
            x, y = y, x
        if x == y:
            return 0 if op == "^" else x
        if x == 0:
            return 0 if op == "&" else y
        if x == 1 and op != "^":
            return 1 if op == "|" else y
        key = (op, x, y)
        if key in self.memo:
            return self.memo[key]
        i, xl, xh = self.nodes[x]
        j, yl, yh = self.nodes[y]
        if i < j:
            yl = yh = y
        if j < i:
            xl = xh = x
        result = self.node(min(i, j), self.gate(op, xl, yl), self.gate(op, xh, yh))
        self.memo[key] = result
        return result

    def evaluate(self, root, assignment):
        while root > 1:
            v, lo, hi = self.nodes[root]
            root = hi if (assignment >> v) & 1 else lo
        return root

    def witness(self, nonzero):
        require(nonzero != 0, "no witness")
        value = 0
        while nonzero > 1:
            var, lo, hi = self.nodes[nonzero]
            if lo:
                nonzero = lo
            else:
                value |= 1 << var
                nonzero = hi
        return value


def specification(d, op, n):
    """Bit k of a + m*b + initial, using integer floor division including m<0."""

    @lru_cache(None)
    def bit(k, i, m, rem):
        def advance(total):
            # Emit column k before shifting to column k+1.
            return total % 2 if i == k else bit(k, i + 1, m, total // 2)

        def branch(a):
            return d.node(2 * i + 2, advance(rem + a), advance(rem + a + m))

        return d.node(2 * i + 1, branch(0), branch(1))

    roots = []
    for k in range(n):
        root = bit(k, 0, COEFFICIENT[op], 0)
        if op == "cin":
            root = d.node(0, root, bit(k, 0, 1, 1))
        if op == "addsub":
            root = d.node(0, root, bit(k, 0, -1, 0))
        roots.append(root)
    bit.cache_clear()
    return roots


def plus(d, a, b, carry=0):
    out = []
    for x, y in zip(a, b, strict=True):
        xy = d.gate("^", x, y)
        out.append(d.gate("^", xy, carry))
        carry = d.gate("|", d.gate("&", x, y), d.gate("&", xy, carry))
    return out


def implementation(d, op, n, source):
    """Closed parser for the byte-exact Verilog dialect issued for this study."""
    ctl = CONTROL.get(op)
    extra = ", input " + ctl if ctl else ""
    bus = f"[{n - 1}:0]"
    header = f"module top(input {bus} a,b{extra}, output {bus} y);"
    lines = source.split("\n")
    require(lines[0] == header and lines[-2:] == ["endmodule", ""], "module or ports")
    a = [d.node(2 * i + 1) for i in range(n)]
    b = [d.node(2 * i + 2) for i in range(n)]
    control = d.node(0) if ctl else None

    def neg(v):
        return [d.gate("^", i, 1) for i in v]

    def shift(s):
        return ([0] * s + b)[:n]

    def scale(s):
        return plus(d, b, shift(s))

    body = lines[1:-2]
    if len(body) == 1:
        line = body[0]
        if line == "assign y = a+b;":
            return plus(d, a, b)
        if line == "assign y = a-b;":
            return plus(d, a, neg(b), 1)
        if line == "assign y = a+b+cin;" and ctl == "cin":
            return plus(d, a, b, control)
        if line == "assign y = sub ? a-b : a+b;" and ctl == "sub":
            return [
                d.node(0, lo, hi)
                for lo, hi in zip(plus(d, a, b), plus(d, a, neg(b), 1), strict=True)
            ]
        m = re.fullmatch(r"assign y = a \+ b \+ \(b << ([12])\);", line)
        require(m, "direct expression")
        return plus(d, plus(d, a, b), shift(int(m[1])))
    require(
        len(body) >= 6
        and body[1:4]
        == [f"wire {bus} z = a ^ t;", f"wire {bus} g = a & t;", f"wire {bus} c;"]
        and body[-1] == "assign y = z ^ c;",
        "bus logic",
    )
    lead = f"wire {bus} t = "
    if body[0] == lead + "b;":
        t = b
    elif body[0] == lead + "~b;":
        t = neg(b)
    elif body[0] == lead + "b ^ {" + str(n) + "{sub}};" and ctl == "sub":
        t = [d.gate("^", x, control) for x in b]
    elif body[0] in (lead + "b + (b << 1);", lead + "b + (b << 2);"):
        t = scale(int(body[0][-3]))
    else:
        raise ValueError("second operand")
    seeds = {"assign c[0] = 1'b0;": 0, "assign c[0] = 1'b1;": 1}
    if ctl:
        seeds[f"assign c[0] = {ctl};"] = control
    require(body[4] in seeds, "carry input")
    net = {"c[0]": seeds[body[4]]}
    for i in range(n):
        net[f"z[{i}]"] = d.gate("^", a[i], t[i])
        net[f"g[{i}]"] = d.gate("&", a[i], t[i])

    signals = r"(?:[gz]\[[0-9]+\]|[gp]_[0-9]+_[0-9]+|c\[[0-9]+\])"
    for line in body[5:-1]:
        record = re.fullmatch(
            r"(?:wire ([gp]_[0-9]+_[0-9]+)|assign (c\[([1-9][0-9]*)\])) = (.+);", line
        )
        require(record, "unknown statement")
        dest = record[1] or record[2]
        require(dest not in net and (not record[2] or int(record[3]) < n), "bad driver")
        prop = re.fullmatch(f"({signals}) & ({signals})", record[4])
        gen = re.fullmatch(rf"({signals}) \| \(({signals}) & ({signals})\)", record[4])
        match = prop or gen
        require(
            match and all(s in net for s in match.groups()),
            "undefined input or expression",
        )
        args = [net[s] for s in match.groups()]
        value = d.gate("&", args[-2], args[-1])
        net[dest] = d.gate("|", args[0], value) if gen else value
    require(all(f"c[{i}]" in net for i in range(n)), "undriven carry")
    return [d.gate("^", net[f"z[{i}]"], net[f"c[{i}]"]) for i in range(n)]


def evaluate(d, roots, assignment):
    return sum(d.evaluate(root, assignment) << k for k, root in enumerate(roots))


def difference(d, expected, actual):
    for k, (want, got) in enumerate(zip(expected, actual, strict=True)):
        if want != got:
            witness = d.witness(d.gate("^", want, got))

            def bits(offset, value=witness):
                return sum(
                    ((value >> (2 * i + offset)) & 1) << i for i in range(len(expected))
                )

            return {
                "bit": k,
                "a": bits(1),
                "b": bits(2),
                "control": witness & 1,
                "expected": evaluate(d, expected, witness),
                "actual": evaluate(d, actual, witness),
            }
    return None


def unique(items):
    result = dict(items)
    require(len(items) == len(result), "duplicate key")
    return result


def catalog(source=SOURCE):
    locked = (HERE / "predictions.json").read_bytes()
    require(sha256(locked).hexdigest() == PREDICTIONS, "forecast revision")
    tasks = json.loads(locked, object_pairs_hook=unique)["tasks"]
    code = source.read_bytes()
    prefix = b"globalThis.SV_CARRY_SOURCE="
    require(
        code.startswith(prefix) and code.endswith(b";\n") and len(code) < 500_000,
        "source format",
    )
    content = json.loads(code[len(prefix) : -2], object_pairs_hook=unique)
    require(len(tasks) == 24 and set(content) == set(tasks), "task coverage")
    out = {}
    for case, record in sorted(tasks.items()):
        task(case)
        decoder = zlib.decompressobj(31)
        raw = decoder.decompress(
            base64.b64decode(content[case], validate=True), 1_000_000
        )
        require(
            decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
            "source stream",
        )
        files = json.loads(raw, object_pairs_hook=unique)
        require(set(files) == set(record["sources"]), "program coverage")
        for name, verilog in files.items():
            require(
                re.fullmatch("[a-z0-9]+", name)
                and sha256(verilog.encode("ascii")).hexdigest()
                == record["sources"][name],
                "different Verilog source",
            )
        out[case] = files
    require(sum(map(len, out.values())) == 261, "frame size")
    return out


def verify(cases):
    words = bits = peak = 0
    for case, files in cases.items():
        op, n = task(case)
        d = Diagram()
        expected = specification(d, op, n)
        for name, rtl in files.items():
            actual = implementation(d, op, n, rtl)
            w = difference(d, expected, actual)
            require(w is None, f"arithmetic mismatch {case}/{name} {w}")
            words += 1
            bits += n
        peak = max(peak, len(d.nodes))
        print(case, len(files), "programs", n * len(files), "output bits", flush=True)
    print(
        f"Two-state equivalence for {words} programs, {bits} output bits, peak {peak} nodes"
    )
    return words, bits


def export(folder, cases):
    folder.mkdir(parents=True, exist_ok=False)
    for case, files in cases.items():
        (folder / case).mkdir()
        for name, rtl in files.items():
            with (folder / case / (name + ".v")).open("xb") as output:
                output.write(rtl.encode("ascii"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export", type=Path, help="new directory for the verified RTL"
    )
    args = parser.parse_args()
    sources = catalog()
    verify(sources)
    if args.export:
        export(args.export, sources)
