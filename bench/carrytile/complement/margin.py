"""Maximize four-bit contrast without losing joint visibility.

The original schedules remain fixed. A byte scores once only if every
member and every arithmetic or bypass answer changes at least four bits.
"""

import argparse
import hashlib
import json
from pathlib import Path

from . import simultaneous as base

ROOT = Path(__file__).resolve().parent / "records"
OUTPUT = ROOT / "margin.json"
LABELS = ("six", "eight", "universal")
# Octets indexed by high-bit family and stop within the byte. Each tuple
# holds one byte per representative. These small witnesses suffice for all
# 32 positions. The verifier expands them to full words and checks every bit.
TRIPLES = (
    ((150, 172, 58), (149, 45, 184), (153, 43, 178)),
    ((198, 240, 54), (197, 53, 240), (225, 51, 210)),
)
QUADS = (
    ((46, 46, 90, 116), (45, 45, 89, 116), (43, 43, 153, 178), (83, 113, 165, 212)),
    ((30, 30, 172, 178), (29, 29, 172, 177), (51, 51, 195, 240), (53, 51, 195, 240)),
)
BOTTOM = (195, 60, 204, 240)
TOP = ((43, 77, 102, 43), (15, 51, 60, 15), (15, 51, 60, 15))


def portable(index, original, expand=False):
    family, k = divmod(index, 33)
    if k == 32:
        return original
    j, r = divmod(k, 8)
    n = 4 if expand else len(original)
    if family < 2 and (r < 3 or r == 3 and n == 4):
        stop = (TRIPLES if n == 3 else QUADS)[family][r]
    else:
        stop = tuple((q >> (8 * j)) & 255 for q in original)
    return [
        int.from_bytes(
            bytes([BOTTOM[t]] * j + [stop[t]] + [TOP[family][t]] * (3 - j)), "little"
        )
        for t in range(n)
    ]


def fit(p, k, links):
    """Allow three changes only in the stop byte, and require four elsewhere."""
    required = base.obligations(k, links)
    mask = sum(1 << x for x in {bit for a, b, _ in required for bit in (a, b)})
    states = {((0, 1), 0): 0}
    for j in range(4):
        new = {}
        for (carry, _), prior in states.items():
            for value, outgoing in base.edges(
                (p >> (8 * j)) & 255, carry, 3 if j == k // 8 else 4
            ):
                q = prior | (value << (8 * j))
                state = (outgoing, q & mask)
                new[state] = min(q, new.get(state, 1 << 32))
        states = new
    # Equal masks have identical coverage. The search only needs one witness.
    patterns = {}
    for q in sorted(states.values()):
        patterns.setdefault(base.coverage(q, required), q)
    full = (1 << len(required)) - 1
    found = {0: ()}
    for _ in range(3):
        following = {}
        for prior, words in found.items():
            for hit, q in patterns.items():
                union = prior | hit
                if union == full:
                    return [*words, q]
                if union != prior:
                    following.setdefault(union, (*words, q))
        found = following
    raise ValueError("no strong non-stop construction")


def optimize(label, original, records):
    bank = []
    upgrades = []
    for index, old in enumerate(original):
        family, k = divmod(index, 33)
        p = base.propagate(index)
        nicer = None
        if label == "universal":
            chosen = portable(index, old)
            if family < 2 and k == 3:
                nicer = portable(index, old, expand=True)
        elif min(base.check_word(p, q) for q in old) == 4:
            chosen = old
        else:
            links = [
                positions
                for (g, _, _, i, _), positions in records.items()
                if i == index and (label == "eight" or g == "six")
            ]
            chosen = fit(p, k, links)
            nicer = base.exact(p, k, links, 4)
        base.need(len(old) == len(chosen), "primary budget changed")
        bank.append(chosen)
        if nicer:
            base.need(len(nicer) > len(chosen), "nonpositive marginal cost")
            upgrades.append(
                {"row": index, "extra": len(nicer) - len(chosen), "words": nicer}
            )
    return {
        "primary": bank,
        "upgrades": sorted(upgrades, key=lambda u: (u["extra"], u["row"])),
    }


def compute():
    source = (ROOT / "simultaneous.json").read_bytes()
    original = json.loads(source)["representatives"]
    links = base.blocks()
    return {
        "schema": "sv-joint-margin-1",
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "posthoc": True,
        "evidence": "integer_visibility_only",
        "schedules": {name: optimize(name, original[name], links) for name in LABELS},
    }


def menu(doc, label, budget):
    spec = doc["schedules"][label]
    selected = spec["primary"][:]
    used = sum(map(len, selected))
    base.need(type(budget) is int and budget >= used, "insufficient pair budget")
    for item in spec["upgrades"]:
        if used + item["extra"] > budget:
            break
        selected[item["row"]] = item["words"]
        used += item["extra"]
    return selected


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help="store a new result only")
    cli.add_argument("--menu", choices=LABELS)
    cli.add_argument("--pairs", type=int)
    args = cli.parse_args()
    if bool(args.menu) != (args.pairs is not None):
        cli.error("supply both --menu and --pairs")
    doc = compute()
    data = (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()
    if args.record and not OUTPUT.exists():
        with OUTPUT.open("xb") as writer:
            writer.write(data)
    base.need(data == OUTPUT.read_bytes(), "schedule drift")
    if args.menu:
        result = menu(doc, args.menu, args.pairs)
        print(
            json.dumps(
                {
                    "representatives": result,
                    "pairs": sum(map(len, result)),
                    "decision": "HOLD",
                    "physical": False,
                },
                separators=(",", ":"),
            )
        )
    else:
        for name, spec in doc["schedules"].items():
            print(
                name,
                sum(map(len, spec["primary"])),
                [(u["row"], u["extra"]) for u in spec["upgrades"]],
            )


if __name__ == "__main__":
    main()
