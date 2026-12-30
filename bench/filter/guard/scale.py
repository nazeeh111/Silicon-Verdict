"""Sharp timing sensitivity and cheapest retained evidence for matched cases."""

from bisect import bisect_left
from fractions import Fraction as F
from math import ceil

M = 10**6


def require(ok, note="invalid timing menu"):
    if not ok:
        raise ValueError(note)


def radius(n):
    if n is None:
        return None
    require(0 <= n <= 1)
    return {
        "fraction": str(n),
        "max_integer_ppm": min(M - 1, int(n * M)),
        "inclusive": n < 1,
    }


def keep(chosen, competitor, factor, discount, shared):
    """Cheapest observations against a single competing row.

    For any pivot t, every candidate job above its discounted reach
    requires its own matching report. Buy those reports plus t. At the
    best solution, one valid pivot is a largest retained report.
    """
    by_cost = sorted(chosen, key=chosen.get, reverse=True)
    negative = [-chosen[k] for k in by_cost]
    rank = {s: i for i, s in enumerate(by_cost)}
    fee = [0]
    end = 0
    if shared:
        for s in by_cost:
            if s not in competitor or factor * competitor[s][1] < chosen[s]:
                break
            fee.append(fee[-1] + competitor[s][0])
            end += 1
    best = None
    for j, (t, (price, amount)) in enumerate(competitor.items()):
        count = bisect_left(negative, -factor * discount * amount)
        if count > end:
            continue
        price = fee[count] + (0 if rank.get(t, count) < count else price)
        if best is None or price < best[0]:
            best = price, j, count, t
    require(best is not None, "internal inconsistency in minimum")
    charge, _, k, pivot = best
    used = set(by_cost[:k]) | {pivot}
    return charge, [s for s in competitor if s in used]


def analyze(table, limit=20100, local=0, common=0, separate=False, fixed=None):
    require(
        all(type(n) is int for n in (limit, local, common))
        and 0 <= limit <= 10 * M
        and 0 <= local < M
        and 0 <= common < M
        and type(separate) is bool
        and (fixed is None or fixed in table)
    )
    require(2 <= len(table) <= 64 and sum(map(len, table.values())) <= 4096)
    q = F(M + limit, M)
    local_ratio = F(M + local, M - local)
    discount = F(M - common, M + common)
    observed = {
        i: {s: (w, v) for s, (w, v) in line.items() if v is not None}
        for i, line in table.items()
    }
    peaks = {
        i: max((v for _, v in row.values()), default=F()) for i, row in observed.items()
    }
    rows = {}
    safe = []
    finite = {}
    for idx, (i, line) in enumerate(observed.items()):
        missing = [s for s, (_, v) in table[i].items() if v is None]
        blank = [j for j in observed if j != i and not observed[j]]
        if missing or blank:
            rows[i] = {
                "unbounded": True,
                "unfinished": missing,
                "unobserved_rivals": blank,
            }
            continue
        chosen = {s: x for s, (_, x) in line.items()}
        # Push the scale of s up, every other scale down and all
        # candidate local factors up. The competing local factors fall.
        ratio = F(0)
        common_limit = F(1)
        witness = None
        for j, rival in observed.items():
            if i == j:
                continue
            discounted = peaks[j] * discount
            for s, v in chosen.items():
                paired = rival.get(s, (0, F(0)))[1] if not separate else F(0)
                bound = v / max(paired, discounted)
                if bound > ratio:
                    ratio = bound
                    witness = [j, s]
                target = local_ratio * v
                if q * paired < target:
                    cap = q * peaks[j]
                    common_limit = min(common_limit, (cap - target) / (cap + target))
        local_limit = (q - ratio) / (q + ratio)
        excess = max(F(0), ratio * local_ratio - 1)
        tol = ceil(M * excess)
        finite[i] = tol
        fields = {
            "unbounded": False,
            "excess": str(excess),
            "limit_needed_ppm": tol,
            "local_radius": radius(local_limit) if local_limit >= 0 else None,
            "common_radius": radius(common_limit) if common_limit >= 0 else None,
            "witness_rival_case": witness if excess else None,
        }
        rows[i] = fields
        if tol > limit:
            continue
        own = sum(w for w, _ in line.values())
        uses = {i: list(line)}
        effort = own
        for j, rival in observed.items():
            if j == i:
                continue
            charge, used = keep(chosen, rival, q / local_ratio, discount, not separate)
            effort += charge
            uses[j] = used
        fields["effort"] = effort
        fields["jobs"] = sum(map(len, uses.values()))
        if fixed is None or fixed == i:
            safe.append((effort, excess, idx, i, uses))
    winner = min(safe) if safe else None
    return {
        "format": "matched-cases-1",
        "limit_ppm": limit,
        "local_ppm": local,
        "common_ppm": common,
        "separate": separate,
        "fixed": fixed,
        "candidates": rows,
        "minimum_limit_ppm": min(finite.values(), default=None)
        if fixed is None
        else finite.get(fixed),
        "status": "choose" if winner else "abstain",
        "choice": winner[3] if winner else None,
        "keep": winner[4] if winner else None,
    }
