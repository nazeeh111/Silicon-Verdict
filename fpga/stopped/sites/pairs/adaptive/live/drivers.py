"""Reread serial captures with the firmware driver and a direct symbol filter.

A strict preflight uses every response. A diagnostic erasure is introduced
after collection. The two decisions answer different questions. Keep probes
after the first hardware stop visible only as simulation evidence.
"""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from ....check import formatted, need, sha
from ... import wire_report
from ..controller import MODES, Library
from . import check, packet, run, score

CAPTURES = run.HERE / "returns"
RELEASE = "c3afbe221f89fff1fe93c7f0f615d1f606a34732"
EXPERIMENT = 51616411193
JOBS = {
    "four": [159541107459, 159541106785, 159541107312],
    "exchange4": [159541107297, 159541107227, 159541107495],
}


BLOBS = {
    "four-0.xz": "4e0119d69a4a7cde8ab949f2c0c52499da68721d9d014ac2bfcba67444761b60",
    "four-1.xz": "764f2c476aa49fa896d756944e0a13a251eae4f91793a196b62ebfb1ba550c7e",
    "four-2.xz": "89e4a22a3e189229d60776fc717bb3117edffd02459d89044654e2f009961172",
    "exchange4-0.xz": "3b58d16ba44917e81e168a0fdf64183b22214a2c49a1e59cd6cf87988a24bfbc",
    "exchange4-1.xz": "e5caf505decd08e33e34b58f721c10e48cdd6e002b2e98ce3e7ea902c9191df2",
    "exchange4-2.xz": "934709da35cc6ed1de4262677249ee4d6a1daf15c32e4bae0d83e5288dd2909c",
}


class Direct:
    """Use all observed labels, including ties. Only the excluded row
    42 lies outside the sample for each image. This reader never consults the adaptive tree.
    """

    def __init__(self, mode):
        self.mode = mode
        self.columns = {k: c[:8] for k, _, _, c in check.samples(mode)}
        buckets = defaultdict(set)
        for k, cols in self.columns.items():
            buckets[cols].add(k)
        self.classes = {
            k: frozenset(group) for group in buckets.values() for k in group
        }
        self.initial = frozenset(self.columns)
        self.symbols = lru_cache(maxsize=1024)(self._symbols)

    def _symbols(self, x):
        result = defaultdict(set)
        for k, cols in self.columns.items():
            result[bytes(c[x] for c in cols)].add(k)
        return result

    def path(self, lines, data):
        case = int(lines[0]["case"])
        n = len(lines)
        erasure = int(lines[0]["erasure"])
        need(0 <= erasure <= n <= 6 and len(data) == 296 * n, "diagnostic length")
        remaining = self.initial
        flags = []
        addresses = []
        first = 0
        rejections = 0
        control = 0
        agreement = 0
        unanimous = 0
        before = (0, 0, 0)
        known = None
        for j, row in enumerate(lines):
            x = int(row["input"])
            need(x not in addresses and row["probe"] == str(j + 1), "order")
            # driver_step calls driver.exchange and the stricter classify
            # branch. After a recorded control rejection its reconstructed
            # counter state is meaningful only for replaying the rest.
            entry = {
                "tag": j,
                "a": x & 255,
                "q": x >> 8,
                "left": row["first"],
                "right": row["second"],
                "bytes": row["ten_bytes"],
                "arm": row["policy"],
                "run": row["path"],
            }
            before, report = wire_report.driver_step(
                self.mode, entry, data[296 * j : 296 * (j + 1)], before
            )
            need(report["ten_match"], "unexpected arithmetic or auxiliary field")
            if report["reject_preflight"]:
                if not first:
                    first = j + 1
                rejections += 1
            if report["status"] == "control_reject":
                control += 1
            agreement += report["agreement_rule_miss"]
            unanimous += report["unanimous_wrong"]
            flags.append(report["status"])
            addresses.append(x)
            if erasure != j + 1:
                answer = bytes.fromhex(report["observed"])[6:14]
                remaining &= self.symbols(x).get(answer, set())
                need(case in remaining, "diagnostic contradiction")
                if known is None and remaining == self.classes[case]:
                    known = j + 1
        need(remaining == self.classes[case] and known, "incomplete class")
        return {
            "path": int(lines[0]["path"]),
            "image": self.mode,
            "case": case,
            "policy": lines[0]["policy"],
            "first": int(lines[0]["first"]),
            "second": int(lines[0]["second"]),
            "erasure": erasure,
            "probes": n,
            "inputs": " ".join(map(str, addresses)),
            "class_size": len(remaining),
            "healthy_class": int(0 in remaining),
            "known_image_decision": known,
            "strict_reject": first,
            "first_reason": flags[first - 1] if first else "clean",
            "strict_reject_count": rejections,
            "control_reject_count": control,
            "unanimous_wrong": unanimous,
            "agreement_rule_miss": agreement,
            "wire_sha256": sha(data),
        }


