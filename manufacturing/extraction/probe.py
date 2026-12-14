"""Fixed-input comparison of computed capacitor networks. This never operates a device."""

import argparse
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path
from struct import pack

from manufacturing.records import REV, digest, formatted, require

HERE = Path(__file__).resolve().parent
BUILD = HERE.parents[1] / "build/pex"
MAGIC = "2d29aa6a8c54efd5b146f0a47826a9c10341e43c"
TECH = "ihp-sg13cmos5l"
PINS = {
    ".tech": "c7d8b4b716f5602e20905a1250a2d7d924fc8aff0a10a9b910535a6eb46c6404",
    "-extract.tech": "58e141c6c85e6b92dcfacc1f530e1ffcd06cb749607d07fcfd411931a8f0edb3",
    "-cifin.tech": "f3c452eec8ad396a033e507cbd61ed2d67246255b1bee753b816b717e2fc8094",
}
LAYERS = (10, 30, 50, 126)


def word(tag, data=b""):
    require(len(data) % 2 == 0, "odd record")
    return pack(">HH", len(data) + 4, tag) + data


def h(tag, x):
    return word(tag, pack(">H", x))


def name(tag, s):
    return word(tag, s.encode() + b"\0" * (len(s) % 2))


def box(layer, datatype, x, y, u, v):
    return (
        word(0x0800)
        + h(0x0D02, layer)
        + h(0x0E02, datatype)
        + word(0x1003, pack(">10i", x, y, x, v, u, v, u, y, x, y))
        + word(0x1100)
    )


def label(layer, n, x, y):
    return (
        word(0x0C00)
        + h(0x0D02, layer)
        + h(0x1602, 25)
        + word(0x1003, pack(">ii", x, y))
        + name(0x1906, n)
        + word(0x1100)
    )


