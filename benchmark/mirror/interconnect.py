"""Check connectivity within every extracted signal using resistor edges only."""

import re
from decimal import Decimal


def need(ok, why):
    if not ok:
        raise ValueError(why)


def graph(text):
    head, *records = text.split("*D_NET ")
    need(
        records
        and all(
            row in head.splitlines()
            for row in ("*C_UNIT 1 PF", "*R_UNIT 1 OHM", "*T_UNIT 1 NS")
        ),
        "empty or unsupported network",
    )
    names = {k: v for k, v in re.findall(r"^(\*\d+) (\S+)$", head, re.MULTILINE)}

    def label(node):
        a, sep, b = node.partition(":")
        return names.get(a, a) + sep + b

    nets = set()
    components = []
    terminal_count = node_count = resistors = 0
    for block in records:
        line, content = block.split("\n", 1)
        ident, total = line.split()
        need(ident not in nets and Decimal(total) > 0, "net identity")
        nets.add(ident)
        conn, after = content.split("*CAP\n")
        caps, suffix = after.split("*RES\n")
        edges, extra = suffix.split("*END\n")
        need(not extra.strip(), "unexpected record tail")
        terminals = [
            line.split()[1]
            for line in conn.splitlines()
            if line.startswith(("*I ", "*P "))
        ]
        need(
            terminals and len(terminals) == len(set(terminals)),
            "repeated or absent terminal",
        )
        nodes = set(terminals)
        for line in caps.splitlines():
            part = line.split()
            if len(part) == 3:
                nodes.add(part[1])
        neighbors = {x: set() for x in nodes}
        for line in edges.splitlines():
            _, a, b, value = line.split()
            r = Decimal(value)
            need(r.is_finite() and r >= 0 and a != b, "invalid resistor")
            neighbors.setdefault(a, set()).add(b)
            neighbors.setdefault(b, set()).add(a)
            resistors += 1
        terminal_count += len(terminals)
        node_count += len(neighbors)
        unseen = set(neighbors)
        groups = []
        while unseen:
            active = {unseen.pop()}
            reached = set()
            while active:
                x = active.pop()
                reached.add(x)
                active.update(unseen.intersection(neighbors[x]))
                unseen.difference_update(neighbors[x])
            groups.append(
                (sorted(map(label, reached.intersection(terminals))), len(reached))
            )
        if len(groups) > 1:
            components.append(
                {
                    "net": label(ident),
                    "components": [
                        {"pins": pins, "nodes": n} for pins, n in sorted(groups)
                    ],
                }
            )
    return {
        "nets": len(nets),
        "resistors": resistors,
        "nodes": node_count,
        "terminals": terminal_count,
        "disconnected": components,
    }
