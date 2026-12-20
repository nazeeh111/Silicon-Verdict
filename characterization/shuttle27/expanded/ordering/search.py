"""Repair only the private write opcodes of the original eight-block fixture."""

import argparse
import random
import statistics
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..writes import design

ROOT = Path(__file__).resolve().parent
PLAN = "45875ef62047c28dc53040d7d60023e01d43ba0d013889a31fcc093e42a7881b"
FREEZE = "b86c611856514ee6197708dcc934abda6acb4339"
BASE = tuple((13 * i + 1) % 32 for i in range(48))
SIZE = 6 * 64 + 2 * 1024
OUTPUT = ROOT / "selection.json"


@lru_cache(maxsize=1)
def opportunities():
    """Each bit denotes a distinguishable (block, private opcode, destination byte)."""
    require(
        digest((ROOT / "plan.md").read_bytes()) == PLAN, "order declaration changed"
    )
    rows = [[0] * 32 for _ in BASE]
    full = [True for _ in BASE]
    by_trial = defaultdict(list)
    for item in design.cases():
        by_trial[item.trial].append(item)
    for i in range(48):
        offset = 0
        for r in by_trial[i]:
            require(r.src == BASE[i] % len(r.prior), "inconsistent input schedule")
            mask = 0
            for j, q in enumerate(r.prior):
                overwritten = (r.active & 128) and (r.active & (1 << r.roles[j // 4]))
                if not overwritten and q != r.value:
                    mask |= 1 << j
            n = len(r.prior)
            if n == 32 and mask != (1 << n) - 1:
                full[i] = False
            for candidate in range(32):
                rows[i][candidate] |= mask << (offset + n * (candidate % n))
            offset += n * n
        require(offset == SIZE, "missing blocks")
    return rows, tuple(full)


def score(schedule):
    table, _ = opportunities()
    covered = 0
    edits = 0
    for i, k in enumerate(schedule):
        covered |= table[i][k]
        edits += int(k != BASE[i])
    return SIZE - covered.bit_count(), edits


def summary(order):
    count, changes = score(order)
    require(Counter(order) == Counter(BASE), "frequency changed")
    return {"blind": count, "edits": changes, "index": list(order)}


def lower_bound():
    table, full = opportunities()
    # Consider the two 32-byte blocks only. Moving one opcode occurrence
    # is necessary for each deficient source address in the 32-byte alphabet.
    good = defaultdict(int)
    for i, k in enumerate(BASE):
        good[k] |= table[i][k] >> (6 * 64)
    deficient = sorted(k for k, bits in good.items() if bits.bit_count() != 64)
    singles = [i for i, k in enumerate(BASE) if k in deficient and BASE.count(k) == 1]
    require(not any(full[trial] for trial in singles), "bound overlap")
    # These sources must arrive at distinct fully exposing slots. A
    # deficient source cannot be the current occupant of a fully exposing slot.
    require(
        not any(full[i] and k in deficient for i, k in enumerate(BASE)),
        "source double charge",
    )
    return {
        "deficient_codes": deficient,
        "singleton_trials": singles,
        "fully_exposing": [i for i in range(48) if full[i]],
        "bound": len(deficient) + len(singles),
    }


def repair(bound):
    # Use the first complementary slot for each deficient repeated command
    # and the first fully revealing donor slots for the singletons. A donor
    # retains another fully revealing occurrence.
    table, full = opportunities()
    singles = bound["singleton_trials"]
    deficient = bound["deficient_codes"]
    chosen = []
    for i, k in enumerate(BASE):
        if not full[i] or k in (BASE[j] for j in chosen):
            continue
        if any(i != j and x == k and full[j] for j, x in enumerate(BASE)):
            chosen.append(i)
        if len(chosen) == len(singles):
            break
    require(len(chosen) == len(singles), "not enough donors")
    order = list(BASE)
    available = singles[:]
    targets = []
    pending = [k for k in dict.fromkeys(BASE) if k in deficient and BASE.count(k) > 1]
    for code in pending:
        positions = [i for i, k in enumerate(BASE) if k == code]

        def feasible(old, new, positions=positions, code=code):
            mask = table[new][code]
            for p in positions:
                if p != old:
                    mask |= table[p][code]
            return (mask >> (6 * 64)).bit_count() == 64

        allowed = [(i, j) for i in positions for j in available if feasible(i, j)]
        require(bool(allowed), "no complementary trial")
        orig, slot = allowed[0]
        order[slot] = code
        available.remove(slot)
        targets.append(orig)
    # Move the singleton from each masked position into a full one.
    # All vacated positions receive the surplus donor commands.
    for i, j in zip(singles, chosen, strict=True):
        order[j] = BASE[i]
    for i, j in zip(sorted(targets + available), chosen, strict=True):
        order[i] = BASE[j]
    result = summary(order)
    require(
        result["blind"] == 0 and result["edits"] == bound["bound"],
        "construction fails to attain lower bound",
    )
    return result


def greedy():
    current = list(BASE)
    trace = []
    while True:
        initial = score(current)
        best = initial
        pair = None
        for i, j in combinations(range(len(BASE)), 2):
            if current[i] == current[j]:
                continue
            current[i], current[j] = current[j], current[i]
            s = score(current)
            if s < best:
                best = s
                pair = (i, j)
            current[i], current[j] = current[j], current[i]
        if pair is None:
            break
        i, j = pair
        current[i], current[j] = current[j], current[i]
        trace.append([i, j, *best])
    return {**summary(current), "trajectory": trace}


def random_baseline():
    rng = random.Random(560396)
    trials = []
    for j in range(1024):
        row = list(BASE)
        rng.shuffle(row)
        trials.append((*score(row), j, row))
    blind = [r[0] for r in trials]
    best = min(trials)
    return {
        "seed": 560396,
        "permutations": len(trials),
        "blind_histogram": {str(b): n for b, n in sorted(Counter(blind).items())},
        "median_blind": statistics.median(blind),
        "complete": blind.count(0),
        "best_index": best[2],
        "best": summary(best[3]),
    }


def decisions():
    inputs = summary(BASE)
    require(inputs["blind"] == 192, "wrong reference")
    bound = lower_bound()
    optimum = repair(bound)
    return {
        "strategy": "repair private command destinations",
        "registered": FREEZE,
        "scope": PLAN,
        "membership_count": SIZE,
        "initial": inputs,
        "lower_bound": bound,
        "solution": optimum,
        "greedy": greedy(),
        "random": random_baseline(),
        "physical": False,
        "assigned": False,
        "approved": False,
        "decision": "HOLD",
    }


def expected(order):
    # Reference projection only for the existing arrays. The strip pair is
    # excluded until after this output and schedule have been committed.
    archive = {}
    for alias in (False, True):
        raw = bytearray()
        for r in design.cases():
            if alias and r.index < 6:
                continue
            address = order[r.trial] % len(r.prior)
            if alias:
                address = {4: 10, 10: 4}.get(address, address)
            raw.extend([address + 128, 208, 209, 212])
            raw.extend(r.final({address}))
        archive["exchange" if alias else "healthy"] = {
            "bytes": len(raw),
            "sha256": digest(raw),
        }
    return archive


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = decisions()
    result["panel_predictions"] = expected(result["solution"]["index"])
    raw = formatted(result)
    if args.record:
        with OUTPUT.open("xb") as f:
            f.write(raw)
    require(OUTPUT.read_bytes() == raw, "changed outcome")
    print(result["lower_bound"])
    print(
        result["solution"],
        "greedy",
        result["greedy"]["blind"],
        result["greedy"]["edits"],
    )
    print(
        "random",
        result["random"]["best"]["blind"],
        result["random"]["median_blind"],
        result["random"]["complete"],
    )
    print(result["panel_predictions"])
    print(digest(raw), "HOLD")
