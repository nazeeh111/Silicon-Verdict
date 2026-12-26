"""Exercise the preferred branch assignment and stop on any unpredicted response."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import panel, simulation
from ..relocation import harness, scan
from . import assemble, menu, place

INPUTS = "cf7c7731fe4a5e005fc18b84df45200b30473426f033dcd1193d80725e32a17d"
CODES = (420, 484, 544, 608, 800, 864, 674, 738)


def expected_log(phase):
    lines = []
    for line in harness.nominal(phase):
        fields = line.split()
        if fields[0] in ("BANK", "SLOT"):
            j = int(fields[1])
            require(int(fields[2]) == place.OLD[j], "previous assignment")
            fields[2] = str(CODES[j])
            line = " ".join(fields)
        lines.append(line)
    return lines


def check_log(phase, fault, result):
    text = result["lines"]
    require(
        digest(("\n".join(text) + "\n").encode("ascii")) == result["sha256"],
        "process bytes",
    )
    if fault:
        harness.check_messages(phase, fault, result["exit"], text)
    else:
        require(
            result["exit"] == 0
            and text[:-1] == expected_log(phase)
            and "$finish" in text[-1],
            "selector, counts or completion",
        )


def exercise(root, model, phase, expected):
    extra = ["+retained"] if phase == "relocated" else []
    output = root / harness.RAW[phase]
    logs = {}
    for fault in [*range(1, len(harness.CONTROL[phase]) + 1), 0]:
        cmd = ["vvp", "-i", model + ".vvp", f"+fault={fault}", *extra]
        code, raw = simulation.run_process(root, phase + "-" + str(fault), cmd, 10800)
        lines = raw.decode("ascii").splitlines()
        item = {"exit": code, "lines": lines, "sha256": digest(raw)}
        print(phase, fault, code, lines[0] if lines else "missing output", flush=True)
        check_log(phase, fault, item)
        logs[str(fault)] = item
        if fault:
            require(not output.exists(), "partial file after failed control")
    received = output.read_bytes()
    require(received == expected, "different " + phase + " bytes")
    if phase == "relocated":
        print(scan.validate(received), flush=True)
    print(phase, len(received), digest(received), flush=True)
    return {"bytes": len(received), "sha256": digest(received), "logs": logs}


def run(root, model, *, fetch=False, native=False):
    body, templates, expected, preloads = assemble.build(root, fetch, native)
    require(
        digest(formatted(body)) == INPUTS and tuple(body["addresses"]) == CODES,
        "configuration changed",
    )
    version = simulation.build(root, model)
    payload = {
        **place.HOLD,
        "plan": menu.PLAN,
        "registered": menu.REGISTERED,
        "assembly": INPUTS,
        "model": model,
        "templates": templates,
        "simulator": version,
        "flags": simulation.DEFINES[model],
        "reference": exercise(root, model, "reference", expected),
        "relocated": exercise(root, model, "relocated", preloads),
    }
    require(
        all(digest((root / k).read_bytes()) == v for k, v in body["files"].items()),
        "changed inputs after simulation",
    )
    with (root / "run.json").open("xb") as fp:
        fp.write(formatted(payload))
    return payload


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", choices=panel.MODELS)
    ap.add_argument("root", type=Path)
    ap.add_argument("--native", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    opts = ap.parse_args()
    result = run(opts.root, opts.model, fetch=opts.fetch, native=opts.native)
    print(
        "TTBranches",
        json.dumps(result, sort_keys=True, separators=(",", ":")),
        flush=True,
    )
