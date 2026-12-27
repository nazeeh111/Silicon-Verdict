"""Bound every byte score independently of the word search.

The only imported circuit-specific code is the checker for the original
minimum pair counts. The margins and local obstructions below use direct
integer addition, with no access to the optimizer's code alphabets.
"""

import contextlib
import hashlib
import io
import json
import zlib
from collections import Counter, defaultdict
from itertools import combinations_with_replacement
from pathlib import Path

from . import verify_simultaneous as prior

ROOT = Path(__file__).resolve().parent / "records"
PIN = "7d2eb549e11da6216a0a50a33f3158a8286deaaae57c9c7f0ff0e182ef765219"
NAMES = ("six", "eight", "universal")
MASK = 2**32 - 1


def require(ok, why):
    if not ok:
        raise ValueError(why)


def word(index):
    family, k = divmod(index, 33)
    upper = (0, 0xAAAAAAAA, MASK)[family]
    return sum(1 << i for i in range(32) if i < k or i > k and (upper >> i) & 1)


def widths(index, values):
    p = word(index)
    margins = [8] * 4
    for q in values:
        for x in (q, MASK - q):
            for y in (0, MASK, (x + (p ^ x)) & MASK, (x + (p ^ x) + 1) & MASK):
                for j, octet in enumerate((x ^ y).to_bytes(4, "little")):
                    margins[j] = min(margins[j], octet.bit_count())
    require(set(margins) <= {3, 4}, "byte guarantee lost")
    return margins


def legal_octets(index):
    """A stop at k has the same incoming carry as the original low input.

    Swapping the members of a pair makes Q[k] zero and leaves the four
    distance tests invariant as a set. This relaxation ignores all other bytes.
    """
    k = index % 33
    require(k < 32, "missing stop")
    j, r = divmod(k, 8)
    p = (word(index) >> (8 * j)) & 255
    out = []
    for q in range(256):
        if q.bit_count() != 4 or (q >> r) & 1:
            continue
        if all((q ^ (((q ^ p) + q + t) % 256)).bit_count() >= 4 for t in (0, 1)):
            out.append(q)
    return out


def local_tasks(name, index, links):
    """Keep only the target pairs inside this octet, relaxing every other obligation."""
    byte, stop = divmod(index % 33, 8)
    if name == "universal":
        return [
            (x, y, copy, t)
            for copy in (True, False)
            for x, y in combinations_with_replacement(range(8 if copy else stop + 1), 2)
            for t in (0, 1)
        ]
    return sorted(
        {
            (x % 8, y % 8, copy, 1 - c)
            for group, c, x, y in links
            if (group == "six" or name == "eight") and x // 8 == y // 8 == byte
            for copy in (False, True)
        }
    )


