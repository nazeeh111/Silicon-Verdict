"""Check actual clock trees and provenance without trusting the score files."""

import argparse
import json
import re
import zlib
from collections import Counter
from hashlib import sha256

from asic.recurrence import archives
from benchmark.product import io

from .. import choices, engine, leaves, lock, reports, routes
from ..program import HERE, canonical, need, sha
from . import recipe

ROOT = HERE / "fanout" / "records"
INDEX = ROOT / "index.json"
INITIAL = "3dd8d20551b6046a262180a69f3550dfd4aada4ed951339f31f1f1d0136659df"
ENGINE = "7ab019346e1972c1b5205a63095bc7735dcf07cbce58b2c0efeef819dd70778c"
PRODUCER = "8ecdb5e3e082bda5d7b04f67703a64bd8ca8b7aa"


def clock_map(netlist):
    """Resolve named connections in either order. No other signal is admissible."""
    drives = {}
    terminals = {}
    for inst, parts in re.findall(
        r"\bsg13cmos5l_buf_\d+\s+(clkbuf_\w+)\s*\(([^;]+)\);", netlist
    ):
        values = re.findall(r"\.([XA])\s*\(\s*(\w+)\s*\)", parts)
        pins = dict(values)
        need(
            len(values) == 2 and set(pins) == {"A", "X"} and inst not in terminals,
            "ambiguous clock buffer",
        )
        need(
            re.fullmatch(r"\s*\.[XA]\(\w+\),\s*\.[XA]\(\w+\)\s*", parts),
            "unread clock ports",
        )
        need(pins["X"] not in drives, "duplicate drivers")
        drives[pins["X"]] = pins["A"]
        terminals[inst] = pins
    need(
        terminals and set(re.findall(r"\bclkbuf_\w+\b", netlist)) == set(terminals),
        "clock cell coverage",
    )
    return terminals, drives


def tree(files, side, p, original=False):
    prefix = side + "/"
    v, layout, spef, log = (
        files[prefix + s]
        for s in ("routed.v", "routed.def", "routed.spef", "route.log")
    )
    by_net = reports.net_check.def_nets(layout)
    need(by_net == reports.net_check.spef_nets(spef), "different extracted terminals")
    loads = leaves.placements(v, layout, log)
    need(original or not loads, "unexpected balancing load")
    cells, parent = clock_map(v)
    terminals = {pin: n for n, pins in by_net.items() for pin in pins}
    need(len(terminals) == sum(map(len, by_net.values())), "repeated terminal")
    roots = []
    for inst, ports in cells.items():
        for pin, net in ports.items():
            need(terminals.get(inst + ":" + pin) == net, "wrong clock terminal")
        if ports["A"] == "clk":
            roots.append(inst)
    need(
        len(roots) == 1 and set(by_net["clk"]) == {"clk", roots[0] + ":A"},
        "primary clock",
    )
    main = cells[roots[0]]["X"]
    branches = {k: len(by_net[k]) - 1 for k in parent}
    expected = {
        f"bank{letter}{j}:CLK"
        for letter, n in (("Z", 10), ("X", 8 * (3 + p)))
        for j in range(n)
    }
    need({t for t in terminals if t.endswith(":CLK")} == expected, "clock sink count")
    known = (
        expected
        | {name + ":A" for name in loads}
        | {name + ":" + pin for name in cells for pin in ("A", "X")}
    )
    need(
        {t for node in parent for t in by_net[node]} == known - {roots[0] + ":A"},
        "clock network completeness",
    )
    depths = Counter()
    used = set()
    for pin in sorted(expected | {name + ":A" for name in loads}):
        node = terminals[pin]
        path = set()
        while node != "clk":
            need(node not in path and node in parent, "clock source unreachable")
            path.add(node)
            node = parent[node]
        used.update(path)
        if pin.endswith(":CLK"):
            depths[len(path)] += 1
    need(set(parent) == used, "dangling clock branch")
    violations = {}
    for corner in engine.asic.LIBS:
        limits = files[prefix + corner + "-limits.rpt"]
        violations[corner] = [
            " ".join(line.split()) for line in limits.splitlines() if "VIOLATED" in line
        ]
    return {
        "root": roots[0],
        "root_fanout": branches[main],
        "max_fanout": max(branches.values()),
        "branches": len(branches),
        "sinks": len(expected),
        "clock_depth": dict(sorted((str(k), n) for k, n in depths.items())),
        "dummy": len(loads),
        "violations": violations,
    }


