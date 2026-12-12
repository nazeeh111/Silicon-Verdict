"""Recheck the frozen pre-placement gate graph, including every lane selector.

One bit of a Python integer represents one complete trial. No HDL simulator,
waveforms, delays, PDK download, hardware or third-party packages are required.
"""

import argparse
import gzip
import json
from functools import cache
from hashlib import sha256
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CHIP = "fa07d9d9ea32bd2a090d4ba948b3f9a1f3f1a7ccaae5ebd882a2a29dcd4af038"
BENCH = "684873efa9f9372fc3552c5fe3be59faa0df78d166db84f235a198435b056d2e"
RECEIPT = HERE / "results/packed.json"
WIDTH = 65536
ZERO = (0,) * 8


# Values outside the active population mask are immaterial. Boolean 1 is
# represented by -1 so Python's complement works for every population size.
GATES = {
    "inv": lambda A: ~A,
    "and2": lambda A, B: A & B,
    "and3": lambda A, B, C: A & B & C,
    "and4": lambda A, B, C, D: A & B & C & D,
    "nand2": lambda A, B: ~(A & B),
    "nand3": lambda A, B, C: ~(A & B & C),
    "nand4": lambda A, B, C, D: ~(A & B & C & D),
    "nand2b": lambda A_N, B: A_N | ~B,
    "nand3b": lambda A_N, B, C: A_N | ~(B & C),
    "or2": lambda A, B: A | B,
    "or3": lambda A, B, C: A | B | C,
    "nor2": lambda A, B: ~(A | B),
    "nor3": lambda A, B, C: ~(A | B | C),
    "nor4": lambda A, B, C, D: ~(A | B | C | D),
    "nor2b": lambda A, B_N: ~A & B_N,
    "xor2": lambda A, B: A ^ B,
    "xnor2": lambda A, B: ~(A ^ B),
    "a21o": lambda A1, A2, B1: (A1 & A2) | B1,
    "a21oi": lambda A1, A2, B1: ~((A1 & A2) | B1),
    "o21ai": lambda A1, A2, B1: ~((A1 | A2) & B1),
    "a22oi": lambda A1, A2, B1, B2: ~((A1 & A2) | (B1 & B2)),
    "a221oi": lambda A1, A2, B1, B2, C1: ~((A1 & A2) | (B1 & B2) | C1),
}


def require(value, why):
    if not value:
        raise ValueError(why)


def word(n):
    return tuple(-((n >> j) & 1) for j in range(8))


