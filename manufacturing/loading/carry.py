"""Bind signed arithmetic, bypass and calibration nets to Magic exports."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from itertools import product

from asic.carryjoint import trials
from asic.carryline import timing as large
from asic.carryspan import assay, timing
from asic.carrytile import audit as tile
from asic.recurrence import archives
from characterization.library import CMOS, FIVE, check_files, verify
from manufacturing import dsp_pex
from manufacturing.comparison import CORNERS
from manufacturing.devices import schematic
from manufacturing.devices.sources import PNL
from manufacturing.flat import graph, network, proof
from manufacturing.panels import bounds, extract
from manufacturing.records import digest, formatted, require

from . import collect, passive, rational, recount

PLAN = "66e0249f181c00668bd69636783e44849befd576b0dfc9058ba514819bb6eb4d"
JOINT_PLAN = "e6f8dc2902de777c098487785667e948957120d7bd8049261b917b58334474ba"
REPEATED = {m: density for density in trials.RUNS for m in trials.modes(density)}
GROUP = {m: g for g, layouts in assay.LAYOUTS.items() for m in layouts}
GROUP.update(dict.fromkeys(REPEATED, "joint"))
STRICT_PLAN = "cf44400e960b32143f4d0d88de714f0bc4a366336fa30b6206b397828d9e965d"
GROUP.update(dict.fromkeys(extract.STRICT, "joint"))
TILE_PLAN = "57ce09896c30c5c363804f08a61a99d2588e7f54db80e0cb17660faa522455dc"
TILE_CASES = extract.TILE_STRICT + extract.TILE_MANUAL
GROUP.update(dict.fromkeys(TILE_CASES, "tile"))
ANTENNAS = {
    "carrytile": 0,
    "carryfliptile": 1,
    "carryrace": 0,
    "carryfliprace": 0,
    "carrybase": 0,
    "carryflipbase": 1,
    "carryspan": 0,
    "carryflipspan": 0,
    "carryspace": 2,
    "carryflipspace": 6,
    "carryjoint": 5,
    "carryflipjoint": 12,
    "carryjoint60": 9,
    "carryflipjoint60": 7,
}
OUT = timing.REPORTS
MODELS = network.CASES
PROTOCOL = "feedback-carry-load"
PREFIX = "audit/carryline-reports/"


def original(mode):
    require(mode in GROUP, "unknown layout")
    return mode.removeprefix("strict-").removeprefix("manual-")


def bank_width(mode):
    if mode in TILE_CASES or mode in tile.stage.MODES:
        return 64
    return 128 if GROUP[mode] == "span" else 256


def protocol(mode):
    require(
        mode in GROUP and digest((collect.HERE / "carry-plan.md").read_bytes()) == PLAN,
        "base protocol",
    )
    if mode in TILE_CASES:
        require(
            digest((tile.ROOT.parent / "loading-plan.md").read_bytes()) == TILE_PLAN,
            "two-lane protocol",
        )
        return TILE_PLAN
    if original(mode) in REPEATED:
        require(
            digest((collect.HERE / "joint-plan.md").read_bytes()) == JOINT_PLAN,
            "new protocol",
        )
        if mode in extract.STRICT:
            require(
                digest((bounds.BASE / "strict-extraction.md").read_bytes())
                == STRICT_PLAN,
                "strict plan",
            )
            return STRICT_PLAN
        return JOINT_PLAN
    return PLAN


def repeated(mode, *, raw=False, fetch=False):
    if raw:
        verify(fetch)
    samples, reports = trials.summaries(
        REPEATED[mode], record=False, raw=raw, fetch=fetch
    )
    return {mode + "-" + c + ".rpt": v for c, v in samples[mode].items()}, reports


def tiles(mode, *, raw=False, fetch=False):
    if raw:
        verify(fetch)
    samples, reports = tile.summaries(mode.replace("flip", ""), raw=raw, fetch=fetch)
    return {mode + "-" + c + ".rpt": v for c, v in samples[mode].items()}, reports


def source(mode, fetch=False):
    protocol(mode)
    check_files(FIVE, fetch, CMOS)
    files = bounds.package(original(mode), fetch)[0]
    name, folder, _ = extract.stage(mode)
    receipt = json.loads((folder / (extract.STAGE + ".json")).read_bytes())
    response = extract.verify(mode)
    require(
        name == original(mode)
        and response["records"]["bare"]["gds"] == digest(files[bounds.GDS]),
        "bare stream",
    )
    return files[PNL], receipt, response


def placed_diodes(antennas):
    out = Counter()
    for instance, w in antennas.items():
        require(
            instance.startswith("ANTENNA_")
            and set(w) == {"A", "VDD", "VSS"}
            and w["VSS"] == "VGND"
            and w["VDD"] == "VPWR"
            and w["A"] not in graph.PORTS,
            "rail diode",
        )
        out[("dantenna", 780, 780, w["VSS"], w["A"])] += 1
        out[("dpantenna", 1340, 1050, w["A"], w["VDD"])] += 1
    return out


def check_diodes(expected, observed, mapping):
    ordered = Counter()
    for (kind, l, w, a, b), n in expected.items():
        require(a in mapping and b in mapping, "diode on missing terminal")
        ordered[kind, l, w, mapping[a], mapping[b]] += n
    require(
        ordered == observed, "different diode model, polarity, size or multiplicity"
    )


def split(text):
    # Keep MOS rows in their original order and restore consecutive indices.
    # Each diode must also be found in the bound powered-cell schematic.
    mos = []
    diodes = Counter()
    count = 0
    for row in text.splitlines():
        if not row.startswith("X"):
            mos.append(row)
            continue
        fields = row.split()
        require(fields[0] == f"X{count}", "nonconsecutive device")
        count += 1
        if fields[3] in ("dantenna", "dpantenna"):
            _, a, b, kind, *rest = fields
            p = dict(item.split("=") for item in rest)
            require(len(rest) == 2 and set(p) == {"l", "w"}, "diode parameters")
            diodes[kind, graph.nm(p["l"]), graph.nm(p["w"]), a, b] += 1
        elif not diodes:
            mos.append(row)
        else:
            mos.append(
                "X"
                + str(count - 1 - sum(diodes.values()))
                + " "
                + row.split(maxsplit=1)[1]
            )
    return "\n".join(mos), diodes


def trace_packet(mode, fetch):
    group = GROUP[mode]
    mode = original(mode)
    if group == "tile":
        summaries, reports = tiles(mode, raw=True, fetch=fetch)
        info = tile.document(mode)
    elif mode in REPEATED:
        summaries, reports = repeated(mode, raw=True, fetch=fetch)
        info = trials.doc(mode)
    else:
        summaries, pin = assay.receipt(group)
        job = "feedback-carry-" + group
        reports = archives.raw(pin, job, fetch)
        info = assay.document(group, mode)
    return read_paths(mode, group, info, summaries, reports)


def read_paths(mode, group, info, summaries, reports):
    """Resolve all path endpoints against one selected timing archive."""
    census = info["registers"]
    model = timing if group in ("span", "tile") else large
    path_groups = timing.groups(bank_width(mode)) if model is timing else large.groups()
    refs = []
    for c in CORNERS:
        key = mode + "-" + c
        text = reports[assay.PREFIX + key + ".json"]
        doc = json.loads(text)
        require(
            doc["report_sha256"] == digest(formatted(info))
            and doc["mode"] == mode
            and doc["corner"] == c,
            "timing input",
        )
        for view, sign in product(large.OBSERVATIONS, large.DIRECTIONS):
            table = summaries[key + ".rpt"][view][sign]
            lookup = {r["end"]: r for r in table}
            for label, indices in path_groups:
                packed = doc["views"][view]["files"][label + "_" + sign + ".json"]
                parsed = model.rows(model.unpack(packed), census)
                require(set(parsed) == set(indices), "timing census")
                for j in indices:
                    _, fs, entry = parsed[j]
                    pins = [r["pin"] for r in entry["source_path"]]
                    require(
                        len(pins) % 2 == 0
                        and len(pins) > 2
                        and digest(formatted(pins)) == lookup[j]["path"]
                        and lookup[j]["period_fs"] == fs
                        and pins[0] == census["source"] + "/Q"
                        and pins[-1] == census["state"][j] + "/D",
                        "path mismatch",
                    )
                    refs.append([c, view, sign, j, label, pins])
    return refs


def membership(mode, refs, pins):
    w = bank_width(mode)
    table = {}
    unique = {}
    hops = []
    incidence = []
    groups = {
        k: set() for k in ("data", "arithmetic", "bypass", "bit31", "taps", "clocks")
    }
    for corner, view, sign, index, label, links in refs:
        require((corner, view, sign, index) not in table, "duplicate path")
        table[corner, view, sign, index] = True
        clock = [pins[links[k].rsplit("/", 1)[0] + "/CLK"] for k in (0, -1)]
        groups["clocks"].update(clock)
        route = []
        tap = index >= w
        require(tap == (label == "taps"), "path class")
        for a, b in zip(links[::2], links[1::2], strict=True):
            net = pins[a]
            require(net == pins[b], "disconnected " + a + " and " + b)
            if (a, b) not in unique:
                unique[a, b] = len(hops)
                hops.append([a, b, net])
            route.append(unique[a, b])
            groups["taps" if tap else "data"].add(net)
            if not tap:
                groups[view].add(net)
                if index % 32 == 31:
                    groups["bit31"].add(net)
        incidence.append([corner, view, sign, index, label, clock, route])
    require(
        len(incidence) == 12 * (w + 16)
        and groups["data"] == groups["arithmetic"] | groups["bypass"],
        "path count",
    )
    return {"hops": hops, "paths": incidence}, groups


def physical(mode, source_bytes, refs, *, antenna_count=None):
    antennas = {}
    left, pins, desc = graph.schematic_graph(
        source_bytes, schematic.DEFAULT.read_bytes(), antennas=antennas
    )
    require(
        len(antennas)
        == (ANTENNAS[original(mode)] if antenna_count is None else antenna_count),
        "antenna count",
    )
    diodes = placed_diodes(antennas)
    index, groups = membership(mode, refs, pins)
    table = {
        "tests": {
            "target": [{"launch_q": refs[0][-1][0], "capture_d": refs[0][-1][-1]}]
        }
    }
    return left, pins, desc, diodes, index, groups, table


def build(mode, fetch):
    pnl, rcpt, response = source(mode, fetch)
    if original(mode) in REPEATED or mode in TILE_CASES:
        require(
            extract.verify(mode, raw=True, fetch=fetch) == response,
            "different extraction",
        )
    refs = trace_packet(mode, fetch)
    evidence = archives.raw(rcpt, extract.STAGE, fetch)
    return prepare(
        mode, pnl, rcpt, response, refs, evidence, extract.PREFIX, protocol(mode)
    )


def prepare(
    mode, pnl, rcpt, response, refs, evidence, prefix, plan, *, antenna_count=None
):
    """Build a graph certificate from one bound netlist, path set and extraction."""
    left, pins, desc, diodes, index, groups, table = physical(
        mode, pnl, refs, antenna_count=antenna_count
    )
    signals = set.union(*groups.values())
    print(
        mode,
        "paths",
        len(refs),
        "unique terminals",
        len(signals),
        "devices",
        sum(left.values()),
        sum(diodes.values()),
        flush=True,
    )
    models = {}
    base = None
    for case in MODELS:
        item = response["records"][case]
        text = dsp_pex.unpack(json.loads(evidence[prefix + case + ".json"]))
        require(digest(text.encode()) == item["text_sha256"], "different SPICE")
        cleaned, rail = split(text)
        cur = network.Extracted(cleaned)
        require(
            cur.series["X"] + sum(rail.values()) == item["elements"]["X"]
            and cur.series["C"] == item["elements"]["C"]
            and cur.signs == item["signs"]
            and not cur.signs["negative"],
            "unaccounted elements",
        )
        mapping, history = graph.match(left, cur.edges)
        graph.verify(left, cur.edges, mapping)
        check_diodes(diodes, rail, mapping)
        faults = collect.controls(left, cur.edges, mapping, pins, table)
        if base is None:
            base = (cur.edges, mapping, rail, history, faults)
        else:
            require(
                base == (cur.edges, mapping, rail, history, faults),
                "graph drift between streams",
            )
        projection = passive.project(
            {name: mapping[name] for name in signals}, cur.nodes, cur.load
        )
        models[case] = {
            "gds": item["gds"],
            "spice": item["text_sha256"],
            "model": projection,
            "stats": cur.summary(),
        }
        print(
            mode,
            case,
            "graph",
            len(mapping),
            "nodes, floating",
            len(projection["diagonal"]),
            flush=True,
        )
        del cur, text, cleaned
    return {
        "schema": "sv-carry-loads-1",
        "plan": plan,
        "source": rcpt["pin"]["commit"],
        "mode": mode,
        "physical": False,
        "approved": False,
        "pnl": digest(pnl),
        "mapping": mapping,
        "cells": desc,
        "controls": faults,
        "history": history,
        "transistors": collect.rows(base[0]),
        "diodes": collect.rows(rail),
        "membership": index,
        "models": models,
    }


def expand(mode, membership_record):
    """Authenticate the compact path index against all published endpoint hashes."""
    mode = original(mode)
    if mode in tile.stage.MODES:
        tables, _ = tiles(mode)
    elif mode in REPEATED:
        tables, _ = repeated(mode)
    else:
        tables, _ = assay.receipt(GROUP[mode])
    return check_membership(mode, membership_record, tables)


def check_membership(mode, membership_record, tables):
    records = []
    look = {}
    for c, view, sign in product(CORNERS, large.OBSERVATIONS, large.DIRECTIONS):
        table = tables[mode + "-" + c + ".rpt"][view][sign]
        for row in table:
            look[c, view, sign, row["end"]] = row["path"]
    hops = membership_record["hops"]
    width = bank_width(mode)
    for c, view, sign, j, label, _, route in membership_record["paths"]:
        require(
            all(type(k) is int and 0 <= k < len(hops) for k in route),
            "invalid hop index",
        )
        links = [p for k in route for p in hops[k][:2]]
        expected = "taps" if j >= width else "lane_" + str(j // 32)
        require(
            label == expected
            and look.pop((c, view, sign, j), None) == digest(formatted(links)),
            "wrong path",
        )
        records.append([c, view, sign, j, label, links])
    require(not look, "missing paths")
    return records


def terminal_record(mode, cert):
    """Fix graph and path identity before summarising signs or matching fills."""
    design = original(mode)
    require(mode in TILE_CASES, "terminal record needs a two-lane layout")
    membership = cert["membership"]
    identity = {
        key: digest(formatted(cert[key]))
        for key in (
            "mapping",
            "cells",
            "controls",
            "history",
            "transistors",
            "diodes",
            "membership",
        )
    }
    identity["powered_netlist"] = cert["pnl"]
    identity["bare_passive"] = digest(formatted(cert["models"]["bare"]))
    return {"identity": identity, "examples": selected_paths(design, membership)}


def selected_paths(design, membership):
    """Follow typical falling paths from the previously published common inputs."""
    if design not in tile.PAIRS["carrytile"]:
        return {}
    raw = (tile.ROOT / "direct/results.json").read_bytes()
    require(
        digest(raw)
        == "7a09f6acdf0e10000ba94eae993533684f9029b7aaf655b1cedc32043819d147",
        "changed direct-port endpoints",
    )
    observed = json.loads(raw)["reports"][design]["examples"]
    modes = tile.document(design)["methods"]
    timings = tiles(design)[0][design + "-tt.rpt"]["arithmetic"]["fall"]
    table = {r["end"]: r for r in timings}
    result = {}
    for k in (31, 32):
        indices = [(a, row) for a, n, row in observed if n == k]
        require(
            [a for a, _ in indices] == [0, 1, 2]
            and all(row == indices[0][1] for _, row in indices),
            "operand families disagree",
        )
        outputs = {}
        for lane, method in enumerate(modes):
            value, positions = indices[0][1][method]
            require(len(positions) == 1, "expected a unique maximum")
            end = 32 * lane + positions[0]
            candidate = [
                p
                for p in membership["paths"]
                if p[:4] == ["tt", "arithmetic", "fall", end]
            ]
            require(
                len(candidate) == 1 and candidate[0][4] == "lane_" + str(lane),
                "missing selected path",
            )
            hops = [membership["hops"][n] for n in candidate[0][-1]]
            path_hash = digest(formatted([pin for a, b, _ in hops for pin in (a, b)]))
            require(
                table[end]["path"] == path_hash and table[end]["period_fs"] == value,
                "different maximizing path",
            )
            outputs[method] = {
                "bit": positions[0],
                "end": end,
                "period_fs": value,
                "path": path_hash,
                "nets": [net for _, _, net in hops],
            }
        result[f"{(1 << k) - 1:08X}"] = outputs
    return result


def solve(
    mode,
    cert,
    pnl,
    response,
    receipt,
    rematch=True,
    *,
    frames=None,
    plan=None,
    antenna_count=None,
):
    if plan is None:
        plan = protocol(mode)
    require(
        cert["schema"] == "sv-carry-loads-1"
        and cert["mode"] == mode
        and cert["plan"] == plan
        and cert["physical"] is cert["approved"] is False
        and cert["pnl"] == digest(pnl)
        and cert["source"] == receipt["pin"]["commit"],
        "identity",
    )
    refs = (
        expand(mode, cert["membership"])
        if frames is None
        else check_membership(mode, cert["membership"], frames)
    )
    left, pins, desc, diodes, index, groups, table = physical(
        mode, pnl, refs, antenna_count=antenna_count
    )
    mapping = cert["mapping"]
    require(
        index == cert["membership"] and desc == cert["cells"],
        "schematic or path membership changed",
    )
    devices = proof.recover(cert["transistors"])
    graph.verify(left, devices, mapping)
    diode_rows = cert["diodes"]
    observed = Counter({tuple(row[:-1]): row[-1] for row in diode_rows})
    require(collect.rows(observed) == diode_rows, "duplicate diodes")
    check_diodes(diodes, observed, mapping)
    require(
        collect.controls(left, devices, mapping, pins, table) == cert["controls"],
        "unverified controls",
    )
    if rematch:
        discovered, h = graph.match(left, devices)
        require(
            discovered == mapping and cert["history"] == h,
            "ambiguous or changed mapping",
        )
    require(set(cert["models"]) == set(MODELS), "network inventory")
    signals = set.union(*groups.values())
    intervals = {}
    exact = {}
    for k in MODELS:
        info = response["records"][k]
        actual = cert["models"][k]
        reported = actual["stats"]
        model = actual["model"]
        require(
            actual["spice"] == info["text_sha256"]
            and actual["gds"] == info["gds"]
            and reported["fingers"]
            == sum(devices.values())
            == info["elements"]["X"] - sum(observed.values())
            and reported["nets"] == len(mapping)
            and reported["capacitor_rows"] == info["elements"]["C"]
            and reported["signature"] == graph.multiset(devices)
            and reported["signs"] == info["signs"]
            and not reported["signs"].get("negative")
            and reported["capacitor_only"] == len(model["floating"])
            and not set(mapping.values()) & set(model["floating"])
            and set(model["sources"]) == signals,
            "projection or component statistics",
        )
        projected = passive.Passive(model)
        intervals[k] = {n: projected.solve(n) for n in sorted(signals)}
        if k in ("bare", "filler"):
            exact[k] = rational.reduce_network(model)
            for n, v in exact[k].items():
                item = intervals[k][n]
                for lower, upper in [
                    item["floating"],
                    item["flux"],
                    (item["cut"], item["grounded"]),
                ]:
                    require(lower <= v <= upper, "independent load solutions disagree")
        print(mode, k, "verified", len(signals), "projected loads", flush=True)
    csv_buffer = io.StringIO()
    csv_writer = csv.writer(csv_buffer, lineterminator="\n")
    csv_writer.writerow(["net", "bare", "filler", "difference", "direction", *groups])
    delta = {}
    for n in sorted(signals):
        a = exact["bare"][n]
        b = exact["filler"][n]
        delta[n] = b - a
        lo, hi = recount.difference(
            intervals["filler"][n], intervals["bare"][n], "floating"
        )
        require(lo <= b - a <= hi, "difference interval")
        csv_writer.writerow(
            [
                n,
                a,
                b,
                b - a,
                rational.sign(b - a),
                *[int(n in values) for values in groups.values()],
            ]
        )
    totals = {}
    for name, nets in groups.items():
        peak = max(abs(delta[n]) for n in nets)
        totals[name] = {
            "count": len(nets),
            "directions": dict(Counter(rational.sign(delta[n]) for n in nets)),
            "maximum": str(peak),
            "maximizers": sorted(n for n in nets if abs(delta[n]) == peak),
            "intervals": {
                case: recount.compare(intervals, nets, case)
                for case in ("filler", "drawing")
            },
        }
    summary = {
        "mode": mode,
        "source": cert["source"],
        "plan": plan,
        "units": "1e-24 F",
        "physical": False,
        "approved": False,
        "paths": len(refs),
        "nets": len(signals),
        "populations": totals,
        "overlap": {
            a + " / " + b: len(x & groups[b])
            for a, x in groups.items()
            for b in groups
            if a < b
        },
        "diodes": sum(diodes.values()),
        "fingers": sum(left.values()),
        "nodes": len(mapping),
        "controls": cert["controls"]["rejected"],
        "two_signs": {"higher", "lower"} <= set(totals["data"]["directions"]),
    }
    if mode in TILE_CASES:
        summary["terminals"] = terminal_record(mode, cert)
    print(
        mode,
        "data",
        totals["data"]["directions"],
        "prediction",
        summary["two_signs"],
        flush=True,
    )
    return {
        "summary.json": formatted(summary),
        "exact.csv": csv_buffer.getvalue().encode(),
        "signals.csv": recount.changes_csv(mapping, intervals, groups),
    }


def run(mode, fetch=False):
    cert = build(mode, fetch)
    binary = collect.packed(cert)
    pnl, receipt, response = source(mode)
    result = solve(mode, json.loads(gzip.decompress(binary)), pnl, response, receipt)
    out = OUT / mode
    out.mkdir(parents=True, exist_ok=False)
    for name, data in {**result, "network.json.gz": binary}.items():
        with (out / name).open("xb") as f:
            f.write(data)
    print("::notice title=Passive load analysis::", mode, digest(binary), len(binary))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=tuple(GROUP))
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    try:
        run(args.mode, args.fetch)
    except Exception as err:
        print(
            "::error title=Per-wire proof::",
            args.mode,
            type(err).__name__,
            " ".join(str(err).split())[-440:],
            flush=True,
        )
        raise
