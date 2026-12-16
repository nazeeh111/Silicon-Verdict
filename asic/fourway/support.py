"""Enumerate the full common support and freeze interval policies before new STA."""

import argparse
import gzip
import json
from collections import Counter
from functools import reduce
from operator import and_, or_

from asic.recurrence import paths, replay
from manufacturing.comparison import CORNERS, fs
from manufacturing.records import digest, formatted, require

from . import chains as c
from . import delivery, score
from . import stage as s

PATH = c.ROOT / "support.json.gz"
PLAN = s.HERE / "support.md"
PIN = "ba39ac111643d8fa506edf74c676d9ba23b579b6d9ec2a9d9a42d31bc41b06db"
COUNT = [0, 128, 128, 320, 128, 0, 0, 114]
POLICIES = ("midpoint", "endpoint")
ARMS = (("signed", "direct"), ("binary", "skew"))


def words(x):
    while x:
        m = x & -x
        yield m.bit_length() - 1
        x -= m


def identity(word, bit):
    a, b = word % 256, word // 256
    q = (21 * a + 25 * b) % 256
    r = (21 * a + 25 * q) % 256
    require((b ^ q).bit_count() == 1 and (q ^ r) & (1 << bit), "invalid state")
    return {
        "a": a,
        "states": [b, q, r],
        "word": word,
        "bit": bit,
        "draw": digest(f"sv-common|{word}|{bit}".encode()),
    }


