"""Translate only the escaped dot in a known flattened SDF instance name."""

import re

from benchmark.product.sources import need, sha

from . import budget

NAME = re.compile(r"(?<![\w.\\])(bank[0-5])\\\.(g(?:0|[1-9]\d*))(?=[.)])")


def adapt(body, instances):
    text = body.decode("ascii")
    cells = re.findall(r"\(INSTANCE ([^\s)]+)\)", text)
    expected = {n for n in instances if "." in n}
    encoded = {w.replace(r"\.", ".") for w in cells if r"\." in w}
    need(
        expected == encoded
        and len(cells) == len(set(cells))
        and all(re.fullmatch(r"bank[0-5]\.g(?:0|[1-9]\d*)", k) for k in expected),
        "SDF scope or duplicate instance",
    )
    need(
        not any("." in v.replace(r"\.", "") for v in cells)
        and not re.search(r"(?<![\w.])bank\d+\.g\d+\b", text),
        "unescaped SDF scope",
    )

    def decoded(m):
        n = m[1] + "." + m[2]
        need(n in expected, "unbound instance")
        return n

    flat = NAME.sub(decoded, text)
    need("\\" not in flat, "remaining SDF escape")
    restored = re.sub(
        r"(?<![\w.])(bank[0-5])\.(g\d+)(?=[.)])", lambda m: m[1] + r"\." + m[2], flat
    )
    need(restored == text, "lossy SDF read")
    return flat.encode("ascii")


def tables(circuit, reference):
    report = reference[0]
    original = reference[4]
    need(report["sdf_sha256"] == {k: sha(v) for k, v in original.items()}, "SDF origin")
    updated = [
        *reference[:4],
        {k: adapt(b, circuit.io.kind) for k, b in original.items()},
    ]
    panels = budget.tables(circuit, updated)
    for table in panels.values():
        for pin in table.wires:
            if "." not in pin:
                continue
            name, port = pin.rsplit(".", 1)
            if "." in name:
                need(
                    name in circuit.io.kind and port in circuit.io.pins[name],
                    "unknown SDF terminal",
                )
                for edge in (0, 1):
                    table.interconnect(name, port, edge)
        table.used.clear()
    return panels
