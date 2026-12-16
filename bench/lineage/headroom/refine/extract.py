"""Save adjacent printed voltage samples for the two slow-corner commands.

This is a sensitivity analysis. It does not replace the full qualification tests
in assess.py. Retain source tokens, including the time column in seconds.
"""

import argparse
from decimal import Decimal as D
from itertools import pairwise

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from ...aperture.records import unpack_traces
from . import assess, records
from . import protocol as p

PATH = p.HERE / "crossings.json"
HALF = D("0.54")
PS = D("1e12")


def take_edges(series):
    """Return directed brackets. Fail closed at exact thresholds and plateaus."""
    hits = []
    for left, right in pairwise(series):
        a, b = D(left[1]), D(right[1])
        require(
            a.is_finite() and b.is_finite() and HALF not in (a, b),
            "ambiguous voltage at threshold",
        )
        if (a < HALF) != (b < HALF):
            hits.append((int(a < b), [left, right]))
    return hits


def project(raw, data, step):
    columns = data["record"]["columns"]
    targets = [f"lane_{i}.sampled[7]" for i in assess.LANES]
    require(
        targets == data["model"]["targets"] and len(columns) == len(set(columns)),
        "ambiguous probe",
    )
    indices = [
        columns.index(w + "/" + pin) + 1 for w in targets for pin in ("CLK", "D", "Q")
    ]
    channels = [[] for i in indices]
    prev = None
    for row, line in enumerate(raw.splitlines(), 1):
        # The digest of the complete trace and its length have already been checked.
        stamp = line.split(None, 1)[0]
        t = D(stamp) * PS
        require(
            t.is_finite()
            and ((t == 0) if prev is None else 0 < t - prev <= step + D(".001")),
            "invalid step",
        )
        prev = t
        if t >= 64990:
            fields = line.split()
            require(len(fields) == 1 + len(columns), "missing column")
            for col, idx in zip(channels, indices, strict=True):
                col.append([stamp, fields[idx]])
    require(
        row == data["record"]["rows"]
        and abs(prev - data["model"]["stop_ps"]) < D(".001"),
        "missing final observation",
    )
    return channels


def condense(raw, data, code, key):
    channels = project(raw, data, p.ALL[key][0])
    new = int(code == "executed")
    output = []
    for j, lane in enumerate(assess.LANES):
        clk, d, q = channels[3 * j : 3 * j + 3]
        clocks, arrivals, readout = map(take_edges, (clk, d, q))
        require(
            [k for k, edges in clocks] == [1, 0, 1, 0]
            and [k for k, edges in arrivals] == [new],
            "unexpected clock or data transition",
        )
        last = D(q[-1][1])
        bit = int(last > HALF)
        bound = D("0.864") if bit else D("0.216")
        tail = [v for t, v in q if D(t) * PS >= data["model"]["stop_ps"] - 1000]
        near = (min if bit else max)(tail, key=D)
        require(
            len(tail) >= 125
            and (D(near) >= bound if bit else D(near) <= bound)
            and [k for k, edges in readout] == ([new] if bit == new else []),
            "unexpected output transition or rail",
        )
        output.append(
            {
                "lane": lane,
                "bit": bit,
                "clock": clocks[2][1],
                "data": arrivals[0][1],
                "output": readout[0][1] if readout else None,
                "least_favorable_tail_v": near,
            }
        )
    return {
        "raw_sha256": data["uncompressed_sha256"],
        "rows": data["record"]["rows"],
        "lanes": output,
    }


def source(key):
    if key in p.HISTORICAL:
        return records.old, p.prior.STAGE, records.old.DEST / "ss" / p.HISTORICAL[key]
    require(key in p.NEW, "unknown condition")
    return records, p.STAGE, records.DEST / key


def collect(fetch):
    # Authenticate all summaries and strict waveform diagnostics, including the
    # two known settings, before opening individual sample archives.
    checked = assess.assess()
    results = {}
    for key in p.ALL:
        module, stage, root = source(key)
        data, receipt = archives.read(
            stage, module.FILES, root=root, prefix=module.PREFIX
        )
        files = archives.raw(receipt, stage, fetch)
        rows = {}
        for c in p.PERIODS:
            summary = data[c + ".json"]
            require(
                checked["outcomes"][c]["observations"][key]["qualified"],
                "missing trace",
            )
            _, raw = unpack_traces(files, summary, c, module.PREFIX)
            rows[c] = condense(raw, summary, c, key)
            print(key, c, [r["bit"] for r in rows[c]["lanes"]], flush=True)
            del raw
        del files
        results[key] = rows
    return {"input": digest(formatted(checked)), "physical": False, "traces": results}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    value = formatted(collect(args.fetch))
    if args.write:
        with PATH.open("xb") as f:
            f.write(value)
    require(value == PATH.read_bytes(), "different samples")
    print(digest(value), "HOLD")
