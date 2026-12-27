"""Repeat four held geometries in two balanced sequences on a single runner."""

import argparse
from decimal import Decimal, Inexact, localcontext
from pathlib import Path

from characterization.shuttle27 import contrast, process, technology
from manufacturing import dsp_pex
from manufacturing.extraction import probe, repeat
from manufacturing.panels import extract
from manufacturing.panels.full_setback import verify_control
from manufacturing.records import digest, formatted, require

from . import arrays, carrier, export, overlay, verify

PLAN = "032f2f7c50256e6a5a93327378404586792be27a1efd0f3ce63c25f96ec95237"
REGISTER = "ab252270128cc80a9618acc9051ad8cc1f50945b"
SEQUENCES = {"bare": "ABBA", "filled": "BAAB"}


def references():
    require(digest((arrays.HERE / "repeat.md").read_bytes()) == PLAN, "repeat protocol")
    old = verify_control.load()[0]
    new, g, _ = verify.read()
    verify.validate(new, g)
    require(old["streams"]["bare"] == new["streams"]["bare"], "mismatched control")
    return {
        "bare": {"A": old["networks"]["bare"], "B": new["networks"]["expanded"]},
        "filled": {"A": old["networks"]["filler"], "B": new["networks"]["filler"]},
    }


def header():
    refs = references()
    return {
        "schema": "sv-enclosure-repeat-1",
        "registered": REGISTER,
        "plan": PLAN,
        "control": verify_control.PIN,
        "edit": verify.PIN["manifest_sha256"],
        "technology": technology.PIN,
        "pdk": technology.REVISIONS[1],
        "magic": probe.MAGIC,
        "procedure": digest((probe.HERE / "probe.tcl").read_bytes()),
        "gds": {
            k: {design: v["gds"] for design, v in item.items()}
            for k, item in refs.items()
        },
        "order": SEQUENCES,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def pair_streams(doc, layers, revised, expected):
    export.verify_streams(doc, revised)
    facts, original = overlay.append(revised["bare"], layers)
    require(facts["layers"] == doc["geometry"]["fill"]["layers"], "changed fill")
    groups = {
        "bare": {"A": revised["bare"], "B": revised["expanded"]},
        "filled": {"A": original["filler"], "B": revised["filler"]},
    }
    require(
        {
            k: {design: digest(blob) for design, blob in stream.items()}
            for k, stream in groups.items()
        }
        == expected,
        "unregistered sequence",
    )
    return groups


def terms(observations):
    require(len(observations) == 4, "four extractions required")
    with localcontext() as ctx:
        ctx.prec = 80
        ctx.traps[Inexact] = True
        totals = [
            format(
                sum((extract.femto(t) * n for t, n in hist.items()), Decimal(0)), "f"
            )
            for _, hist in observations
        ]
    edits = {}
    for i, j in contrast.PAIRS:
        left, right = observations[i][0], observations[j][0]
        edits[str(i) + str(j)] = [
            sum((left - right).values()),
            sum((right - left).values()),
        ]
    return {"printed_fF": totals, "terms": edits}


def measure(kind, streams, rc, folder):
    order = SEQUENCES[kind]
    readings = []
    caps = []
    rows = []
    work = folder.parent / "spice"
    work.mkdir(exist_ok=True)
    for i, key in enumerate(order):
        label = f"via-{kind}-{i}"
        print("EXTRACT", label, key, flush=True)
        _, row, values = dsp_pex.extract(label, streams[key], rc, work)
        readings.append(row)
        caps.append(values)
        rows.append(repeat.read(dsp_pex.TARGET / label, row))
        content = (work / (label + ".json")).read_bytes()
        copy = folder / ("spice-" + row["text_sha256"] + ".json")
        if copy.exists():
            require(copy.read_bytes() == content, "inconsistent SPICE encoding")
        else:
            with copy.open("xb") as dst:
                dst.write(content)
    changes = [contrast.patch(rows[0], other) for other in rows[1:]]
    for delta, other in zip(changes, rows[1:], strict=True):
        require(contrast.restore(rows[0], delta) == other, "intermediate delta")
    for name, values in (("base", sorted(rows[0].elements())), ("edits", changes)):
        with (folder / (kind + "-" + name + ".json")).open("xb") as dst:
            dst.write(formatted(dsp_pex.pack(values)))
    result = contrast.contrast(order, readings, rows)
    print("EXT", kind, result["distance"], flush=True)
    return {"intermediate": {"readings": readings, **result}, "export": terms(caps)}


def perform():
    info = header()
    _, _, _, rc = process.tools(
        Path("build/ihp"), Path("build/pdk27"), Path("build/tool")
    )
    doc, _, layers, revised = overlay.recover(True)
    groups = pair_streams(doc, layers, revised, info["gds"])
    folder = contrast.OUT
    folder.mkdir(parents=True, exist_ok=False)
    blocks = {k: measure(k, groups[k], rc, folder) for k in SEQUENCES}
    data = formatted({**info, "blocks": blocks})
    with (folder / "study.json").open("xb") as f:
        f.write(data)
    print("REPEAT", digest(data), "HOLD", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("panel", choices=[carrier.PADS])
    cli.parse_args()
    perform()
