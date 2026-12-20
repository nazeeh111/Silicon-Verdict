"""Independent finite-population audit. Run with python3 -IB from a checkout."""

import gzip
import json
from hashlib import sha256
from itertools import combinations, pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
LOCKS = {
    "60": {
        "assay": "366651ed423f8505fa36bfbb87cc91a03f9353f75ecc10a08476b49547ab3fcf",
        "lock": "59bc4a349b12db86960d82cef262bb21afc3b18d9792cfc8b9bcf8381e6d3bcf",
    },
    "64": {
        "assay": "7ebc2163905826808c2552434111a2afc9d4b660cc0914254d7aa7bd9091da67",
        "lock": "079c0e8c6591654e227f0dc6db49c74eab7c878602a9668fef74416e0c9664d3",
    },
}
PROGRAMS = ("default", "neural", "skip8", "stagger")
PREFIX = "audit/carryline-reports/"
LIMIT = 50000


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(file, pin):
    raw = file.read_bytes()
    if file.suffix == ".gz":
        raw = gzip.decompress(raw)
    check(sha256(raw).hexdigest() == pin, "identity " + file.name)
    return json.loads(raw)


def inspect(density):
    folder = ROOT / density
    lock = LOCKS[density]
    ref = json.loads((folder / "assessment.json").read_bytes())
    book = read(
        folder / ("exploratory.json" if density == "60" else "trial-book.json"),
        lock["lock"],
    )
    manifest = json.loads((folder / "assay/manifest.json").read_bytes())
    encoded = (
        json.dumps(manifest["manifest"], sort_keys=True, indent=2) + "\n"
    ).encode()
    check(sha256(encoded).hexdigest() == lock["assay"] == ref["receipt"], "report pin")
    check(
        ref["physical"] is ref["approved"] is False
        and ref["decision"] == "HOLD"
        and ref["density"] == int(density)
        and ref["uncertainty_per_score_fs"] * 2 == LIMIT,
        "wrong evidence",
    )

    def load(name):
        return read(
            folder / "assay" / (name + ".json.gz"),
            manifest["manifest"]["files"][PREFIX + name + ".json"],
        )

    modes = [
        s + ("60" if density == "60" else "") for s in ("carryjoint", "carryflipjoint")
    ]
    check(set(modes) == set(ref["layouts"]) == set(book["layouts"]), "group")
    clear = bracketed = stable = absent = all_taps = miss = hits = sky = steps = 0
    outcomes = {}
    names = {}
    clocks = tx = size = 0
    for mode in modes:
        item = book["layouts"][mode]
        doc = json.loads((ROOT / (mode + ".json")).read_bytes())
        eligible = not doc["fanout"]["violations"]
        check(
            eligible is (mode != "carryflipjoint")
            and eligible != ref["layouts"][mode]["electrical_exclusion"],
            "excluded layout",
        )
        bank = load(mode + "-banks")
        probes = load(mode + "-checks")
        check(
            bank["scheduled"] == probes["schedule"] == ref["input_lock"] == lock["lock"]
            and bank["routed"] == probes["gate"] == doc["net_sha256"],
            "gate source",
        )
        check(
            bank["alias_replies"] == bank["routed_replies"]
            and len(bank["routed_replies"]) == len(item["transactions"]),
            "functional mismatch",
        )
        for i, (op, response) in enumerate(
            zip(item["transactions"], bank["routed_replies"], strict=True)
        ):
            number, returned = response
            packet = bytes.fromhex(returned)
            check(
                number == op["index"] == i
                and len(packet) == 43
                and packet[-3] == op["token"],
                "response shifted",
            )
            size += len(packet)
            tx += 1
            clocks += 46 + len(bytes.fromhex(op["command_data"])) // 2
        names[mode] = doc["methods"]
        for c in ("ff", "tt", "ss"):
            key = mode + "-" + c
            src = read(folder / "timing" / (key + ".rpt.gz"), item["timing"][c])
            observation = load(key + "-support")
            high = {k: 0 for k in PROGRAMS}
            for sign in ("fall", "rise"):
                arithmetic = src["arithmetic"][sign]
                bypass = src["bypass"][sign]
                check(
                    len(arithmetic) == len(bypass) == 272
                    and arithmetic[256:] == bypass[256:],
                    "measurement taps",
                )
                periods = [row["period_fs"] for row in arithmetic[256:]]
                all_taps += int(all(x < y for x, y in pairwise(periods)))
                signal = observation["signs"][sign]
                steps += sum(
                    w["shared_ps"][0] > 0 for w in signal["timing"]["taps"][1:]
                )
                timings = [r["period_fs"] for r in arithmetic[:256]]
                for k in PROGRAMS:
                    worst = max(
                        t for i, t in enumerate(timings) if names[mode][i // 32] == k
                    )
                    bracketed += int(periods[0] + LIMIT < worst < periods[-1] - LIMIT)
                    high[k] = max(high[k], worst)
                for j, (row, encoded_hits) in enumerate(
                    zip(
                        signal["support"]["rows"],
                        probes["results"][c]["signs"][sign],
                        strict=True,
                    )
                ):
                    check(
                        j == arithmetic[j]["end"] == bypass[j]["end"] and j < 256,
                        "endpoint order",
                    )
                    expected = 1 << (63 - j % 32)
                    check(int(row["bypass"][1]) == 1 << 64, "bypass not universal")
                    stable += 1
                    absent += int(row["arithmetic"][1] == "0")
                    check(
                        int(row["arithmetic"][2]) == expected == int(row["paired"][2]),
                        "cofactor size",
                    )
                    p, d, s, q = (int(x, 16) for x in encoded_hits)
                    check(p == q and p > 0 and p & d == p and p & s == s, "coverage")
                    hits += p.bit_count()
                    miss += int(s == 0)
            rank = ref["layouts"][mode]["corners"][c]["rank"]
            check(
                rank["cost_fs"] == high
                and rank["can_win"]
                == sorted(
                    k for k, v in high.items() if v <= min(high.values()) + LIMIT
                ),
                "different ranking",
            )
            clear += int(high["neural"] - high["skip8"] > LIMIT)
            sky += int(all(high["skip8"] < high[k] for k in PROGRAMS if k != "skip8"))
            outcomes[mode, c] = high
    changes = robust = 0
    for c in ("ff", "tt", "ss"):
        for x, y in combinations(PROGRAMS, 2):
            a, b = [outcomes[m, c][x] - outcomes[m, c][y] for m in modes]
            old = ref["exchanges"][c][x + " vs " + y]
            check(
                (a, b) == (old["primary_fs"], old["exchange_fs"])
                and old["reversal"] is (a * b < 0)
                and old["resolved"] is (min(abs(a), abs(b)) > LIMIT),
                "exchange contrast",
            )
            check(
                old["regret_using_primary_choice_on_exchange_fs"]
                == (abs(b) if a * b < 0 else (0 if a else None)),
                "choice cost",
            )
            changes += int(a * b < 0)
            robust += int(a * b < 0 and min(abs(a), abs(b)) > LIMIT)
    summary = ref["summary"]
    bus = summary["bus"]
    check(
        (changes, robust, sky, clear)
        == (
            summary["exchange_reversals"],
            summary["resolved_reversals"],
            summary["skip8_unique_wins"],
            summary["neural_gap_gt_50ps"],
        ),
        "choice report",
    )
    check(
        (clocks, tx, size, hits, miss)
        == tuple(
            bus[k]
            for k in (
                "mixed",
                "transactions",
                "bytes_per_build",
                "expected_hits",
                "no_strict",
            )
        ),
        "bus report",
    )
    check(
        (bracketed, stable, absent, all_taps, steps)
        == tuple(
            summary["paths"][k]
            for k in (
                "within_range",
                "universal_bypass",
                "unsupported_arithmetic",
                "taps_strict",
                "shared_ps_up",
            )
        ),
        "path report",
    )
    check(book["cost"]["pure"] == bus["best_pure"] and stable == 3072, "scope")
    print(
        density,
        changes,
        robust,
        "reversals and resolved subset",
        hits,
        "hits",
        miss,
        "strict gaps",
        clocks,
        "modeled clocks",
    )


if __name__ == "__main__":
    for which in ("64", "60"):
        inspect(which)
