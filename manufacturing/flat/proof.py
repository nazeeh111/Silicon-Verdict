"""A portable witness for every channel and the studied signal names."""

from collections import Counter
from pathlib import Path

from asic.recurrence import followup
from characterization.library import CMOS, FIVE, check_files
from manufacturing import recurrence
from manufacturing.devices import schematic
from manufacturing.devices.sources import PNL
from manufacturing.records import digest, formatted, require

from . import graph, network

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "study.json"
CERT = ROOT / "witness.json"
REG = ROOT.parent / "dsp" / "connectivity.md"


def terminals():
    prior, plan, _ = followup.frozen()
    choice = plan["arms"]["model"]["choices"]["single_active"]
    require(
        choice["ab"] == [205, 2] and choice["states"] == [2, 3, 28],
        "arithmetic endpoint",
    )
    paths = {}
    for s in choice["paths"]:
        launch = s["launch_q"].split("/")[0]
        capture = s["capture_d"].split("/")[0]
        require(
            s["path"][0][2] == s["launch_q"] and s["path"][-1][3] == s["capture_d"],
            "path binding",
        )
        targets = [(k, w, x, y) for k, (w, _, x, y) in enumerate(s["path"])]
        targets += [
            ("launch", None, launch + "/CLK", None),
            ("capture", None, capture + "/CLK", None),
        ]
        paths[str(s["lane"])] = targets
    require(set(paths) == {"10", "11", "12", "13"}, "four paths")
    return prior, paths


def signals(pins, paths):
    selected = {}
    for lane, chain in paths.items():
        names = []
        for i, w, x, y in chain:
            net = pins[x]
            if y:
                require(net == w == pins[y], "wrong physical pin " + x)
            names.append(net)
        selected[lane] = names
    return selected


def from_library(fetch):
    check_files(FIVE, fetch, CMOS)
    design = recurrence.restore(recurrence.core_parts())["two"]
    return design[PNL], schematic.DEFAULT.read_bytes()


def readout(d, selected, mapping):
    result = {}
    for net in sorted({k for names in selected.values() for k in names}):
        node = mapping[net]
        rail = sum(d.load[tuple(sorted((node, v)))] for v in ("VPWR", "VGND"))
        result[net] = {
            "terminal": node,
            "incident_ff": network.ff(d.incident[node]),
            "rail_ff": network.ff(rail),
            "other_ff": network.ff(d.incident[node] - rail),
        }
    return result


def controls(pnl, lib, right):
    tests = {}
    for fault in ["D", "width"]:
        altered = graph.schematic_graph(pnl, lib, fault)[0]
        try:
            graph.match(altered, right)
        except ValueError as exc:
            require(
                str(exc)
                in (
                    "parallel edge counts",
                    "different net partitions",
                    "MOS connectivity, width, length, model or multiplicity",
                ),
                "non-discriminating failure",
            )
            tests[fault] = {
                "rejected": True,
                "reason": str(exc),
                "signature": graph.multiset(altered),
            }
        else:
            raise ValueError("accepted corrupted circuit " + fault)
    return tests


def generate(fetch=False):
    prior, chains = terminals()
    panel, r = network.receipt()
    require(panel["records"]["bare"]["gds"] == prior["gds_sha256"], "other DSP route")
    source = from_library(fetch)
    left, pins, summary = graph.schematic_graph(*source)
    selected = signals(pins, chains)
    networks = {}
    changes = {}
    table = {}
    for name, text in network.exported(fetch):
        cur = network.Extracted(text)
        target = panel["records"][name]
        require(
            cur.series == target["elements"] and cur.signs == target["signs"],
            "partial SPICE",
        )
        if name == "bare":
            bare = cur
            mapping, steps = graph.match(left, cur.edges)
            witness = {
                "nets": mapping,
                "schematic": [[*t, n] for t, n in sorted(left.items())],
                "extracted": [[*t, n] for t, n in sorted(cur.edges.items())],
                "signal_pins": {
                    k: pins[k]
                    for group in chains.values()
                    for _, _, x, y in group
                    for k in (x, y)
                    if k
                },
            }
            rejected = controls(*source, cur.edges)
        else:
            graph.verify(left, cur.edges, mapping)
            changes[name] = network.changes(bare, cur)
        networks[name] = cur.summary()
        table[name] = readout(cur, selected, mapping)
        print(name, networks[name], flush=True)

    return {
        "schema": "sv5-connectivity-1",
        "evidence": "model_diagnostic",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "method": digest(REG.read_bytes()),
        "panel": r["pin"]["commit"],
        "schematic": summary,
        "ports": len(graph.PORTS),
        "schematic_signature": graph.multiset(left),
        "failures": rejected,
        "networks": networks,
        "comparisons": changes,
        "signals": selected,
        "loading": table,
        "refinement": steps,
        "witness": digest(formatted(witness)),
    }, witness


