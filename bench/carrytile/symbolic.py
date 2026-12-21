"""Symbolically execute the stopped-clock experiment on a routed cell graph.

The proof is bounded to the specified pulse histories. Roots are reduced ordered
binary decision diagrams. Outputs are combinational observations before an edge.
The read address is symbolic, so we can also inspect every possible next state
if the stopped clock were to receive a pulse at that address.
"""

import argparse
import json
from functools import cache

from asic.carrytile import delivery, stage
from asic.carrytile.proof import COUNT, Network
from benchmark.trace.bitproof import Diagram, evaluate, plus
from characterization.library import verify
from manufacturing.records import formatted

from . import read
from .read import HERE, digest, require

PLAN = "e3af79c2d8ef85bbf8f5807e76dbf00636f7b3847a258c808603332f83a0ed95"
REGISTRATION = "6b66cfd64f8d812355ecd329d06ffd74b607b0e5"
RECORD = HERE / "records" / "symbolic.json"
ADDRESS = 5
CLOCK = 5
START = 6
LIMIT = START + 67
OLD = 128


def bits(value, width=8):
    require(0 <= value < 1 << width, "constant width")
    return [(value >> j) & 1 for j in range(width)]


def project(d, roots, addr):
    """The five address variables precede all other inputs in the decision order."""
    require(type(addr) is int and 0 <= addr < 27, "address")
    result = []
    for root in roots:
        while d.nodes[root][0] < ADDRESS:
            var, lo, hi = d.nodes[root]
            root = hi if (addr >> var) & 1 else lo
        result.append(root)
    return result


def cardinality(d, root):
    """Count stimulus assignments. Reject residual address, clock or state inputs."""

    @cache
    def count(node, first):
        if node < 2:
            return node << (LIMIT - first)
        var, a, b = d.nodes[node]
        require(first <= var < LIMIT, "unexpected independent variable")
        return (count(a, var + 1) + count(b, var + 1)) << (var - first)

    return count(root, START)


def equal(d, x, y):
    root = 1
    for left, right in zip(x, y, strict=True):
        root = d.gate("&", root, d.gate("^", 1, d.gate("^", left, right)))
    return root


def choose(d, control, yes, no):
    return d.gate("^", no, d.gate("&", control, d.gate("^", yes, no)))


