"""Independent check of optimality for the 99-row two-lane experiment.

Only the carry definition, pinned maxima, earlier operands and proposed
menu enter this verifier. It imports no search or acquisition software.
"""

import csv
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from itertools import combinations_with_replacement
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MASK = 2**32 - 1
COMPARISONS = "fd88c1a941ac4e05805320cb18b5b28707937f7e096f36199dc77daf34dc3234"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pairs(data):
    trials = defaultdict(dict)
    for row in csv.DictReader(data.decode("ascii").splitlines()):
        n = 33 * int(row["family"]) + int(row["low_ones"])
        key = (row["group"], row["mode"], row["corner"], n, int(row["initial_carry"]))
        lane = int(row["lane"])
        endpoints = row["bits"].split()
        require(
            lane not in trials[key] and lane in (0, 1) and len(endpoints) <= 1,
            "unknown endpoint",
        )
        trials[key][lane] = int(endpoints[0]) if endpoints else None
    require(len(trials) == 4752, "view census")
    return {key: (v[0], v[1]) for key, v in trials.items()}


def direct(p, q, t, copy):
    # A derived independently, with both sums using arbitrary-precision addition.
    want = MASK * t if copy else ((p ^ q) + q + t) % 2**32
    return q ^ want


def validate_words(p, menu):
    require(
        type(menu) is list
        and 1 <= len(menu) <= 4
        and all(type(q) is int and 0 <= q <= MASK for q in menu),
        "invalid representatives",
    )
    words = [x for q in menu for x in (q, MASK - q)]
    require(
        len(words) == len(set(words))
        and all(type(q) is int and 0 <= q <= MASK for q in words),
        "duplicated words",
    )
    minimum = 8
    masks = {}
    for bypass in (0, 1):
        for t in (0, 1):
            contrasts = [direct(p, q, t, bypass) for q in words]
            masks[bypass, t] = contrasts
            minimum = min(
                minimum,
                min(x.bit_count() for z in contrasts for x in z.to_bytes(4, "little")),
            )
    require(minimum >= 3, "lost byte guarantee")
    return masks, minimum


def portable(masks, k):
    checked = 0
    for (bypass, _), m in masks.items():
        for a, b in combinations_with_replacement(
            range(32 if bypass else min(k + 1, 32)), 2
        ):
            bits = (1 << a) | (1 << b)
            require(any(x & bits == bits for x in m), "missed future pair")
            checked += 1
    return checked


def code_lower():
    """Exhaust each possible byte histogram with one to three complementary pairs.

    Normalize the three stored bits at the carry stop to zero, whenever
    there is a stop. Any two result positions must share some bypass test.
    Thus no two columns can be complements. The distance bound forces
    3..5 ones per test in every octet.
    """
    for length in (1, 2, 3):
        complement = (1 << length) - 1
        valid = []
        for codes in combinations_with_replacement(range(1 << length), 8):
            if any(complement - z in codes for z in codes):
                continue
            weights = [sum((word >> b) & 1 for word in codes) for b in range(length)]
            if min(weights) < 3 or max(weights) > 5:
                continue
            valid.append(codes)
        if length < 3:
            require(not valid, "a smaller code exists")
        else:
            require(
                valid
                and all(set(item) in ({0, 3, 5, 6}, {1, 2, 4, 7}) for item in valid),
                "unexpected alphabet",
            )
    require(len(valid) == 26, "histogram count")
    return len(valid)


def possible_short(p, k):
    """Enumerate normalized stored octets for a stop inside byte zero.

    With three pairs the only alphabet including an all-zero column is
    even parity. Two arbitrary eligible stored octets fix the third by XOR.
    Check all actual sums rather than the optimizer's transition states.
    """
    b = p & 255
    domain = set()
    for x in range(256):
        if (x >> k) & 1:
            continue
        target = [0, 255, (x + (b ^ x)) % 256, (x + (b ^ x) + 1) % 256]
        if min((x ^ t).bit_count() for t in target) >= 3:
            domain.add(x)
    for first, second in combinations_with_replacement(sorted(domain), 2):
        if (first ^ second) not in domain:
            continue
        active = (1 << k) - 1
        if (first | second) & active == active:
            return True
    return False


def portable_min(p, k):
    if k == 32:
        return 3
    if k >= 8:
        # Normalize the stop to column 000. Code 111 is then
        # forbidden in every octet, so every complete lower octet
        # must use all four even columns. Its 000 position would
        # lack an arithmetic witness with the stop.
        return 4
    return 3 if possible_short(p, k) else 4