def confirm_failure(fetch=False):
    """Demonstrate that a named port parser correction cannot clear the initial failure."""
    need(sha(routes.INDEX) == INITIAL, "original routing group changed")
    d = routes.read(3, choices.read())
    files = archives.raw(d["receipt"], "process-sparse-route3", fetch)
    expected = ["clkbuf_0_clk/X 8 16 -8 (VIOLATED)"]
    count = 0
    for label in d["results"]:
        meta, contents = io.decode(
            "route3", label, files[choices.PREFIX + label + ".json"]
        )
        need(not meta["error"], "missing layout")
        for side in engine.SIDES:
            r = tree(contents, side, 3, True)
            need(
                r["root_fanout"] == 16
                and r["dummy"] == 6
                and all(x == expected for x in r["violations"].values()),
                "root finding",
            )
            count += 1
    need(count == 132, "missing sides")
    print(
        count,
        "original layouts still fail fanout in all three libraries after resolving both buffer port orders",
    )


def source(p):
    need(type(p) is int and 0 <= p < 4, "fanout group")
    return "process-sparse-" + recipe.GROUPS[p]


def review(receipt, p, tools, forecast):
    need(
        sha(routes.INDEX) == INITIAL and sha(HERE / "engine.py") == ENGINE,
        "implementation source changed",
    )
    m = archives.check(receipt, source(p))
    need(
        m["head_sha"] == PRODUCER
        and m["created_at"] > forecast["receipt"]["manifest"]["updated_at"],
        "after registration",
    )
    inputs = engine.jobs(routes.name(p))
    need(
        set(m["files"]) == {choices.PREFIX + k + ".json" for k in ("tools", *inputs)},
        "lost task",
    )
    digest = sha256(recipe.script().encode()).hexdigest()
    expected = {
        **forecast["tools"],
        "phase": routes.name(p),
        "engine": ENGINE,
        "tcl": digest,
        "parent": recipe.PARENT,
        "plan": recipe.PLAN,
    }
    need(
        expected == tools
        and sha256(canonical(tools)).hexdigest()
        == m["files"][choices.PREFIX + "tools.json"],
        "changed toolchain",
    )


def reconstruct(p, receipt, files, forecast):
    phase = routes.name(p)
    tools = json.loads(files[choices.PREFIX + "tools.json"])
    review(receipt, p, tools, forecast)
    results = {}
    for key, (_, _, text) in engine.jobs(phase).items():
        meta, data = io.decode(phase, key, files[choices.PREFIX + key + ".json"])
        need(
            meta["input"] == lock.digest(text) and data["tree.tcl"] == recipe.script(),
            "wrong circuit or clock intervention",
        )
        if meta["error"]:
            results[key] = {"error": meta["error"], "issues": ["tool failure"]}
            continue
        record = reports.check(phase, key, data)
        for side in engine.SIDES:
            record["sides"][side]["clock"] = tree(data, side, p)
        results[key] = record
    return {
        "schema": "sv-alternate-clock-1",
        "group": p,
        "registration": recipe.REGISTERED,
        "predictions": choices.PIN,
        "receipt": receipt,
        "tools": tools,
        "physical": False,
        "approved": False,
        "results": results,
    }


