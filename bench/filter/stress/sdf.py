"""Read the emitted nextpnr iCE40 SDF subset into a setup timing graph.

Reject other timing dialects. The graph is structural. Cell delays, clock
to output and setup stay fixed. Only data interconnect delays vary.
"""

import graphlib
import json
import re
from collections import defaultdict
from fractions import Fraction as Q

import packed

LAUNCH = "@launch"
CAPTURE = "@capture"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sexp(raw):
    stack = [[]]
    for token in re.findall(r"[()]|[^\s()]+", raw):
        if token == "(":
            need(len(stack) < 15, "SDF depth")
            stack.append([])
        elif token == ")":
            need(len(stack) > 1 and stack[-1], "SDF parentheses")
            item = stack.pop()
            stack[-1].append(item)
        else:
            stack[-1].append(token)
    (root,) = stack
    (data,) = root
    return data


def delay(item):
    (triple,) = item
    x, y, z = triple.split(":")
    need(x == y == z and re.fullmatch("[0-9]{1,7}", x), "non-scalar delay")
    return int(x)


def unescape(name):
    value = re.sub(r"\\(.)", r"\1", name)
    need(value and not any(s in value for s in ("/", "\\", '"')), "cell name")
    return value


def pin(word):
    cell, port = word.split("/")
    return unescape(cell), port


def build(text, cells):
    data = sexp(text)
    need(
        data[:7]
        == [
            "DELAYFILE",
            ["SDFVERSION", '"3.0"'],
            ["DESIGN", '"top"'],
            ["VENDOR", '"nextpnr"'],
            ["PROGRAM", '"nextpnr"'],
            ["DIVIDER", "/"],
            ["TIMESCALE", "1ps"],
        ],
        "unsupported SDF header or units",
    )
    # Incoming edges by destination. An edge stores (fixed ps, wire ps).
    graph = defaultdict(dict)
    types = {}
    registers = set()
    checks = defaultdict(dict)
    links = {}
    data_ports = set()
    arcs = set()
    buffers_with_timing = set()

    def connect(a, b, value):
        need(a not in graph[b], "duplicate arc")
        graph[b][a] = value

    for cell in data[7:]:
        token, header, ref, *sections = cell
        cellkey, kind = header
        need(
            token == "CELL" and cellkey == "CELLTYPE" and ref[0] == "INSTANCE",
            "cell syntax",
        )
        if kind == '"top"':
            need(ref == ["INSTANCE"], "top instance")
            ident = ""
        else:
            need(
                kind in {'"ICESTORM_LC"', '"SB_GB"', '"SB_IO"'} and len(ref) == 2,
                "cell model",
            )
            ident = unescape(ref[1])
        need(ident not in types, "repeated instance")
        types[ident] = kind
        seen = set()
        for section, *parts in sections:
            need(section not in seen, "duplicate section")
            seen.add(section)
            if section == "TIMINGCHECK":
                need(kind == '"ICESTORM_LC"', "clocked cell")
                for entry, transition, clock, setup, hold in parts:
                    edge, port = transition
                    need(
                        entry == "SETUPHOLD"
                        and clock == ["posedge", "CLK"]
                        and delay(hold) == 0,
                        "timing check",
                    )
                    need(
                        port in ("I0", "I1", "I2", "I3", "SR", "CEN")
                        and edge in ("posedge", "negedge"),
                        "capture pin",
                    )
                    key = ident, port
                    need(edge not in checks[key], "duplicate check")
                    checks[key][edge] = delay(setup)
                continue
            need(section == "DELAY", "unrecognized SDF record")
            (absolute,) = parts
            need(absolute[0] == "ABSOLUTE", "non-absolute delay")
            for arc, a, b, up, down in absolute[1:]:
                d = delay(up)
                need(d == delay(down), "edge-dependent timing")
                if kind == '"top"':
                    need(arc == "INTERCONNECT", "net record")
                    src, dst = pin(a), pin(b)
                    need(dst not in links, "multiple drivers")
                    links[dst] = (src, d)
                    continue
                need(arc == "IOPATH", "cell arc")
                if kind == '"SB_GB"':
                    need(
                        [a, b]
                        == ["USER_SIGNAL_TO_GLOBAL_BUFFER", "GLOBAL_BUFFER_OUTPUT"],
                        "global clock",
                    )
                    need(ident not in buffers_with_timing, "clock arc repeated")
                    buffers_with_timing.add(ident)
                    continue
                need(kind == '"ICESTORM_LC"', "logic arc")
                if a == "CLK":
                    need(b == "O" and ident not in registers, "launch pin")
                    registers.add(ident)
                    connect(LAUNCH, (ident, b), (d, 0))
                else:
                    need(
                        a in ("I0", "I1", "I2", "I3", "CIN")
                        and b in ("O", "COUT", "LO"),
                        "logic pins",
                    )
                    arcs.add((ident, a, b))
                    data_ports.add((ident, a))
                    connect((ident, a), (ident, b), (d, 0))
    need(
        "" in types and registers and registers == {c for c, p in checks},
        "unmatched registers",
    )
    for key, values in checks.items():
        need(
            set(values) == {"posedge", "negedge"}
            and values["posedge"] == values["negedge"],
            "paired setup times",
        )
        data_ports.add(key)
        connect(key, CAPTURE, (values["posedge"], 0))
    clocks = set()
    clocked = set()
    buffers = {name for name, tag in types.items() if tag == '"SB_GB"'}
    models, drivers, internal, ends, starts, idle = packed.expect(cells)
    need(
        types == {"": '"top"', **{c: '"' + v + '"' for c, v in models.items()}},
        "SDF cell list",
    )
    need(buffers_with_timing == buffers, "global buffer timing")
    need(drivers == {k: v[0] for k, v in links.items()}, "connected wire mismatch")
    need(internal == arcs, "packed logic arcs differ")
    need(ends == set(checks) and starts == registers, "register boundaries differ")
    need(not idle.intersection(data_ports), "inactive pin used")
    for (c, p), (source, d) in links.items():
        a, b = source
        need(a in types and c in types, "unresolved cell")
        if p == "CLK":
            need(
                c in registers and a in buffers and b == "GLOBAL_BUFFER_OUTPUT",
                "clock feed",
            )
            clocks.add(source)
            clocked.add(c)
        elif c in buffers:
            need(
                p == "USER_SIGNAL_TO_GLOBAL_BUFFER"
                and types[a] == '"SB_IO"'
                and b == "D_IN_0",
                "clock input",
            )
        elif (c, p) in idle and p in ("I0", "I1", "I2", "I3"):
            # Independent 16-entry LUT scan above proves this pin has
            # no influence. The pin feeds neither carry nor a flip-flop.
            continue
        elif p == "CIN" and (c, p) in idle:
            # nextpnr carry extraction can connect the same COUT to CIN
            # and I3. With no CIN arc, only I3 reaches a timing endpoint.
            need(
                b == "COUT"
                and types[a] == '"ICESTORM_LC"'
                and types[c] == '"ICESTORM_LC"'
                and links.get((c, "I3"), (None, None))[0] == source
                and (c, "I3") in data_ports
                and (c, "COUT") not in graph,
                "dangling CIN without the timed I3 connection",
            )
        elif types[c] == '"SB_IO"':
            need(
                p == "D_OUT_0" and types[a] == '"ICESTORM_LC"' and b == "O",
                "external output",
            )
        else:
            need(
                (c, p) in data_ports
                and (
                    types[a] == '"ICESTORM_LC"'
                    and b in ("O", "COUT", "LO")
                    or types[a] == '"SB_IO"'
                    and b == "D_IN_0"
                ),
                "unmodeled input " + str((c, p, a, b)),
            )
            connect(source, (c, p), (0, d))
    need(len(clocks) == len(buffers) == 1 and clocked == registers, "clock consistency")
    need(data_ports <= links.keys(), "missing input wires")
    (clock_cell,) = buffers
    need((clock_cell, "USER_SIGNAL_TO_GLOBAL_BUFFER") in links, "clock disconnected")
    return dict(graph)


