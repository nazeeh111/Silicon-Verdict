"""Replay complete E records privately and supplement the original readback result."""

import argparse
from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path

from bench.model import digest, require
from .. import analysis, collect, protocol
from .bounds import compare
from .check import PLAN, HERE

VALID = ("bracketed", "left_censored", "right_censored")


def observation(case, row, exchanged):
    """Extract the bit pair in method order from the two simultaneous returned words."""
    packet = bytes.fromhex(row["raw"])
    pre, post = packet[:27], packet[54:81]
    require(
        len(packet) == 108 and pre[::-1] == packet[27:54]
        and post[::-1] == packet[81:] and pre[21] == post[21] == 15,
        "wrong scans or addition setting",
    )
    q = int.from_bytes(pre[:4], "little")
    a = int.from_bytes(pre[16:20], "little")
    c = pre[20] - 164
    require(
        pre[:4] == pre[4:8] and [a, q, c] == [case[k] for k in ("a", "q", "carry")]
        and c in (0, 1), "wrong addition operands",
    )
    pair = {}
    for i, lane in enumerate(case["lanes"]):
        method = ("default", "neural")[i ^ int(exchanged)]
        require(lane["lane"] == i and lane["method"] == method, "wrong method placement")
        observed = int.from_bytes(post[4 * i:4 * i + 4], "little")
        error = observed ^ ((a + q + 1 - c) & 0xFFFFFFFF)
        require(error == row["word_xor"][i], "altered lane outcome")
        # A hidden target must stay absent, including after a word-level error.
        bits = lane["target_bits"]
        hit = bool(error & (1 << bits[0])) if bits else None
        require(hit is row["target_failed"][i], "selected bit disagreement")
        pair[method] = hit
    # Fraction(float) retains every bit of the outward-rounded enclosure.
    left, right = (Fraction(v) * 1000 for v in row["clock_ps"])
    return left, right, pair["default"], pair["neural"]


def assess(pretest, stamp, folder, receipt, documents=None):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan changed")
    plan, rows = collect.replay(pretest, stamp, folder, receipt, documents)
    require(plan["schema"] == protocol.SELECTOR, "E matched selector plan required")
    primary = analysis.summarize(plan, rows)
    config = plan["config"]
    original, exchanged = protocol.SELECTOR_MODES
    require(config["layout"] in (original, exchanged), "unknown chip design")
    by_case = defaultdict(list)
    for row in rows:
        evt, key, arm, _, _ = row["event"]
        if evt == "sample" and arm == "addition":
            by_case[str(key)].append(row)
    cases = plan["predictions"]["cases"]
    require(set(by_case) == set(cases), "incomplete addition panel")
    results = {}
    for key, item in cases.items():
        selected = primary["cases"][key]["endpoints"]["selected"]
        status = {m: z["status"] for m, z in selected["methods"].items()}
        samples = by_case[key]
        values = [observation(item, row, config["layout"] == exchanged) for row in samples]
        allowed = (
            item["eligibility"] == "visible"
            and all(s in VALID for s in status.values())
            and all(None not in pair for pair in values)
        )
        results[key] = {
            "arm": item["arm"],
            "eligibility": item["eligibility"],
            "predicted_order": item["ordinal"],
            "original_status": status,
            "original_decision": selected["decision"],
            "original_order": selected["observed_order"],
            "original_delta_ps": selected["first_minus_second_ps"],
            "sample_count": len(values),
            "discordant_indices": [
                row["index"] for row, (lo, hi, d, n) in zip(samples, values, strict=True)
                if d is not None and n is not None and d != n
            ],
            "perturbation_fs": compare(values, item["ordinal"]) if allowed else None,
        }
    return {
        "schema": "sv-common-pulse-supplement-1",
        "decision": "HOLD",
        "device_verified": False,
        "physical_claim": False,
        "approved": False,
        "eligible_for_training": False,
        "source": config["source"],
        "layout": config["layout"],
        "events": len(rows),
        "plan_sha256": stamp,
        "record_sha256": receipt,
        "study_plan_sha256": PLAN,
        "cases": results,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pretest", type=Path)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--plan-sha256", required=True)
    ap.add_argument("--receipt", required=True)
    ap.add_argument("--documents", type=Path)
    args = ap.parse_args()
    report = assess(args.pretest, args.plan_sha256, args.folder, args.receipt, args.documents)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
