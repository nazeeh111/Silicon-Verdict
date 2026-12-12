"""Test the reported data pin chain at settled logic levels using exact bitsets.

The first bitset population contains all possible initial words for a specified
one-bit launch. The second contains the frozen common workload, in file order.
In the injection-mux variants, the stable alternate bank holds the SECOND word.
"""

import json
import re
import sys
from functools import lru_cache

from .polarity import ROOT, require, sha

sys.path.insert(0, str(ROOT / "characterization"))
from transitions import BITS, FULL, Signal, expression, logic, reference, task

WORKLOAD = ROOT / "manufacturing/predictions/workload.json"


def words():
    rows = json.loads(WORKLOAD.read_text())
    require(
        len(rows) == 383 and len({tuple(row) for row in rows}) == 383,
        "common population",
    )
    require(
        all(
            len(row) == 4
            and all(type(n) is int and 0 <= n < 256 for n in row)
            and row[:2] != row[2:]
            for row in rows
        ),
        "bad common stimulus",
    )
    return [(a + 256 * b, c + 256 * d) for a, b, c, d in rows]


def vector(pair):
    return [v for w in pair for v in (w & 255, w >> 8)]


def table(values):
    return [sum(((v >> b) & 1) << i for i, v in enumerate(values)) for b in range(16)]


class Stimulus:
    def __init__(self, bit):
        self.bit = bit
        if bit is None:
            self.records = words()
            self.mask = (1 << len(self.records)) - 1
            self.old = table([a for a, b in self.records])
            self.new = table([b for a, b in self.records])
        else:
            require(0 <= bit < 16, "bad launch")
            self.mask = FULL
            self.old = BITS.copy()
            self.new = BITS.copy()
            self.new[bit] ^= FULL

    def pair(self, index):
        if self.bit is None:
            return self.records[index]
        return (index, index ^ (1 << self.bit))

    @lru_cache(maxsize=128)  # noqa: B019 - only seventeen fixed populations
    def answers(self, kind):
        golden = reference(kind)
        if self.bit is None:

            def expected(i):
                return tuple(
                    sum(
                        ((bits >> row[i]) & 1) << j
                        for j, row in enumerate(self.records)
                    )
                    for bits in golden
                )

            return expected(0), expected(1)
        from transitions import flip

        return golden, [flip(bits, self.bit) for bits in golden]

    def assignment(self, wire, lane):
        require(2 <= lane <= 13, "outside competing banks")
        # Launch address d0, held across both edges. No address read mid-pair.
        if wire in {"rst_n", "ena"}:
            return FULL, FULL
        if p := re.fullmatch(r"(ui|uio)_in\[([0-7])\]", wire):
            constant = 0xD0 if p[1] == "uio" else 0
            state = FULL if constant & (1 << int(p[2])) else 0
            return state, state
        # Broadcast updates all launch banks. The excluded four-tile delay
        # map also has foreign-bank leaves in side cones. They must toggle
        # exactly as on the uncut chip. The selected Q must still be local.
        if p := re.fullmatch(r"lane_(?:[0-9]|1[0-4])\.([ab])_q\[([0-7])\]", wire):
            i = int(p[2]) + 8 * (p[1] == "b")
            return self.old[i], self.new[i]
        if p := re.fullmatch(r"([ab])([01])\[([0-7])\]", wire):
            i = int(p[3]) + 8 * (p[1] == "b")
            value = (self.new if p[2] == "1" else self.old)[i]
            return value, value
        raise ValueError("unmodeled input to arithmetic " + wire)


@lru_cache(None)
def population(bit):
    return Stimulus(bit)