def transpose(data):
    """Transpose scalar bytes into eight columns, with row zero at bit zero."""
    require(len(data) % 8 == 0, "pad the population to a whole byte")
    values = []
    for j in range(8):
        col = bytearray(len(data) // 8)
        for i, v in enumerate(data):
            col[i >> 3] |= ((v >> j) & 1) << (i & 7)
        values.append(int.from_bytes(col, "little"))
    return tuple(values)


def examples():
    rows = [
        (0, 0, 255, 1, 1, 0),
        (127, 1, 128, 128, 1, 3),
        (170, 85, 0, 0, 1, 0),
        (255, 255, 255, 255, 1, 13),
    ]
    rows.extend((50, 9, 197, 14, 0, i) for i in range(16))
    # Four padded trials outside the low 20 bits are always masked.
    return [transpose(list(x) + [0] * 4) for x in zip(*rows, strict=True)]


@cache
def full_words():
    return [
        transpose(bytes(fn(i) & 255 for i in range(WIDTH)))
        for fn in (lambda i: ~i, lambda i: i * 17, lambda i: i, lambda i: i >> 8)
    ]


@cache
def oracle(a, b, n):
    # Deliberately scalar. It shares neither gate operators nor the RTL's
    # arithmetic decomposition. Indexing of each row is little-endian.
    def to_rows(w):
        octets = [(v & ((1 << n) - 1)).to_bytes((n + 7) // 8, "little") for v in w]
        return [
            sum(((p[i // 8] >> (i % 8)) & 1) << j for j, p in enumerate(octets))
            for i in range(n)
        ]

    pairs = list(zip(to_rows(a), to_rows(b), strict=True))
    columns = []
    for op in (
        lambda x, y: x,
        lambda x, y: x ^ y,
        lambda x, y: x + y,
        lambda x, y: 3 * x + 5 * y,
    ):
        columns.append(transpose([op(x, y) & 255 for x, y in pairs] + [0] * (-n % 8)))
    return [columns[0], columns[1], *[columns[2]] * 6, *[columns[3]] * 6, columns[1]]


class GateGraph:
    def __init__(self):
        graph = gzip.decompress((HERE / "results/chip.json.gz").read_bytes())
        require(sha256(graph).hexdigest() == CHIP, "mapping drift")
        require(
            sha256((ROOT / "test/tb.sv").read_bytes()).hexdigest() == BENCH,
            "bench drift",
        )
        chip = json.loads(graph)["modules"]["tt_um_silicon_verdict"]
        names = ["a0", "b0", "a1", "b1", "edges"] + [
            f"lane_{i}.{key}"
            for i in range(15)
            for key in ("a_q", "b_q", "sampled")
            if i or key != "b_q"
        ]
        self.words = {k: tuple(chip["netnames"][k]["bits"]) for k in names}
        self.ports = {k: tuple(v["bits"]) for k, v in chip["ports"].items()}
        self.flops, self.driver, self.kinds = {}, {}, {}
        driven = {
            w
            for v in chip["ports"].values()
            if v["direction"] == "input"
            for w in v["bits"]
        }
        driven.update(["0", "1"])
        for row in chip["cells"].values():
            kind = row["type"]
            if kind == "$scopeinfo":
                continue
            require(
                kind.startswith("sg13cmos5l_") and kind.endswith("_1"),
                "wrong namespace",
            )
            short = kind.removeprefix("sg13cmos5l_").removesuffix("_1")
            pins = {}
            for port, wires in row["connections"].items():
                (wire,) = wires
                pins[port] = wire
            (out,) = [k for k, d in row["port_directions"].items() if d == "output"]
            dest = pins.pop(out)
            require(dest not in driven, "multiple drivers")
            driven.add(dest)
            if short == "dfrbpq":
                require(
                    out == "Q"
                    and pins["RESET_B"] == "1"
                    and pins["CLK"] == self.ports["clk"][0],
                    "unexpected FF",
                )
                self.flops[dest] = pins["D"]
            else:
                self.driver[dest] = (GATES[short], pins)
                self.kinds[short] = (out, sorted(pins))
        require(
            len(self.flops) == 392
            and len(self.driver) + len(self.flops) == 2139
            and self.kinds.keys() == GATES.keys(),
            "changed population",
        )

        named = [w for word_bits in self.words.values() for w in word_bits]
        require(
            len(named) == 392 and set(named) == self.flops.keys(),
            "incomplete state mapping",
        )

    def library(self):
        """Optional independent truth-table comparison against the local Liberty."""
        from library import verify
        from transitions import FULL, Signal, expression, logic

        verify()
        count = 0
        for name, (out, pins) in self.kinds.items():
            expr = expression("sg13cmos5l_" + name + "_1", out)
            for xs in product((0, -1), repeat=len(pins)):
                args = dict(zip(pins, xs, strict=True))
                gold = logic(expr, {k: Signal(v & FULL, FULL) for k, v in args.items()})
                require(
                    (GATES[name](**args) & FULL) == gold.value,
                    "Liberty mismatch " + name,
                )
                count += 1
        return count

    def run(self, vectors, n, force=None, initial=-1):
        a, b, c, d, enable, lane = vectors
        mask = (1 << n) - 1
        # Selection applies to both launch and capture edges. The index
        # 15 selects only the control counter when broadcast is false.
        active = []
        for k in range(15):
            selected = mask
            for j in range(4):
                selected &= lane[j] if (k >> j) & 1 else ~lane[j]
            active.append((selected | enable[0]) & mask)
        reg = dict.fromkeys(self.flops, initial)
        history = sha256()
        cols = 0
        ticks = 0

        def state(tick):
            # Model the ten *specified* edges by ordinal independently of
            # command decoding. Capture registers have no reset mux, and
            # sample the preceding operands even on reset and disabled edges.
            start = 255 if initial else 0
            first = [start, 0, *([2 * start] * 6), *([8 * start] * 6), 0]
            want = {"edges": word(min(tick, 8))}
            for j, k in enumerate(("a0", "b0", "a1", "b1"), 1):
                want[k] = (a, b, c, d)[j - 1] if tick >= j else ZERO
            x, y = (ZERO, ZERO) if tick < 5 else (a, b) if tick < 7 else (c, d)
            sampled = oracle(a, b, n) if tick < 8 else oracle(c, d, n)
            for k, on in enumerate(active):
                prefix = f"lane_{k}."
                want[prefix + "a_q"] = tuple(v & on for v in x)
                if k:
                    want[prefix + "b_q"] = tuple(v & on for v in y)
                want[prefix + "sampled"] = (
                    word(first[k])
                    if tick == 0
                    else ZERO
                    if tick < 6
                    else tuple(v & on for v in sampled[k])
                )
            for name, refs in want.items():
                for j, (wire, ref) in enumerate(
                    zip(self.words[name], refs, strict=True)
                ):
                    diff = (reg[wire] ^ ref) & mask
                    if diff:
                        row = (diff & -diff).bit_length() - 1
                        raise ValueError(
                            f"scoreboard mismatch at tick {tick}, row {row}, {name}[{j}]"
                        )

        def visit(ctrl, ui, rst=-1, ena=-1):
            inputs = reg | {"0": 0, "1": -1}
            for name, words in [
                ("clk", (0,)),
                ("ui_in", ui),
                ("uio_in", ctrl),
                ("rst_n", (rst,)),
                ("ena", (ena,)),
            ]:
                inputs.update(zip(self.ports[name], words, strict=True))
            if force is not None:
                inputs[force] = 0

            @cache
            def calc(wire):
                if wire in inputs:
                    return inputs[wire]
                fn, pins = self.driver[wire]
                return fn(**{pin: calc(w) for pin, w in pins.items()})

            return calc

        def edge(cmd, ui=ZERO, rst=-1, ena=-1):
            nonlocal reg, data, ticks
            data = ui
            ctrl = word(cmd << 5)
            if cmd in (5, 6):
                ctrl = lane[:4] + (enable[0],) + ctrl[5:]
            read = visit(ctrl, ui, rst, ena)
            reg = {q: read(pin) for q, pin in self.flops.items()}
            read.cache_clear()
            state(ticks)
            ticks += 1

        def check(sel, expected, ena=-1):
            nonlocal cols
            read = visit(word(sel), data, ena=ena)
            for port, want in [
                ("uo_out", expected),
                ("uio_out", ZERO),
                ("uio_oe", ZERO),
            ]:
                for j, (w, ref) in enumerate(zip(self.ports[port], want, strict=True)):
                    actual = read(w) & mask
                    bad = (actual ^ ref) & mask
                    if bad:
                        row = (bad & -bad).bit_length() - 1
                        raise ValueError(
                            f"scoreboard mismatch at column {cols}, row {row}, address {sel:#x}, {port}[{j}]"
                        )
                    history.update(actual.to_bytes((n + 7) // 8, "little"))
            read.cache_clear()
            cols += 1

        def check_lanes(x, y):
            for idx, expected in enumerate(oracle(x, y, n)):
                check(idx, tuple(v & active[idx] for v in expected))

        data = ZERO
        edge(0, rst=0)
        for i, v in enumerate((a, b, c, d), 1):
            edge(i, v)
        edge(5)
        edge(5)
        check_lanes(a, b)
        edge(6)
        check_lanes(a, b)
        edge(6)
        check_lanes(c, d)
        check(15, word(8))
        for i, w in enumerate([a, b, c, d, word(83), word(86)]):
            check(224 + i, w)
        edge(1, word(99), ena=0)
        check(224, ZERO, ena=0)
        check(224, a)
        check(15, word(8))
        require(cols == 55 and ticks == 10, "incomplete trial")
        return history.hexdigest()


def audit(graph, selected):
    prefix = graph.run(examples(), 20)
    require(graph.run(examples(), 20, initial=0) == prefix, "reset dependence")
    fingerprints = {"prefix": prefix}
    for index in range(17 if selected else 1):
        lane = max(index - 1, 0)
        key = "broadcast" if not index else f"lane-{lane:02d}"
        inputs = [*full_words(), word(int(not index)), word(lane)]
        fingerprints[key] = graph.run(inputs, WIDTH)
        print(key, fingerprints[key], flush=True)
    faults = []
    for pin, bit in [("uo_out", 0), ("ena", 0), ("uio_in", 4), ("ui_in", 7)]:
        try:
            graph.run(examples(), 20, force=graph.ports[pin][bit])
        except ValueError as e:
            if "scoreboard mismatch" not in str(e):
                raise
            faults.append([pin, bit])
        else:
            raise ValueError("undetected injection " + pin)
    total = 20 + (len(fingerprints) - 1) * WIDTH
    return {
        "domain": "preplacement_frozen_gate_logic",
        "hardware": False,
        "chip_json_sha256": CHIP,
        "testbench_sha256": BENCH,
        "original_trials": WIDTH + 20,
        "state_bits_checked": total * 392 * 10,
        "original_checks": (WIDTH + 20) * 55,
        "additional_selected_trials": total - WIDTH - 20,
        "checks": 55 * total,
        "stuck_at_zero_detected": faults,
        "response_digests": fingerprints,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--selected",
        action="store_true",
        help="repeat the complete sweep on each lane individually",
    )
    ap.add_argument(
        "--library",
        action="store_true",
        help="cross-check every combinational cell on the pinned local Liberty",
    )
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    graph = GateGraph()
    if a.library:
        print("Liberty truth rows checked", graph.library(), flush=True)
    result = audit(graph, a.selected)
    if a.write:
        require(a.selected and a.library, "refresh requires all lanes and library")
        RECEIPT.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    else:
        expected = json.loads(RECEIPT.read_text())
        if not a.selected:
            expected["response_digests"] = {
                k: v
                for k, v in expected["response_digests"].items()
                if k in ("prefix", "broadcast")
            }
            expected["additional_selected_trials"] = 0
            expected["state_bits_checked"] = expected["original_trials"] * 392 * 10
            expected["checks"] = expected["original_checks"]
        require(expected == result, "changed gate response")
    print("PASS", result["checks"], "zero-delay checks, no device")


if __name__ == "__main__":
    main()