def group(tag):
    return tag["policy"] + (".loss" if tag["erasure"] else ".clean")


def summarize(paths):
    result = Counter()
    for p in paths:
        k = p["strict_reject"]
        n = p["probes"]
        result.update(
            paths=1,
            losses=int(p["erasure"] > 0),
            transactions=n,
            unique_label_paths=int(p["class_size"] == 1),
            probes_after_known_image_decision=n - p["known_image_decision"],
            healthy_class=p["healthy_class"],
            rejected_paths=bool(k),
            controls_rejected_paths=bool(p["control_reject_count"]),
            first_control=p["first_reason"] == "control_reject",
            first_arithmetic=p["first_reason"] == "arithmetic_mismatch",
            accepted_nonzero=(not k and p["case"] != 0),
            accepted_wrong_class=(not k and not p["healthy_class"]),
            probes_through_first_rejection=k or n,
            probes_after_first_rejection=n - k if k else 0,
            rejected_probes=p["strict_reject_count"],
            control_rejected_probes=p["control_reject_count"],
            unanimous_wrong=p["unanimous_wrong"],
            agreement_rule_miss=p["agreement_rule_miss"],
        )
    need(
        result["first_control"] + result["first_arithmetic"] == result["rejected_paths"]
        and result["transactions"]
        == result["probes_after_first_rejection"]
        + result["probes_through_first_rejection"],
        "stop accounting",
    )
    return dict(result)


def panel(reader, part, blob, lib):
    record, pins, logs, ends = packet.decode(blob)
    mode = reader.mode
    need(record["mode"] == mode and record["part"] == part, "swapped panel")
    need(sha(blob) == BLOBS[f"{mode}-{part}.xz"], "different historical job")
    result = score.verify(record, pins, logs, ends, lib=lib)
    paths = []
    offset = 0
    for _, lines in check.sequences(mode, part):
        stop = offset + len(lines) * 296
        paths.append(reader.path(lines, pins[offset:stop]))
        offset = stop
    counts = summarize(paths)
    c = result["counts"]
    need(
        len(pins) == offset
        and counts["paths"] == c["paths"] == c["class_match"]
        and counts["unique_label_paths"] == c["unique_label"]
        and counts["transactions"] == c["ten_match"]
        and counts["losses"] == c["losses"]
        and counts["control_rejected_probes"] == c["control_reject"]
        and counts["rejected_probes"] == c["reject_preflight"]
        and counts["controls_rejected_paths"] == c["paths_with_control_rejection"]
        and counts["rejected_paths"] == c["paths_with_rejection"]
        and counts["unanimous_wrong"] == c["unanimous_wrong"]
        and counts["agreement_rule_miss"] == c["agreement_rule_miss"],
        "driver and independent classification differ",
    )
    return paths, {
        "job": JOBS[mode][part],
        "xz": sha(blob),
        "record": record,
        "readback": result,
    }


def examine(folder=CAPTURES):
    check.verify()
    lib = Library()
    data = {}
    rows = []
    for mode in MODES:
        reader = Direct(mode)
        for part in range(3):
            name = f"{mode}-{part}.xz"
            blob = (folder / name).read_bytes()
            paths, report = panel(reader, part, blob, lib)
            data[name] = report
            rows.extend(paths)
            print(name, len(paths), "diagnoses verified", flush=True)
    rows.sort(key=lambda p: p["path"])
    need([p["path"] for p in rows] == list(range(1, 10319)), "incomplete coverage")
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    export = out.getvalue().encode("ascii")
    totals = summarize(rows)
    need(totals["losses"] == 6870 and totals["transactions"] == 30168, "totals")
    return {
        "release": RELEASE,
        "run": EXPERIMENT,
        "freeze": run.PIN,
        "protocol": run.PLAN,
        "shards": data,
        "summary": totals,
        "groups": {
            k: summarize(p for p in rows if group(p) == k)
            for k in sorted(set(map(group, rows)))
        },
        "paths_sha256": sha(export),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }, export


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--store", type=Path, default=CAPTURES)
    ap.add_argument("--export", type=Path)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    result, table = examine(args.store)
    path = args.store / "drivers.json"
    if args.write:
        with path.open("xb") as file:
            file.write(formatted(result))
    need(path.read_bytes() == formatted(result), "changed record")
    if args.export:
        with args.export.open("xb") as file:
            file.write(table)
    print(json.dumps(result["summary"], sort_keys=True))