def value(line, x):
    return line[0] + line[1] * x


def hull(lines):
    """Active upper envelope on x >= 0. Drop segments consisting of one point."""
    # Parallel lines keep only the larger intercept.
    best = {}
    for a, b in lines:
        if b not in best or best[b] < a:
            best[b] = a
    stack = []
    for b in sorted(best):
        a = best[b]
        while stack:
            prev, (c, d) = stack[-1]
            cross = Q(c - a, b - d)
            if cross > prev:
                break
            stack.pop()
        stack.append((cross if stack else Q(0), (a, b)))
    return stack


def longest(graph):
    """Propagate maxima, retaining back pointers only on the active segments."""
    active = {LAUNCH: {(0, 0): None}}
    for node in graphlib.TopologicalSorter(graph).static_order():
        if node == LAUNCH:
            continue
        candidates = {}
        for pred, (fixed, wire) in graph.get(node, {}).items():
            for a, b in active.get(pred, {}):
                line = (a + fixed, b + wire)
                candidates.setdefault(line, (pred, (a, b)))
        active[node] = {line: candidates[line] for _, line in hull(candidates)}
    need(active.get(CAPTURE), "missing register-to-register path")
    witnesses = {}
    for line in active[CAPTURE]:
        node, key = CAPTURE, line
        path = []
        while node != LAUNCH:
            node, key = active[node][key]
            if node != LAUNCH:
                path.append(node)
        witnesses[line] = list(reversed(path))
    return witnesses


def typical(report, graph):
    parsed = json.loads(report, parse_float=Q)
    (clock,) = parsed["fmax"]
    freq = parsed["fmax"][clock]
    need(freq["constraint"] == 12 and freq["achieved"] > 0, "clock specification")
    time = Q(10**6) / freq["achieved"]
    (chain,) = [
        x["path"]
        for x in parsed["critical_paths"]
        if x["from"] == x["to"] == "posedge " + clock
    ]
    need(
        chain[0]["type"] == "clk-to-q" and chain[-1]["type"] == "setup",
        "report endpoint",
    )
    last = LAUNCH
    a = b = 0
    for i, item in enumerate(chain):
        u, v = [(item[end]["cell"], item[end]["port"]) for end in ("from", "to")]
        if i == 0:
            need(u == v, "launch mismatch")
            u = LAUNCH
        elif i == len(chain) - 1:
            need(u == v, "capture mismatch")
            v = CAPTURE
        else:
            need(item["type"] in ("routing", "logic"), "reported category")
        need(u == last and u in graph.get(v, {}), "critical arc " + str((u, v)))
        fixed, wire = graph[v][u]
        need(
            (
                item["type"] == "routing"
                and fixed == 0
                or item["type"] != "routing"
                and wire == 0
            )
            and abs(1000 * item["delay"] - fixed - wire) < Q(1, 100),
            "reported edge delay",
        )
        last = v
        a += fixed
        b += wire
    need(abs(time - a - b) < 1, "frequency vs path")
    return a, b


def analyze(text, report, cells):
    graph = build(text, cells)
    primary = typical(report, graph)
    values = longest(graph)
    need(sum(primary) == max(map(sum, values)), "wrong nominal maximum")
    return primary, values
