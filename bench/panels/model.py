"""Independent snapshot oracle, command compiler and table reader. No I/O."""

from ..model import byte_array, dumps, require
from . import plan


def clipped(product):
    return [product & 255, product >> 8]


def product(u):
    return sum(((u >> 8) << bit) for bit in range(8) if (u >> bit) & 1)


def cycle(u, mask):
    return product(u) ^ mask


def snapshot(layout, values, n):
    require(
        layout in plan.catalog.MODES and type(n) is int and n in range(4),
        "snapshot mode",
    )
    a, b = values
    if layout == "mask":
        mask = product(a) ^ b
        current = [a, b, cycle(b, mask)]
        current.append(cycle(current[-1], mask))
        return (
            clipped(current[n]) * 6 + clipped(mask) + [[0, 255, 15, 255][n], 159 + 2**n]
        )
    regs = [a if n else b, b ^ (a if n & 1 else 0)]
    for x, y in [(39, 45), (37, 45), (53, 59)]:
        regs.extend([(x * a * sum(y**j for j in range(n)) + b * y**n) % 256] * 4)
    return regs + [regs[1], 159 + 2**n]


def transact(adapter, layout, values, period, sink):
    driver = plan.firmware(layout)
    call = driver.run if layout == "mask" else driver.paired
    return call(adapter, *values, period, sink)


class Recorder:
    """Infer replies from the actual command sequence sent by the firmware."""

    def __init__(self, layout):
        self.layout = layout
        self.actions = []
        self.bytes = {}
        self.xy = None
        self.n = 0

    def begin(self):
        self.actions.append(["begin"])
        return "ready_low"

    def slow(self, run, cmd, value):
        self.actions.append(["slow", run, cmd, value])
        if not run:
            require(cmd == value == 0, "reset command")
            self.bytes = {}
            self.n = 0
            self.xy = None
        elif cmd == 47:
            require(
                self.xy is not None and self.n < 3 and self.constant() == value,
                "wrong held value",
            )
            self.n += 1
        elif cmd == 48:
            require(self.xy is None, "missing reset")
            if self.layout == "mask":
                require(
                    list(self.bytes) == [64, 65, 28, 29, 30]
                    and self.bytes[30] == 0
                    and value == 255,
                    "mask load",
                )
                u = self.bytes[64] + 256 * self.bytes[65]
                m = self.bytes[28] + 256 * self.bytes[29]
                self.xy = [u, cycle(u, m)]
            else:
                require(list(self.bytes) == [31], "DSP load")
                self.xy = [value, self.bytes[31]]
        else:
            require(cmd not in self.bytes and self.xy is None, "duplicate byte")
            self.bytes[cmd] = value

    def constant(self):
        return 255 if self.layout == "mask" else self.xy[0]

    def read(self, index):
        require(self.xy is not None and 0 <= index < 16, "read before preparation")
        self.actions.append(["read", index])
        return snapshot(self.layout, self.xy, self.n)[index]

    def pair(self, cmd, value, period):
        require(
            self.n == 0
            and self.xy is not None
            and cmd == 47
            and value == self.constant(),
            "wrong pair command",
        )
        self.actions.append(["pair", cmd, value, period])
        self.n = 2
        return b"compiled-pair"

    def isolate(self):
        self.actions.append(["isolate"])
        return "isolated"


def commands(f, pin):
    for index, event in enumerate(plan.sequence(f)):
        if event[0] in ("before", "after"):
            actions = [["calibrate", event[-1]]]
        else:
            recipe = Recorder(f["layout"])
            values = plan.inputs(f, event)
            result = transact(recipe, f["layout"], values, event[-1], lambda *_: None)
            require(
                recipe.xy == values and result["controls"] and not result["mismatch"],
                "compiler oracle",
            )
            actions = recipe.actions
        shared = {}
        if "suite" in f:
            shared["targets"] = f["profile"]["groups"].get(event[1], [])
        yield {
            **plan.metadata(f, pin),
            **shared,
            "index": index,
            "event": event,
            "actions": actions,
        }


def template(layout):
    if layout == "mask":
        starts = [
            ("slow" + str(j) + "_before", 0) if prep else ("slow" + str(j), j)
            for j in (1, 2, 3)
            for prep in (True, False)
        ]
        return [
            *(
                v
                for key, n in [*starts, ("before", 0)]
                for v in ((key, n), (key + "_again", n))
            ),
            ("trace", None),
            ("after", 2),
            ("after_again", 2),
        ]
    return [
        *((f"slow{i}", i) for i in range(4)),
        ("before", 0),
        ("trace", None),
        ("after", 2),
        ("again", 2),
    ]


def measure(f, event, reads):
    if event[0] in ("before", "after"):
        require(reads == [], "spurious calibration data")
        return [], []
    layout = f["layout"]
    values = plan.inputs(f, event)
    expected = template(layout)
    require(
        isinstance(reads, list) and len(reads) == len(expected),
        "incomplete stopped scans",
    )
    for i, ((name, order), pair) in enumerate(zip(expected, reads, strict=True)):
        require(
            type(pair) is list and len(pair) == 2 and pair[0] == name, "scan sequence"
        )
        got = pair[1]
        if order is None:
            require(got is None, "waveform separate")
        elif i < len(expected) - 2:
            require(
                byte_array(got, 16)
                and dumps(got) == dumps(snapshot(layout, values, order)),
                "preflight " + name,
            )
        else:
            require(byte_array(got, 16), "invalid response")
    left, right = reads[-2][1], reads[-1][1]
    require(left == right, "inconsistent repeated read")
    want = snapshot(layout, values, 2)
    wrong = [i for i, v in enumerate(left) if v != want[i]]
    controls = (12, 13, 14, 15) if layout == "mask" else (0, 1, 14, 15)
    require(not set(wrong).intersection(controls), "control byte or edge count")
    if event[0] in ("guard", "null"):
        require(not wrong, "unsuccessful guard or baseline")
        return [], []

    def lane(data, i):
        return data[2 * i] + 256 * data[2 * i + 1] if layout == "mask" else data[i]

    old = snapshot(layout, values, 1)

    def misses(tag):
        profile = f["profile"]["arms"][tag]
        require(profile["operands"] == values, "mismatched shared stimulus")
        bit = profile["bit"]
        require(
            all((lane(old, i) ^ lane(want, i)) >> bit & 1 for i in profile["lanes"]),
            "inactive target",
        )
        return [
            i for i in profile["lanes"] if (lane(left, i) ^ lane(want, i)) >> bit & 1
        ]

    if "suite" in f:
        return wrong, {k: misses(k) for k in f["profile"]["groups"][event[1]]}
    return wrong, misses(event[1])