def intervals(layouts, methods, controls):
    """Compute oriented minimum widths and the extra controller screen, all in fs."""
    results = []
    for fast, slow in (methods, methods[::-1]):
        widths = []
        clear = []
        local = []
        for k in CORNERS:
            cap = []
            trail = []
            for m in c.PAIRS:
                d = layouts[m][k]
                ctl = controls[m][k]
                positions = s.positions(m)
                a = [i for i in c.LANES if s.METHODS[positions[i]] == fast]
                b = [i for i in c.LANES if s.METHODS[positions[i]] == slow]
                require(
                    len(a) == len(b) == 2
                    and all(x // 2 == y // 2 for x, y in zip(a, b, strict=True)),
                    "crossed local comparisons",
                )
                cap.extend([ctl, *[d[i][1] for i in a]])
                trail.extend(d[i][0] for i in b)
                clear.extend(d[i][0] - ctl for i in a)
                local.extend(d[j][0] - d[i][1] for i, j in zip(a, b, strict=True))
            widths.append(min(trail) - max(cap))
        results.append(
            {
                "first": fast,
                "interval_fs": min(widths),
                "control_fs": min(clear),
                "local_fs": min(local),
                "strict_fs": min(*widths, *clear),
            }
        )
    return results


def estimate(row, paths_by_mode, controls, method):
    values = {}
    for mode in c.PAIRS:
        values[mode] = {}
        for k in CORNERS:
            d = {}
            for uid in row["links"][mode]:
                item = paths_by_mode[mode][uid]
                lo, hi = map(fs, item["timing"][k]["period_ps"])
                require(lo <= hi and (lo + hi) % 2 == 0, "SDF precision")
                d[item["lane"]] = (
                    (lo, hi) if method == "endpoint" else ((lo + hi) // 2,) * 2
                )
            values[mode][k] = d
    return {fast: intervals(values, (fast, other), controls) for fast, other in ARMS}


def nomination(rows, indices, arm, policy):
    if policy == "draw":
        indices = [min(indices, key=lambda i: rows[i]["draw"])]
        policy = "midpoint"

    def key(pair):
        i, j = pair
        row = rows[i]
        return (
            -row["estimate"][policy][arm][j]["strict_fs"],
            row["word"],
            row["bit"],
            j,
        )

    idx, d = min(((i, j) for i in indices for j in range(2)), key=key)
    row = rows[idx]
    return {
        "index": idx,
        "word": row["word"],
        "bit": row["bit"],
        "order": d,
        **row["estimate"][policy][arm][d],
    }


def decide(rows):
    chosen = {}
    for arm, _ in ARMS:
        chosen[arm] = {}
        for cohort in ("all", "fresh"):
            indices = [
                j for j, row in enumerate(rows) if cohort == "all" or not row["known"]
            ]
            require(indices, "no unseen candidates")
            chosen[arm][cohort] = {
                p: nomination(rows, indices, arm, p) for p in (*POLICIES, "draw")
            }
    return chosen


def setup(mode, fetch):
    source = delivery.record(mode, fetch)
    release, net, _, _, sdf = source
    data = json.loads((c.ROOT / mode / (mode + ".json")).read_bytes())
    previous = {x["script"] for x in data["answers"]["directed"].values()}
    require(
        release["netlist"] == data["proof"]["net"] and len(previous) > 0,
        "different delivered net",
    )
    network = paths.Network(net)
    tables = {k: paths.Delays(network, sdf[k]) for k in CORNERS}
    options = {i: paths.bank(network, tables, i, (21, 25)) for i in c.LANES}
    return network, options, previous


def generate(fetch=False):
    old = score.read()
    controls = {
        m: {k: r["ceiling_fs"] for k, r in data["static"].items()}
        for m, data in old["layouts"].items()
    }
    context = {m: setup(m, fetch) for m in c.PAIRS}
    links = {m: {} for m in c.PAIRS}
    trials = {}
    for bit, count in enumerate(COUNT):
        all_paths = {(m, i): context[m][1][i][bit][0] for m in c.PAIRS for i in c.LANES}
        eligible = reduce(
            and_,
            (
                reduce(or_, (t[0].mask for t in group), 0)
                for group in all_paths.values()
            ),
        )
        require(eligible.bit_count() == count, "support count")
        for word in words(eligible):
            row = identity(word, bit)
            row["links"] = {}
            known = False
            for mode in c.PAIRS:
                network, _, prior = context[mode]
                row["links"][mode] = []
                for lane in c.LANES:
                    (option,) = (
                        x for x in all_paths[mode, lane] if x[0].mask >> word & 1
                    )
                    path = paths.describe(network, lane, bit, word, option)
                    uid = digest(formatted(path))
                    if uid not in links[mode]:
                        scripts = {
                            k: digest(replay.command(path, k).encode()) for k in CORNERS
                        }
                        links[mode][uid] = {**path, "scripts": scripts}
                    used = set(links[mode][uid]["scripts"].values())
                    known |= bool(used & prior)
                    row["links"][mode].append(uid)
            row["known"] = known
            row["estimate"] = {
                policy: estimate(row, links, controls, policy) for policy in POLICIES
            }
            trials[word, bit] = row
        print("common by bit", bit, count, flush=True)
    rows = [trials[k] for k in sorted(trials)]
    overview = {
        "by_bit": COUNT,
        "trials": len(rows),
        "words": len({r["word"] for r in rows}),
        "prior_overlap": sum(r["known"] for r in rows),
        "queries": {
            m: len({v for x in links[m].values() for v in x["scripts"].values()})
            for m in c.PAIRS
        },
    }
    return {
        "schema": "sv-common-trials-1",
        "summary": overview,
        "plan": digest(PLAN.read_bytes()),
        "source": score.PIN,
        "controls": controls,
        "physical": False,
        "approved": False,
        "nominees": decide(rows),
        "rows": rows,
        "paths": links,
    }


def read():
    body = gzip.decompress(PATH.read_bytes())
    table = json.loads(body)
    require(
        digest(body) == PIN
        and table["physical"] is table["approved"] is False
        and table["plan"] == digest(PLAN.read_bytes())
        and table["source"] == score.PIN,
        "wrong cohort",
    )
    rows = table["rows"]
    keys = [(r["word"], r["bit"]) for r in rows]
    require(
        len(rows) == sum(COUNT)
        and keys == sorted(set(keys))
        and Counter(b for _, b in keys) == Counter(dict(enumerate(COUNT)))
        and all(
            all(r[k] == v for k, v in identity(r["word"], r["bit"]).items())
            for r in rows
        )
        and table["nominees"] == decide(rows),
        "trial roster",
    )
    return table


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    a = cli.parse_args()
    if a.record or a.fetch or a.raw:
        result = generate(a.fetch)
        value = formatted(result)
        if a.record:
            require(PIN is None, "already sealed")
            with PATH.open("xb") as f:
                f.write(gzip.compress(value, compresslevel=9, mtime=0))
        require(gzip.decompress(PATH.read_bytes()) == value, "recomputed trial list")
        print("forecast", digest(value))
    if not a.record:
        result = read()
    print(result["summary"])
    for group, table in result["nominees"].items():
        print(group, table["all"])
