"""Search common signed path classes and draw reference transitions without replacement."""

from benchmark.product.sources import dump, need, sha
from manufacturing.comparison import CORNERS

from . import budget, chains, feasibility, pairs


def name(pair):
    labels = chains.labels()
    return "/".join(labels[z] for z in pair)


def plans(projection):
    rows = projection["grid"]
    targets = {}
    for i, j in chains.COMPARISONS:
        pair = (i, j)
        label = name(pair).replace("/", "|")
        ranks = [r["strict"][f"pair{i}{j}"] for r in rows]
        seen = set()
        total = sum(ranks)
        n = 0
        targets[pair] = []
        while len(seen) < min(total, 8):
            rank = int(sha(f"mask-reference|{label}|{n}".encode("ascii")), 16) % total
            n += 1
            if rank in seen:
                continue
            seen.add(rank)
            pos = rank
            for row, k in zip(rows, ranks, strict=True):
                if pos < k:
                    targets[pair].append((row["launch"], row["bit"], pos, rank, n - 1))
                    break
                pos -= k
        need(len(targets[pair]) == min(total, 8), "rank selection")
    return targets


def tree(entries):
    # A branch represents the union of all stimuli in its descendant classes.
    # A zero intersection eliminates the whole branch, without sampling.
    if not entries:
        return 0, None, None
    if len(entries) == 1:
        return entries[0].mask, entries[0], None
    k = len(entries) // 2
    left, right = tree(entries[:k]), tree(entries[k:])
    need(not left[0] & right[0], "overlapping single-lane classes")
    return left[0] | right[0], left, right


def split(records, allow):
    roots = [tree(entries) for entries in records]

    def visit(nodes, bits, found):
        if not bits:
            return
        if not nodes:
            yield bits, found
            return
        remaining = nodes[1:]
        pending = [nodes[0]]
        while pending:
            mask, left, right = pending.pop()
            shared = bits & mask
            if not shared:
                continue
            if right is None:
                yield from visit(remaining, shared, (*found, left))
            else:
                pending.extend((right, left))

    yield from visit(roots, allow, ())


def bounds(views, control):
    need(set(views) == set(control) == set(CORNERS), "corner set")
    gaps = [[], []]
    above = []
    for k in CORNERS:
        v = views[k]
        need(len(v) == 4 and all(0 < a <= b for a, b in v), "replica envelope")
        above.append(min(a for a, _ in v) - control[k])
        for i in range(2):
            slow = v[2 - 2 * i : 4 - 2 * i]
            fast = v[2 * i : 2 * i + 2]
            gaps[i].append(min(x[0] for x in slow) - max(x[1] for x in fast))
    score = [min(min(v), min(above)) for v in gaps]
    winner = int(score[1] > score[0])
    return {
        "winner": winner,
        "score_fs": score[winner],
        "gap_fs": min(gaps[winner]),
        "clearance_fs": min(above),
        "gaps_fs": gaps,
        "controls_fs": above,
        "corner_order": list(CORNERS),
        "positive": score[winner] > 0,
        "strict_25ps": score[winner] > 50000,
    }


