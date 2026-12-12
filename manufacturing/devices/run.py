"""Run the unmodified IHP KLayout deck on the submitted-format layout and controls."""

import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from manufacturing.records import REV, TOP, digest, formatted, require

from .schematic import BASE, FAULTS, sv1
from .sources import MODELS, prepare

DECK = "0d91cb6e4c4aba974ffb07175614c183faab1cb8c6b7fab483e38d3cfcb5df5c"
TOOL = "0.30.14"
DEFAULT = Path("build/ihp")


def setup(pdk):
    head = subprocess.check_output(
        ["git", "-C", pdk, "rev-parse", "HEAD"], text=True
    ).strip()
    require(head == REV, "unrecognized deck revision")
    subprocess.run(
        [
            "git",
            "-C",
            pdk,
            "diff",
            "--exit-code",
            "HEAD",
            "--",
            "ihp-sg13cmos5l/libs.tech/klayout/tech/lvs",
            "ihp-sg13g2/libs.tech/klayout/tech/lvs",
        ],
        check=True,
    )
    root = pdk.resolve() / "ihp-sg13cmos5l"
    deck = root / "libs.tech/klayout/tech/lvs/sg13cmos5l.lvs"
    library = root / "libs.ref/sg13cmos5l_stdcell/spice/sg13cmos5l_stdcell.spice"
    require(digest(deck.read_bytes()) == DECK, "altered rule deck")
    version = subprocess.check_output(["klayout", "-b", "-v"], text=True)
    require(
        version.strip() == "KLayout " + TOOL, "wrong KLayout version " + version.strip()
    )
    return deck, library


def compare_db(path):
    from klayout import db

    require(db.__version__ == TOOL, "incompatible database reader")
    lvs = db.LayoutVsSchematic()
    lvs.read(str(path))
    x = lvs.xref()
    counts = {k: Counter() for k in ("circuit", "net", "pin", "subcircuit", "device")}
    circuits = {}
    for pair in x.each_circuit_pair():
        c = pair.first() or pair.second()
        name = c.name
        status = str(pair.status())
        counts["circuit"][status] += 1
        require(name not in circuits, "duplicate circuit")
        counts_here = {}
        for what in ("net", "pin", "subcircuit", "device"):
            by_status = Counter(
                str(p.status()) for p in getattr(x, "each_" + what + "_pair")(c)
            )
            counts[what].update(by_status)
            counts_here[what] = dict(by_status)
        circuits[name] = {"status": status, "pairs": counts_here}
    for name, item in circuits.items():
        if item["status"] != "Match":
            print("check", name, item, flush=True)
    print("cross-reference", json.dumps(counts, sort_keys=True), flush=True)
    return {"pairs": {k: dict(v) for k, v in counts.items()}, "circuits": circuits}


def command(deck, directory, mode, variant):
    out = directory / mode / variant
    flags = {
        "run_mode": mode,
        "topcell": TOP,
        "input": directory / "layout.gds",
        "schematic": directory / (variant + ".cir"),
        "target_netlist": out / "extracted.cir",
        "report": out / "layout.lvsdb",
        "log": out / "rule.log",
    }
    return ["klayout", "-b", "-r", str(deck)] + [
        arg for k, v in flags.items() for arg in ("-rd", f"{k}={v}")
    ]


def compare(deck, directory, mode, variant):
    folder = directory / mode / variant
    folder.mkdir(exist_ok=True, parents=True)
    require(
        not (folder / "layout.lvsdb").exists(), "use a fresh directory per comparison"
    )
    print("Checking", mode, variant, flush=True)
    result = subprocess.run(
        command(deck, directory, mode, variant),
        cwd=folder,
        check=False,
        timeout=600,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (folder / "stdout.log").write_text(result.stdout)
    log = (folder / "rule.log").read_text() if (folder / "rule.log").exists() else ""
    relevant = [
        s
        for s in result.stdout.splitlines()
        if re.search(
            r"ERROR|Warning:|WARNING|Netlist|Devices to compare|mismatch|match\.|missing|unconnected",
            s,
            re.IGNORECASE,
        )
    ]
    print("CLI status", result.returncode, "relevant lines", len(relevant), flush=True)
    print(
        "\n".join(
            s[:220]
            for s in (relevant[:7] + relevant[-12:] if len(relevant) > 19 else relevant)
        )
    )
    if result.returncode or not log:
        print(result.stdout[-1600:], flush=True)
    require(result.returncode == 0 and log, "tool error")
    match = "Congratulations! Netlists match." in log
    mismatch = "ERROR : Netlists don't match" in log
    require(match != mismatch, "no explicit comparison")
    require(
        "flag_missing_ports enabled: missing/mislabeled top-level ports are treated as errors."
        in log
        and "Selected IGNORE_TOP_PORTS_MISMATCH option: true" not in log
        and "Selected DISABLE_TAP_EXTRACTION option: false" in log
        and "Selected IMPLICIT_NETS option: (none)" in log
        and "Selected NET_ONLY option: false" in log,
        "unexpected options",
    )
    (numbers,) = re.findall(r"Devices to compare: layout=(\d+) schematic=(\d+)", log)
    require(min(map(int, numbers)) > 0, "empty comparison")
    extracted = (folder / "extracted.cir").read_bytes()
    require(len(extracted) > 1000, "empty extraction")
    db = compare_db(folder / "layout.lvsdb")
    return {
        "match": match,
        "layout_devices_before_simplification": int(numbers[0]),
        "schematic_devices_per_definition": int(numbers[1]),
        "database": db,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk", type=Path, default=DEFAULT)
    p.add_argument("--mode", choices=("deep", "flat"), default="deep")
    p.add_argument("--design", choices=("all", *MODELS), default="sv1")
    p.add_argument(
        "--fetch", action="store_true", help="obtain routed files by immutable commit"
    )
    opts = p.parse_args()
    deck, lib = setup(opts.pdk)
    failed = []
    for label in MODELS if opts.design == "all" else (opts.design,):
        try:
            print("Design", label, flush=True)
            inventory = (
                sv1(lib)
                if label == opts.design == "sv1"
                else prepare(label, lib, opts.fetch)
            )
            one(label, inventory, deck, opts.mode)
        except (ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            failed.append(label)
            print("FAILED", label, exc, flush=True)
    require(not failed, "unverified designs " + repr(failed))


def one(label, inventory, deck, mode):
    directory = (BASE / label).resolve()
    print(
        "Schematic",
        inventory["devices_with_multiplicity"],
        digest(formatted(inventory)),
    )
    out = {
        "deck": DECK,
        "tool": TOOL,
        "pdk": REV,
        "mode": mode,
        "authorized": False,
        "physical": False,
        "inventory_sha256": digest(formatted(inventory)),
        "results": {},
    }
    for v in FAULTS:
        r = compare(deck, directory, mode, v)
        out["results"][v] = r
        if v == "reference" and not r["match"]:
            print(
                "Stock comparison failed. No negative control can establish sensitivity."
            )
            break
    dest = directory / (mode + ".json")
    dest.write_bytes(formatted(out))
    print("Receipt", dest.name, digest(dest.read_bytes()), flush=True)
    require(
        list(out["results"]) == list(FAULTS)
        and all(r["match"] == (v == "reference") for v, r in out["results"].items()),
        "comparison did not discriminate both controls",
    )
    print(
        "PASS transistor comparison and two rejected schematic mutations. No authorization."
    )


if __name__ == "__main__":
    main()