def covers(index, q, tasks):
    p = word(index) >> (8 * (index % 33 // 8)) & 255
    hit = 0
    for i, (x, y, copy, t) in enumerate(tasks):
        for stored in (q, 255 - q):
            value = 255 * t if copy else ((stored ^ p) + stored + t) % 256
            changed = stored ^ value
            if (changed >> x) & (changed >> y) & 1:
                hit |= 1 << i
                break
    return hit


def local_cost(name, index, n, links):
    """Lower bound on cost to make the stop octet strong. None means impossible."""
    if index % 33 == 32:
        return n, "no stop"
    pool = legal_octets(index)
    if not pool:
        return None, "no balanced octet"
    tasks = local_tasks(name, index, links)
    full = (1 << len(tasks)) - 1
    masks = {covers(index, q, tasks) for q in pool}
    combined = 0
    for m in masks:
        combined |= m
    if combined != full:
        # Report the actual unsatisfiable bypass partner.
        failed = [
            (a, b)
            for i, (a, b, copy, _) in enumerate(tasks)
            if copy and not (combined >> i) & 1
        ]
        require(name == "universal" and failed, "unexpected obstruction")
        return None, "missing bypass agreement"
    # This lower bound need only exclude costs below three (guided) or
    # four (universal). An attaining 32-bit word set is checked separately.
    cap = 4 if name == "universal" else 3
    for size in range(n, cap):
        for proposal in combinations_with_replacement(masks, size):
            union = 0
            for mask in proposal:
                union |= mask
            if union == full:
                return size, "local fit"
    return cap, "smaller local covers excluded"


def check_row(name, i, values, links):
    p = word(i)
    tests, _ = prior.validate_words(p, values)
    levels = widths(i, values)
    count = prior.portable(tests, i % 33) if name == "universal" else 0
    failures = 0
    for cohort, c, x, y in links:
        target = (1 << x) | (1 << y)
        ok = all(
            any(mask & target == target for mask in tests[copy, 1 - c])
            for copy in (0, 1)
        )
        if not ok:
            require(name == "six" and cohort == "transfer", "lost fitted comparison")
            failures += 1
    return levels.count(4), int(min(levels) == 4), count, failures


def frontier(name, spec, baseline, links):
    primary = spec["primary"]
    require(len(primary) == 99, "wrong row count")
    primary_pairs = sum(map(len, baseline))
    points = []
    alternatives = {}
    reason = Counter()
    old_rows = old_bytes = 0
    for i, values in enumerate(baseline):
        v = widths(i, values)
        old_rows += min(v) == 4
        old_bytes += v.count(4)
        minimum = len(values)
        require(len(primary[i]) == minimum, "changed row budget")
        lower, why = local_cost(name, i, minimum, links[i])
        reason[why] += 1
        alternatives[i] = None if lower is None else lower - minimum
    # Each paid upgrade can rescue at most one additional row and one byte.
    available = sorted(v for v in alternatives.values() if v is not None)
    achievable = Counter()
    spent = 0
    for n, delta in enumerate(available, 1):
        spent += delta
        achievable[spent] = n
    expected = sorted((delta, i) for i, delta in alternatives.items() if delta)
    upgrades = spec["upgrades"]
    require(
        [(u["extra"], u["row"]) for u in upgrades] == expected,
        "missing or mispriced upgrade",
    )
    rows = [check_row(name, i, qs, links[i]) for i, qs in enumerate(primary)]

    def point(extra):
        s, t, n, miss = map(sum, zip(*rows, strict=True))
        require(
            t == achievable[extra] and s == 3 * 99 + t,
            "joint upper bounds not attained",
        )
        require(n == (143616 if name == "universal" else 0), "incomplete positions")
        points.append(
            {
                "pairs": primary_pairs + extra,
                "transactions": 16 * (primary_pairs + extra),
                "strong_rows": t,
                "strong_bytes": s,
                "additional_layout_misses": miss,
            }
        )

    point(0)
    extra = 0
    for u in upgrades:
        i = u["row"]
        require(len(u["words"]) == len(primary[i]) + u["extra"], "replacement size")
        rows[i] = check_row(name, i, u["words"], links[i])
        extra += u["extra"]
        point(extra)
    require(len(available) == (35 if name == "universal" else 55), "maximum change")
    return {
        "baseline_rows": old_rows,
        "baseline_bytes": old_bytes,
        "no_balanced_octet": reason["no balanced octet"],
        "no_agreement": reason["missing bypass agreement"],
        "points": points,
    }


def verify(doc):
    src = (ROOT / "simultaneous.json").read_bytes()
    require(
        doc["schema"] == "sv-joint-margin-1"
        and doc["source_sha256"] == hashlib.sha256(src).hexdigest() == PIN,
        "source identity",
    )
    require(
        doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved"] is False
        and doc["posthoc"] is True
        and doc["evidence"] == "integer_visibility_only",
        "claim status",
    )
    require(set(doc["schedules"]) == set(NAMES), "schedule inventory")
    old = json.loads(src)
    with contextlib.redirect_stdout(io.StringIO()):
        prior.verify(old)
    panel = prior.pairs(zlib.decompress((ROOT / "maxima.csv.z").read_bytes()))
    links = defaultdict(list)
    for (group, _, _, i, c), (x, y) in panel.items():
        if x is not None and y is not None:
            require(
                0 <= x <= min(i % 33, 31) and 0 <= y <= min(i % 33, 31),
                "inactive target",
            )
            links[i].append((group, c, x, y))
    require(sum(map(len, links.values())) == 4536, "eligibility")
    return {
        name: frontier(
            name, doc["schedules"][name], old["representatives"][name], links
        )
        for name in NAMES
    }


if __name__ == "__main__":
    print(json.dumps(verify(json.loads((ROOT / "margin.json").read_bytes())), indent=2))
