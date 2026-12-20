"""Re-evaluate arithmetic and bypass on the very same initial words.

Reuse the carry truth functions. The first 64 or 128 data bits belong to the
smaller designs. Make control IDs consistent with the original 0..333 model
while keeping all actual instance names, connected pins and path records.
"""

from asic.carryline import common
from asic.carryline import symbolic as sy
from asic.carryline.support import Timing
from asic.offset.excite import interval

from . import proof, stage
from .stage import require

N = 1 << 32
TOTAL = N * N
SIZE = {
    "carryspace": (10431, 15041, 668, 668),
    "carryflipspace": (10410, 15137, 668, 668),
    "carryspan": (5963, 9021, 412, 412),
    "carryflipspan": (5969, 8960, 412, 412),
}


def canonical(index, width):
    require(width in (64, 128, 256) and 0 <= index < width + 78, "physical state index")
    return index if index < width else index + 256 - width


class Network(sy.Network):
    def __init__(self, net, width):
        if width == 256:
            super().__init__(net)
            return
        text = net.decode()
        bank = proof.Network(text, width=width)
        self.cells, self.drivers = bank.cells, bank.drivers
        self.registers = {
            n: (canonical(j, width), p) for n, (j, p) in bank.registers.items()
        }
        self.state = {j: n for n, (j, _) in self.registers.items()}
        self.index_cells(text)
        require(
            len(self.state) == width + 78 and self.state[288] == bank.bybit[width + 32],
            "register projection",
        )


class Delays(Timing):
    def __init__(self, mode, net, data):
        self.read_tables(data.decode(), net, SIZE[mode])


class Space(sy.Space):
    """Panels are ordered as 32 ordinary, 36 uniform complements, 36 top-bit variants."""

    def __init__(self):
        super().__init__()
        self.panel = [sy.interleave(*pair) for pair in stage.stimuli()]
        require(
            self.panel[:68] == self.samples and len(self.panel) == 104,
            "registered panel",
        )
        self.bits = {}
        lower = self.both(
            *(
                self.gate("^", x, y)
                for x, y in zip(self.a[:31], self.b[:31], strict=True)
            )
        )
        self.alternative = self.both(
            lower, self.neg(self.gate("^", self.a[31], self.b[31]))
        )
        require(self.count(self.alternative) == N, "top-bit class")

    def population(self, root):
        if root not in self.bits:
            flags = sum(
                self.evaluate(root, word) << k for k, word in enumerate(self.panel)
            )
            self.bits[root] = {
                "population": str(self.count(root)),
                "panel": f"{flags:026x}",
                "reference": (flags & (N - 1)).bit_count(),
                "complement": ((flags >> 32) & ((1 << 36) - 1)).bit_count(),
                "alternative": (flags >> 68).bit_count(),
            }
        return self.bits[root]


def decode(net, model, doc, table, edge, traces, summary):
    width = len(doc["methods"]) * 32
    d = Space()
    sign = sy.DIRECTION[edge]
    roots = {}
    delays = {}
    samples = {}
    for name in ("arithmetic", "bypass"):
        signals = net.evaluate(d, edge, name == "bypass", width=width)
        roots[name] = {}
        delays[name] = {}
        samples[name] = summary[name][edge]
        raw = traces["views"][name]["files"]
        groups = model.groups(width) if width < 256 else model.groups()
        for prefix, indices in groups:
            report = model.rows(
                model.unpack(raw[prefix + "_" + edge + ".json"]), doc["registers"]
            )
            require(set(report) == set(indices), "path count")
            for j in indices:
                code = canonical(j, width)
                _, arrival, row = report[j]
                basic, hops = net.trace(d, row, code, edge, signals)
                item = samples[name][j if j < width else j - 42]
                require(
                    (item["end"], item["period_fs"]) == (j, arrival),
                    "different endpoint",
                )
                roots[name][j] = basic
                delays[name][j] = table.contributions(net, code, hops)
                expect = TOTAL if name == "bypass" or j >= width else TOTAL >> (j % 32)
                require(
                    d.count(basic[0]) == expect
                    and d.both(basic[2], basic[1]) == basic[2],
                    "transition support",
                )
                if j >= width:
                    require(basic[2] == 1, "incomplete reference")
    a, b = roots["arithmetic"], roots["bypass"]
    spans = doc["registers"].get("tap_indices", list(range(110, 126)))
    series = samples["arithmetic"][width:]
    require(
        len(spans) == len(series) == 16 and samples["bypass"][width:] == series,
        "tap rows",
    )
    taps = []
    for i, w in enumerate(series):
        j = w["end"]
        require(
            j == width + 42 + i and delays["arithmetic"][j] == delays["bypass"][j],
            "tap term changed",
        )
        line = delays["arithmetic"][j]
        band = interval((1, line))
        obs = {"stage": spans[i], "period_fs": w["period_fs"], "sdf_ps": band}
        if i:
            last = taps[-1]
            obs.update(
                {
                    "step_fs": w["period_fs"] - last["period_fs"],
                    "separate_ps": [
                        band[0] - last["sdf_ps"][1],
                        band[1] - last["sdf_ps"][0],
                    ],
                    "shared_ps": interval((-1, delays["arithmetic"][j - 1]), (1, line)),
                }
            )
        taps.append(obs)
    rows = []
    for j in range(width):
        x, y = samples["arithmetic"][j], samples["bypass"][j]
        rx, ry = a[j][2], b[j][2]
        obs = {
            "lane": j // 32,
            "method": doc["methods"][j // 32],
            "bit": j % 32,
            "arithmetic_fs": x["period_fs"],
            "bypass_fs": y["period_fs"],
            "paired_fs": x["period_fs"] - y["period_fs"],
            "residual_fs": x["period_fs"] - x["last_stage_fs"],
            "end": int(x["end_direction"]),
            "copy_end": int(y["end_direction"]),
            "arithmetic": d.population(rx),
            "bypass": d.population(ry),
            "arithmetic_directions": str(d.count(a[j][1])),
            "copy_directions": str(d.count(b[j][1])),
            "paired": d.population(d.both(rx, ry)),
            "sdf_ps": interval((1, delays["arithmetic"][j]), (-1, delays["bypass"][j])),
        }
        if j % 32 == 31:
            operand = common.command(0, sign, obs["end"])
            target = d.alternative if operand == common.LOW else d.complement
            require(d.both(rx, target) == rx, "incorrect sign rule")
            obs.update(
                {
                    "xor": f"{operand:08x}",
                    "covers_all_A": rx == target,
                    "paired_all_A": d.both(rx, ry) == target,
                }
            )
        rows.append(obs)
    top = list(range(31, width, 32))
    extremes = []
    for method in stage.PROGRAMS:
        if method not in doc["methods"]:
            continue
        maximum = max(v["arithmetic_fs"] for v in rows if v["method"] == method)
        extremes.extend(
            j
            for j, v in enumerate(rows)
            if v["method"] == method and v["arithmetic_fs"] == maximum
        )
    return {
        "arithmetic_bit31": d.population(d.both(*(a[j][2] for j in top))),
        "bypass_bit31": d.population(d.both(*(b[j][2] for j in top))),
        "joint_bit31": d.population(d.both(*(d.both(a[j][2], b[j][2]) for j in top))),
        "joint_maxima": d.population(d.both(*(a[j][2] for j in extremes))),
        "maximizers": extremes,
        "masks": [rows[j]["xor"] for j in top],
        "taps": taps,
        "rows": rows,
    }