def dispatch(
    banks,
    data,
    records,
    admitted,
    launch,
    bit,
    pair,
    lookup,
    reference,
    ledger,
    control,
):
    i, j = pair
    ids = [*chains.banks(i), *chains.banks(j)]
    sets = [records[b] for b in ids]
    positions = {
        pairs_u: (rank, ctr)
        for l, e, pos, rank, ctr in reference
        if (l, e) == (launch, bit)
        for pairs_u in (chains.locate(admitted, pos),)
    }
    covered = 0
    positives = robust = groups = 0
    for mask, routes in split(sets, admitted):
        need(mask & covered == 0, "overlapping choice")
        covered |= mask
        groups += 1
        study = [lookup(bank, item) for bank, item in zip(ids, routes, strict=True)]
        interval = {
            c: [[1000 * t for t in item[c]["period_ps"]] for item in study]
            for c in CORNERS
        }
        forecast = bounds(interval, control)
        positives += int(forecast["positive"]) * mask.bit_count()
        robust += int(forecast["strict_25ps"]) * mask.bit_count()
        smallest = pairs.first(mask)
        priority = (-forecast["score_fs"], forecast["winner"], launch, bit, smallest)
        selected = not ledger["target"] or priority < ledger["priority"]
        wanted = [u for u in positions if (mask >> u) & 1]
        if not selected and not wanted:
            continue

        def sample(
            u,
            routes=routes,
            study=study,
            forecast=forecast,
            interval=interval,
            mask=mask,
        ):
            cases = []
            for bank, item, sdf in zip(ids, routes, study, strict=True):
                obs = chains.describe_one(
                    banks[bank], bit, launch, data[bank], item, u, sdf
                )
                need(
                    feasibility.direct(obs, data[bank])[-1] == item.mask,
                    "directed group replay",
                )
                cases.append(obs)
            return {
                "launch": launch,
                "bit": bit,
                "assignment": ids,
                "rows": cases,
                **pairs.answer(u, u ^ (1 << launch)),
                "score": forecast,
                "envelopes_fs": interval,
                "class_size": mask.bit_count(),
                "class_sha256": sha(mask.to_bytes(8192, "little")),
            }

        if selected:
            ledger.update(target=sample(smallest), priority=priority)
        for u in wanted:
            rank, ctr = positions[u]
            ledger["references"].append({"rank": rank, "counter": ctr, **sample(u)})
    need(covered == admitted, "share count")
    return {
        "launch": launch,
        "bit": bit,
        "eligible": admitted.bit_count(),
        "classes": groups,
        "positive": positives,
        "strict_25ps": robust,
    }


def select(circuit, projection, tables, summary):
    control = {k: v["ceiling_fs"] for k, v in summary.items()}
    declared = plans(projection)
    ledgers = {k: {"target": None, "references": [], "stats": []} for k in declared}
    for l, bit, data, changed, records, masks, overlap, six in chains.windows(circuit):
        if not bit:
            print("Search launch", l, flush=True)
        announced = projection["grid"][16 * l + bit]
        need(
            announced["changes"] == changed.bit_count()
            and announced["strict"]["all"] == six.bit_count(),
            "population mismatch",
        )
        cache = {}

        def lookup(bank, item, cache=cache, bit=bit):
            q = (bank, item.hops)
            if q not in cache:
                cap = circuit.reg[16 * bank + bit]
                cache[q] = {
                    corner: budget.sdf_score(t, item.launch, cap, item.hops, item.edge)
                    for corner, t in tables.items()
                }
            return cache[q]

        for arm, ledger in ledgers.items():
            i, j = arm
            need(
                announced["strict"][f"pair{i}{j}"] == overlap[arm].bit_count(),
                "target mismatch",
            )
            ledger["stats"].append(
                dispatch(
                    circuit.words,
                    data,
                    records,
                    overlap[arm],
                    l,
                    bit,
                    arm,
                    lookup,
                    declared[arm],
                    ledger,
                    control,
                )
            )
    results = {}
    for pair, result in ledgers.items():
        a, b = pair
        result.pop("priority", None)
        result["references"].sort(key=lambda r: r["counter"])
        options = declared[pair]
        need(
            [
                (r["launch"], r["bit"], r["rank"], r["counter"])
                for r in result["references"]
            ]
            == [(l, e, rank, ctr) for l, e, pos, rank, ctr in options],
            "reference order",
        )
        result["totals"] = {
            k: sum(r[k] for r in result["stats"])
            for k in ("eligible", "positive", "strict_25ps", "classes")
        }
        need(
            result["totals"]["eligible"]
            == projection["totals"][f"pair{a}{b}"]["strict"]
            and bool(result["target"]) == bool(result["totals"]["eligible"]),
            "target counts",
        )
        results[name(pair)] = result
    return {
        "projected": sha(dump(projection)),
        "controls_fs": control,
        "physical": False,
        "approved": False,
        "comparisons": results,
    }
