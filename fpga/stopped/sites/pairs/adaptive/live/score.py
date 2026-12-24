"""Read actual wire records only after the simulator process has exited."""

import re
from collections import Counter
from pathlib import Path

from ....check import need
from ... import wire_check
from ..controller import Library
from . import check, engine, run


def log_check(text, a, b, n):
    lines = text.decode("ascii").splitlines()
    need(len(lines) == 7 and text.endswith(b"\n"), "short or contaminated log")
    need(
        lines[:5]
        == [
            f"START {a} {b}",
            "CAUGHT 17 reset edges",
            f"PASS {4 * n} bursts, {8 * n} frames, idle fault and reset",
            "- pins_tb.sv:122: Verilog $finish",
            "- S i m u l a t i o n   R e p o r t: Verilator 5.053 devel",
        ],
        "process or reset record",
    )
    need(
        re.fullmatch(
            r"- Verilator: \$finish at [0-9.a-z]+; walltime [0-9.]+ s; speed [0-9.]+ [a-z]+/s",
            lines[5],
        )
        and re.fullmatch(
            r"- Verilator: cpu [0-9.]+ s on 1 threads; allocated [0-9.]+ MB", lines[6]
        ),
        "unknown process trailer",
    )


def path(lib, mode, lines, data, log):
    """Validate an entire path and the membership returned for its known image."""
    case = lines[0]
    a, b, loss = map(int, (case["first"], case["second"], case["erasure"]))
    name = case["policy"]
    need(len(lines) * 296 == len(data), "length differs from forecast")
    log_check(log, a, b, len(lines))
    s = lib.session(name)
    counts = Counter(paths=1, losses=int(bool(loss)))
    for j, r in enumerate(lines):
        x = int(r["input"])
        need(x == s.query() and int(r["probe"]) == j + 1, "incorrect next probe")
        row = {
            "tag": j,
            "a": x % 256,
            "q": x // 256,
            "arm": name,
            "run": r["path"],
            "left": a,
            "right": b,
            "bytes": r["ten_bytes"],
        }
        result = wire_check.inspect(mode, row, data[296 * j : 296 * (j + 1)])
        if not result["ten_match"]:
            raise ValueError(
                f"projection mismatch at path {r['path']} probe {j + 1}: {result['predicted']} vs {result['observed']}"
            )
        visible = bytes.fromhex(result["observed"])[6:14]
        s.consume(x, None if j + 1 == loss else visible)
        counts["ten_match"] += 1
        counts[result["status"]] += 1
        for key in ("unanimous_wrong", "agreement_rule_miss", "reject_preflight"):
            counts[key] += int(result[key])
    need(s.query() is None and s.lost == bool(loss), "unexpected continuation")
    admitted = s.finish(mode)
    need((a, b) in admitted, "wrong membership")
    counts["class_match"] += 1
    counts["unique_label"] += int(len(admitted) == 1)
    counts["paths_with_rejection"] += int(counts["reject_preflight"] > 0)
    counts["paths_with_control_rejection"] += int(counts["control_reject"] > 0)
    return counts


def verify(record, pins, log, ends, lib=None):
    mode, part = record["mode"], record["part"]
    keys = record["tools"]
    need(
        set(keys) == {"verilator", "compiled_test", "compiler_log"}
        and all(re.fullmatch("[0-9a-f]{64}", val) for val in keys.values()),
        "tool digests",
    )
    need(
        record == run.proof(mode, part, keys, pins, log, ends, engine.sources(mode)),
        "acquisition identity",
    )
    totals = Counter()
    by_group = {}
    start = pos = 0
    library = lib or Library()
    expected = check.sequences(mode, part)
    for (number, lines), entry in zip(expected, ends.splitlines(), strict=True):
        r = lines[0]
        size = len(lines) * 296
        fields = entry.decode("ascii").split(",")
        need(
            len(fields) == 8
            and fields[:5]
            == [r[key] for key in ("case", "first", "second", "policy", "erasure")]
            and fields[7] == "0"
            and int(fields[5]) == start + size
            and number == int(r["path"]),
            "process boundary",
        )
        finish = int(fields[6])
        need(pos < finish <= len(log), "log boundary")
        result = path(library, mode, lines, pins[start : start + size], log[pos:finish])
        key = r["policy"] + (".loss" if int(r["erasure"]) else ".clean")
        by_group.setdefault(key, Counter()).update(result)
        totals.update(result)
        start += size
        pos = finish
    need(
        pos == len(log)
        and start == len(pins)
        and len(ends.splitlines()) == totals["class_match"] == record["paths"],
        "partial panel",
    )
    return {
        "image": mode,
        "part": part,
        "groups": by_group,
        "counts": totals,
        "physical": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    args = ap.parse_args()
    print(verify(*run.read(args.root)))