def recover(records):
    out = Counter()
    for *k, n in records:
        require(
            type(n) is int
            and n > 0
            and len(k) == 7
            and graph.edge(*k) == tuple(k)
            and tuple(k) not in out,
            "MOS multiset",
        )
        out[tuple(k)] = n
    return out


def verify(record, proof, search=False):
    panel, r = network.receipt()
    prior, chains = terminals()
    require(
        record["witness"] == digest(formatted(proof))
        and record["schema"] == "sv5-connectivity-1"
        and record["evidence"] == "model_diagnostic"
        and record["physical"] is record["approved"] is False
        and record["decision"] == "HOLD"
        and record["method"] == digest(REG.read_bytes())
        and record["panel"] == r["pin"]["commit"]
        and prior["gds_sha256"] == panel["records"]["bare"]["gds"],
        "evidence scope",
    )
    left, right = [recover(proof[k]) for k in ("schematic", "extracted")]
    m = proof["nets"]
    graph.verify(left, right, m)
    if search:
        mapping, history = graph.match(left, right)
        require(mapping == m and history == record["refinement"], "partition replay")
    require(
        graph.multiset(left) == record["schematic_signature"]
        and record["ports"] == len(graph.PORTS)
        and record["refinement"][-1] == [len(m), 1]
        and set(record["failures"]) == {"D", "width"}
        and all(
            v["rejected"] is True and v["signature"] != record["schematic_signature"]
            for v in record["failures"].values()
        ),
        "source or controls",
    )
    dims = Counter()
    for (model, length, width, *_), mult in left.items():
        dims[model, length, width] += mult
    source = record["schematic"]
    require(
        sum(dims.values()) == sum(int(k) * n for k, n in source["ng"].items())
        and sum(source["ng"].values()) == source["calls"]
        and [[*t, n] for t, n in sorted(dims.items())] == source["sizes"],
        "finger expansion",
    )
    signals_by_lane = signals(proof["signal_pins"], chains)
    require(record["signals"] == signals_by_lane, "disconnected signal")
    keys = {k for names in signals_by_lane.values() for k in names}
    checksum = graph.multiset(right)
    require(
        set(record["networks"]) == set(record["loading"]) == set(network.CASES)
        and set(record["comparisons"]) == {"drawing", "filler"},
        "missing controls",
    )
    for name, s in record["networks"].items():
        require(
            s["signature"] == checksum
            and s["fingers"] == sum(dims.values())
            and s["nets"] == len(m)
            and s["unique"] == len(right)
            and s["signs"] == panel["records"][name]["signs"]
            and s["capacitor_rows"] == sum(s["signs"].values()),
            "net or capacitor counts",
        )
        require(set(record["loading"][name]) == keys, "omitted nets")
        for k, v in record["loading"][name].items():
            require(
                v["terminal"] == m[k]
                and network.si(v["rail_ff"]) + network.si(v["other_ff"])
                == network.si(v["incident_ff"]),
                "load balance",
            )
        if name == "bare":
            continue
        delta = record["comparisons"][name]
        base = record["networks"]["bare"]
        require(
            sum(delta["incident_nets"].values()) == len(m)
            and delta["changed_common_value"] <= delta["overlap"]
            and delta["geometry_changes"] == len(delta["geometry_by_node_si"])
            and network.si(base["total_ff"]) + network.si(delta["total_delta_ff"])
            == network.si(s["total_ff"])
            and delta["matched_terms"] + delta["added"] == s["capacitor_rows"]
            and delta["matched_terms"] + delta["removed"] == base["capacitor_rows"]
            and delta["overlap"] + delta["pairs_removed"] == base["endpoint_pairs"]
            and delta["overlap"] + delta["pairs_added"] == s["endpoint_pairs"],
            "comparison totals",
        )
    return len(keys)
