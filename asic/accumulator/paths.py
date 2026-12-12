"""Directed UI0 paths and the two independently locked questions."""

from collections import Counter
import json
import re

from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import digest, require
from characterization.paired.search import (
    FULL,
    Net,
    View,
    Select,
    DelayTables,
    plus,
    minus,
    UNCERTAINTY,
    trace,
    describe,
    groups,
    vector,
)
from characterization.toggle.frame import score_paths
from .proof import state_map, canonical
from .stage import ROOT


class Launch(Select):
    """A is on the pins and the independent B bytes are stable before the edge."""

    def assignment(self, wire, lane):
        wire = canonical(wire)
        if wire in ("ena", "rst_n"):
            return FULL, FULL
        if m := re.fullmatch(r"uio_in\[([0-7])\]", wire):
            val = FULL if (0x2F >> int(m[1])) & 1 else 0
            return val, val
        if m := re.fullmatch(r"ui_in\[([0-7])\]", wire):
            i = int(m[1])
            return self.profile.old[i], self.profile.new[i]
        if m := re.fullmatch(r"q(\d+)\[([0-7])\]", wire):
            require(lane == int(m[1]), "foreign B register " + wire)
            value = self.profile.old[8 + int(m[2])]
            return value, value
        raise ValueError("unexpected leaf " + wire)


class Network(Net):
    """Provide the capture API for Net.cone without changing the real pin names."""

    def __init__(self, raw):
        # The graph parser needs one output name per active gate. Assign a
        # distinct unconnected name to dangling inverter loads only in this
        # view. No model read by the simulator, SAT solver or STA is edited.
        require(b"__sv_dangling_" not in raw, "graph name already exists")
        graph = re.sub(
            rb"(?m)^( sg13cmos5l_inv_\d+ (clkload\d+) \(\.A\([^)]+\))\);",
            rb"\1, .Y(__sv_dangling_\2));",
            raw,
        )
        super().__init__(graph, 124)
        self.registers = state_map(raw.decode())
        for name, (i, pins) in self.registers.items():
            actual = pins["Q"].strip().lstrip("\\")
            require(name == self.source[actual], "register identity")
            if i < 120:
                key = f"lane_{i // 8}.sampled[{i % 8}]"
                require(key not in self.source, "ambiguous name")
                self.source[key] = name

    def overlap(self):
        # Separate logic driven only by control, only by UI and all other logic.
        # Structural dependence is tested even when a captured value masks it.
        owners = {}
        types = {}
        leaves = {}
        for lane in range(15):
            roots, order, _ = self.cone(lane)
            local = {
                self.pins[k]["Q"]
                for k, (i, _) in self.registers.items()
                if i // 8 == lane
            }
            allowed = (
                local
                | {"ena", "rst_n"}
                | {f"{p}_in[{i}]" for i in range(8) for p in ("ui", "uio")}
            )
            require(
                local <= roots and roots <= allowed,
                "foreign register in lane " + str(lane) + repr(roots - allowed),
            )
            leaves[str(lane)] = sorted(roots)
            depends = {
                w: {
                    "state"
                    if w in local
                    else "operand"
                    if w.startswith("ui_in[")
                    else "control"
                }
                for w in roots
            }
            for wire, inp, _ in order:
                support = set().union(*(depends[w] for w in inp.values()))
                depends[wire] = support
                gate = self.source[wire]
                owners.setdefault(gate, []).append(lane)
                label = "+".join(sorted(support)) if support else "constant"
                require(types.setdefault(gate, label) == label, "ambiguous support")
        shared = {g: owners[g] for g in owners if len(owners[g]) > 1}
        require(
            not any("state" in types[g] for g in shared), "state-dependent shared gate"
        )
        return dict(
            leaves=leaves,
            shared=shared,
            shared_types=dict(sorted(Counter(types[g] for g in shared).items())),
            total_cells_in_cones=len(owners),
            private_cells=len(owners) - len(shared),
        )


class Delays(DelayTables):
    def __init__(self, net, body):
        raw = body.decode()
        counts = raw.count("(INTERCONNECT "), raw.count("(IOPATH "), 248, 248
        require(counts[0] > 500 and counts[1] > 500, "empty delay table")
        view = View(net)
        for cell in view.out:
            if re.fullmatch("clkload[0-9]+", cell) and net.kind[cell].startswith(
                "sg13cmos5l_inv_"
            ):
                view.out[cell] = "Y"
        self.read_tables(raw, view, counts)


def envelope(table, route, capture):
    # The external edge can now be falling. Insist on the actual directed arc.
    require(route.launch == "ui_in[0]" and route.hops[0][2] in (0, 1), "invalid port")
    cells = (0, 0)
    wires = table.interconnect(capture, "D", route.edge)
    for gate, pin, din, dout in route.hops:
        cells = plus(cells, table.arcs[gate, pin, dout])
        wires = plus(wires, table.interconnect(gate, pin, din))
    clock = table.clock(capture, 0)
    setup = table.setup[capture, route.edge]
    lead = minus(plus(cells, wires, setup, (UNCERTAINTY, UNCERTAINTY)), clock)
    require(-10000 < lead[0] <= lead[1] < 20000, "invalid delay")
    return dict(
        lead_ps=lead,
        cell_ps=cells,
        wire_ps=wires,
        capture_clock_ps=clock,
        setup_ps=setup,
    )