class Protocol:
    def __init__(self, net):
        self.net = net
        self.d = d = Diagram()
        self.clock = d.node(CLOCK)
        self.address = [d.node(j) for j in range(ADDRESS)] + [0] * 3
        self.initial, self.hold, self.bypass = (d.node(j) for j in range(6, 9))
        self.a = [d.node(9 + 2 * j) for j in range(32)]
        self.q = [d.node(10 + 2 * j) for j in range(32)]
        self.settings = bits(15, 6) + [self.hold, self.bypass]
        self.final = d.gate("^", self.initial, d.gate("^", self.hold, 1))
        require(
            len({self.initial, self.hold, self.bypass, *self.a, *self.q}) == 67,
            "symbolic bits",
        )
        order = [*range(138, 142), *range(98, 106), 96, 97, *range(106, 138)]
        for j in range(32):
            order.extend((64 + j, j, 32 + j))
        require(sorted(order) == list(range(COUNT)) and COUNT == 142, "state order")
        self.start = [d.node(OLD + order.index(j)) for j in range(COUNT)]

    def witness(self, condition):
        d = self.d
        value = d.witness(condition)
        require(d.evaluate(condition, value) == 1, "missing witness")
        return {
            "a": evaluate(d, self.a, value),
            "q": evaluate(d, self.q, value),
            "carry": d.evaluate(self.initial, value),
            "inhibit": d.evaluate(self.hold, value),
            "bypass": d.evaluate(self.bypass, value),
        }

    def compare(self, actual, expected, label):
        require(len(actual) == len(expected), label + " width")
        for j, (a, b) in enumerate(zip(actual, expected, strict=True)):
            if a != b:
                wrong = self.d.gate("^", a, b)
                witness = self.d.witness(wrong)
                record = {
                    "property": label,
                    "bit": j,
                    "actual": self.d.evaluate(a, witness),
                    "expected": self.d.evaluate(b, witness),
                    "assignment": hex(witness),
                    **self.witness(wrong),
                }
                raise ValueError("counterexample " + json.dumps(record, sort_keys=True))

    def transition(self, state, op, data, reset=1):
        require(len(state) == COUNT and len(op) == len(data) == 8, "port width")
        pins = {"clk": self.clock, "rst_n": reset, "ena": 1}
        for j in range(8):
            pins[f"uio_in[{j}]"] = op[j]
            pins[f"ui_in[{j}]"] = data[j]
        after, out = self.net.actual(self.d, pins, state)
        require(len(after) == COUNT and len(out) == 24, "unresolved state or output")
        self.compare(out[8:], [0] * 16, "drive and enable")
        return after, out[:8]

    def pulse(self, state, cmd, payload, reset=1):
        return self.transition(state, bits(cmd), payload, reset)[0]

    def preload(self):
        state = self.start
        for i in range(3):
            state = self.pulse(state, 0, bits(0), 0)
            self.compare(state, [0] * COUNT, f"reset {i}")
        for base, word in ((0x94, self.a), (0x90, self.q)):
            for j in range(4):
                state = self.pulse(state, base + j, word[j * 8 : j * 8 + 8])
        state = self.pulse(state, 0x98, [self.initial] + [0] * 7)
        for _ in range(2):
            state = self.pulse(state, 0xC0, self.settings)
        return state

    def truth(self, history):
        """Construct the entire expected state and bank directly, without the gate evaluator."""
        require(history in read.HISTORIES, "history")
        started = history != "omitted"
        captured = history in ("complete", "long")
        flags = {"omitted": 1, "short": 2, "complete": 4, "long": 4, "interrupted": 8}[
            history
        ]
        prev = self.initial if started else 0
        c = self.final if started else self.initial
        word = self.q
        if captured:
            total = plus(self.d, self.a, self.q, c)
            word = [choose(self.d, self.bypass, c, v) for v in total]
        ref = [c] * 16 if captured else [0] * 16
        token = bits(0xAD if captured else 0)
        count = bits(int(history == "long"))
        control = self.settings + ref + token + count
        state = word + word + self.a + [c, prev] + control + bits(flags, 4)
        bank = (
            word
            + word
            + [0] * 64
            + self.a
            + [c, prev]
            + bits(0xA4)[2:]
            + control
            + bits(0xD0 | flags)
        )
        require(len(state) == COUNT and len(bank) == 27 * 8, "oracle widths")
        return state, bank

    def inspect(self, history, state, interrupted):
        expected, bank = self.truth(history)
        self.compare(state, expected, history + " stored")
        next_state, output = self.transition(state, self.address, bits(0))
        for addr in range(27):
            label = f"{history} read {addr:02x}"
            self.compare(
                project(self.d, output, addr), bank[addr * 8 : addr * 8 + 8], label
            )
            if history in ("omitted", "short", "complete"):
                # No pulse was requested by the normal scan. Evaluate the
                # counterfactual next state if an edge did arrive at this address.
                target = interrupted if history == "short" else state
                self.compare(project(self.d, next_state, addr), target, label + " edge")

    def diagnose(self, states):
        d = self.d
        complete = states["complete"]
        condition = choose(
            d,
            self.bypass,
            equal(d, self.q, [self.final] * 32),
            equal(d, self.a, [self.final] * 32),
        )
        for history in ("omitted", "short", "interrupted"):
            alias = equal(d, states[history][:64], complete[:64])
            self.compare([alias], [condition], history + " result alias")
        self.compare(
            complete[:64] + complete[138:],
            states["long"][:64] + states["long"][138:],
            "long result and flags",
        )
        self.compare(
            [equal(d, complete[130:138], states["long"][130:138])],
            [0],
            "counter must differ",
        )

        findings = {}
        for branch, value in (("add", 0), ("bypass", 1)):
            for label, match in (("visible", 0), ("hidden", 1)):
                root = d.gate(
                    "&",
                    equal(d, [self.bypass], [value]),
                    equal(d, [condition], [match]),
                )
                n = cardinality(d, root)
                require(n == (2**34 if match else 2**66 - 2**34), "condition count")
                findings[f"{branch}_{label}"] = {
                    "assignments": n,
                    "example": self.witness(root),
                }
        return findings

    def controls(self, states):
        d = self.d
        complete = states["complete"]
        mistoken = self.pulse(states["short"], 0xC1, bits(0xAC))
        suppressed = self.pulse(states["omitted"], 0, bits(0))
        effects = {}
        for name, a, b in (
            ("extra_C1", states["long"], complete),
            ("token_AC", mistoken, complete),
            ("omitted_launch", suppressed, states["short"]),
        ):
            differs = d.gate("^", equal(d, a, b), 1)
            require(differs == 1, "mutation not detected " + name)
            witness = self.witness(differs)
            chosen = d.witness(differs)
            value, normal = evaluate(d, a, chosen), evaluate(d, b, chosen)
            require(value != normal, "mutation witness " + name)
            effects[name] = {
                "inputs": witness,
                "actual_state": hex(value),
                "expected_state": hex(normal),
            }
        return effects

    def run(self):
        pre = self.preload()
        one = self.pulse(pre, 0xC1, bits(0xAD))
        done = self.pulse(one, 0xC1, bits(0xAD))
        states = {
            "omitted": pre,
            "short": one,
            "complete": done,
            "long": self.pulse(done, 0xC1, bits(0xAD)),
            "interrupted": self.pulse(one, 0, bits(0)),
        }
        for name, state in states.items():
            self.inspect(name, state, states["interrupted"])
        results = self.diagnose(states)
        changes = self.controls(states)
        return {"nodes": len(self.d.nodes), "conditions": results, "controls": changes}


def prove(mode, fetch=False):
    require(digest((HERE / "symbolic-plan.md").read_bytes()) == PLAN, "plan changed")
    text = delivery.gates(mode, fetch)
    net = Network(text.decode("ascii"))
    net.structure()
    result = Protocol(net).run()
    print(
        mode,
        digest(text),
        result["nodes"],
        "nodes, 135 bank bytes, 81 read-edge cases",
        flush=True,
    )
    return {"net_sha256": digest(text), **result}


def report(fetch=False):
    verify(fetch)
    cases = {mode: prove(mode, fetch) for mode in stage.MODES}
    common = [(x["conditions"], x["controls"]) for x in cases.values()]
    require(
        len(cases) == 6 and all(v == common[0] for v in common), "layout disagreement"
    )
    return {
        "schema": "sv-tile-stopped-symbolic-1",
        "plan": PLAN,
        "registration": REGISTRATION,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "history_count": 5,
        "starting_bits": 142,
        "trial_bits": 67,
        "read_pulse_cases_per_layout": {
            "unchanged_after_arming": 27,
            "invalidated_after_launch": 27,
            "unchanged_after_capture": 27,
        },
        "cases": cases,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--mode", choices=stage.MODES)
    args = cli.parse_args()
    if args.mode:
        verify(args.fetch)
        print(json.dumps(prove(args.mode, args.fetch), indent=2))
    else:
        body = formatted(report(args.fetch))
        if args.record:
            with RECORD.open("xb") as f:
                f.write(body)
        require(RECORD.read_bytes() == body, "different proof result")
        print("Verified both lane orders of three comparisons", digest(body))
