"""Compare namespaced and parent timing queries, including every report byte."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from asic.carryspan import timing
from manufacturing.records import TOP, digest, formatted, require

from .. import direction_audit as audit
from .. import directional as d
from ..pair import replay as pair
from . import gates


def setup(census, choice, *, name, mask):
    require(name in (*pair.TOPS, TOP), "top outside test")
    script = (
        timing.program(census, choice)
        if choice == "base"
        else d.script(census, choice, mask=mask)
    )
    original = "link_design " + TOP
    require(
        script.splitlines().count(original) == 1 and script.count(TOP) == 1,
        "link declaration",
    )
    return script.replace(original, "link_design " + name, 1)


def compare_reports(a, b, label):
    """Never collapse a difference in a printed time, cell, pin or transition."""
    require(a.keys() == b.keys(), label + " missing reports")
    changed = []
    for key in a:
        if a[key] != b[key]:
            changed.append(key)
            require(key.endswith(".json"), label + " changed " + key)

            # Retain all number tokens, including printed precision, while
            # allowing whitespace and ordering of object keys to differ.
            def tree(raw):
                return json.loads(
                    raw,
                    parse_float=lambda x: ("float", x),
                    parse_int=lambda x: ("int", x),
                )

            require(tree(a[key]) == tree(b[key]), label + " changed path report " + key)
    return sorted(changed)


def invoke(sta, package, corner, name, mask=None):
    def query(census, view):
        return setup(census, view, name=name, mask=mask)

    with tempfile.TemporaryDirectory() as tmp:
        results = timing.invocation(
            sta,
            package,
            Path(tmp) / "view",
            corner,
            "base" if mask is None else "arithmetic",
            query=query,
            count=142,
        )
    return results


def bound(slot, corner, sta):
    mode, top = pair.SLOTS[slot], pair.TOPS[slot]
    source = d.package(mode)
    staged = gates.timed_files(slot)
    doc = source[0]
    require(
        source[0] == staged[0] and doc["fanout"]["violations"] == 0,
        "input registration",
    )
    old = invoke(sta, source, corner, TOP)
    new = invoke(sta, staged, corner, top)
    base_diff = compare_reports(old, new, "unrestricted")
    census = doc["registers"]
    original = timing.check_base(old, census, 0, width=64)
    stats = timing.check_base(new, census, 0, width=64)
    require(stats == original, "base summary changed")
    tool, earlier = audit.load(mode, corner)
    require(tool == audit.TOOL, "unrecognized timing archive")
    diff, count, report_sums = {}, 0, {}
    for mask in d.MASKS:
        live = invoke(sta, staged, corner, top, mask)
        require(set(live) == d.expected(), "missing arithmetic reports")
        diff[str(mask)] = compare_reports(
            earlier[mask], live, mode + "/" + corner + "/" + str(mask)
        )
        control = {}
        split = {}
        for c, sign in enumerate(d.SIGNS):
            for lane in (0, 1):
                stem = f"lane_{lane}_{sign}"
                control.update(audit.parse(live[stem + ".json"], doc, c, lane, None))
                for end, label in enumerate(d.SIGNS):
                    split.update(
                        audit.parse(
                            live[stem + "_" + label + ".json"], doc, c, lane, end
                        )
                    )
        count += audit.verify(
            control, split, audit.original()[mode, corner] if mask == 0 else None
        )
        report_sums[str(mask)] = digest(
            formatted({key: digest(val) for key, val in live.items()})
        )
    require(count == 1024, "not all directed slots replayed")
    return {
        "mode": mode,
        "top": top,
        "corner": corner,
        "library": d.lib_hash(corner),
        "slots": count,
        "base": stats,
        "unrestricted_original": {k: digest(v) for k, v in old.items()},
        "unrestricted": {k: digest(v) for k, v in new.items()},
        "unrestricted_serialization_changes": base_diff,
        "arithmetic_serialization_changes": diff,
        "reports": report_sums,
    }


def run(sta):
    version = subprocess.check_output([sta, "-version"], text=True).strip()
    require(version == audit.TOOL["version"], "different OpenSTA version")
    stamp = digest(sta.read_bytes())
    d.libraries()
    rows = []
    for slot in (0, 1):
        for corner in d.CORNERS:
            row = bound(slot, corner, sta)
            rows.append(row)
            require(
                digest(sta.read_bytes()) == stamp
                and digest(timing.library(corner).read_bytes()) == d.lib_hash(corner),
                "changed timing inputs",
            )
            print(
                row["mode"],
                corner,
                "setup and hold slack in fs",
                row["base"]["setup_slack_fs"],
                row["base"]["hold_slack_fs"],
                row["slots"],
                "directed slots",
                flush=True,
            )
    changed = sum(
        len(v["unrestricted_serialization_changes"])
        + sum(map(len, v["arithmetic_serialization_changes"].values()))
        for v in rows
    )
    result = {
        "schema": "sv-e-top-replay-1",
        "tool": {"version": version, "sha256": stamp},
        "parent_tool": audit.TOOL,
        "parent_archive": audit.ARCHIVE,
        "identity": gates.IDENTITY,
        "decision": "HOLD",
        "fabrication_approval": False,
        "integrated": False,
        "measurements": 0,
        "rows": rows,
        "changed_report_serializations": changed,
    }
    print("6,144 directed slots. Changed report serializations", changed, "HOLD.")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta", required=True, type=Path)
    p.add_argument("--report", required=True, type=Path)
    args = p.parse_args()
    result = run(args.sta.resolve(strict=True))
    raw = formatted(result)
    with args.report.open("xb") as f:
        f.write(raw)
    print("Timing digest", digest(raw))
    for row in result["rows"]:
        summary = row["base"]
        print(
            "::notice title=Unplaced macro timing::",
            row["mode"],
            row["corner"],
            summary["setup_slack_fs"],
            summary["hold_slack_fs"],
            len(summary["open_clock_loads"]),
            row["slots"],
            "HOLD",
        )
    print(
        "::notice title=Timing audit::",
        result["tool"]["sha256"],
        digest(raw),
        result["changed_report_serializations"],
        "changed serializations",
    )


if __name__ == "__main__":
    main()