def minimum_known(p, k, links):
    """Exhibit a two- or three-pair obstruction. Every row is mandatory."""
    lower = {min(a, b) for a, b in links if a != b and max(a, b) == k}
    if not lower:
        return 1
    if p == 0xFFF7FFFF and k == 19:
        # Normalize the stop to zero in each pair. For a lower bit to
        # share both kinds of trials with the stop its two coordinates
        # must disagree. Two complementary pairs leave only codes 01/10.
        require(
            {16, 17, 18} <= lower and {(16, 18), (17, 18)} <= links, "wrong obstruction"
        )
        # The two lower-lower links force all three codes equal. Hence on
        # one test, the low four bits of the third octet are all zero.
        for x in range(0, 256, 16):
            want = ((0xF7 ^ x) + x + 1) & 255
            require(
                min(x.bit_count(), (x ^ want).bit_count()) < 3,
                "exceptional row feasible",
            )
        return 3
    return 2


def verify(doc):
    require(
        doc["schema"] == "sv-simultaneous-targets-1"
        and doc["old_results"] == "d90d2f1cdb59d6fb8280000895f49a2ef9de60c6",
        "source identity",
    )
    root = ROOT / "records"
    data = zlib.decompress((root / "maxima.csv.z").read_bytes())
    require(hashlib.sha256(data).hexdigest() == COMPARISONS, "new timing table")
    require(
        doc["physical"] is doc["approved"] is doc["new_gate_simulation"] is False
        and doc["posthoc"] is True
        and doc["decision"] == "HOLD",
        "claim status",
    )
    tests = pairs(data)
    old = (ROOT / "operands.json").read_bytes()
    require(
        hashlib.sha256(old).hexdigest()
        == "9a03fd8880455e62075629392888bca04a662c7bdab8abe97a7471a7b198c462",
        "baseline identity",
    )
    baseline = json.loads(old)["rows"]
    menus = doc["representatives"]
    require(
        set(menus) == {"original", "six", "eight", "universal"} == set(doc["coverage"]),
        "missing design",
    )
    allpairs = 0
    h = code_lower()
    for name, inputs in menus.items():
        require(len(inputs) == 99, "row count")
        registry = doc["coverage"][name]
        choices = Counter()
        groups = defaultdict(Counter)
        missed = []
        fours = 0
        for idx, values in enumerate(inputs):
            f, k = divmod(idx, 33)
            high = (0, 0xAAAAAAAA, MASK)[f]
            p = sum(
                ((1 if j < k else 0 if j == k else high >> j & 1) << j)
                for j in range(32)
            )
            masks, level = validate_words(p, values)
            fours += level == 4
            choices[str(len(values))] += 1
            links = set()
            for keys, (a, b) in tests.items():
                group, mode, corner, i, c = keys
                if i != idx:
                    continue
                if a is None or b is None:
                    groups[group]["absent"] += 1
                    continue
                if name == "eight" or group == "six":
                    links.add(tuple(sorted((a, b))))
                hit = []
                for branch in (0, 1):
                    hit.append(
                        any((v >> a) & (v >> b) & 1 for v in masks[branch, 1 - c])
                    )
                status = ("sum" if hit[0] else "no_sum") + (
                    "_copy" if hit[1] else "_no_copy"
                )
                groups[group][status] += 1
                if not all(hit):
                    require(
                        name == "original" or (name == "six" and group == "transfer"),
                        "coverage shortfall",
                    )
                    missed.append([group, mode, corner, i, c, a, b, status])
            if name == "universal":
                allpairs += portable(masks, k)
                expected = portable_min(p, k)
            elif name == "original":
                require(values == [baseline[idx]["q"]], "replaced baseline")
                expected = 1
            else:
                expected = minimum_known(p, k, links)
            require(len(values) == expected, "not minimal")
        require(
            choices == Counter(registry["distribution"])
            and dict(groups) == registry["counts"]
            and sum(map(len, inputs))
            == registry["pair_count"]
            == registry["transactions_per_layout"] // 16
            and registry["transactions_per_layout"] % 16 == 0
            and fours == registry["floor_four_rows"],
            "incorrect counts",
        )
        digest = hashlib.sha256(
            (json.dumps(sorted(missed), separators=(",", ":")) + "\n").encode()
        ).hexdigest()
        require(digest == registry["missing_sha256"], "changed miss list")
        print(name, registry["pair_count"], dict(choices), dict(groups), flush=True)
    require(allpairs == 143616, "position count")
    print("Byte histograms", h, "future position tests", allpairs)
    return allpairs


if __name__ == "__main__":
    verify(json.loads((ROOT / "records/simultaneous.json").read_bytes()))
