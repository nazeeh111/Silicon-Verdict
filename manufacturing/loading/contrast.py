"""Fast exact replay for the five locked one-tile certificates using the standard library."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

if __package__:
    from . import rational
else:
    import rational

STORE = Path(__file__).resolve().parent / "single"
PINS = {
    "four": "21b4b666a08cee13bf369b25a6e4fdee33d9492635e046963c89f94ab4f44fd7",
    "exchange4": "6304a18c05895d6d749de5c1e0d011d1f7fa9f8b09d77207502b9118f439cfda",
    "fine-four": "fff7a91bad1c1f037340282836d5ede7e320f8767c44767b721b3f07eb6fdd15",
    "fine-exchange4": "137cfb812e7c8b648e6b85a0678b6016b8fc93e5996fb82cec3a89f190f07eb9",
    "edge-four": "2bff92dcbf3eb82da32e2c197c6527c5d92a1c16f1a657825be707625a27b375",
}
NAMES = {
    "four": ("four", "fine-four", "edge-four"),
    "exchange4": ("exchange4", "fine-exchange4"),
}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def read(name):
    base = STORE / name
    receipt = (base / "process-path-loads.json").read_bytes()
    check(sha256(receipt).hexdigest() == PINS[name], "receipt")
    m = json.loads(receipt)["manifest"]
    raw = gzip.decompress((base / "network.json.gz").read_bytes())
    files = {
        s: (base / s).read_bytes() for s in ("summary.json", "exact.csv", "signals.csv")
    }
    check(
        m["files"]
        == {
            "audit/fourway/reports/" + k: sha256(v).hexdigest()
            for k, v in {**files, "network.json": raw}.items()
        },
        "decompressed certificate",
    )
    data = json.loads(raw)
    info = json.loads(files["summary.json"])
    check(
        data["layout"] == info["layout"] == name
        and data["approved"]
        is data["physical"]
        is info["physical"]
        is info["approved"]
        is False
        and data["networks"]["filler"]["gds"] == info["gds"],
        "target",
    )
    values = {
        k: rational.reduce_network(data["networks"][k]["model"])
        for k in ("bare", "filler")
    }
    table = {}
    records = csv.DictReader(io.StringIO(files["signals.csv"].decode()))
    labels = sorted(values["bare"])
    for net, row, entry in zip(
        labels,
        records,
        csv.DictReader(io.StringIO(files["exact.csv"].decode())),
        strict=True,
    ):
        check(
            net == row["signal"] == entry["signal"]
            and row["spice_node"] == data["extracted"]["nets"][net],
            "net",
        )
        delta = values["filler"][net] - values["bare"][net]
        check(
            delta == Fraction(entry["change"])
            and rational.sign(delta) == entry["sign"],
            "sign",
        )
        for case in ("bare", "filler"):
            x = values[case][net]
            check(
                x == Fraction(entry[case])
                and int(row[case + "_lo"]) <= x <= int(row[case + "_hi"]),
                "interval",
            )
        check(
            int(row["filler_change_lo"]) <= delta <= int(row["filler_change_hi"]),
            "change",
        )
        table[net] = delta
    members = {}
    for group, meta in info["groups"].items():
        kind, element = group.split("_")
        subset = {
            n
            for link in data["paths"]
            if link["trial"] == kind and link["status"] == "resolved"
            for n in link[element]
        }
        check(
            meta["count"] == len(subset)
            and meta["exact"] == Counter(rational.sign(table[s]) for s in subset)
            and Fraction(meta["maximum"]) == max(abs(table[s]) for s in subset),
            "group census",
        )
        members[group] = subset
    check(
        len(table) == info["signals"] and set().union(*members.values()) == set(table),
        "incomplete table",
    )
    return values["bare"], table, members


def compare(a, b):
    bare, x, groups = a
    before, y, others = b
    check(bare == before and set(x) == set(y) and groups == others, "changed baseline")
    out = {}
    for k, s in groups.items():
        changes = [y[i] - x[i] for i in s]
        out[k] = {
            "strict_sign_flips": sum(x[i] * y[i] < 0 for i in s),
            "tie_changes": sum((x[i] == 0) != (y[i] == 0) for i in s),
            "difference": dict(Counter(map(rational.sign, changes))),
            "maximum_abs": str(max(map(abs, changes))),
        }
    return out


def audit():
    results = {}
    for modes in NAMES.values():
        cases = {m: read(m) for m in modes}
        for i, x in enumerate(modes):
            for y in modes[i + 1 :]:
                compare_key = f"{x} to {y}"
                result = compare(cases[x], cases[y])
                results[compare_key] = result
                record = result["common_data"]
                print(
                    compare_key,
                    record["strict_sign_flips"],
                    record["tie_changes"],
                    round(float(Fraction(record["maximum_abs"])) / 10**9, 6),
                    "fF",
                )
    return {
        "comparisons": results,
        "units": "1e-24 F",
        "evidence": "printed_passive_capacitors",
        "physical": False,
        "approved": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    data = (json.dumps(audit(), sort_keys=True, indent=2) + "\n").encode()
    file = STORE / "contrasts.json"
    if a.record:
        with file.open("xb") as f:
            f.write(data)
    check(file.read_bytes() == data, "changed passive contrast")
