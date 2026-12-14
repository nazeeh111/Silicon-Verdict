"""Check a minimum suite without importing the optimizer."""

import gzip
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path

from bench.model import digest, loads, require, sha
from bench.panels import catalog
from manufacturing.records import formatted

from . import incidence

HOME = Path(__file__).resolve().parent
SAMPLES = HOME / "schedules.json"
TABLE = HOME / "verified.json"
PIN = "aed434eb7700f7fb76bc6ccd767aef5ff0cf2208dd3943cb9db9fcda0289db94"
PAIRS = ("01", "02", "12")
WHOLE = (1 << 65536) - 1


def vectors(launch, start, words, domains):
    require(
        words
        and len(words) == len(set(words))
        and all(
            type(u) is int
            and 0 <= u < 65536
            and (start is None or ((u >> launch) & 1) == start)
            for u in words
        ),
        "invalid or duplicate command",
    )
    active = sum(1 << u for u in words)
    require(all(bits & active for bits in domains.values()), "unobserved target")


def refute(domains, row):
    """If k-1 words suffice, some allocation must survive every split."""
    group = row["incompatible"]
    size = len(row["commands"])
    require(
        1 <= len(group) <= size
        and all(type(x) is int and x in domains for x in group)
        and all(domains[i] & domains[j] == 0 for i, j in combinations(group, 2)),
        "incorrect incompatibility witness",
    )
    proof = iter(row["proof"])

    def reject(slots, left, depth):
        chosen = next(proof, None)
        require(
            depth < len(domains) and type(chosen) is int and chosen in domains,
            "missing refutation branch",
        )
        target = domains[chosen]
        require(
            not any(not (slot & ~target) for slot in slots), "obligation is implied"
        )
        for i, slot in enumerate(slots):
            keep = slot & target
            if keep:
                narrower = slots.copy()
                narrower[i] = keep
                reject(narrower, left, depth + 1)
        if left:
            reject(slots + [target], left - 1, depth + 1)

    if len(group) < size:
        reject([domains[i] for i in group], size - 1 - len(group), 0)
    require(
        next(proof, "end") == "end" and all(type(j) is int for j in row["proof"]),
        "unused certificate data",
    )


def reference_greedy(domains):
    """Best first marginal benefit by a descending set of threshold masks."""
    sequence = []
    pending = list(domains.values())
    while pending:
        counts = [WHOLE]
        # counts[t] is the set of words satisfying at least t obligations.
        for column in pending:
            counts.append(0)
            for j in range(len(counts) - 1, 0, -1):
                counts[j] |= counts[j - 1] & column
        top = next(k for k in reversed(counts) if k)
        chosen = (top & -top).bit_length() - 1
        sequence.append(chosen)
        pending = [col for col in pending if not (col >> chosen) & 1]
    return sequence


def masks(raw, l, directions):
    """Rebuild per-command incidence using independent binary stripes for U and V."""
    groups = {None: {}} if not directions else {0: {}, 1: {}}
    for out in range(16):
        for j in range(3):
            pos = (16 * l + out) * 3 + j
            bits = int.from_bytes(raw[8192 * pos : 8192 * (pos + 1)], "little")
            if not bits:
                continue
            if not directions:
                groups[None][3 * out + j] = bits
            else:
                for src in (0, 1):
                    for target in (0, 1):
                        selected = (
                            bits & stripe(l, src) & stripe(out, target ^ int(l == out))
                        )
                        if selected:
                            groups[src][6 * out + 2 * j + target] = selected
    return groups


def stripe(bit, state):
    length = 1 << bit
    low = WHOLE // ((1 << length) + 1)
    return low << length if state else low


def count(row, domains):
    require(
        row["required"] == len(domains) and all(domains.values()),
        "incomplete comparison",
    )
    for stage in ("commands", "greedy", "deduplicated"):
        vectors(row["launch"], row["start"], row[stage], domains)
    reduced = set(domains.values())
    require(
        sum(not any(x != y and x & y == y for y in reduced) for x in reduced)
        == row["minimal_domains"],
        "domain reduction",
    )
    earliest = {(w & -w).bit_length() - 1 for w in domains.values()}
    require(
        sorted(earliest) == row["deduplicated"]
        and reference_greedy(domains) == row["greedy"],
        "reference schedules",
    )
    refute(domains, row)
    return {
        **{
            k: len(row[k])
            for k in ("deduplicated", "greedy", "commands", "incompatible", "proof")
        },
        "required": len(domains),
        "support": sum(v.bit_count() for v in domains.values()),
    }


def verify(data, raw):
    require(
        data["membership"] == digest(raw) == incidence.PIN
        and len(raw) == 8192 * 16 * 48
        and data["scope"] == sha(incidence.SCOPE) == incidence.PLAN
        and data["physical"] is data["approved"] is False
        and data["evidence"] == "combinational_gate_model"
        and set(data["cases"]) == {"position", "directed"},
        "scope",
    )
    menu = catalog.read("mask")["vectors"]
    report = {}
    for mode, rows in data["cases"].items():
        directed = mode == "directed"
        expected = {
            (l, a): d for l in range(16) for a, d in masks(raw, l, directed).items()
        }
        require(
            len(rows) == len(expected)
            and {(r["launch"], r["start"]) for r in rows} == expected.keys(),
            "incomplete partition",
        )
        totals = {}
        for row in rows:
            key = (row["launch"], row["start"])
            domains = expected[key]
            tally = count(row, domains)
            if not directed:
                for k, mask in domains.items():
                    slot = f"p{PAIRS[k % 3]}-{key[0]}-{k // 3}"
                    u, v = menu[slot]["operands"]
                    require(
                        (mask & -mask) == 1 << u and v == u ^ (1 << key[0]),
                        "changed first-witness command",
                    )
            for k, n in tally.items():
                totals[k] = totals.get(k, 0) + n
        totals["groups"] = len(rows)
        totals["infeasible"] = 16 * 16 * 3 * (4 if directed else 1) - totals["required"]
        totals["branch_groups"] = sum(bool(r["proof"]) for r in rows)
        report[mode] = totals
    require(
        report["position"]["required"] == len(menu)
        and report["position"]["support"] == report["directed"]["support"],
        "lost witness or duplicate polarity",
    )
    return report


def check(record=False):
    raw = gzip.decompress(incidence.RELATION.read_bytes())
    require(sha(SAMPLES) == PIN, "different certificate")
    report = verify(loads(SAMPLES.read_bytes()), raw)
    doc = {
        "evidence": "combinational_gate_model",
        "netlist": catalog.read("mask")["netlist"],
        "physical": False,
        "approved": False,
        "certificate": PIN,
        "summary": report,
    }
    body = formatted(doc)
    if record:
        with TABLE.open("xb") as f:
            f.write(body)
    require(TABLE.read_bytes() == body, "changed summary")
    print(report)
    return doc


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    check(cli.parse_args().record)