def legacy():
    old = json.loads((ROOT / "characterization/toggle/lock.json").read_bytes())[
        "trials"
    ]
    return {
        k: dict(
            target=x["target_bit"],
            direction=x["predicted_faster"],
            stimulus=x["stimulus"],
        )
        for k, x in old.items()
    }


def targets(prior):
    return {"carry": legacy(), **({"prospective": prior} if prior is not None else {})}


def frame(files, prior=None):
    """Reconstruct eligibility on a test layout but time only prior choices."""
    _, raw, _, _, sdfs = files
    net = Network(raw)
    overlap = net.overlap()
    tables = {c: Delays(net, sdfs[c]) for c in CORNERS}
    book = targets(prior)
    bank = {}
    for lane in range(2, 14):
        cone = net.cone(lane)
        routes = trace(net, cone, lane, 0, True, Launch(0))
        require(len(routes) == 8, "lost capture bit")
        for bit, (values, paths, changed) in enumerate(routes):
            ff = net.source[f"lane_{lane}.sampled[{bit}]"]
            bank[lane, bit] = (
                [
                    (p, {c: envelope(tables[c], p, ff) for c in CORNERS}, ff, values)
                    for p in paths
                ],
                changed,
            )
    out = {}
    for key, lanes in ARMS.items():
        rows = []
        stats = []
        for bit in range(8):
            selected = {}
            for question, lock in book.items():
                if (frozen := lock[key]) and frozen["target"] == bit:
                    a, b, c, d = frozen["stimulus"]
                    require(a ^ c == 1 and b == d, "not a UI0 comparison")
                    selected[question] = a + 256 * b
            if prior is not None and not selected:
                continue
            arms = [bank[i, bit] for i in lanes]
            changed = arms[0][1]
            require(all(x[1] == changed for x in arms), "arithmetic differs")
            used = 0
            total = 0
            for valid, quad in groups([x[0] for x in arms]):
                require(
                    valid & used == 0 and valid & changed == valid,
                    "overlapping or constant case",
                )
                used |= valid
                total += 1
                first = (valid & -valid).bit_length() - 1
                labels = {}
                if prior is None:
                    labels[first] = ["development"]
                for label, word in selected.items():
                    if valid >> word & 1:
                        labels.setdefault(word, []).append(label)
                for word, purposes in labels.items():
                    rows.append(
                        dict(
                            questions=purposes,
                            target=bit,
                            stimulus=vector((word, word ^ 1)),
                            members=valid.bit_count(),
                            mask_sha256=digest(valid.to_bytes(8192, "little")),
                            paths=[
                                describe(net, i, bit, word, x)
                                for i, x in zip(lanes, quad, strict=True)
                            ],
                        )
                    )
            if prior is None:
                stats.append(
                    dict(
                        target=bit,
                        changed=changed.bit_count(),
                        certified=used.bit_count(),
                        classes=total,
                    )
                )
        out[key] = dict(classes=rows, census=stats)
    return out, overlap


def summary(rows, controls, paths, prior=None):
    book = targets(prior)
    scored = {}
    for question, lock in book.items():
        outcome = {}
        for key in ARMS:
            original = lock[key]
            candidates = [
                row for row in rows[key]["classes"] if question in row["questions"]
            ]
            require(len(candidates) <= 1, "non-unique choice")
            if not original:
                require(not candidates, "unregistered target")
                result = dict(available=False, status="no_forecast")
            elif not candidates:
                # Keep only the prediction identity. The forecast's score and
                # pass flag belong to development, never to a missing result.
                result = dict(
                    available=False,
                    status="no_joint_witness",
                    stimulus=original["stimulus"],
                    target=original["target"],
                    direction=original["direction"],
                )
            else:
                item = candidates[0]
                require(
                    (item["target"], item["stimulus"])
                    == (original["target"], original["stimulus"]),
                    "swapped holdout",
                )
                result = dict(
                    item, **score_paths(item, paths, controls, original["direction"])
                )
            outcome[key] = result
        scored[question] = outcome
    if prior is None:
        winners = {}
        for key, panel in rows.items():
            eligible = [r for r in panel["classes"] if "development" in r["questions"]]
            require(
                sum(x["classes"] for x in panel["census"]) == len(eligible),
                "partial search",
            )
            use = []
            for row in eligible:
                case = score_paths(row, paths, controls)
                if case["available"]:
                    use.append(dict(row, **case))
            best = min(
                use,
                key=lambda r: (
                    -r["score_fs"],
                    r["direction"] != "direct",
                    r["target"],
                    r["stimulus"][0] + 256 * r["stimulus"][1],
                ),
                default=None,
            )
            winners[key] = dict(
                eligible_classes=len(eligible),
                exact_classes=len(use),
                certified=sum(x["certified"] for x in panel["census"]),
                changed=sum(x["changed"] for x in panel["census"]),
                clear_classes=sum(int(x["clears_25ps"]) for x in use),
                selected=best,
            )
        scored["development"] = winners
    return scored