def fixture(layer, kind):
    require(
        layer in LAYERS and kind in ("bare", "filler", "drawing"), "invalid fixture"
    )
    dates = pack(">12h", *([2026, 12, 12, 0, 0, 0] * 2))
    units = bytes.fromhex("3e4189374bc6a7f03944b82fa09b5a54")
    records = [
        h(0x0002, 600),
        word(0x0102, dates),
        name(0x0206, "SV"),
        word(0x0305, units),
        word(0x0502, dates),
        name(0x0606, "fixture"),
    ]
    width, margin, island, step = (
        (2000, 3500, 6000, 10000) if layer == 126 else (400, 800, 3500, 5000)
    )
    for text, y in (("LOW", 0), ("HIGH", width + 2 * margin + island)):
        records.extend(
            [
                box(layer, 0, 0, y, 21 * step, y + width),
                label(layer, text, 500, y + width // 2),
            ]
        )
    if kind != "bare":
        for i in range(20):
            x = (i + 1) * step
            y = width + margin
            records.append(
                box(layer, 22 if kind == "filler" else 0, x, y, x + island, y + island)
            )
    return b"".join([*records, word(0x0700), word(0x0400)])


def setup(pdk):
    require(
        subprocess.check_output(
            ["git", "-C", pdk, "rev-parse", "HEAD"], text=True
        ).strip()
        == REV,
        "PDK",
    )
    subprocess.run(["git", "-C", pdk, "diff", "--exit-code", "HEAD"], check=True)
    folder = pdk / TECH / "libs.tech/magic"
    for suffix, pin in PINS.items():
        require(
            digest((folder / (TECH + suffix)).read_bytes()) == pin, "process mismatch"
        )
    return (folder / (TECH + ".magicrc")).resolve()


def signs(values):
    """Interpret only the sign. Metric suffixes leave it unchanged."""
    result = Counter()
    for token in values:
        match = re.fullmatch(
            r"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)(?:[aAfFpPnNuUmM])?",
            token,
        )
        if not match:
            result["unparsed"] += 1
            continue
        number = match[1]
        if not any(c in "123456789" for c in number.lower().split("e")[0]):
            result["zero"] += 1
        else:
            result["negative" if number.startswith("-") else "positive"] += 1
    return dict(result)


def probe(rc, raw, dest, top, inspect=False):
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "input.gds").write_bytes(raw)
    proc = subprocess.run(
        ["magic", "-dnull", "-noconsole", "-rcfile", str(rc), str(HERE / "probe.tcl")],
        cwd=dest,
        check=False,
        capture_output=True,
        text=True,
        timeout=1950,
        env={**os.environ, "SV_PARENT": top},
    )
    log = proc.stdout + "\n" + proc.stderr
    (dest / "run.log").write_text(log)
    if proc.returncode or ("COMPLETE " + top) not in log:
        print(log[-2400:])
    if inspect:
        print("Sample log", log[:2100], flush=True)
    require(
        proc.returncode == 0
        and "PROCESS " + TECH in log
        and "COMPLETE " + top in log
        and "Magic 8.3 revision 715 -" in log
        and 'Extraction style is now "ngspice()"' in log
        and "exttospice finished." in log,
        "incomplete extraction",
    )
    require((dest / "input.gds").read_bytes() == raw, "source mutation")
    ext = (dest / (top + ".ext")).read_text().splitlines()
    spice = (dest / "circuit.spice").read_text().splitlines()
    caps = sorted(" ".join(x.split()[1:]) for x in spice if re.match(r"^C[0-9]+\s", x))
    rows = sorted(
        x
        for x in ext
        if x.startswith(("node ", "cap ", "equiv ", "substrate ", "port ", "merge "))
    )
    if inspect:
        print("Sample EXT", ext[:15], "SPICE", spice[:14], flush=True)
    summary = {
        "gds": digest(raw),
        "capacitors": len(caps),
        "spice_cap_sha256": digest(formatted(caps)),
        "extraction_sha256": digest(formatted(rows)),
        "ext_counts": dict(Counter(x.split()[0] for x in rows)),
        "mos_count": sum(bool(re.match(r"^M\w*\s", x)) for x in spice),
        "detailed": caps if top == "fixture" else [],
        "sample": rows if top == "fixture" else [],
        "diagnostic_messages": sum(
            bool(re.search(r"error|warning", s, re.IGNORECASE))
            for s in log.splitlines()
        ),
    }

    if top != "fixture":
        values = sorted(x.split()[2] for x in caps)
        summary["signs"] = signs(values)
        terms = [x.split() for x in rows if x.startswith("node ") and "fill " in x]
        summary["node_types"] = dict(Counter(x[6] for x in terms))
        summary["fill_terms"] = dict(
            Counter("zero" if x[3] == "0" else "nonzero" for x in terms)
        )
        summary["values_sha256"] = digest(formatted(values))
        summary["sample_values"] = values[:2] + values[-2:]
        (dest / "capacitors.json").write_bytes(formatted(caps))
    return summary


def run(rc):
    results = {}
    for layer in LAYERS:
        for kind in ("bare", "filler", "drawing"):
            key = str(layer) + "-" + kind
            report = probe(
                rc, fixture(layer, kind), BUILD / key, "fixture", key == "10-bare"
            )
            results[key] = report
            print(
                key,
                report["ext_counts"],
                report["capacitors"],
                report["spice_cap_sha256"],
                report["diagnostic_messages"],
                flush=True,
            )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk", type=Path, default=Path("build/ihp"))
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    rc = setup(opts.pdk)
    results = run(rc)
    record = {
        "mode": "public_magic_pex_fixture",
        "physical": False,
        "authorization": False,
        "tool": MAGIC,
        "technology": PINS,
        "revision": REV,
        "plan": digest((HERE / "plan.md").read_bytes()),
        "result": results,
    }
    doc = formatted(record)
    output = BUILD / "probe.json"
    output.write_bytes(doc)
    print("RECORD", digest(doc), flush=True)
    for key, row in results.items():
        print(
            "RC",
            key,
            json.dumps(row, sort_keys=True, separators=(",", ":")),
            flush=True,
        )
    if opts.check:
        require(doc == (HERE / "probe.json").read_bytes(), "different extractor output")


if __name__ == "__main__":
    main()
