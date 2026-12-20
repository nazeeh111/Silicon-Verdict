"""Independent star-mesh reader for the face-reduction certificates.

No import of the face generator, component solver or moment builder.
Use the first saved screen to eliminate every nonlimiting launch.
"""

import argparse
import gzip
import itertools
import json
import math
from fractions import Fraction as Q

from .reader import HERE, PRIOR, STATES, confirm, inputs, sha, verify

B = 40_000
UNIT = 10**12
SQ = UNIT * UNIT
TICKS = SQ // 50_000
PLAN = "758ecb571946df9c52d59d9c0454763a7ce9d1c2f63fb6080a8a4fb3c9a3ee24"
COMMIT = "89cae4268155dd60dc0e2307bbd5efb97e61cea2"
TRACES = {
    "mixed": "a1b6a78fdc11e71f77ee1f680d57cdec801f7b8fba4d273fb5c725b37de4d23c",
    "swapped": "f46fb8f4a83a6403c1f9f4c8ea4c1c9ff2fb636a3353384de13ef61dfc436cde",
}


def load(path, compressed=False):
    b = path.read_bytes()
    raw = gzip.decompress(b) if compressed else b
    return json.loads(raw), sha(raw)


def branch_graph(network):
    """Use a global vertex index for the two projected circuits."""
    ns = len(network["sources"])
    sources = sorted(network["sources"])
    free = network["diagonal"]
    rest = [network["sources"][v][0] for v in sources] + list(free)
    edges = {}

    def add(i, j, value):
        verify(
            0 <= i < j < len(rest) and value > 0 and (i, j) not in edges, "branch index"
        )
        rest[i] -= value
        rest[j] -= value
        edges[i, j] = value

    for a, b, c in network["direct"]:
        add(a, b, c)
    for a, b, c in network["mutual"]:
        add(ns + a, ns + b, c)
    for i, label in enumerate(sources):
        for j, c in network["sources"][label][1]:
            add(i, ns + j, c)
    verify(min(rest) >= 0, "net has a negative residual")
    for i, c in enumerate(rest):
        if c:
            edges[-1, i] = c
    return edges


def verify_graph(mode, moments, reference, words):
    signal = gzip.decompress((HERE / (mode + "-ports.bin.gz")).read_bytes())
    panels = moments["components"]
    pins = sorted(set().union(*(set(row["pins"]) for row in panels)))
    verify(
        sha(signal) == TRACES[mode] and len(signal) == 16384 * len(pins),
        "partial pin archive",
    )
    changes = {}
    for i, p in enumerate(pins):
        pos = i * 16384
        u = int.from_bytes(signal[pos : pos + 8192], "little")
        d = int.from_bytes(signal[pos + 8192 : pos + 16384], "little")
        verify(u & d == 0, "inconsistent signed state")
        changes[p] = u | d, d
    raw = (HERE.parent / "shift" / mode / "projected.json.gz").read_bytes()
    verify(sha(raw) == PRIOR[mode][2], "changed graph")
    pair = json.loads(gzip.decompress(raw))["cases"]
    west, east = [pair[s]["model"] for s in ("west", "east")]
    p = moments["ports"]
    verify(
        west["floating"] == east["floating"]
        and p == len(west["sources"])
        and sorted(west["sources"]) == sorted(east["sources"]),
        "shared labels",
    )
    a, b = branch_graph(west), branch_graph(east)
    retained = {}
    seen = set()
    for record in panels:
        rows = record["branches"]
        nodes = set(record["vertices"])
        ids = record["pins"]
        verify(
            nodes
            and min(nodes) >= p
            and seen.isdisjoint(nodes)
            and len(nodes) == len(record["vertices"]),
            "overlapping component",
        )
        seen.update(nodes)
        verify(
            ids == sorted({i for i, _, _, _ in rows if 0 <= i < p})
            and any(u != v for _, _, u, v in rows),
            "port membership",
        )
        for i, j, u, v in rows:
            verify(
                j in nodes
                and (i < p or i in nodes)
                and (i, j) not in retained
                and a.get((i, j), 0) == u
                and b.get((i, j), 0) == v
                and u + v > 0,
                "retained edge mismatch",
            )
            retained[i, j] = u, v
        for x, r in zip(ids, record["gram"], strict=True):
            m, s = changes[x]
            for y, val in zip(ids, r, strict=True):
                n, t = changes[y]
                common = m & n
                verify(
                    val == common.bit_count() - 2 * ((s ^ t) & common).bit_count(),
                    "gram entry",
                )
        verify(set(record["launches"]) == set(map(str, words)), "direction inventory")
        for word in words:
            data = record["launches"][str(word)]
            for j, v in zip(ids, data, strict=True):
                mask, neg = changes[j]
                verify(
                    v == ((mask >> word) & 1) - 2 * ((neg >> word) & 1),
                    "wrong extra launch",
                )
    fixed = set()
    for x in a.keys() | b.keys():
        if x[0] in seen or x[1] in seen:
            verify(x in retained, "cut connection")
        if a.get(x, 0) != b.get(x, 0):
            if x[1] >= p:
                verify(x in retained, "missing variable component")
            else:
                fixed.add(x)
    verify(
        sorted(fixed | set(retained)) == list(map(tuple, reference)), "different labels"
    )
    return fixed