def validate(doc, p, forecast):
    need(
        doc["schema"] == "sv-alternate-clock-1"
        and doc["group"] == p
        and doc["physical"] is doc["approved"] is False
        and doc["registration"] == recipe.REGISTERED
        and doc["predictions"] == choices.PIN,
        "evidence type",
    )
    review(doc["receipt"], p, doc["tools"], forecast)
    need(set(doc["results"]) == set(engine.jobs(routes.name(p))), "group membership")
    for k, row in doc["results"].items():
        if "error" in row:
            need(row["error"] and row["issues"] == ["tool failure"], "failure omitted")
            continue
        base = forecast["screen"][k]
        need(
            all(row[v] == base[v] for v in ("p", "mask", "map", "source")),
            "changed map",
        )
        flags = []
        for side in engine.SIDES:
            item = row["sides"][side]
            c = item["clock"]
            need(
                c["sinks"] == 34 + 8 * p == sum(c["clock_depth"].values())
                and c["dummy"] == 0,
                "register count",
            )
            need(0 < c["root_fanout"] <= c["max_fanout"], "root fanout")
            need(item["issues"] == reports.issues(item), "missing issue")
            for view, entries in c["violations"].items():
                need(
                    len(entries) == item["views"][view]["limit_violations"],
                    "hidden electrical violations",
                )
                if c["root_fanout"] > 8:
                    need(
                        any(
                            z.startswith(
                                c["root"] + "/X 8 " + str(c["root_fanout"]) + " "
                            )
                            for z in entries
                        ),
                        "fanout omitted",
                    )
            flags.extend(side + "-" + reason for reason in item["issues"])
        need(flags == row["issues"], "qualification changed")
    return doc


def read(p, forecast, raw=False, fetch=False):
    need(not fetch or raw, "use --fetch with --raw")
    key = recipe.GROUPS[p]
    index = json.loads(INDEX.read_bytes())[key]
    compressed = (ROOT / (key + ".json.z")).read_bytes()
    z = zlib.decompressobj()
    plain = z.decompress(compressed, routes.MAX)
    need(
        z.eof and not z.unused_data and sha256(plain).hexdigest() == index["digest"],
        "projection digest",
    )
    doc = validate(json.loads(plain), p, forecast)
    receipt = doc["receipt"]
    need(
        receipt["pin"] == index["pin"] and plain == canonical(doc),
        "noncanonical projection",
    )
    if raw:
        files = archives.raw(receipt, source(p), fetch)
        need(
            plain == canonical(reconstruct(p, receipt, files, forecast)),
            "report replay drift",
        )
    return doc


def admit(p, run, commit, forecast):
    receipt, files = archives.seal(run, commit, source(p))
    doc = validate(reconstruct(p, receipt, files, forecast), p, forecast)
    plain = canonical(doc)
    key = recipe.GROUPS[p]
    path = ROOT / (key + ".json.z")
    index = json.loads(INDEX.read_bytes()) if INDEX.exists() else {}
    need(
        key not in index and not path.exists() and len(plain) < routes.MAX,
        "present or oversize",
    )
    index[key] = {"pin": receipt["pin"], "digest": sha256(plain).hexdigest()}
    ROOT.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(zlib.compress(plain, 9))
    INDEX.write_bytes((json.dumps(index, indent=2, sort_keys=True) + "\n").encode())
    return read(p, forecast)


def describe(doc):
    rows = doc["results"]
    fanout = Counter(
        v["clock"]["root_fanout"]
        for r in rows.values()
        for v in r.get("sides", {}).values()
    )
    print(
        "p",
        doc["group"],
        "jobs",
        len(rows),
        "qualified",
        sum(not r["issues"] for r in rows.values()),
        "root fanout",
        dict(fanout),
        flush=True,
    )
    print(
        "exclusions",
        Counter(flag for r in rows.values() for flag in r["issues"]),
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("p", type=int, nargs="?", choices=range(4))
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--original", action="store_true")
    cli.add_argument("--admit", nargs=2, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.original:
        confirm_failure(args.fetch)
    else:
        forecast = choices.read()
        if args.admit:
            need(args.p is not None, "group required")
            describe(admit(args.p, *args.admit, forecast))
        else:
            for p in range(4) if args.p is None else [args.p]:
                describe(read(p, forecast, args.raw, args.fetch))
