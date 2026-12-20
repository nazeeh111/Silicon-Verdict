"""Find and verify a net bijection using only MOS terminals, sizes and fixed ports.

No capacitor, placement coordinate, schematic internal name or instance order
enters the match. All rows and all repeated fingers have to match exactly.
"""

from collections import Counter, defaultdict
from decimal import Decimal
from functools import lru_cache

from manufacturing.devices import schematic
from manufacturing.records import digest, formatted, require

PORTS = frozenset(schematic.PORTS)
TYPES = {"sg13_lv_nmos", "sg13_lv_pmos"}
ZERO = Decimal(0)


@lru_cache(None)
def nm(value):
    require(value[-1] in ("n", "u"), "unrecognized channel unit")
    n = Decimal(value[:-1]) * (1000 if value.endswith("u") else 1)
    require(n > 0 and n == n.to_integral(), "channel grid")
    return int(n)


def device(fields):
    x, d, g, s, b, model, *rest = fields
    require(x.startswith("X") and model in TYPES, "unsupported device")
    p = dict(v.split("=") for v in rest)
    require(
        len(rest) == len(p)
        and p.get("m", "1") == "1"
        and set(p) - {"ng", "m"} == {"ad", "as", "pd", "ps", "w", "l"},
        "unrecognized MOS parameters",
    )
    w, l = nm(p["w"]), nm(p["l"])
    count = int(p.get("ng", "1"))
    require(0 < count <= 16 and w % count == 0, "nonuniform channel")
    return (model, l, w // count, g, b, d, s), count, p


def edge(t, l, w, g, b, d, s):
    return (t, l, w, g, b, min(d, s), max(d, s))


def rename(key, mapping):
    t, l, w, g, b, d, s = key
    return edge(t, l, w, mapping[g], mapping[b], mapping[d], mapping[s])


def schematic_graph(pnl, lib, mutation=None, *, antennas=None):
    """An optional output dictionary separates rail diodes for a second check.

    Default callers still reject any non-MOS leaf. The library reader pins the
    entire cell library. Every diode terminal must also be a MOS terminal.
    """
    require(
        antennas is None or (type(antennas) is dict and not antennas), "diode inventory"
    )
    require(mutation in (None, "D", "width"), "unknown mutation")
    cells = schematic.library(lib)
    instances, names, opened = schematic.netlist(pnl, cells)
    aliases = {k: v for k, v in names.items() if v in PORTS}
    edges = Counter()
    channels = Counter()
    controls = []
    interface = {}
    definitions = {}
    counts = Counter()
    for u, (kind, pins) in instances.items():
        binding = {k: aliases.get(v, v) for k, v in pins.items()}
        if mutation == "D" and u == "_3643_":
            require(binding["D"] not in PORTS, "D witness")
            binding["D"] = "VGND"
        for k, v in binding.items():
            interface[u + "/" + k] = v
        if kind == "sg13cmos5l_antennanp" and antennas is not None:
            require(
                set(binding) == {"A", "VSS", "VDD"} and u not in antennas,
                "antenna diode terminals",
            )
            antennas[u] = binding
            continue
        if kind not in definitions:
            definitions[kind] = [
                device(x.split())[:2]
                for x in cells[kind][2].splitlines()
                if x.startswith("X")
            ]
        for key, n in definitions[kind]:
            t, l, w, g, b, d, s = key
            if mutation == "width" and not controls and u == "_3643_":
                w += 5
                controls.append(u)
            ref = [binding.get(k, u + "/" + k) for k in (g, b, d, s)]
            edges[edge(t, l, w, *ref)] += n
            counts[n] += 1
            channels[t, l, w] += n
    require(
        set(interface.values()) >= PORTS
        and all("/" not in v for v in interface.values()),
        "unbound routed pin or ambiguous internal prefix",
    )
    require(set(nodes(edges)) >= set(interface.values()), "pin has no transistor")
    return (
        edges,
        interface,
        {
            "instances": len(instances),
            "open_pins": sorted(opened),
            "ng": {str(n): cnt for n, cnt in counts.items()},
            "calls": sum(counts.values()),
            "sizes": [[t, l, w, n] for (t, l, w), n in sorted(channels.items())],
        },
    )


def nodes(edges):
    return {x for row in edges for x in row[3:]}


def multiset(edges):
    return digest(formatted([[*k, v] for k, v in sorted(edges.items())]))


def adjacency(edges):
    links = defaultdict(list)
    for (t, l, w, g, b, d, s), n in edges.items():
        # Gate and bulk have distinct roles. The two channel ends are
        # unordered. Preserve both occurrences when they have the same name.
        links[g].append(((t, l, w, n, 0), b, d, s))
        links[b].append(((t, l, w, n, 1), g, d, s))
        links[d].append(((t, l, w, n, 2), g, b, s))
        links[s].append(((t, l, w, n, 2), g, b, d))
    return links


def verify(left, right, mapping, ports=PORTS):
    require(
        set(mapping) == nodes(left)
        and set(mapping.values()) == nodes(right)
        and len(set(mapping.values())) == len(mapping)
        and all(mapping.get(p) == p for p in ports),
        "not a port-preserving bijection",
    )
    translated = Counter()
    for k, n in left.items():
        translated[rename(k, mapping)] += n
    require(
        translated == right, "MOS connectivity, width, length, model or multiplicity"
    )
    return True


def match(left, right, ports=PORTS):
    """Joint partition refinement. Reject residual ambiguity or any unequal row."""
    require(Counter(left.values()) == Counter(right.values()), "parallel edge counts")
    fixed = {k: i + 1 for i, k in enumerate(sorted(ports))}
    graphs = [adjacency(x) for x in (left, right)]
    labels = [{k: fixed.get(k, 0) for k in graph} for graph in graphs]
    require(all(ports <= set(graph) for graph in graphs), "port missing")
    history = []
    previous = 0
    while True:
        counts = [Counter(c.values()) for c in labels]
        require(counts[0] == counts[1], "different net partitions")
        sizes = counts[0]
        ambiguous = {k for k, count in sizes.items() if count > 1}
        history.append([len(sizes), max(sizes.values())])
        if not ambiguous:
            break
        require(len(sizes) > previous, "unresolved symmetric nets")
        previous = len(sizes)
        shared = {}
        new = []
        for graph, current in zip(graphs, labels, strict=True):
            updated = {}
            for net, c in current.items():
                tag = (c,)
                if c in ambiguous:
                    local = []
                    for code, i, j, k in graph[net]:
                        a, b = current[j], current[k]
                        if code[-1] != 2 and b < a:
                            a, b = b, a
                        local.append((code, current[i], a, b))
                    tag = (c, tuple(sorted(local)))
                updated[net] = shared.setdefault(tag, len(shared))
            new.append(updated)
        # Singleton colors are already pinned. A changed edge at a frozen
        # color is still detected by the final global multiset comparison.
        labels = new
    inverse = {color: net for net, color in labels[1].items()}
    mapping = {net: inverse[v] for net, v in labels[0].items()}
    verify(left, right, mapping, ports)
    return mapping, history
