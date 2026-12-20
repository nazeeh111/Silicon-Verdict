"""Re-derive the bound and check every operand byte without the optimizer."""

from collections import deque

from manufacturing.records import require

A = 0x35AC9E71
GROUPS = ("broadcast", "private", "ordered", "assignment")
FULL = (1 << 32) - 1


def constraints(sample, sign):
    carry = int(sign == "fall")
    lanes = [set(), set()]
    by_corner = {}
    for corner, raw in sample.items():
        words = []
        for j in range(64):
            v = raw["arithmetic"][sign][j]
            w = raw["bypass"][sign][j]
            require(
                v["end"] == w["end"] == j and int(w["end_direction"]) == carry,
                "direction contract",
            )
            bit = j % 32
            mask = (1 << bit) - 1
            if int(v["end_direction"]) != carry:
                mask |= 1 << bit
            # Store least significant bit first. Prefix inclusion now means implication.
            lanes[j // 32].add(f"{mask:0{bit + 1}b}"[::-1])
            words.append([bit + 1, mask])
        by_corner[corner] = words
    return lanes, by_corner


def maximal(items):
    return sorted(
        (p for p in items if not any(x != p and x.startswith(p) for x in items)),
        key=lambda p: (len(p), p),
    )


def mismatch(a, b):
    conflict = [i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y]
    require(len(conflict) <= 1, "arithmetic prefix structure lost")
    return len({i // 8 for i in conflict})


def minimum(cost):
    """Find a maximum zero-cost matching via shortest augmenting paths."""
    n = len(cost)
    require(
        n > 0 and all(len(r) == n and set(r) <= {0, 1} for r in cost), "nonbinary cost"
    )
    matching = {}
    for i in range(n):
        todo = deque([i])
        seen = set()
        parent = {}
        while todo:
            row = todo.popleft()
            for j, w in enumerate(cost[row]):
                if w or j in seen:
                    continue
                seen.add(j)
                if j not in matching:
                    while True:
                        matching[j] = row
                        if row == i:
                            break
                        row, j = parent[row]
                    todo.clear()
                    break
                other = matching[j]
                parent[other] = (row, j)
                todo.append(other)
    require(
        len(set(matching.values())) == len(matching)
        and all(cost[r][j] == 0 for j, r in matching.items()),
        "augmenting result",
    )
    return n - len(matching)


def certificate(left, right, proof):
    n = len(left)
    p = proof["right"]
    u, v = proof["u"], proof["v"]
    require(
        sorted(p) == list(range(n))
        and len(u) == len(v) == len(right) == n
        and all(type(k) is int for k in p + u + v),
        "assignment dimensions",
    )
    cost = [[mismatch(a, b) for b in right] for a in left]
    for i, row in enumerate(cost):
        for j, c in enumerate(row):
            require(u[i] + v[j] <= c, "dual infeasible")
        require(u[i] + v[p[i]] == row[p[i]], "untight matched edge")
    charge = sum(row[p[i]] for i, row in enumerate(cost))
    require(
        charge == sum(u) + sum(v) == minimum(cost), "invalid optimality certificate"
    )
    return charge


def decode(op, index, sign, words, private):
    data = bytes.fromhex(op["bytes"])
    require(
        len(data) % 2 == 0 and 30 <= len(data) <= 38 and op["index"] == index,
        "command size",
    )
    commands = list(zip(data[::2], data[1::2], strict=True))
    tag = 0xC1 ^ (index & 255)
    flags = 15 + 128 * int(op["bypass"])
    init = int(sign == "fall")
    require(
        commands[-7:] == [(0x98, init)] + [(0xC0, flags)] * 2 + [(0xC1, tag)] * 4,
        "bad command trailer",
    )
    require(
        [r for r, _ in commands[:4]] == list(range(0x94, 0x98))
        and int.from_bytes(bytes(b for _, b in commands[:4]), "little") == A,
        "wrong A",
    )
    loads = {}
    for cmd, byte in commands[4:-7]:
        require(
            128 <= cmd <= 135 or (not private and 144 <= cmd <= 147), "bad load address"
        )
        for lane in [0, 1] if cmd >= 144 else [(cmd - 128) // 4]:
            key = (lane, cmd % 4)
            require(key not in loads, "duplicate byte")
            loads[key] = byte
    require(len(loads) == 8, "incomplete data")
    q = [sum(loads[k, i] << (8 * i) for i in range(4)) for k in range(2)]
    require(words == q, "wrong private word")
    diffs = sum(loads[0, j] != loads[1, j] for j in range(4))
    cost = 4 if private else diffs
    require(
        len(commands) == 15 + cost and op["edges"] == 3 + len(commands) + 19,
        "unsupported command count",
    )
    carry = 1 - init
    sums = [(v + A + carry) & FULL for v in q]
    result = [carry * FULL] * 2 if op["bypass"] else sums
    return b"".join(y.to_bytes(4, "little") for y in [*result, A]) + bytes(
        (164 + init * 2 + carry, flags, 255 * carry, 255 * carry, tag, 2, 212)
    )


def verify(case, sample):
    require(
        case["read"] == [*range(8), *range(16, 27)]
        and case["physical"] is case["approved"] is False,
        "read bank",
    )
    pointer = 0
    results = {}
    rows = case["transactions"]
    for sign in ("rise", "fall"):
        rule = case["signs"][sign]
        lanes, expect = constraints(sample, sign)
        require(
            rule["classes"] == expect
            and rule["a"] == A
            and rule["initial_carry"] == int(sign == "fall"),
            "command requirements",
        )
        maxima = list(map(maximal, lanes))
        n = max(map(len, maxima))
        bcast = len(maximal(lanes[0] | lanes[1]))
        require(
            rule["lanes"]
            == [[[len(p), int(p[::-1], 2)] for p in seq] for seq in maxima],
            "maximal classes",
        )
        left, right = [seq + [""] * (n - len(seq)) for seq in maxima]
        proof = rule["assignment_certificate"]
        diff = certificate(left, right, proof)
        require(diff == bcast - n, "union lower bound not tight")
        totals = {}
        for policy in GROUPS:
            entry = rule[policy]
            words = entry["q"]
            require(
                len(words) == (bcast if policy == "broadcast" else n), "panel count"
            )
            for lane in range(2):
                bits = [f"{A ^ word[lane]:032b}"[::-1] for word in words]
                require(
                    all(any(b.startswith(x) for b in bits) for x in lanes[lane]),
                    "uncovered direction",
                )
                if policy in ("ordered", "assignment"):
                    needs = left if lane == 0 else right
                    for i, v in enumerate(bits):
                        j = proof["right"][i] if lane and policy == "assignment" else i
                        require(v.startswith(needs[j]), "wrong assignment index")
            total = 0
            require(
                entry["transactions"] == list(range(pointer, pointer + 2 * len(words))),
                "transaction order",
            )
            for j, old in enumerate(words):
                if policy == "broadcast":
                    require(old[0] == old[1], "broadcast mismatch")
                for bypass in (False, True):
                    op = rows[pointer]
                    require(
                        op["word"] == j
                        and op["sign"] == sign
                        and op["bypass"] is bypass
                        and op["policy"] == policy,
                        "operation tag",
                    )
                    require(
                        len(decode(op, pointer, sign, old, policy == "private")) == 19,
                        "bad response",
                    )
                    total += op["edges"]
                    pointer += 1
            bound = {
                "broadcast": 37 * bcast,
                "private": 41 * n,
                "ordered": 37 * n
                + sum(mismatch(a, b) for a, b in zip(left, right, strict=True)),
                "assignment": 36 * n + bcast,
            }[policy]
            require(entry["edges"] == total == 2 * bound, "incorrect edge count")
            totals[policy] = total
        results[sign] = {**totals, "needed": n, "joint": bcast, "unavoidable": diff}
    require(pointer == len(rows), "extra transaction")
    return results