class Net:
    def __init__(self, raw, flops):
        self.kind = {}
        self.pins = {}
        self.out = {}
        self.source = {}
        for kind, instance, body in re.findall(
            r"^ (sg13cmos5l_\w+)\s+(\w+)\s*\(([^;]*)\);", raw.decode(), re.MULTILINE
        ):
            require(instance not in self.kind, "repeated cell")
            self.kind[instance] = kind
            if kind.startswith(("sg13cmos5l_decap", "sg13cmos5l_fill")):
                continue
            pairs = re.findall(r"\.(\w+)\(([^()]*)\)", body)
            pins = {k: w.strip().lstrip("\\") for k, w in pairs}
            require(len(pins) == len(pairs), "repeated pin")
            if (
                re.fullmatch(r"clkload\d+", instance)
                and set(pins) == {"A"}
                and kind.startswith("sg13cmos5l_buf_")
            ):
                continue
            if kind == "sg13cmos5l_antennanp" and set(pins) == {"A"}:
                continue
            (q,) = [p for p in pins if p in {"Q", "X", "Y", "L_HI", "L_LO"}]
            wire = pins[q]
            require(wire and wire not in self.source, "multiple drivers")
            self.source[wire] = instance
            self.pins[instance] = pins
            self.out[instance] = q
        require(sum(q == "Q" for q in self.out.values()) == flops, "wrong flop count")

    def cone(self, lane):
        leaves = set()
        order = []
        seen = set()
        visiting = set()

        def visit(w):
            require(w not in visiting, "loop")
            if w in seen:
                return
            visiting.add(w)
            if w not in self.source or self.out[self.source[w]] == "Q":
                leaves.add(w)
            else:
                n = self.source[w]
                q = self.out[n]
                inputs = {k: x for k, x in self.pins[n].items() if k != q}
                for x in inputs.values():
                    visit(x)
                order.append((w, inputs, expression(self.kind[n], q)))
            visiting.remove(w)
            seen.add(w)

        ends = []
        for bit in range(8):
            ff = self.source[f"lane_{lane}.sampled[{bit}]"]
            require(self.out[ff] == "Q", "a capture endpoint was optimized away")
            ends.append(self.pins[ff]["D"])
            visit(ends[-1])
        return (leaves, order, ends)

    def evaluate(self, lane, cone, pop):
        leaves, order, ends = cone
        pre = {}
        post = {}
        for w in leaves:
            a, b = pop.assignment(w, lane)
            pre[w] = Signal(a, FULL ^ (a ^ b))
            post[w] = Signal(b, FULL)
        for w, inputs, expr in order:
            pre[w] = logic(expr, {k: pre[x] for k, x in inputs.items()})
            post[w] = logic(expr, {k: post[x] for k, x in inputs.items()})
            require(
                (pre[w].value ^ post[w].value) & pre[w].stable & pop.mask == 0,
                "changing net marked stable",
            )
        expect = pop.answers(task(lane))
        for j, w in enumerate(ends):
            for state, correct in zip([pre, post], expect, strict=True):
                require(
                    (state[w].value ^ correct[j]) & pop.mask == 0,
                    f"wrong arithmetic {lane} {j}",
                )
        return {w: (v.value, post[w].value, v.stable) for w, v in pre.items()}

    def path(self, row, edges, lane):
        seq = row["source_path"]
        require(
            len(seq) == 2 * len(edges) and re.fullmatch("[01]+", edges),
            "direction count",
        )
        require(
            seq[0]["pin"] == row["startpoint"]
            and seq[-1]["pin"] == row["endpoint"]
            and row["startpoint"].endswith("/Q")
            and row["endpoint"].endswith("/D"),
            "wrong terminal",
        )
        start = row["startpoint"][:-2]
        end = row["endpoint"][:-2]
        a = re.fullmatch(rf"lane_{lane}\.([ab])_q\[([0-7])\]", self.pins[start]["Q"])
        b = re.fullmatch(rf"lane_{lane}\.sampled\[([0-7])\]", self.pins[end]["Q"])
        require(a and b, "wrong bank")
        driver = start
        path = []
        other = {}
        for i, (src, dst, edge) in enumerate(
            zip(seq[::2], seq[1::2], edges, strict=True)
        ):
            x, q = src["pin"].split("/")
            y, p = dst["pin"].split("/")
            require(
                x == driver
                and self.out[x] == q
                and self.out[y] != p
                and src["cell"] == self.kind[x]
                and dst["cell"] == self.kind[y]
                and src["instance"] == x
                and dst["instance"] == y,
                "wrong path instance",
            )
            wire = self.pins[x][q]
            require(
                wire == self.pins[y][p] == src["net"] == dst["net"], "disconnected wire"
            )
            path.append((wire, int(edge), src["pin"], dst["pin"]))
            if i != len(edges) - 1:
                require(self.out[y] in {"X", "Y"}, "intermediate state")
                for pin, w in self.pins[y].items():
                    if pin not in (p, self.out[y]):
                        other[y + "/" + pin] = w
            driver = y
        return {
            "launch": int(a[2]) + 8 * (a[1] == "b"),
            "output": int(b[1]),
            "path": path,
            "side": other,
        }


def masks(assignment, description, mask):
    """Data directions, then equal side endpoints, then proven stable sides."""
    required = quiet = stable = mask
    for w, direction, _, _ in description["path"]:
        before, after, _ = assignment[w]
        required &= (before & ~after) if direction else (~before & after)
    for w in description["side"].values():
        a, b, safe = assignment[w]
        quiet &= ~(a ^ b)
        stable &= safe
    require(stable & ~quiet == 0, "unsafe stability")
    return required, required & quiet, required & stable


def digest_row(row):
    return sha(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())
