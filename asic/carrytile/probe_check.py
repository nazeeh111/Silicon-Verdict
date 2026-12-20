"""Independently compare logic-level observations with every signed pin on the original paths."""

from collections import Counter

from firmware import carrytile as driver
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import audit, pin_archive, probe


def expected_directions(trial, bit, initial):
    """Compute both sum bits with ordinary integer arithmetic."""
    a, b = trial.operands()
    v = a + b
    before = ((v + trial.carry) >> bit) & 1
    after = ((v + 1 - trial.carry) >> bit) & 1
    return initial == before and before != after


def screen(before, after, masks):
    through, initial, side = masks
    require(
        through and (initial & through) == initial and not side & through,
        "invalid path mask",
    )
    matched = before & through == initial and (before ^ after) & through == through
    return matched, not bool((before ^ after) & side)


def validate(mode, record, reports):
    commands, wanted = driver.commands()
    idx = {t: i for i, t in enumerate(driver.trials())}
    names = record["names"]
    routes = record["paths"]
    require(
        record["physical"] is record["approved"] is False
        and record["decision"] == "HOLD"
        and record["mode"] == mode
        and record["schema"] == "sv-tile-direct-1"
        and record["plan"] == probe.PLAN
        and record["revision"] == probe.REVISION
        and record["net"] == audit.document(mode)["net_sha256"]
        and record["commands"] == digest(commands) == probe.PROGRAM
        and digest(probe.bench(names)) == record["bench"]
        and set(routes)
        == {
            c + "-" + s + "-" + v
            for c in CORNERS
            for s in ("rise", "fall")
            for v in ("arithmetic", "bypass")
        }
        and len(idx)
        == len(wanted)
        == len(record["pins"])
        == len(record["banks"])
        == 792,
        "unexpected drive or port inventory",
    )
    bits = len(names)
    exposure = Counter()
    differences = []
    numbers = []
    for i, (bus, value) in enumerate(zip(record["banks"], record["pins"], strict=True)):
        require(
            len(bus) == 38 and len(value) == (bits + 3) // 4, "truncated observation"
        )
        require(
            all(ch in "0123456789abcdef" for ch in bus + value), "unknown settled bit"
        )
        val = int(value, 16)
        require(val.bit_length() <= bits, "oversized port word")
        numbers.append(val)
        exposure["read_bytes"] += 19
        expected = wanted[i][1]
        if bus != expected:
            exposure["bank_errors"] += 1
            differences.append(["bank", i, expected, bus])
    for t, i in idx.items():
        if not t.inhibit:
            continue
        alternate = idx[t._replace(inhibit=False, carry=1 - t.carry)]
        drift = numbers[i] ^ numbers[alternate]
        exposure.update(
            controls=1, control_bits=bits, control_differences=drift.bit_count()
        )
        if drift:
            differences.append(["inhibited", i, alternate, format(drift, "x")])
    lookup = {}
    limit = 1 << bits
    coverage = 0
    for key, rows in routes.items():
        require(len(rows) == 64, "missing path")
        lookup[key] = []
        for row in rows:
            m = tuple(int(x, 16) for x in row)
            require(len(m) == 3 and all(0 <= x < limit for x in m), "mask range")
            coverage |= m[0] | m[2]
            lookup[key].append(m)
    require(coverage == limit - 1, "unused port")
    watched = []
    lane_failures = []
    for c in CORNERS:
        table = reports[mode + "-" + c + "-support.json"]
        require(
            record["traces"][c] == table["trace"]
            and table["net"] == record["net"]
            and table["mode"] == mode
            and table["corner"] == c,
            "report provenance",
        )
        for sign, data in table["signs"].items():
            initial = int(sign == "fall")
            prefix = c + "-" + sign + "-"
            paths = data["timing"]["rows"]
            facts = data["support"]["rows"]
            for family in range(3):
                for k in range(33):
                    request = driver.Trial(family, k, initial, False, False)
                    observed = []
                    for copy in (False, True):
                        t = request._replace(bypass=copy)
                        before = numbers[idx[t._replace(inhibit=True)]]
                        after = numbers[idx[t]]
                        observed.append(
                            [
                                screen(before, after, r)
                                for r in lookup[
                                    prefix + ("bypass" if copy else "arithmetic")
                                ]
                            ]
                        )
                    peaks = {}
                    for j, (a, b, p, s) in enumerate(
                        zip(*observed, paths, facts, strict=True)
                    ):
                        pred = expected_directions(request, j % 32, p["end"])
                        strict = int(s["paired"][1])
                        require(
                            strict in (0, 1 << (63 - j % 32))
                            and s["equal"] is True
                            and int(s["bypass"][1]) == 2**64,
                            "class missing exact pin support",
                        )
                        selected = pred and strict > 0
                        good = bool(a[0] and b[0])
                        steady = good and a[1] and b[1]
                        exposure.update(
                            paired_paths=1,
                            predicted=int(pred),
                            matched=int(good),
                            strict=int(selected),
                            strict_violations=int(selected and not steady),
                            arithmetic_errors=int(a[0] != pred),
                            bypass_errors=int(not b[0]),
                            bypass_side_errors=int(not b[1]),
                            endpoint_stable_outside_strict=int(steady and not selected),
                        )
                        if (
                            a[0] != pred
                            or not (b[0] and b[1])
                            or (selected and not steady)
                        ):
                            differences.append(
                                [
                                    "path",
                                    c,
                                    sign,
                                    family,
                                    k,
                                    j,
                                    int(pred),
                                    int(selected),
                                    list(a),
                                    list(b),
                                ]
                            )
                        if selected and steady:
                            v = p["method"]
                            time = p["arithmetic_fs"]
                            if v not in peaks or time > peaks[v][0]:
                                peaks[v] = [time, [j % 32]]
                            elif time == peaks[v][0]:
                                peaks[v][1].append(j % 32)
                    if (
                        mode in ("carrytile", "carryfliptile")
                        and c == "tt"
                        and initial
                        and k >= 31
                    ):
                        watched.append([family, k, peaks])
                        if len(peaks) != 2:
                            lane_failures.append([family, k])
    return {
        "mode": mode,
        "pins": bits,
        "record": digest(formatted(record)),
        "totals": dict(exposure),
        "differences": differences,
        "examples": watched,
        "missing": lane_failures,
    }


def check(pair, directory):
    """Re-evaluate a local run without any archive transfer or hardware access."""
    import json

    support = pin_archive.read(pair)
    for mode in audit.PAIRS[pair]:
        file = directory / (mode + "-ports.json")
        doc = json.loads(file.read_bytes())
        summary = validate(mode, doc, support)
        print(
            mode,
            summary["pins"],
            summary["totals"],
            "exceptions",
            len(summary["differences"]),
            flush=True,
        )
        print(summary["examples"][:2], flush=True)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pair", choices=tuple(audit.PAIRS))
    cli.add_argument("--directory", type=Path, default=Path("build/carryline-reports"))
    check(**vars(cli.parse_args()))
