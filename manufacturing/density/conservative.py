"""Sensitivity of the exact rectangular bound to the alternate PDK parameters."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import digest, formatted, require

from .audit import audit
from .compute import BUILD, HERE, NAMES, apply, calculate, compile_grid
from .fixtures import alternative

PINS = {
    "sg13cmos5l_tech.json": "b4d28ed1978d5929c03ef78c74ae4e20fb380ef77ad38d7ab71d028212b6474a",
    "sg13cmos5l_tech_default.json": "3ff702c5bde8d01d027f30cdc6f5c08c0eff6b3e8fd7e709a6f40dcc73b1ca83",
    "sg13cmos5l_tech_mod.json": "58f1c6506792ed8f6f9a4646cc5cd04ece9e7d93d427293ae9214fe92e3d63d0",
}
TEST = {"MFil_a1": 2.0, "MFil_a2": 5.0, "MFil_b": 0.60, "MFil_c": 0.42}
FIELDS = ("origins", "envelope_nm2", "rows_nm2", "columns_nm2", "upper_nm2", "decision")


def sources(folder):
    for file, pin in PINS.items():
        raw = (folder / file).read_bytes()
        require(digest(raw) == pin, "changed technology")
        obj = json.loads(raw)
        for name in ("techParams", "drc_rules"):
            if name in obj:
                require(
                    all(obj[name][k] == v for k, v in TEST.items()),
                    "different rule value",
                )
    print("All technology files and parameters match.")


def trials(exe):
    fixtures = [
        (400, 400, []),
        (400, 1119, []),
        (1120, 401, []),
        (400, 1121, []),
        (2980, 400, []),
        (400, 4200, []),
        (485, 400, [(484, 0, 485, 400)]),
        (484, 400, [(483, 0, 484, 400)]),
        (461, 461, [(460, 460, 461, 461)]),
        (460, 460, [(459, 459, 460, 460)]),
        (1301, 401, [(650, 0, 665, 200)]),
        (401, 1900, [(1, 608, 5, 620), (100, 1310, 399, 1390)]),
    ]
    for w, h, r in fixtures:
        want = alternative(w, h, r, minimum=400, gap=120)
        got = apply(exe, 5 * w, 5 * h, [[x * 5 for x in b] for b in r])
        require(
            tuple(got[k] for k in FIELDS[:4]) == want,
            "strict small-window disagreement",
        )
    print(len(fixtures), "conservative windows agree.")


def verify(key, standard, row):
    expected = dict(standard)
    expected["plan"] = digest((HERE / "conservative.md").read_bytes())
    expected["parameters_um"] = TEST
    expected["parameter_files"] = PINS
    require(
        row.keys() == expected.keys()
        and all(row[k] == v for k, v in expected.items() if k not in FIELDS),
        "different GDS",
    )
    area = row["width_nm"] * row["height_nm"]
    require(
        all(type(row[k]) is int and 0 <= row[k] <= standard[k] for k in FIELDS[:-1])
        and 0 < max(row["rows_nm2"], row["columns_nm2"]) <= row["envelope_nm2"]
        and row["upper_nm2"]
        == row["drawn_nm2"] + min(row["rows_nm2"], row["columns_nm2"])
        and row["decision"]
        == ("insufficient" if 100 * row["upper_nm2"] < 35 * area else "inconclusive"),
        "inconsistent stricter screen",
    )
    coarse = json.loads((HERE / "diagnostics" / (key + ".json")).read_bytes())[
        "layers"
    ]["M2"]
    require(
        max(coarse["unthinned_nm2"]["strict"]) <= row["upper_nm2"],
        "counterexample to bound",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--params", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--fixtures", action="store_true")
    o = p.parse_args()
    if o.params:
        sources(o.params)
    standard = audit()
    BUILD.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as temp:
        exe = compile_grid(Path(temp), strict=True)
        trials(exe)
        if o.fixtures:
            return
        data = {}
        for key in NAMES:
            row = calculate(key, exe, Path(temp), o.fetch)
            row.update(
                plan=digest((HERE / "conservative.md").read_bytes()),
                parameters_um=TEST,
                parameter_files=PINS,
            )
            verify(key, standard[key], row)
            print(
                "PARAM",
                key,
                json.dumps(row, sort_keys=True, separators=(",", ":")),
                flush=True,
            )
            data[key] = row
        encoded = formatted(data)
        print("PARAM-DIGEST", digest(encoded))
        (BUILD / "conservative.json").write_bytes(encoded)
        if o.check:
            require(
                (HERE / "conservative.json").read_bytes() == encoded,
                "conservative output changed",
            )


if __name__ == "__main__":
    main()
