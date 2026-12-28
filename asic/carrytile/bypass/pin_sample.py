"""Independent packed simulation of path conditions on the registered input stream."""

from itertools import product

from asic.carryspan.sidepins import EDGES, Simulation
from characterization.exercise.model import expression
from manufacturing.records import require

from . import population


def stimuli(c):
    """Keep each unfiltered trial at its original carry, then exercise all long prefixes."""
    refs = [(a, q) for a, q, sign in population.inputs() if sign == c]
    # These extra rows are for checking both transitions at each endpoint,
    # never for estimating a population mean.
    anchors = [
        (q ^ ((1 << k) - 1), q) for k in range(33) for q in (0, 0x55AA33CC, 0xFFFFFFFF)
    ]
    return refs + anchors, len(refs)


class Packed:
    def __init__(self, net, c):
        self.net, self.c = net, c
        pairs, self.n = stimuli(c)
        self.sim = Simulation(pairs)
        self.read = self.sim.solve(net, 64, ("rise", "fall")[c], "arithmetic")
        self.full = self.sim.full
        self.vars = [self.sim.inputs[i % 2][i // 2] for i in range(64)]
        self.values = {0: 0, 1: self.full}
        self.gates = {}

    def evaluate(self, space, root):
        """Evaluate a diagram as a bit vector, independently of symbolic counting."""
        if root not in self.values:
            idx, lo, hi = space.nodes[root]
            mask = self.vars[idx]
            self.values[root] = (self.evaluate(space, lo) & ~mask) | (
                self.evaluate(space, hi) & mask
            )
        return self.values[root]

    def transmit(self, node, pin, initial, outgoing):
        """Check every simultaneous assignment of the uncertain side inputs."""
        key = (node, pin, initial, outgoing)
        if key in self.gates:
            return self.gates[key]
        kind, out, ports = self.net.cells[node]
        fn = expression(kind, out)
        side = sorted(set(ports) - {out, pin})
        fixed = good = self.full
        levels = {}
        for k in side:
            _, _, low, high = self.read(ports[k])
            fixed &= ~(low ^ high)
            levels[k] = (self.full ^ low, high)
        if fixed != self.full:
            for candidate in product((0, 1), repeat=len(side)):
                possible = self.full
                args = {}
                for s, x in zip(side, candidate, strict=True):
                    possible &= levels[s][x]
                    args[s] = self.sim.fixed(x)
                if not possible:
                    continue
                for bit in (0, 1):
                    args[pin] = self.sim.fixed(initial ^ bit)
                    actual = self.sim.evaluate(fn, args)[0]
                    if actual != self.full * (outgoing ^ bit):
                        good &= ~possible
        # If all sides are certified the directed transitions already check
        # the actual truth table at both values of the changing pin.
        self.gates[key] = good, fixed
        return good, fixed

    def path(self, points):
        full = self.full
        directed = logic = stable = full
        endpoint = 0
        for j in range(1, len(points), 2):
            receiver = points[j]
            node, pin = receiver["pin"].split("/")
            wire = self.net.cells[node][2][pin]
            before, after, _, _ = self.read(wire)
            initial = EDGES[receiver["sv_transition"]]
            endpoint = (before & ~after) if initial else (after & ~before)
            directed &= endpoint
            if j + 1 < len(points):
                allowed, certain = self.transmit(
                    node, pin, initial, EDGES[points[j + 1]["sv_transition"]]
                )
                logic &= allowed
                stable &= certain
        return (endpoint, directed, directed & logic, directed & stable)

    def verify(self, space, points, conditions):
        observed = self.path(points)
        require(
            observed[0]
            and tuple(self.evaluate(space, r) for r in conditions) == observed,
            "independent interval simulation disagrees",
        )
        return [(v & ((1 << self.n) - 1)).bit_count() for v in observed]
