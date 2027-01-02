"""Decide whether a workload summary already settles a circuit choice."""

import argparse
import hashlib
import json
from fractions import Fraction
from importlib.resources import files
from pathlib import Path

from .decision import require, unique
from .menu import evaluate


def serialize(value):
    return json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"


def receipt(data):
    return hashlib.sha256(serialize(data).encode()).hexdigest()


def samples():
    return json.loads(
        (files(__package__) / "examples.json").read_bytes(), object_pairs_hook=unique
    )


def rtl(result):
    """Count known context labels, never physical transitions or arrival times."""
    require(result["status"] == "count", "A counter is not prescribed")
    events = result["counter"]["events"]
    n = len(events[0])
    bits = result["trials"].bit_length()
    compare = " ||\n             ".join(f"(tag == {n}'b{key})" for key in events)
    return f"""// Trial labels must be known upstream. This is not an arrival-time sensor.
// Synchronous reset. Overflow is sticky. Count width covers all {result["trials"]} labels.
module sv_event_count (
    input wire clk, reset, valid,
    input wire [{n - 1}:0] tag,
    output reg [{bits - 1}:0] count,
    output reg overflow
);
  wire hit = {compare};
  always @(posedge clk) begin
    if (reset) begin
      count <= {bits}'d0;
      overflow <= 1'b0;
    end else if (valid && hit) begin
      if (&count) overflow <= 1'b1;
      else count <= count + 1'b1;
    end
  end
endmodule
"""


def verdict(doc, reading=None):
    advice = evaluate(serialize(doc))
    if reading is None:
        return advice
    require("reading" not in doc and advice["status"] == "count", "No pending counter")
    events = advice["counter"]["events"]
    return evaluate(
        serialize(
            doc
            | {
                "reading": {
                    "count": reading,
                    "events": events,
                    "error": doc["counter_error"],
                }
            }
        )
    )


def text(advice, unit):
    def pretty(v):
        return format(float(Fraction(v)), ".7g")

    gr = advice["best_guarantee"]
    possibilities = advice["possibilities"]
    noun = "table" if possibilities == 1 else "tables"
    lines = [
        f"{possibilities} possible {noun} for {advice['trials']} trials.",
        f"Best worst-case loss now {pretty(gr['now'])}{unit} per trial.",
        f"Allowed loss {pretty(advice['regret_budget'])}{unit} per trial.",
    ]
    status = advice["status"]
    if status == "decisive":
        lines.append(
            "Within budget in every case — " + ", ".join(advice["eligible"]) + "."
        )
    elif status == "count":
        m = advice["counter"]
        lines += [
            f"Count once for any label in {{{', '.join(m['events'])}}}.",
            f"Report with --reading N. Allowed count error ±{m['count_error']}.",
            f"At most {m['worst_increments']} increments across {m['needed_gain']} selected labels.",
            f"Worst loss with this counter {pretty(m['guarantee'])}{unit} per trial.",
        ]
    elif status == "counter_too_noisy":
        lines.append(
            f"Reduce count error to {advice['counter']['max_count_error']} or less."
        )
    else:
        lines.append(
            "Even the exact workload cannot settle this budget. Refine the cost model."
        )
    lines.extend(
        [
            f"Best guarantee across all counters {pretty(gr['one_counter'])}{unit}.",
            f"Best guarantee with exact counts {pretty(gr['exact_table'])}{unit}.",
        ]
    )
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    pick = p.add_mutually_exclusive_group()
    pick.add_argument("--input", type=Path, help="sv-menu-v1 JSON request")
    pick.add_argument(
        "--example", default="carry/720", help="simulation case, default carry/720"
    )
    pick.add_argument("--list", action="store_true")
    p.add_argument("--error", type=int, help="maximum integer error in the new count")
    p.add_argument("--budget", help="allowable mean regret, exact decimal or fraction")
    p.add_argument("--reading", type=int, help="count for the recommended event list")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--json", action="store_true", help="exact bounds and witnessing tables"
    )
    mode.add_argument(
        "--request", action="store_true", help="print the numerical input"
    )
    mode.add_argument(
        "--rtl", action="store_true", help="emit a synchronous counter for known tags"
    )
    mode.add_argument(
        "--verify", type=Path, help="recompute and compare a saved JSON result"
    )
    args = p.parse_args()
    try:
        if args.list:
            for name in samples():
                print(name)
            return
        if args.input:
            doc = json.loads(args.input.read_text(), object_pairs_hook=unique)
        else:
            bank = samples()
            require(args.example in bank, "Unknown case. See --list.")
            doc = bank[args.example]
        require(type(doc) is dict, "Expected a decision request")
        if args.error is not None:
            doc["counter_error"] = args.error
        if args.budget is not None:
            doc["regret_budget"] = args.budget
        choice = verdict(doc, args.reading)
        report = {
            "input_sha256": receipt(doc),
            "reading": args.reading,
            "origin": "supplied" if args.input else "circuit_simulation",
            "decision": choice,
        }
        if args.verify:
            saved = json.loads(args.verify.read_text(), object_pairs_hook=unique)
            require(
                serialize(saved) == serialize(report), "Different decision or input"
            )
            print("Exact decision reproduced", receipt(report))
        elif args.request:
            require(args.reading is None, "Use --json for the observed decision")
            print(serialize(doc), end="")
        elif args.rtl:
            require("reading" not in doc and args.reading is None, "Already observed")
            print(rtl(choice), end="")
        elif args.json:
            print(serialize(report), end="")
        else:
            if args.input:
                print("Conditional on the supplied cost scenarios.")
            else:
                print("Simulation only. No device measurements.")
            print(text(choice, "" if args.input else " fJ"))
    except (ValueError, OverflowError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