def mesh(panel, index, factors):
    """Eliminate minimum-degree nodes and recover their terminal weights."""
    free = set(panel["vertices"])
    pins = panel["pins"]
    adj = {i: {} for i in free | set(pins) | {-1}}
    for row, z in zip(panel["branches"], factors, strict=True):
        i, j = row[:2]
        edge = row[index] * z
        if edge:
            adj[i][j] = adj[j][i] = Q(edge)
    history = []
    while free:
        v = min(free, key=lambda i: (len(adj[i]), i))
        free.remove(v)
        neighbors = adj[v]
        degree = sum(neighbors.values())
        verify(degree > 0, "floating island")
        history.append((v, [(i, w / degree) for i, w in neighbors.items()]))
        for i in neighbors:
            del adj[i][v]
        for i, j in itertools.combinations(neighbors, 2):
            if i in free or j in free:
                adj[i][j] = adj[j][i] = (
                    adj[i].get(j, 0) + neighbors[i] * neighbors[j] / degree
                )
    coeff = {i: [Q(int(k == i)) for k in pins] for i in [-1, *pins]}
    for v, weights in reversed(history):
        coeff[v] = [sum(c * coeff[i][k] for i, c in weights) for k in range(len(pins))]
    den = math.lcm(*(x.denominator for row in coeff.values() for x in row))
    points = {
        i: [c.numerator * (den // c.denominator) for c in col]
        for i, col in coeff.items()
    }
    drops = [
        [a - b for a, b in zip(points[i], points[j], strict=True)]
        for i, j, _, _ in panel["branches"]
    ]
    return den, drops


def sqrt_upper(num, den_sq):
    verify(num >= 0, "negative quadratic")
    return 1 + math.isqrt((num - 1) // den_sq) if num else 0


def up(n, d):
    return (n + d - 1) // d


def unpack(item):
    verify(set(item) <= set("+-."), "unknown probe sign")
    return [int(ch == "+") - int(ch == "-") for ch in item]


def state(panel, point, q, diff, count, word, cache):
    key = tuple(q + z for z in point)
    if key not in cache:
        cache[key] = (mesh(panel, 2, key), mesh(panel, 3, key))
    (wl, wvec), (el, evec) = cache[key]
    x = panel["launches"][str(word)]
    gram = panel["gram"]

    def norm(row):
        use = [i for i, u in enumerate(row) if u]
        part = sum(row[i] * row[i] * gram[i][i] for i in use)
        part += 2 * sum(
            row[i] * row[j] * gram[i][j] for i, j in itertools.combinations(use, 2)
        )
        part += count * sum(row[i] * x[i] for i in use) ** 2
        return part * SQ

    result = []
    for w, e, (i, j, cw, ce) in zip(wvec, evec, panel["branches"], strict=True):
        a = (B - diff) * ce
        b = (B + diff) * cw
        cross = [a * u * wl - b * v * el for u, v in zip(e, w, strict=True)]
        we, ee = norm(w), norm(e)
        lo = ee * a // (el * el) - up(we * b, wl * wl)
        hi = up(ee * a, el * el) - we * b // (wl * wl)
        result.append(
            (
                i,
                j,
                a,
                b,
                lo,
                hi,
                sqrt_upper(ee, el**2),
                sqrt_upper(we, wl**2),
                sqrt_upper(norm(cross), (el * wl) ** 2),
            )
        )
    return result


def radius(nodes, items, coeff, forces, opened):
    """A second traversal of the maximum principle, in original vertex names."""
    diagonal = dict.fromkeys(nodes, 0)
    fixed = dict.fromkeys(nodes, 0)
    links = {i: [] for i in nodes}
    power = dict.fromkeys(nodes, 0)
    for row, load, (u, v) in zip(items, forces, opened, strict=True):
        a, b = row[:2]
        for i, j in ((a, b), (b, a)):
            if i not in diagonal:
                continue
            power[i] += load
            val = row[coeff]
            diagonal[i] += val * u
            if j in diagonal:
                links[i].append((j, v * val))
            else:
                fixed[i] += val * u
    verify(min(fixed.values()) > 0, "lower anchor")
    max_jump = max(up(power[j], fixed[j]) for j in nodes)
    bound = dict.fromkeys(nodes, max_jump)
    for _ in range(16):
        changed = {}
        for i in nodes:
            value = power[i] + sum(v * bound[j] for j, v in links[i])
            changed[i] = min(bound[i], up(value, diagonal[i]))
        bound = changed
    return [bound.get(i, 0) + bound.get(j, 0) for i, j, *_ in items]


def panel_claim(model, trajectory, q, diff, n, word, cache):
    nodes = model["vertices"]
    count = len(model["branches"])
    active = [0] * count
    trials = []
    verify(0 < len(trajectory) <= count + 7, "face count")
    for test, pins in trajectory:
        probe = unpack(test)
        next_face = unpack(pins)
        verify(
            len(next_face) == len(probe) == count
            and all(
                not v or v == p == w
                for p, v, w in zip(probe, active, next_face, strict=True)
            ),
            "unfixed coordinate",
        )
        items = state(model, probe, q, diff, n, word, cache)
        domain = [(q + a, q + a) if a else (q - 1, q + 1) for a in active]
        widths = [0 if a else (1 + abs(v)) for a, v in zip(active, probe, strict=True)]
        force = [
            width * row[2] * row[6] for width, row in zip(widths, items, strict=True)
        ]
        dx = radius(nodes, items, 2, force, domain)
        residual = [
            width * row[8] + abs(row[2] - row[3]) * x * pair[1]
            for row, width, x, pair in zip(items, widths, dx, domain, strict=True)
        ]
        dy = radius(nodes, items, 3, residual, domain)
        above = below = 0
        for j, row in enumerate(items):
            _, _, a, b, lo, hi, _, u, v = row
            left, right = domain[j]
            at = q + probe[j]
            x, y = dx[j], dy[j]
            above += at * hi
            base = lo - max(0, b - a) * x * x
            below += min(
                left * base - 2 * (at - left) * v * x,
                right * base - 2 * (right - at) * v * x,
            )
            if next_face[j] and not active[j]:
                slack = x * (2 * v + abs(b - a) * x) + b * (2 * u + 2 * x + y) * y
                verify(
                    (next_face[j] < 0 and lo >= slack)
                    or (next_face[j] > 0 and hi <= -slack),
                    "fixed sign does not hold on the parent face",
                )
        verify(below <= above, "incorrect margin")
        trials.append((below, above, probe))
        active = next_face
    best = min(trials, key=lambda row: row[1])
    return max(v[0] for v in trials), best[1], best[2], sum(i != 0 for i in active)


def verify_budget(
    target, snapshot, panels, paths, archive, uniform, trial, clamped, cache
):
    q = 10**6 // snapshot["common_ppm"]
    d = snapshot["differential_ppm"] // 25
    word = snapshot["repeated_word"]
    k = target["repeats"]
    verify(
        type(k) is int and snapshot["strict_through"] <= k <= snapshot["reversed_at"],
        "wrong search range",
    )
    work = [a + k * b for a, b in zip(uniform, trial, strict=True)]
    earlier = archive["terms"]
    lower = upper = 0
    mids = [0] * 4
    mask = {}
    for edge, one, delta in zip(
        archive["edges"], earlier["sum"], earlier[str(word)], strict=True
    ):
        pair = tuple(edge)
        a, b, c, e = (x + k * y for x, y in zip(one, delta, strict=True))
        for j, h in enumerate((c, e, a, b)):
            mids[j] += h
        if pair in clamped:
            lo = (B - d) * c - (B + d) * b
            hi = (B - d) * e - (B + d) * a
            mask[pair] = 1 if hi < 0 else -1
            lower += q * lo - abs(lo)
            upper += q * hi - abs(hi)
    minimum = max(0, work[0] - mids[1], work[2] - mids[3])
    maximum = min(work[1] - mids[0], work[3] - mids[2])
    verify(minimum <= maximum, "residual score")
    lower = (lower - (q + 1) * 2 * d * maximum) * TICKS
    upper = (upper - (q + 1) * 2 * d * minimum) * TICKS
    reductions = 0
    for i, (panel, transcript) in enumerate(zip(panels, paths, strict=True)):
        l, h, signs, total = panel_claim(panel, transcript, q, d, k, word, cache[i])
        for (a, b, *_), val in zip(panel["branches"], signs, strict=True):
            verify((a, b) not in mask, "duplicate sign")
            mask[a, b] = val
        lower += l
        upper += h
        reductions += total
    command = bytes(1 + mask[tuple(edge)] for edge in archive["edges"])
    verify(
        target
        == {
            "adverse": sha(command),
            "repeats": k,
            "lower": lower,
            "upper": upper,
            "minimized": reductions,
            "states": sum(map(len, paths)),
            "scale": q * B * SQ * 10**9,
        },
        "failed endpoint readback",
    )


PARENTS = {
    "mixed": "adcd052165afd2d01977b56a0c36e588b4be7ec5a25165223948d0a124cc6cf0",
    "swapped": "306bb3230ae42eff9eb89df93f91462fb64924fed3911c77d5fdcdd5480f6fd9",
}


def prior(mode, folder):
    """Check the signed workload population before deriving its open cases."""
    report, digest = load(folder / (mode + ".json"))
    verify(digest == PARENTS[mode], "different parent workload")
    selected = [
        (v["common_ppm"], v["differential_ppm"])
        for v in report["conditions"]
        if v["open_integers"]
    ]
    expected = [
        (r, d)
        for d in (0, 25, 50)
        for r in (1000, 10000)
        if not (mode == "swapped" and d == 50 and r == 10000)
    ]
    verify(
        len(report["conditions"]) == 15
        and selected == expected
        and sum(v["open_integers"] for v in report["conditions"])
        == (364 if mode == "mixed" else 295),
        "missing parent case",
    )
    return report, digest


def audit(mode, folder=HERE):
    before, hash_prior = prior(mode, folder)
    original, _, uniform, population = inputs(mode, HERE)
    proof, psha = load(folder / (mode + "-faces.json.gz"), True)
    record, _ = load(folder / (mode + "-turnover.json"))
    basis, bsha = load(folder / (mode + "-moments.json"))
    table, registered = load(HERE / (mode + "-edges.json.gz"), True)
    verify(
        registered == original["endpoints_sha256"]
        and before == original
        and record["mode"] == basis["assignment"] == mode
        and basis["input"] == PRIOR[mode][2]
        and basis["signals"] == STATES[mode]
        and record["plan"]
        == basis["plan"]
        == PLAN
        == sha((HERE / "refinement.md").read_bytes())
        and record["revision"] == basis["revision"] == COMMIT
        and record["original"] == basis["parent"] == hash_prior
        and record["certificate"] == psha
        and record["moments"] == bsha
        and record["physical"]
        is record["approved"]
        is basis["physical"]
        is basis["approved"]
        is False
        and record["decision"] == basis["decision"] == "HOLD",
        "receipt mismatch",
    )
    old = [r for r in before["conditions"] if r["open_integers"]]
    words = {r["repeated_word"] for r in old}
    clamped = verify_graph(mode, basis, table["edges"], words)
    panels = basis["components"]
    verify(
        len(proof) == 2 * len(old)
        and record["comparison_rows"]
        == 2 * len(words) * sum(len(i["branches"]) for i in panels),
        "audit size",
    )
    results = []
    cache = [{} for _ in panels]
    for j, (row, item) in enumerate(zip(old, record["correction"], strict=True)):
        confirm(row, table["terms"], uniform, population)
        w = row["repeated_word"]
        # The prior reader proves every other direction through anchor_upper,
        # which is no smaller than the earlier reverse bound.
        verify(
            row["retained"] == [w]
            and item["retained_word"] == w
            and row["common_ppm"] == item["common_ppm"]
            and row["differential_ppm"] == item["differential_ppm"],
            "different competitor",
        )
        for pos, name in enumerate(("strict_through", "first_reverse")):
            verify_budget(
                item[name],
                row,
                panels,
                proof[2 * j + pos],
                table,
                uniform,
                population[w],
                clamped,
                cache,
            )
        start = item["strict_through"]
        end = item["first_reverse"]
        verify(
            start["repeats"] + 1 == end["repeats"]
            and start["lower"] > 0 > end["upper"],
            "unresolved comparison",
        )
        results.append(end["repeats"])
        print(
            mode,
            row["common_ppm"],
            row["differential_ppm"],
            start["repeats"],
            end["repeats"],
            w,
            "strict",
            flush=True,
        )
    return results


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("mode", choices=TRACES)
    opt = cmd.parse_args()
    print("Verified", audit(opt.mode), "HOLD")
