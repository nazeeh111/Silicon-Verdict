"""Read paired OpenSTA reports without executing the source design or Tcl.

Input is a local manifest. One run pairs a setup view with a conservative
minimum-slack hold view. Use -format full -fields {input_pin} alongside stock
JSON to preserve the transition sequence. The annotated Silicon Verdict JSON
already records the directions. No network or equipment access is used.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import struct
import sys
from dataclasses import dataclass
from decimal import ROUND_FLOOR, InvalidOperation
from decimal import Decimal as D
from pathlib import Path

if __package__:
    from .records import FIELDS, fs, number, parse, ps, require
else:
    from records import FIELDS, fs, number, parse, ps, require

META = (
    "case",
    "run",
    "lane",
    "method",
    "bit",
    "held",
    "before",
    "after",
    "stimulus",
    "weight",
    "clock",
)
CHECKS = (
    "timing_clock",
    "period_ps",
    "uncertainty_ps",
    "setup_file",
    "setup_count",
    "startpoint",
    "endpoint",
    "launch",
    "hold_file",
    "hold_count",
)
HEADER = (*META, *CHECKS, "directions_file")
FS = D(10) ** 15
TRANS = {
    "^": "rise",
    "rise": "rise",
    "r": "rise",
    "v": "fall",
    "fall": "fall",
    "f": "fall",
}
LIMIT = 32 << 20


def unique(rows):
    result = {}
    for key, value in rows:
        require(key not in result, "repeated JSON key " + key)
        result[key] = value
    return result


def bad(token):
    raise ValueError("invalid numeric token " + token)


def seconds(value):
    require(
        type(value) in (int, D) and D(value).is_finite() and abs(value) < 1,
        "expected seconds",
    )
    return D(value)


def single(x):
    return struct.unpack(">f", struct.pack(">f", float(x)))[0]


def check_time(item, context, kind):
    """Check the original floating-point slack and the declared period separately."""
    clock, period, uncertainty = context
    require(
        item["type"] == "check"
        and item["path_type"] == kind
        and item["source_clock"] == item["target_clock"] == clock
        and item["source_clock_edge"] == item["target_clock_edge"] == "rise",
        "wrong clock, edge or path type",
    )
    require(
        not {"path_margin", "path_delay", "multi_cycle_path"}.intersection(item),
        "only ordinary single-cycle paths are supported",
    )
    path = item["source_path"]
    require(
        len(path) >= 2
        and path[0]["pin"] == item["startpoint"]
        and path[-1]["pin"] == item["endpoint"],
        "data path endpoints disagree",
    )
    for key, terminal in [("source_clock_path", 0), ("target_clock_path", -1)]:
        ck = item[key]
        require(
            ck
            and ck[-1]["instance"] == path[terminal]["instance"]
            and seconds(ck[0]["arrival"]) == 0,
            "mismatched clock path or nonzero input latency",
        )
    arrival = seconds(item["data_arrival_time"])
    required = seconds(item["required_time"])
    slack = seconds(item["slack"])
    require(arrival == seconds(path[-1]["arrival"]), "endpoint arrival disagreement")
    result = single(single(required) - single(arrival))
    if kind == "min":
        result = -result
    require(result == single(slack), "slack does not reproduce in binary32")
    capture = seconds(item["target_clock_path"][-1]["arrival"])
    margin = seconds(item["margin"])
    common = seconds(item["crpr"])
    offset = period - uncertainty if kind == "max" else uncertainty
    predicted = (
        capture + common + (-margin if kind == "max" else margin)
    ) * FS + offset
    # Printed numbers are independently rounded. This is an accounting check,
    # separate from the integer threshold. Four relative binary32 epsilons.
    scale = max(
        abs(predicted), abs(required * FS), abs(capture * FS), D(abs(offset)), D(1)
    )
    require(
        abs(predicted - required * FS) <= max(D("0.5"), scale / 2**21),
        "period, uncertainty or clock accounting mismatch",
    )
    if kind == "min":
        return int((slack * FS).to_integral_value(rounding=ROUND_FLOOR))
    duration = period - round(slack * FS)
    require(duration > 0, "nonpositive setup requirement")
    return duration


def paired_text(data):
    """Read nanosecond full paths with the increment and total before each direction."""
    require(0 < len(data) <= LIMIT, "invalid direction report size")
    traces = []
    for chunk in re.split(r"(?m)^Startpoint:\s*", data.decode("utf-8"))[1:]:
        captures = re.findall(
            r"(?m)^[ \t]*[-+.\deE]+[ \t]+([-+.\deE]+)[ \t]+(\^|v|r|f|rise|fall)[ \t]+(\S+)",
            chunk,
        )
        require(captures, "no printed directions. Include input pins and eight digits")
        traces.append(
            tuple((pin, TRANS[edge], D(value) * 10**6) for value, edge, pin in captures)
        )
    require(traces, "empty full report")
    return traces


def pin_order(path, printed):
    keys = [p["pin"] for p in path]
    require(all(isinstance(v, str) and v for v in keys), "invalid pin")
    sequence = None
    if any("sv_transition" in p for p in path):
        require(
            all(p.get("sv_transition") in TRANS for p in path),
            "incomplete transition annotations",
        )
        sequence = tuple(TRANS[p["sv_transition"]] for p in path)
    if printed is not None:
        matches = []
        for trace in printed:
            for i, (pin, _, _) in enumerate(trace):
                if pin != keys[0]:
                    continue
                run = trace[i : i + len(keys)]
                if [name for name, _, _ in run] == keys:
                    for data, (_, _, at) in zip(path, run, strict=True):
                        actual = seconds(data["arrival"]) * FS
                        require(
                            abs(actual - at) <= max(D("0.5"), abs(actual) / 2**21),
                            "printed arrival disagrees with JSON. Use nanoseconds and eight digits",
                        )
                    matches.append(tuple(s for _, s, _ in run))
        require(len(matches) == 1, "missing or ambiguous complete pin sequence")
        require(
            sequence in (None, matches[0]), "printed and annotated directions disagree"
        )
        sequence = matches[0]
    require(
        sequence is not None,
        "missing data transitions. Supply a full report in directions_file",
    )
    return sequence


@dataclass(frozen=True)
class Arc:
    start: str
    end: str
    launch: str
    capture: str
    time: int


def read_checks(raw, kind, context, count, full=None):
    require(kind in ("max", "min") and 0 < len(raw) <= LIMIT, "invalid check group")
    report = json.loads(
        raw, parse_float=D, object_pairs_hook=unique, parse_constant=bad
    )
    checks = report["checks"]
    require(
        type(checks) is list and len(checks) == count and count > 0, "wrong check count"
    )
    printed = paired_text(full) if full is not None else None
    require(printed is None or len(printed) == len(checks), "different report sizes")
    rows = []
    for item in checks:
        timing = check_time(item, context, kind)
        if kind == "max":
            signs = pin_order(item["source_path"], printed)
            launch, capture = signs[0], signs[-1]
        else:
            launch = capture = ""
        rows.append(Arc(item["startpoint"], item["endpoint"], launch, capture, timing))
    require(
        len({(a.start, a.end, a.launch, a.capture) for a in rows}) == len(rows),
        "multiple results for a selected endpoint and direction",
    )
    return rows


def select(row, arcs):
    if row["method"] == "control":
        require(
            not any(row[k] for k in ("startpoint", "endpoint", "launch")),
            "control must bound every supplied path",
        )
        return max(a.time for a in arcs)
    require(row["launch"] in ("rise", "fall"), "unknown launch direction")
    bit = number(row["bit"])
    require(0 <= bit < 4096, "invalid bit")
    before, after = number(row["before"]), number(row["after"])
    require(((before ^ after) >> bit) & 1, "no data transition for requested path")
    end = "rise" if (after >> bit) & 1 else "fall"
    key = (row["startpoint"], row["endpoint"], row["launch"], end)
    hits = [v for v in arcs if (v.start, v.end, v.launch, v.capture) == key]
    require(
        len(hits) == 1, "expected exactly one launch, endpoint and transition match"
    )
    return hits[0].time


def sha(data):
    return hashlib.sha256(data).hexdigest()


def convert(table, load):
    """Parse each source once and retain just the timing fields needed for matching."""
    reader = csv.DictReader(
        io.StringIO(table.decode("utf-8-sig"), newline=""), strict=True
    )
    require(
        reader.fieldnames is not None and sorted(reader.fieldnames) == sorted(HEADER),
        "expected manifest columns " + ",".join(HEADER),
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(FIELDS)
    inventory = {}
    cache = {}
    runs = {}
    n_rows = 0

    def read(name):
        require(
            re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,180}\.(?:json|rpt)", name),
            "use a report basename in the manifest folder",
        )
        data = load(name)
        code = sha(data)
        require(
            inventory.setdefault(name, code) == code, "report changed during import"
        )
        return data

    def group(name, kind, context, count, text):
        require(
            name.endswith(".json") and (not text or text.endswith(".rpt")),
            "expected JSON and optional RPT",
        )
        spec = (kind, context, count, text)
        if name not in cache:
            cache[name] = (
                spec,
                read_checks(
                    read(name), kind, context, count, read(text) if text else None
                ),
            )
        saved, hits = cache[name]
        require(saved == spec, "same report used with conflicting assumptions")
        return hits

    for r in reader:
        try:
            require(None not in r and None not in r.values(), "wrong number of columns")
            period = fs(r["period_ps"])
            uncertainty = fs(r["uncertainty_ps"])
            context = (r["timing_clock"], period, uncertainty)
            require(0 <= uncertainty < period and context[0], "clock constraints")
            run = r["run"]
            policy = (context, r["hold_file"], r["hold_count"])
            require(
                runs.setdefault(run, policy) == policy,
                "changed clock or hold scope inside run",
            )
            hold = None
            if r["hold_file"]:
                bound = min(
                    v.time
                    for v in group(
                        r["hold_file"], "min", context, number(r["hold_count"]), ""
                    )
                )
                hold = ps(bound)
            else:
                require(not r["hold_count"], "missing hold file")
            setup = group(
                r["setup_file"],
                "max",
                context,
                number(r["setup_count"]),
                r["directions_file"],
            )
            period = select(r, setup)
            writer.writerow(
                [
                    r[k]
                    if k not in {"setup_ps", "hold_ps"}
                    else (ps(period) if k == "setup_ps" else hold)
                    for k in FIELDS
                ]
            )
            n_rows += 1
        except (KeyError, IndexError, TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError(f"map row {reader.line_num} — {exc}") from exc
    body = output.getvalue().encode()
    cases = parse(body)
    record = {
        "schema": "silicon-verdict-opensta-import-1",
        "evidence": "conditional_setup_model",
        "decision": "HOLD",
        "measurements": 0,
        "physical": False,
        "approved": False,
        "input_sha256": sha(table),
        "reports": inventory,
        "csv_sha256": sha(body),
        "cases": len(cases),
        "rows": n_rows,
    }
    return body, record


def local(folder):
    root = folder.resolve()

    def read(name):
        path = root / name
        require(
            path.resolve() == path and path.is_file() and path.stat().st_size <= LIMIT,
            "expected a regular local report up to 32 MiB",
        )
        return path.read_bytes()

    return read


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("map", type=Path)
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument(
        "--out", type=Path, help="new directory for lanes.csv and sources.json"
    )
    dest.add_argument(
        "--verify", type=Path, help="repeat the import and check both files"
    )
    a = cli.parse_args()
    try:
        raw, record = convert(a.map.read_bytes(), local(a.map.parent))
        if not (a.out or a.verify):
            sys.stdout.buffer.write(raw)
            return
        files = {
            "lanes.csv": raw,
            "sources.json": (
                json.dumps(record, indent=2, sort_keys=True) + "\n"
            ).encode(),
        }
        if a.out:
            a.out.mkdir(mode=0o700)
            for name, data in files.items():
                with (a.out / name).open("xb") as stream:
                    stream.write(data)
        root = a.out or a.verify
        for name, data in files.items():
            require(
                not (root / name).is_symlink() and (root / name).read_bytes() == data,
                "changed " + name,
            )
        print(
            "Verified",
            record["cases"],
            "cases,",
            record["rows"],
            "rows,",
            len(record["reports"]),
            "reports",
        )
    except (OSError, ValueError, TypeError, KeyError, csv.Error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
