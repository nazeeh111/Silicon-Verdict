"""Pinned public file subset and synthetic 27a coordinate fixture."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from characterization.shuttle27 import inputs
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
WORK = inputs.BASE / "carrier"
SRC = WORK / "source"
REPORTS = WORK / "reports"
PIN = "64978e37e87425245402ef18aaeb2edc67913cfcea6941d6029f5743e180c6a9"
W, H = 202080, 154980
MODES = ("four", "exchange4")
GDS = {
    "four": "faf3de8fe16ed28f2587d4452a1cf1a6097a99258a248528b77665371009c43b",
    "exchange4": "85b827d7c4929231a5b77c2eccda2a546ff569b5301ed94dce086d3c6d960473",
}
ACTIVE = tuple(k for k in range(24) if k not in (2, 5, 8, 10))
TECH = "ihp-sg13cmos5l"
PDK = SRC / "pdk" / TECH / "libs.tech/klayout/tech"
BOOST = SRC / "chip/fill/ihp_fill_m2_boost.lym"
SAMPLES = ((0, 4), (0, 5), (3, 4), (3, 5))


def snapshot():
    raw = (HERE / "inputs.json").read_bytes()
    require(digest(raw) == PIN, "carrier scripts changed")
    doc = json.loads(raw)
    book = inputs.snapshot()
    require(
        doc["repositories"]["pdk"] == book["repositories"]["pdk"]
        and doc["submodules"]
        == {
            name: book["repositories"][role][1]
            for name, role in (
                ("IHP-Open-PDK", "pdk"),
                ("tt", "tools"),
                ("tt-multiplexer", "mux"),
            )
        },
        "different PDK or grid",
    )
    for path in ("config.yaml", ".github/workflows/gds.yaml"):
        require(
            doc["files"]["chip/" + path] == book["files"]["shuttle/" + path],
            "older digital fixture disagrees",
        )
    return doc


def sources(fetch):
    doc = snapshot()
    for name, item in doc["files"].items():
        kind, rel = name.split("/", 1)
        dest = SRC / name
        require(
            dest.resolve().is_relative_to(SRC.resolve()) and not dest.is_symlink(),
            "source path",
        )
        if not dest.exists():
            require(fetch, "restore pinned carrier sources with --fetch")
            project, ref = doc["repositories"][kind]
            url = f"https://raw.githubusercontent.com/{project}/{ref}/{rel}"
            raw = subprocess.check_output(
                [
                    "curl",
                    "--proto",
                    "=https",
                    "-fsSL",
                    "--max-time",
                    "80",
                    "--retry",
                    "4",
                    "--max-filesize",
                    str(item["bytes"] + 1024),
                    url,
                ],
                timeout=450,
            )
            inputs.verify_bytes(raw, item)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(raw)
        inputs.verify_bytes(dest.read_bytes(), item)
    text = (PDK / "macros/sg13cmos5l_filler_Metal.lym").read_text()
    require(
        all(
            token in text
            for token in (
                "'distance_m2' => 1.5",
                "width_m2_s = 1.0",
                "height_m2_s = 1.0",
                "width_m2_m = width_m2_s + distance_m2_s + width_m2_s",
                "height_m2_m = height_m2_s + distance_m2_s + height_m2_s",
                "M2Fil_c.size(0.42",
                "M2Fil_b.size(0.42",
            )
        ),
        "unexpected standard mode",
    )
    require(
        all(
            x in BOOST.read_text()
            for x in (
                "width_m2_xs = 1.0",
                "height_m2_xs = 1.0",
                "distance_m2_xs = 0.42",
                'NoMetFiller = source.input("160/0")',
                "fill_area = EdgeSeal.holes",
            )
        ),
        "unexpected boost mode",
    )
    return doc


def site(mux, block):
    require(mux in ACTIVE and 0 <= block < 16, "masked or unknown controller position")
    right, upper = bool(mux & 2), bool(mux & 1)
    x = (7 - block // 2) * 217440 + 12480
    y = (6 + mux // 4 if upper else 5 - mux // 4) * 396900
    flip_y = upper == bool(block & 1)
    if flip_y:
        y += 238140
    if right:
        x = 3575040 - x - W
    return [447360 + x, 468720 + y, (("N", "FS"), ("FN", "S"))[right][flip_y]]


def positions():
    return {f"{m}/{b}": site(m, b) for m in ACTIVE for b in range(16)}


def fixture():
    return "modules:\n" + "".join(
        f"  - name: 'sv_site_{m}_{b}'\n    mux_id: {m}\n    blk_id: {b}\n    pg_vdd: true\n"
        for m in ACTIVE
        for b in range(16)
    )


def native(fetch):
    # Exercise every digital coordinate with anonymous one-tile stand-ins.
    # No statement about an available or purchasable location follows.
    doc = inputs.snapshot()
    for name, rec in doc["files"].items():
        if name.startswith(("mux/py/tt/", "mux/cfg/")):
            inputs.one(name, rec, doc["repositories"], fetch)
    require(
        not os.environ.get("TT_CONFIG") and not os.environ.get("TT_MODULES"),
        "configuration override",
    )
    folder = inputs.DATA / "mux" / "py"
    require(
        {str(p.relative_to(inputs.DATA)) for p in (folder / "tt").glob("*.py")}
        == {p for p in doc["files"] if p.startswith("mux/py/tt/")},
        "unexpected local grid generator",
    )
    sys.path.insert(0, str(folder))
    import tt

    require(
        Path(tt.__file__).resolve() == (folder / "tt/__init__.py").resolve(),
        "grid implementation",
    )
    with tempfile.TemporaryDirectory() as temp:
        config = Path(temp) / "sites.yaml"
        config.write_text(fixture())
        design = tt.TinyTapeout(config=inputs.CFG, modules=str(config))
        out = {}
        for macro in design.die.get_sub_macros():
            if not macro.mod_name.startswith("tt_um_sv_site_"):
                continue
            key = macro.mod_name[len("tt_um_sv_site_") :].replace("_", "/")
            require(
                key not in out and (macro.elem.width, macro.elem.height) == (W, H),
                "unexpected site geometry",
            )
            out[key] = [int(macro.pos.x), int(macro.pos.y), macro.orient]
    require(out == positions() and len(out) == 320, "native placement mismatch")
    return out


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--fetch", action="store_true")
    args.add_argument("--native", action="store_true")
    opts = args.parse_args()
    snapshot()
    p = positions()
    if opts.fetch or opts.native:
        sources(opts.fetch)
        native(opts.fetch)
    print("27a grid", len(p), digest(formatted(p)))
