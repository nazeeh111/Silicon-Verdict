"""Controlled decimal edits of the particular OpenRCX SPEF dialect in our kits."""

import itertools
import re
from collections import defaultdict
from decimal import Decimal as D

from manufacturing.records import digest, require

NOMINAL = (10, 10, 10)
CASES = (
    NOMINAL,
    *(
        (r, c, c)
        for r, c in itertools.product((9, 10, 11), repeat=2)
        if (r, c) != (10, 10)
    ),
    (10, 9, 11),
    (10, 11, 9),
)
NUMBER = re.compile(r"([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?)([ \t]*\n)$")


def key(case):
    require(case in CASES, "unregistered wire factors")
    return "-".join(str(n) for n in case)


def value(line):
    match = NUMBER.search(line)
    require(
        match is not None and match.start() > 0 and line[match.start() - 1] in " \t",
        "malformed value",
    )
    number = D(match[1])
    require(
        number.is_finite()
        and 0 <= number < 1_000_000
        and len(number.as_tuple().digits) <= 12
        and number.as_tuple().exponent >= -22,
        "unexpected RC precision",
    )
    return number, match


def replace(line, match, original, new):
    require(new.is_finite() and new >= 0, "negative RC")
    if new == original:
        return line
    return line[: match.start()] + format(new, "f") + match[2]


def transform(raw, factors):
    key(factors)
    text = raw.decode("ascii")
    head, *segments = text.split("*D_NET ")
    require(
        len(segments) > 0
        and head.count("*C_UNIT 1 PF\n") == 1
        and head.count("*R_UNIT 1 OHM\n") == 1
        and head.count("*T_UNIT 1 NS\n") == 1
        and head.count("*NAME_MAP\n") == 1,
        "units or sections",
    )
    r, c, m = [D(v) / 10 for v in factors]
    names = set()
    nodes = {}
    mutual = defaultdict(list)
    counts = [0, 0, 0]
    output = [head]
    for section in segments:
        first, rest = section.split("\n", 1)
        first += "\n"
        name, source = first.split()
        require(
            name not in names and re.fullmatch(r"\*\d+", name),
            "repeated or unmapped net",
        )
        names.add(name)
        before, tail = rest.split("*CAP\n")
        require(before.startswith("*CONN\n"), "missing connections")
        caps, tail = tail.split("*RES\n")
        resistors, after = tail.split("*END\n")
        require(not after.strip(), "unexpected SPEF suffix")
        initial, match = value(first)
        require(initial == D(source), "net total")
        ground = other = D(0)
        updated = []
        for i, line in enumerate(caps.splitlines(keepends=True), 1):
            parts = line.split()
            require(len(parts) in (3, 4) and int(parts[0]) == i, "capacitor index")
            x, pos = value(line)
            if len(parts) == 3:
                require(
                    nodes.setdefault(parts[1], name) == name,
                    "ground terminal on multiple nets",
                )
                factor = c
                ground += x
                counts[1] += 1
            else:
                a, b = sorted(parts[1:3])
                require(a != b, "self coupling")
                factor = m
                other += x
                mutual[a, b].append((name, x, x * m))
                counts[2] += 1
            updated.append(replace(line, pos, x, x * factor))
        # Preserve the writer's D_NET rounding residual. Each listed mutual is
        # part of both nets' totals. Do not divide a copy by two.
        require(
            abs(initial - ground - other) <= D("0.00001") * (ground + other),
            "net total residual",
        )
        new = initial + (c - 1) * ground + (m - 1) * other
        output.extend(
            (
                "*D_NET ",
                replace(first, match, initial, new),
                before,
                "*CAP\n",
                *updated,
                "*RES\n",
            )
        )
        for i, line in enumerate(resistors.splitlines(keepends=True), 1):
            parts = line.split()
            require(
                len(parts) == 4 and int(parts[0]) == i and parts[1] != parts[2],
                "resistance index",
            )
            for node in parts[1:3]:
                require(
                    nodes.setdefault(node, name) == name, "node shared by disjoint nets"
                )
            x, pos = value(line)
            output.append(replace(line, pos, x, x * r))
            counts[0] += 1
        output.extend(("*END\n", after))
    for (a, b), copies in mutual.items():
        require(
            len(copies) == 2
            and copies[0][0] != copies[1][0]
            and copies[0][1:] == copies[1][1:]
            and {nodes.get(a), nodes.get(b)} == {copies[0][0], copies[1][0]},
            "missing or inconsistent mutual",
        )
    data = "".join(output).encode("ascii")
    require((data == raw) == (factors == NOMINAL), "ineffective SPEF transformation")
    return data, {
        "original": digest(raw),
        "variant": digest(data),
        "nets": len(names),
        "nodes": len(nodes),
        "resistors": counts[0],
        "ground_caps": counts[1],
        "mutual_copies": counts[2],
        "factors_tenths": list(factors),
    }
