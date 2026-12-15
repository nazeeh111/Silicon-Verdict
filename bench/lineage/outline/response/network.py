"""Examine all SPEF sections and scale each numerical term for a positive control."""

import re
from decimal import Decimal

from manufacturing.records import digest, require

SCALE = Decimal("1.25")


def stable(raw):
    """The only ignored line is the extraction timestamp."""
    clean, n = re.subn(rb'(?m)^\*DATE "[^"\r\n]*"\r?\n', b"", raw)
    require(n == 1, "missing or duplicate date")
    return clean


def inspect_spef(raw, *, control=False):
    """Return the full electrical inventory or a deliberately inflated control."""
    require(b"*C_UNIT 1 PF" in raw and b"*R_UNIT 1 OHM" in raw, "units")
    stable(raw)
    out = []
    count = {"D_NET": 0, "ground": 0, "coupling": 0, "resistance": 0}
    totals = dict.fromkeys(count, Decimal(0))
    active = None
    kind = None
    names = set()
    for line in raw.splitlines(keepends=True):
        t = line.split()
        if not t:
            if control:
                out.append(line)
            continue
        name = None
        if t[0] == b"*D_NET":
            require(len(t) == 3 and active is None and t[1] not in names, "net census")
            active = t[1]
            names.add(active)
            name = "D_NET"
        elif t[0] in (b"*CONN", b"*CAP", b"*RES"):
            require(active is not None, "unbound section")
            kind = t[0]
        elif t[0] == b"*END":
            require(active is not None, "unexpected terminator")
            active = kind = None
        elif active and kind in (b"*CAP", b"*RES"):
            require(t[0].isdigit() and len(t) in (3, 4), "invalid SPEF term")
            if kind == b"*RES":
                require(len(t) == 4, "resistance structure")
                name = "resistance"
            else:
                name = "coupling" if len(t) == 4 else "ground"
        elif active:
            require(
                kind == b"*CONN" and t[0] in (b"*P", b"*I"), "unknown network syntax"
            )
        if name:
            d = Decimal(t[-1].decode("ascii"))
            require(d.is_finite() and d >= 0, "invalid network value")
            count[name] += 1
            totals[name] += d
            if control:
                prefix, token, suffix = line.rpartition(t[-1])
                require(token and not suffix.strip(), "term not at line end")
                line = prefix + format(d * SCALE, "f").encode("ascii") + suffix
        if control:
            out.append(line)
    require(not active and min(count.values()) > 0, "partial network")
    if control:
        return b"".join(out)
    return {
        "shape": count,
        "sums_as_printed": {k: str(v.normalize()) for k, v in totals.items()},
        "raw_sha256": digest(raw),
        "stable_sha256": digest(stable(raw)),
    }


def compare(networks):
    require(
        set(networks) == {"archive", "bare", "repeat", "filler", "scaled"},
        "missing scope",
    )
    rows = {key: inspect_spef(blob) for key, blob in networks.items()}
    require(
        networks["scaled"] == inspect_spef(networks["bare"], control=True),
        "altered control",
    )
    a, b = rows["bare"], rows["scaled"]
    require(
        a["shape"] == b["shape"]
        and all(
            Decimal(a["sums_as_printed"][k]) * SCALE == Decimal(b["sums_as_printed"][k])
            for k in a["shape"]
        ),
        "scaling failure",
    )
    require(
        all(v["shape"]["D_NET"] == 3157 for v in rows.values()), "changed net count"
    )
    matches = {k: v["stable_sha256"] == a["stable_sha256"] for k, v in rows.items()}
    require(not matches["scaled"], "unresponsive scaling control")
    return {"inventories": rows, "same_as_bare_except_date": matches}
