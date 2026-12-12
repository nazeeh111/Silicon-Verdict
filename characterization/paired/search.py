"""Search for common, bit-specific launch pairs, keeping both replicas.

The score is a deterministic screening heuristic based on archived SDF entries.
All directions and the exact selected pin chains are fixed before STA replay.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.records import HERE, TOP, digest, formatted, from_zip, require
from manufacturing.rebuild import BUILDS
from characterization.exercise.model import Net, population, vector
from characterization.exercise.polarity import ROOT
from characterization.library import verify
from transitions import FULL, DelayTables, PathRecord, SDF, score, UNCERTAINTY, plus, minus

OUT = Path(__file__).resolve().parent
CENSUS = {"reference": (7153,10258,784,784), "counter_two": (7324,10192,800,800),
          "dual": (6771,10779,800,800)}
SCHEMA = "sv-joint-bit-v1"


def files(label):
    record = json.loads((HERE/"comparison"/(label+".json")).read_bytes())
    require(not record["electrical_exceptions"] and record["physical"] is False, "ineligible layout")
    folder = HERE/("sv1" if label == "reference" else "candidates")
    kit = folder/("tt_submission.zip" if label == "reference" else label+".zip")
    raw = kit.read_bytes()
    require(digest(raw) == record["kit"], "kit hash")
    contents = from_zip(raw)
    net = contents["tt_submission/"+TOP+".v"]
    require(digest(net) == record["netlist"], "layout logic")
    run = record["run"].split("/")[-1]
    manifest = (folder/(run+".json")).read_bytes()
    if label == "reference":
        from manufacturing.records import PINS
        pin = PINS[0][3]
    else:
        pin = BUILDS[label][2][0][3]
    require(digest(manifest) == pin, "manifest identity")
    signed = json.loads(manifest)["files"]
    reports = from_zip((folder/"reports.zip").read_bytes())

    def read(name):
        key = signed[name]
        require(digest(reports[key]) == key, "report identity "+name)
        return reports[key]

    paths = {c:f"final/sdf/nom_{n}/{TOP}__nom_{n}.sdf" for c,(n,_) in SDF.items()}
    sdfs = {c: read(v) for c, v in paths.items()}
    spef = contents["tt_submission/"+TOP+".nom.spef"]
    require(digest(spef) == record["spef_sha256"], "extraction identity")
    return record, net, sdfs, spef, read("final/sdc/"+TOP+".sdc")


class View:
    def __init__(self, logic):
        self.net = logic
        self.kind = logic.kind
        self.out = dict(logic.out)
        for n in self.kind:
            if re.fullmatch("clkload[0-9]+", n):
                self.out[n] = "X"

    def source(self, n, pin):
        wire = self.net.pins[n][pin]
        if wire not in self.net.source:
            return wire
        driver = self.net.source[wire]
        return driver+"."+self.net.out[driver]


class Tables(DelayTables):
    def __init__(self, net, sdf, layout):
        self.read_tables(sdf.decode(), View(net), CENSUS[layout])


class Select:
    def __init__(self, bit):
        self.profile = population(bit)
        self.mask = FULL

    def assignment(self, wire, lane):
        if wire == "ui_in[0]":
            return 0, FULL
        if wire.startswith("uio_in["):
            return FULL, FULL
        before, _ = self.profile.assignment(wire, lane)
        # The lane Q holds word zero. a1 and b1 hold word one throughout.
        return before, before

    def answers(self, kind):
        return self.profile.answers(kind)


def lead(t, r, capture):
    require(r.launch == "ui_in[0]" and r.hops[0][2] == 0, "wrong port or polarity")
    cells = (0,0)
    wires = t.interconnect(capture, "D", r.edge)
    for n, p, start, end in r.hops:
        cells = plus(cells, t.arcs[n,p,end])
        wires = plus(wires, t.interconnect(n,p,start))
    clock = t.clock(capture, 0)
    setup = t.setup[capture,r.edge]
    lead_ps = minus(plus(cells,wires,setup,(UNCERTAINTY,UNCERTAINTY)), clock)
    require(-10000 < lead_ps[0] <= lead_ps[1] < 20000, "invalid lead")
    return dict(lead_ps=lead_ps, cell_ps=cells, wire_ps=wires, setup_ps=setup,
                capture_clock_ps=clock, logic_stages=len(r.hops))


def trace(net, cone, lane, bit, select=False, stimulus=None):
    """Return disjoint launch masks indexed by pin-level switching route."""
    pop = stimulus if stimulus is not None else (Select(bit) if select else population(bit))
    values = net.evaluate(lane, cone, pop)
    leaves, order, results = cone
    paths = defaultdict(list)
    for wire in leaves:
        initial, final, stable = values[wire]
        moving = initial ^ final
        if not moving:
            continue
        allowed = wire == "ui_in[0]" if select else wire.startswith(f"lane_{lane}.")
        require(moving == FULL and not stable and allowed,
                "different lane or multiple launch sources")
        launch = wire if select else net.source[wire]
        for sense, mask in enumerate((final,initial)):
            if mask:
                paths[wire].append(PathRecord(mask, sense, launch, ()))
    require(len(paths) == 1, "single launch required")
    for wire, inputs, _ in order:
        initial, final, _ = values[wire]
        before = (final, initial)
        change = initial ^ final
        if not change:
            continue
        used = 0
        gate = net.source[wire]
        for p, src in inputs.items():
            if not paths[src]:
                continue
            okay = change
            for q, arg in inputs.items():
                if p != q:
                    okay &= values[arg][2]
            for r in paths[src]:
                for sense, mask in enumerate(before):
                    active = okay & r.mask & mask
                    if active:
                        require(not active & used, "ambiguous pin chain")
                        used |= active
                        hop = (gate, p, r.edge, sense)
                        paths[wire].append(PathRecord(active, sense, r.launch, r.hops+(hop,)))
    return [(values, paths[w], values[w][0] ^ values[w][1]) for w in results]


def describe(net, lane, outbit, word, item):
    route, timing, capture, values = item
    require(route.mask & (1 << word), "missing common witness")
    chain = []
    sides = {}
    side_values = {}
    src = route.launch
    for gate, pin, edge, _ in route.hops + ((capture,"D",route.edge,None),):
        wire = net.pins[gate][pin]
        port = src == "ui_in[0]"
        require(net.source.get(wire,wire) == src and ((values[wire][0] >> word) & 1) == edge,
                "polarity or driver")
        driver = src if port else src+"/"+net.out[src]
        chain.append([wire, edge, driver, gate+"/"+pin])
        if gate != capture:
            for q, w in net.pins[gate].items():
                if q in (pin, net.out[gate]):
                    continue
                require((values[w][2] >> word) & 1, "uncertain side input")
                sides[gate+"/"+q] = w
                side_values[gate+"/"+q] = (values[w][0] >> word) & 1
        src = gate
    key = "select_port" if route.launch == "ui_in[0]" else "launch_q"
    return dict(lane=lane, output=outbit, path=chain, side=sides, case=side_values,
                capture_d=chain[-1][3], timing=timing, **{key:chain[0][2]})


def groups(sets, mask=FULL, chosen=()):
    """Enumerate joint path classes by bitset intersection, never by sampling."""
    if not sets:
        yield mask, chosen
        return
    for row in sets[0]:
        common = mask & row[0].mask
        if common:
            yield from groups(sets[1:], common, chosen+(row,))


def margins(quad, control, select=False):
    """Integer femtoseconds. Order is Direct copy 1, 2, then alternate 1, 2."""
    orders = [[], []]
    controls = []
    for c in CORNERS:
        pairs = [x[1][c]["lead_ps" if select else "period_ps"] for x in quad]
        controls.append(min(fs(p[0]) for p in pairs) - control[c])
        for i in range(2):
            a, b = pairs[i], pairs[i+2]
            orders[0].append(fs(b[0])-fs(a[1]))
            orders[1].append(fs(a[0])-fs(b[1]))
    return min(controls), [min(x) for x in orders]


def solve(label, select=False):
    record, raw, sdfs, _, _ = files(label)
    net = Net(raw, record["registers"])
    views = {c:Tables(net, sdfs[c], label) for c in CORNERS}
    control = {c:fs(record["timing"][c]["select" if select else "held"]["control_ps"]) for c in CORNERS}
    summaries = {}
    cones = {k:net.cone(k) for k in range(2,14)}
    for task,start in [("add",2), ("fir",8)]:
        for arm in ("draw","search"):
            summaries[task+"_"+arm] = dict(changes=0, certified=0, classes=0,
                                          qualified=[0,0], best=None, selected=None)
        for bit in range(16):
            prepared = {}
            for lane in range(start,start+6):
                outputs = trace(net, cones[lane], lane, bit, select)
                for j, (values, paths, changed) in enumerate(outputs):
                    cap = net.source[f"lane_{lane}.sampled[{j}]"]
                    rows = []
                    for path in paths:
                        scores = {c:(lead if select else score)(view,path,cap) for c,view in views.items()}
                        rows.append((path,scores,cap,values))
                    prepared[lane,j] = rows,changed
            for arm in ("draw","search"):
                key = task+"_"+arm
                lanes = ARMS[key]
                acc = summaries[key]
                for j in range(8):
                    cases = [prepared[k,j] for k in lanes]
                    changed = cases[0][1]
                    require(all(mask==changed for _,mask in cases), "task changed")
                    acc["changes"] += changed.bit_count()
                    used = 0
                    for mask, quad in groups([paths for paths,_ in cases]):
                        require(not (mask & used) and mask & changed == mask, "invalid joint mask")
                        used |= mask
                        n = mask.bit_count()
                        acc["classes"] += 1
                        acc["certified"] += n
                        word = (mask & -mask).bit_length()-1
                        margin, gaps = margins(quad,control,select)
                        for i,gap in enumerate(gaps):
                            value = min(margin,gap)
                            if value > 50000:
                                acc["qualified"][i] += n
                            rank = (value,-i,-j,-bit,-word)
                            if acc["best"] is None or rank > acc["best"]:
                                acc["best"] = rank
                                acc["selected"] = dict(
                                    direction=("direct","challenger")[i], gap_fs=gap, control_gap_fs=margin,
                                    score_fs=value, clears_25ps=value>50000, changing_input=bit, target=j,
                                    stimulus=vector((word,word ^ (1 << bit))), identical_routes=n,
                                    paths=[describe(net,k,j,word,x) for k,x in zip(lanes,quad,strict=True)])
        for arm in ("draw","search"):
            row = summaries[task+"_"+arm]
            row.pop("best")
            require(sum(row["qualified"]) <= row["certified"] <= row["changes"], "counts")
            print(label,task,arm,row["certified"],row["qualified"],
                  None if not row["selected"] else row["selected"]["score_fs"],flush=True)
    return dict(gds_sha256=record["gds_sha256"], netlist=record["netlist"],
                sdf_sha256={k:digest(b) for k,b in sdfs.items()},
                control_fs=control, comparisons=summaries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path, help="create a new search file")
    parser.add_argument("--select", action="store_true", help="separate UI0 lead experiment on dual")
    args = parser.parse_args()
    verify()
    plan, dest = ("phase-plan.md", "phase-selection.json") if args.select else ("plan.md", "selection.json")
    endpoint = "select_lead_target_bit" if args.select else "held_launch_target_bit"
    names = ["dual"] if args.select else CENSUS
    result = dict(schema=SCHEMA, endpoint=endpoint, physical=False,
                  plan_sha256=digest((OUT/plan).read_bytes()),
                  approved_for_testing=False, layouts={name:solve(name, args.select) for name in names})
    body = formatted(result)
    if args.write:
        with args.write.open("xb") as dest:
            dest.write(body)
    else:
        require((OUT/dest).read_bytes() == body, "different search output")
    print("Selection SHA-256", digest(body))


if __name__ == "__main__":
    main()
