"""Verify a comparison policy, its lower bound and its fixed-panel comparator.

Run with python3 -IB bench/next_test/check.py MENU.csv PROOF.json.
No production code, numerical packages, hardware or network access are needed.
"""

import argparse
import json
import re
import sys
from fractions import Fraction as Q
from functools import cache, lru_cache
from itertools import combinations
from math import ceil
from pathlib import Path

M = 1_000_000
LABEL = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_ .()+/-]{0,39}")
STR = ("", "left", "right", "lost")
SIGNS = ".LRX"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(x, lo, hi):
    need(type(x) is int and lo <= x <= hi, "invalid integer")
    return x


def natural(s, lo, hi):
    need(isinstance(s, str) and re.fullmatch(r"0|[1-9][0-9]*", s), "invalid digits")
    return integer(int(s), lo, hi)


def no_duplicates(items):
    need(len(dict(items)) == len(items), "duplicate proof key")
    return dict(items)


def keys(m, *names):
    need(
        type(m) is dict and set(m) == set(names),
        "incomplete or unexpected proof fields",
    )


def encode(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"))


def decode(text, limit=20100, errors=0, losses=0):
    need(isinstance(text, str) and len(text) <= 40000, "input size")
    lines = [
        line
        for line in text.removeprefix("\ufeff")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .split("\n")
        if line.strip()
    ]

    def split(row):
        return [c.strip() for c in row.split("\t" if "\t" in row else ",")]

    need(
        2 <= len(lines) <= 65
        and [k.lower() for k in split(lines[0])]
        == ["left", "right", "margin_ppm", "cost", "result"],
        "header or size",
    )
    names = []
    rows = []
    for s in lines[1:]:
        left, right, q, c, t = split(s)
        need(left != right and t.lower() in STR, "invalid test")
        for name in (left, right):
            need(LABEL.fullmatch(name), "option name")
            if name not in names:
                names.append(name)
        rows.append(
            [
                names.index(left),
                names.index(right),
                natural(q, 0, 10000000),
                natural(c, 1, M),
                SIGNS[STR.index(t.lower())],
            ]
        )
    need(
        2 <= len(names) <= 12 and len({n.lower() for n in names}) == len(names),
        "option list",
    )
    need(sum(row[4] == "X" for row in rows) <= losses, "loss budget exceeded")
    return {
        "names": names,
        "rows": rows,
        "limit": integer(limit, 0, 10000000),
        "errors": integer(errors, 0, 2),
        "losses": integer(losses, 0, 64),
    }


def larger(x, y):
    return y is not None and (x is None or x > y)


def orientations(p, s):
    out = []
    for i, (a, b, eps, _, _) in enumerate(p["rows"]):
        if s[i] in "LR":
            if s[i] == "R":
                a, b = b, a
            out.append((i, a, b, Q(M + eps, M)))
    return out


def tight(p, s):
    # Independent multiplicative Floyd-Warshall over all allowed deletions.
    n = len(p["names"])
    worst = [Q(1)] * n
    reports = orientations(p, s)
    for omit in combinations(reports, min(len(reports), p["errors"])):
        graph = [[None] * n for _ in range(n)]
        for i in range(n):
            graph[i][i] = Q(1)
        for edge in reports:
            if edge in omit:
                continue
            _, a, b, q = edge
            if larger(graph[a][b], q):
                graph[a][b] = q
        for via in range(n):
            for a in range(n):
                if graph[a][via] is None:
                    continue
                for b in range(n):
                    if graph[via][b] is not None:
                        val = graph[a][via] * graph[via][b]
                        if larger(graph[a][b], val):
                            graph[a][b] = val
        for i, row in enumerate(graph):
            high = None if None in row else max(row)
            if larger(high, worst[i]):
                worst[i] = high
    return worst


def verify_audit(p, s, risk, entry):
    keys(entry, "best", "risk", "safe", "witness")
    n = len(risk)
    numbers = [None if z is None else str(ceil(M * (z - 1))) for z in risk]
    require_best = min(range(n), key=lambda k: (risk[k] is None, risk[k] or 0, k))
    need(
        integer(entry["best"], 0, n - 1) == require_best and entry["risk"] == numbers,
        "sharp bound or winner",
    )
    best = risk[require_best]
    limit = Q(M + p["limit"], M)
    need(entry["safe"] is (best is not None and best <= limit), "decision")
    need(type(entry["witness"]) is list and len(entry["witness"]) == n, "witness count")
    arcs = orientations(p, s)
    for i, cert in enumerate(entry["witness"]):
        if risk[i] == 1:
            need(cert is None, "exact winner")
            continue
        keys(cert, "against", "ignored", "values", "scale")
        against = integer(cert["against"], 0, n - 1)
        excluded = cert["ignored"]
        need(
            isinstance(excluded, list)
            and all(type(k) is int for k in excluded)
            and len(set(excluded)) == len(excluded) <= p["errors"]
            and set(excluded) <= {r[0] for r in arcs},
            "exclusions",
        )
        need(type(cert["values"]) is list and len(cert["values"]) == n, "witness size")
        weights = [natural(v, 1, 10**110) for v in cert["values"]]
        den = natural(cert["scale"], 1, 10**110)
        need(weights[against] == min(weights) == den, "witness normalization")
        need(
            all(k in excluded or weights[a] <= q * weights[b] for k, a, b, q in arcs),
            "incompatible alternative",
        )
        realized = Q(weights[i], den)
        need(
            (realized > limit if risk[i] is None else realized == risk[i]),
            "where is the loss attained?",
        )


def check(p, proof):
    need(
        encode(p) == encode(proof["problem"]) and proof["format"] == "sv-next-1",
        "menu or thresholds changed",
    )
    rows = p["rows"]
    minimum = tuple(r[4] for r in rows)
    n = len(p["names"])
    root = proof["history"]

    def extends(t, previous):
        need(
            type(t) is str
            and len(t) == len(rows)
            and all(
                v in SIGNS and u in (".", v) for u, v in zip(previous, t, strict=True)
            )
            and t.count("X") <= p["losses"],
            "outcome history",
        )

    extends(root, minimum)
    # The supplied CSV is the independently chosen statement to be proved.
    need(
        root == "".join(minimum),
        "supply the CSV containing the exact starting outcomes",
    )

    @lru_cache(maxsize=65536)
    def risks(s):
        return tight(p, s)

    limit = Q(M + p["limit"], M)

    def terminal(s):
        return any(value is not None and value <= limit for value in risks(s))

    def labels(s):
        return "LRX" if s.count("X") < p["losses"] else "LR"

    def step(s, k, a):
        need(s[k] == "." and a in labels(s), "invalid continuation")
        return s[:k] + a + s[k + 1 :]

    def weight(subset):
        return sum(rows[k][3] for k in subset)

    verify_audit(p, root, risks(root), proof["audit"])
    category = proof["status"]
    minimal = ("format", "problem", "history", "audit", "status")
    if category == "limited":
        keys(proof, *minimal, "reason")
        need(
            not terminal(root) and type(proof["reason"]) is str,
            "invalid incomplete search",
        )
        return "INCOMPLETE. Only the current comparison bounds were verified."
    if category == "impossible":
        keys(proof, *minimal, "completion", "final")
        finish = proof["completion"]
        extends(finish, root)
        need("." not in finish and not terminal(finish), "not a blocking completion")
        verify_audit(p, finish, risks(finish), proof["final"])
        return "IMPOSSIBLE. A complete legal transcript still has no guaranteed option."
    keys(proof, *minimal, "cost", "tree", "refusal", "fixed")
    need(category == ("choose" if terminal(root) else "test"), "policy status")
    offered = [i for i, k in enumerate(root) if k == "."]
    long = len(offered) > 12 and category == "test"
    if long:
        need(
            not p["errors"]
            and p["losses"] == root.count("X")
            and len(proof["tree"]) <= 4095
            and proof["refusal"] == {root: "cut"},
            "large policies require a counting proof, with no outstanding failures",
        )
    total = integer(proof["cost"], 0, weight(offered))
    tree = proof["tree"]
    need(type(tree) is dict, "policy")
    visited = set()

    def upper(s):
        visited.add(s)
        node = tree[s]
        if terminal(s):
            keys(node, "choose")
            j = integer(node["choose"], 0, n - 1)
            need(risks(s)[j] is not None and risks(s)[j] <= limit, "leaf decision")
            return 0
        keys(node, "test")
        k = integer(node["test"], 0, len(rows) - 1)
        return rows[k][3] + max(upper(step(s, k, a)) for a in labels(s))

    need(
        upper(root) == total and visited == set(tree),
        "wrong upper bound or unreachable policy entry",
    )
    counter = proof["refusal"]
    need(type(counter) is dict, "lower proof")

    @cache
    def lower(s, remaining):
        need(not terminal(s) and remaining >= 0, "false lower bound")
        choices = [k for k, v in enumerate(s) if v == "."]
        line = counter[s]
        if line == "cut":
            # Even ignoring all silent errors, a guaranteed choice must
            # have directed paths to all other candidates. Every missing
            # incoming edge except one needs its own additional test.
            targets = {to for _, _, to, _ in orientations(p, s)}
            least = max(n - 1 - len(targets), 1) + p["losses"] - s.count("X")
            costs = sorted(rows[j][3] for j in choices)
            need(
                len(costs) < least or sum(costs[:least]) > remaining,
                "invalid counting lower bound",
            )
            return
        need(type(line) is str and len(line) == len(rows), "counter-strategy width")
        for k, response in enumerate(line):
            c = rows[k][3]
            if k in choices and c <= remaining:
                lower(step(s, k, response), remaining - c)
            else:
                need(response == ".", "extraneous counter-response")

    if total:
        lower(root, total - 1)
    need(len(counter) == lower.cache_info().currsize, "unvisited lower proof")
    fixed = proof["fixed"]
    keys(fixed, "cost", "tests", "obstructions")
    given = fixed["tests"]
    need(
        type(given) is list
        and all(type(g) is int for g in given)
        and len(set(given)) == len(given)
        and set(given) <= set(offered),
        "fixed menu",
    )
    cost = integer(fixed["cost"], total, weight(offered))
    need(cost == weight(given), "fixed effort")

    def full(s, i):
        if terminal(s):
            return True
        if i == len(given):
            return False
        return all(full(step(s, given[i], x), i + 1) for x in labels(s))

    # A full transcript projected onto any adaptive branch retains its
    # report inequalities and has at most the same total number of errors
    # and losses. So the union of the policy's tests is sufficient.
    contains = {v["test"] for v in tree.values() if "test" in v} <= set(given)
    need(contains or (not long and full(root, 0)), "insufficient fixed set")
    witnesses = []
    need(type(fixed["obstructions"]) is list, "fixed lower proof")
    for s in fixed["obstructions"]:
        extends(s, root)
        need(not terminal(s), "certified obstruction")
        witnesses.append({j for j in offered if s[j] != "."})
    # A fixed panel must distinguish two possible unique optima with
    # arbitrary separation above the requested finite tolerance. A weak
    # comparison cannot distinguish a ratio just above that tolerance.
    if not any(c in "LR" for c in root):
        direct_count = 1 + p["losses"] - root.count("X") + 2 * p["errors"]
    else:
        direct_count = 0

    def dominated(group):
        if weight(group) < total or any(set(group) <= w for w in witnesses):
            return True
        if not direct_count:
            return False
        return any(
            sum(
                set(rows[j][:2]) == set(pair) and rows[j][2] <= p["limit"]
                for j in group
            )
            < direct_count
            for pair in combinations(range(n), 2)
        )

    # Every pair with no recorded incoming arc admits two indistinguishable
    # cost vectors if fewer than 1 + 2b + e comparisons are offered for it.
    # Make outsiders equally expensive. Give the second option a cost just
    # above the tolerance and below every looser bound. Erase e reports,
    # split the remaining tight votes, then swap the two true costs.
    free = set(range(n)) - {b for _, _, b, _ in orientations(p, root)}
    floor = 0
    required = 1 + p["losses"] - root.count("X") + 2 * p["errors"]
    for pair in combinations(sorted(free), 2):
        fees = sorted(
            rows[j][3]
            for j in offered
            if tuple(sorted(rows[j][:2])) == pair and rows[j][2] <= p["limit"]
        )
        need(len(fees) >= required, "undistinguished pair")
        floor += sum(fees[:required])
    need(cost >= floor, "pair lower bound")
    if cost > max(total, floor):
        need(not long, "missing compact lower proof for large fixed menu")
        for m in range(len(offered) + 1):
            for group in combinations(offered, m):
                if weight(group) < cost:
                    need(dominated(group), "missing lower proof for cheaper fixed set")
    return f"VERIFIED. Minimum worst remaining cost {total}. Minimum fixed cost {cost}. Policy nodes {len(tree)}."


def remedies(p, package):
    """Independently reconstruct every proposed change and its boundary."""
    keys(package, "format", "original", "target", "cap", "extra")
    need(package["format"] == "sv-remedies-1", "repair format")
    original = package["original"]
    need(original["status"] == "impossible", "original decision")
    check(p, original)
    messages = ["VERIFIED. Original menu cannot guarantee a decision."]
    high = max((z[2] for z in p["rows"] if z[4] == "."), default=0)
    maximum = 10_000_000

    def require(problem, evidence, success):
        need(
            evidence["status"] in (("choose", "test") if success else ("impossible",)),
            "boundary status",
        )
        check(problem, evidence)

    def clip(k):
        return {
            **p,
            "rows": [
                [a, b, min(r, k) if v == "." else r, c, v]
                for a, b, r, c, v in p["rows"]
            ],
        }

    cap = package["cap"]
    if cap is not None:
        keys(cap, "pass", "fail")
        k = -1
        if cap["pass"] is not None:
            k = max(r[2] for r in cap["pass"]["problem"]["rows"] if r[4] == ".")
            integer(k, 0, high - 1)
            require(clip(k), cap["pass"], True)
        require(clip(k + 1), cap["fail"], False)
        messages.append(
            f"Maximum future cap {k} ppm."
            if k >= 0
            else "Even exact remaining tests can fail."
        )
    else:
        messages.append("Cap unresolved.")

    extra = package["extra"]
    if extra is not None:
        need(len(p["rows"]) < 64, "full menu")
        pairs = list(combinations(range(len(p["names"])), 2))

        def add(pair, k):
            return {**p, "rows": p["rows"] + [[*pair, k, 1, "."]]}

        if "failures" in extra:
            keys(extra, "failures")
            need(
                type(extra["failures"]) is list
                and len(pairs) == len(extra["failures"]),
                "missing pair",
            )
            for pair, proof in zip(pairs, extra["failures"], strict=True):
                require(add(pair, 0), proof, False)
            messages.append("No one-test repair.")
        else:
            keys(extra, "pair", "pass", "fail")
            pair = extra["pair"]
            need(
                type(pair) is list
                and all(type(v) is int for v in pair)
                and tuple(pair) in pairs,
                "pair",
            )
            k = integer(extra["pass"]["problem"]["rows"][-1][2], 0, p["limit"])
            require(add(pair, k), extra["pass"], True)
            if k < p["limit"]:
                require(add(pair, k + 1), extra["fail"], False)
            else:
                need(extra["fail"] is None, "end of permitted range")
            messages.append(
                f"One-test repair through {k} ppm for this pair in the allowed range."
            )
    else:
        messages.append("Extra test unresolved or full.")

    target = package["target"]
    if target is not None:
        keys(target, "pass", "fail")
        if target["pass"] is None:
            k = integer(target["fail"]["problem"]["limit"], p["limit"], maximum)
            require({**p, "limit": k}, target["fail"], False)
            unbounded = all(x is None for x in target["fail"]["final"]["risk"])
            need(k == maximum or unbounded, "unsupported threshold")
            messages.append(
                "Unbounded." if unbounded else "No target through 10000000 ppm."
            )
        else:
            k = integer(target["pass"]["problem"]["limit"], p["limit"] + 1, maximum)
            require({**p, "limit": k}, target["pass"], True)
            require({**p, "limit": k - 1}, target["fail"], False)
            messages.append(f"Minimum changed target {k} ppm.")
    else:
        messages.append("Target unresolved.")
    return " ".join(messages)


def verify(p, proof):
    if proof["format"] == "sv-remedies-1":
        return remedies(p, proof)
    return check(p, proof)


def verify_notes(p, text):
    """Check the side implied by each auxiliary pair of simultaneous hard bounds."""
    lines = text.splitlines()
    need(
        1 <= len(lines) <= 65
        and lines[0] == "row,left_low,left_high,right_low,right_high,side",
        "notes header",
    )
    seen = set()
    for line in lines[1:]:
        index, *data, side = line.split(",")
        k = natural(index, 1, len(p["rows"])) - 1
        need(k not in seen and len(data) == 4, "duplicate or malformed note")
        seen.add(k)
        need(
            all(re.fullmatch(r"[0-9]{1,24}(?:\.[0-9]{1,12})?", x) for x in data),
            "note decimals",
        )
        a, b, c, d = map(Q, data)
        need(0 < a <= b and 0 < c <= d, "cost intervals")
        _, _, r, _, actual = p["rows"][k]
        left = b / c
        right = d / a
        expected = (
            "X" if min(left, right) > Q(M + r, M) else ("L" if left <= right else "R")
        )
        need(expected == side == actual, "note disagrees with report")
    return len(seen)


class Command(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, "REJECTED. " + message + "\n")


def main():
    cli = Command(description=__doc__, allow_abbrev=False)
    cli.add_argument("menu", type=Path)
    cli.add_argument("proof", type=Path)
    cli.add_argument("--notes", action="append", type=Path)
    for name in ("limit", "errors", "losses"):
        cli.add_argument("--" + name, action="append")
    args = cli.parse_args()

    def budget(values, default, hi):
        if values is None:
            return default
        need(len(values) == 1, "duplicate budget")
        return natural(values[0], 0, hi)

    try:
        need(
            args.menu.stat().st_size <= 50000 and args.proof.stat().st_size <= 32000000,
            "input size",
        )
        p = decode(
            args.menu.read_text(encoding="utf8"),
            budget(args.limit, 20100, 10000000),
            budget(args.errors, 0, 2),
            budget(args.losses, 0, 64),
        )
        proof = json.loads(args.proof.read_bytes(), object_pairs_hook=no_duplicates)
        statement = verify(p, proof)
        if args.notes:
            need(
                len(args.notes) == 1 and args.notes[0].stat().st_size <= 18000,
                "note size or count",
            )
            count = verify_notes(p, args.notes[0].read_text(encoding="ascii"))
            print(
                "Consistent interval entries",
                count,
                "of",
                sum(r[4] != "." for r in p["rows"]),
                "attempts.",
            )
        print(statement)
    except (
        IndexError,
        KeyError,
        ValueError,
        TypeError,
        ArithmeticError,
        OSError,
        RecursionError,
    ) as exc:
        print(
            "REJECTED. Recheck the exact menu, results, tolerances and proof.",
            type(exc).__name__,
            file=sys.stderr,
        )
        return 1
    return 2 if proof.get("status") == "limited" else 0


if __name__ == "__main__":
    raise SystemExit(main())
