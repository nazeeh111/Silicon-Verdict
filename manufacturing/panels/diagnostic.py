"""Check isolated diagnostic fill and the associated full KLayout reports."""

import argparse
import json
import struct
from pathlib import Path

from asic.accumulator import devices
from asic.accumulator.study import pack, unpack
from manufacturing.density import compute, place
from manufacturing.devices import drc, run
from manufacturing.devices.sources import GDS
from manufacturing.records import REV, digest, formatted, require

from . import bounds

PLAN = "43475ca1aaae67c602e0cf6661f3d2715e293a39fcc00dc2b5e432fb2a67f88e"
FILES = ("density.json", "comparisons.json", "rectangles.json")
PINS = {
    "carrybase": "fb6152e982802d06051c15dadc725b9bb7e9bfac9d2e3678079c90a593e39f10",
    "carryflipbase": "dfe03746479e89090ad8d9a37a4035ef9354b6fc05b06753117b46d3bd4e2c30",
    "carrytile": "5840332a2db84a9484cc0d5dec360595a11ccde4ee3dd5f440a41ff5930d99ca",
    "carryfliptile": "ae4ad773ccc22b1059dd4894887043400fe7e61ba52ac257d46edc979bdf7292",
    "carryrace": "d68923609b7266a9507f407ad5bfbaffd476594ea7bd92d9ad6443e56a9b3019",
    "carryfliprace": "310d1bd4bbc83c495e9b914e8e0ae96def82cfc39d72b300b2cdaf5429722eee",
    "carryjoint60": "224b973ef0009fb11e12dec100bd64dbb03583390c53298eed96cba96bbc46ee",
    "carryflipjoint60": "b7b8e72adc8811cea0191ac9c77bbd42aae1a26145cdf20dfa2d192be3ff0c34",
    "carryjoint": "e11fe65b54da80e85aee9987eb80de817f8df582d7632a8e60847b1e6494f92f",
    "carryflipjoint": "d71eb9d41fa36e7319c0c15f9a0102791db20d027cf1732962d04a27bc8607ea",
    "carrysquare": "821077cda6984885d70662d08df501e73489dfae91c2777a952b12a299085f29",
    "carryflipsquare": "35f2b21b99c2eba51040d8fd8bc1f5cbe0937e703b5e0d6dc6baca81eb4ed12f",
    "carryseven": "9dd30699c653a8fff1053067d55fb12ac9ba6058e140dd93411cc4a97b78bffe",
    "carryflipseven": "a570f01b2aca4300516f031abc808a3f03c4794c00198158ff72c86ae443bd31",
    "offset": "07546f25842e78ab297cb81d85a0429078229b0707291110b42007f60bcfefd8",
    "offsetwide": "9f6ba5dc7c5bc5da260ba3a990b223e22c5624de0766d6166e0354444ad17daf",
    "offsetswapwide": "79b01bae6305e3f07f8a8e0a934dcb9f5fc8790b652f8ee9e51ba65b778bf74f",
    "carryspan": "9b17ab7eef2a76a412b6fbe707e39eb549b5c222c79ae896440b3f5a86159481",
    "carryflipspan": "1688ea39d9db2932a8555f76941619d38fec89e03f5db5f6ca53a36b72c6bda3",
    "carryspace": "ff88be952bd5a0eec391e59c814416113150e62daa9a36b27bbe3164296783e2",
    "carryflipspace": "6289108aa424dd0c13bd52050eda6a597eb22de81703b0cc36e2d494cf53b965",
    "exchange4": "32c17c3d2cab3597616d985358a8887030fa66e4ee46597435a87799538bf729",
    "four": "50a0b3ba03d8e5859b837ce354df6a0fa05b9e6201a8f943e20183bb293a56fa",
    "swapped": "c5d94d30c5783f07c8a0b808afa7aefeb46402495a5295018afca1223abe5b29",
    "mixed": "557f65d36ded86ddd281969cf90c87faa787466fee53f6fa0d083f81ad849378",
    "mask": "2238c428259a3bd17d51810061f15cac7e67086eebce3f8fa2268c48d4670c94",
    "exchange": "57704e3ee2fd1714b6dd5cebe3f2b7792fd5a01d93a862c0cc4adbac59f5e23b",
    "base": "534fa38a4988ca327260ae762be423b61454362db4e4e6b4a31b67cc2d7e3fbe",
}


def recover(raw, data, info):
    insert = info["insert"]
    offset = insert["position"]
    payload = data[offset : offset + insert["length"]]
    require(
        0 < offset < len(raw)
        and len(payload) > 0
        and digest(payload) == insert["sha256"]
        and data[:offset] + data[offset + len(payload) :] == raw,
        "original bytes",
    )
    lookup = {v: k for k, v in place.LEVELS.items()}
    levels = {k: [] for k in place.LEVELS}
    for row in struct.iter_unpack(">10H10i2H", payload):
        require(row[4] in lookup, "unexpected layer")
        levels[lookup[row[4]]].append([row[i] for i in (10, 11, 14, 15)])
    require(place.insert(raw, levels) == (data, insert), "unexpected stream records")
    return levels


def protocol(mode):
    return bounds.drawing_plan(mode) if mode in bounds.DELAYED else PLAN


def independent(mode, doc):
    table = json.loads(bounds.drawing_file(mode).read_bytes())
    require(
        set(table) == ({mode} if mode in bounds.PER_LAYOUT else set(bounds.PREVIOUS)),
        "missing delayed-data layout",
    )
    line = table[mode]
    raw = doc["original"]
    w, h = bounds.size(mode)
    require(
        bounds.drawing_plan(mode) == doc["protocol"]
        and mode == doc["mode"] == line["design"]
        and doc["gds"] == line["gds"]
        and line["geometry"] == raw["geometry_sha256"]
        and line["raw"] == raw["rectangles"]
        and (w, h)
        == (raw["width_nm"], raw["height_nm"])
        == (line["width_nm"], line["height_nm"])
        and raw["metals_nm2"]["M2"] == line["drawn_nm2"]
        and doc["decision"] == "HOLD"
        and doc["physical"]
        is doc["approved"]
        is line["physical"]
        is line["approved"]
        is False,
        "different geometry or protocol",
    )
    require(set(doc["bounds"]) == {"manual", "strict"}, "missing envelope")
    for b in doc["bounds"].values():
        require(
            b["drawn_nm2"] == line["drawn_nm2"]
            and b["drawn_nm2"] + min(b["rows_nm2"], b["columns_nm2"]) == b["upper_nm2"]
            and 0 < b["drawn_nm2"] <= b["upper_nm2"] <= w * h
            and b["decision"]
            == (
                "insufficient" if 100 * b["upper_nm2"] < 35 * w * h else "inconclusive"
            ),
            "invalid conditional envelope",
        )


def identity(mode, doc):
    if mode in bounds.DELAYED:
        return independent(mode, doc)
    bound = json.loads(bounds.table(mode).read_bytes())[mode]
    model = doc["original"]
    width, height = bounds.size(mode)
    require(
        digest((bounds.BASE / "plan.md").read_bytes()) == PLAN
        and doc["protocol"] == PLAN
        and doc["mode"] == mode
        and doc["bounds"] == bound["bounds"]
        and doc["gds"] == bound["gds"]
        and model["geometry_sha256"] == bound["geometry"]
        and model["rectangles"] == bound["raw"]
        and model["metals_nm2"]["M2"] == bound["bounds"]["manual"]["drawn_nm2"]
        and (model["width_nm"], model["height_nm"]) == (width, height)
        and doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD",
        "different scope",
    )


def validate(mode, folder, fetch=False, raw=None, *, refined=False, paired=False):
    doc = json.loads((folder / "density.json").read_bytes())
    identity(mode, doc)
    if raw is None:
        raw = bounds.package(mode, fetch)[0][GDS]
    item = doc["copy"]
    groups = unpack(json.loads((folder / "rectangles.json").read_bytes()))
    data, stamp = place.insert(raw, groups)
    require(
        item["original"] == doc["gds"] == digest(raw)
        and item["design"] == "panel_" + mode
        and digest(data) == item["diagnostic"]
        and data != raw
        and stamp == item["insert"]
        and groups == recover(raw, data, item)
        and item["physical"]
        is item["approved"]
        is item["operational"]
        is item["postfill_pex"]
        is False
        and item["diagnostic_only"] is True,
        "different filler or original",
    )
    width, height = bounds.size(mode)
    total = width * height
    require(not (paired and refined), "select one geometry")
    if paired:
        from .pairing import check_geometry as check_pairs

        check_pairs(mode, doc, groups, raw)
    if refined:
        from .repair import check_geometry

        check_geometry(mode, doc, groups, raw)
    require(
        groups.keys() == item["layers"].keys() == place.LEVELS.keys(), "fill layer set"
    )
    for name, boxes in groups.items():
        stats = item["layers"][name]
        policy = stats["policy"]
        require(
            policy
            in (
                ("combined",)
                if (refined or paired) and name == "M2"
                else (("top",) if name == "TM1" else ("manual", "strict"))
            ),
            "unknown policy",
        )
        lo, hi, grid, _, _ = place.VIEWS[policy]
        require(
            stats["count"] == len(boxes) == len({tuple(r) for r in boxes})
            and stats["rectangles_sha256"] == digest(formatted(boxes))
            and all(
                0 <= x < u <= width
                and 0 <= y < v <= height
                and lo <= u - x <= hi
                and lo <= v - y <= hi
                and all(t % 5 == 0 for t in [x, y, u, v])
                for x, y, u, v in boxes
            ),
            "invalid rectangles",
        )
        metal = doc["original"]["metals_nm2"][name]
        occupied = metal + sum(map(place.square_area, boxes))
        require(
            occupied == stats["total_nm2"]
            and occupied * 100 <= total * (70 if name == "TM1" else 60),
            "coverage mismatch",
        )
        if name == "M2":
            bound_key = "manual" if policy == "combined" else policy
            require(occupied <= doc["bounds"][bound_key]["upper_nm2"], "area bound")
        print(
            mode,
            name,
            policy,
            "nm grid",
            grid,
            round(100 * metal / total, 5),
            round(100 * occupied / total, 5),
        )
    orig = bounds.locations(mode)[0] / mode
    old = json.loads((orig / "drc.json").read_bytes())
    rules = item["rules"]
    require(
        rules["diagnostic_only"]
        and rules["run"] == old["run"]
        and rules["design"] == item["design"]
        and rules["gds"] == item["diagnostic"]
        and rules["decision"] == "HOLD"
        and rules["physical"] is rules["authorized"] is False
        and rules["tool"] == run.TOOL
        and rules["main_deck"] == drc.MAIN
        and rules["runner"] == drc.RUNNER
        and rules["revision"] == REV
        and rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
        and rules["markers"]
        == sum(sum(r.values()) for r in rules["violations"].values())
        and rules["markers_present"] is (rules["markers"] > 0)
        and rules["runner_exit"] == int(rules["markers"] > 0),
        "rule status mismatch",
    )
    prior = json.loads((orig / "deep.json").read_bytes())["results"]
    comp = (folder / "comparisons.json").read_bytes()
    results = json.loads(comp)
    compare = item["lvs"]
    require(
        compare["original_pairs"] == digest(formatted(prior))
        and compare["new_pairs"] == digest(comp)
        and compare["identical"] is (prior == results)
        and results.keys() == prior.keys() == set(devices.sc.FAULTS)
        and {k: r["match"] for k, r in results.items()} == compare["outcomes"]
        and all(r["match"] is (k == "reference") for k, r in results.items()),
        "device controls",
    )
    print(mode, "markers", rules["markers"], rules["violations"], "HOLD")
    return data


def build(
    mode,
    pdk,
    fetch,
    *,
    refined=False,
    paired=False,
    strict_pair=False,
    reflections=False,
):
    require(
        sum(map(int, [refined, paired, strict_pair, reflections])) <= 1,
        "choose one method",
    )
    devices.audit(mode)
    work = compute.ROOT / "build/dsp-density"
    work.mkdir(exist_ok=False, parents=True)
    out = work / "reports"
    out.mkdir()
    raw = bounds.package(mode, fetch)[0][GDS]
    key = "panel_" + mode
    geometry, rect = compute.project(key, raw, work)
    report = {
        "protocol": protocol(mode),
        "original": geometry,
        "mode": mode,
        "gds": digest(raw),
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "bounds": {},
    }
    for policy in ("manual", "strict"):
        report["bounds"][policy] = compute.apply(
            compute.compile_grid(work, policy == "strict"),
            geometry["width_nm"],
            geometry["height_nm"],
            rect,
        )
    identity(mode, report)
    args = dict(geometry, design=key, gds=digest(raw), **report["bounds"]["manual"])
    exe = work / "place"
    place.compile_placer(exe)
    extra = {}
    if paired:
        from .pairing import prepare as prepare_pairs

        extra = prepare_pairs(mode, work, report)
    if refined:
        from .repair import prepare

        extra = prepare(mode, work, report)
    trial = place.attempt(
        key,
        pdk,
        False,
        exe,
        args,
        True,
        strict_pair=strict_pair,
        reflections=reflections,
        **extra,
    )
    groups = recover(raw, (work / key / "layout.gds").read_bytes(), trial)
    report["copy"] = trial
    if strict_pair or reflections:
        if reflections:
            from .reflections import geometry
        else:
            from .strict import geometry

        geometry(mode, report, groups, raw)
    (out / "density.json").write_bytes(formatted(report))
    (out / "rectangles.json").write_bytes(formatted(pack(groups)))
    (out / "comparisons.json").write_bytes(
        (work / key / "comparisons.json").read_bytes()
    )
    validate(mode, out, raw=raw, refined=refined, paired=paired)


def verify(mode, fetch=False, admit=False):
    folder = bounds.BASE / mode
    meta = (folder / "manifest.json").read_bytes()
    manifest = json.loads(meta)
    require(
        digest(meta) == PINS.get(mode) or (admit and mode not in PINS), "unverified run"
    )
    require(
        manifest["path"] == ".github/workflows/fill-demo.yml"
        and manifest["run_attempt"] == 1
        and manifest["conclusion"] == "success"
        and manifest["artifacts"][0]["name"]
        == "audit-dsp-density-" + manifest["head_sha"]
        and manifest["files"]
        == {"audit/" + k: digest((folder / k).read_bytes()) for k in FILES},
        "incomplete diagnostic",
    )
    devices.audit(mode)
    data = validate(mode, folder, fetch)
    print("DIAGNOSTIC", mode, digest(meta), digest(data))
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=bounds.GEOMETRIES + bounds.DELAYED)
    p.add_argument("--pdk", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--admit", action="store_true")
    p.add_argument("--diagnostic", type=Path)
    a = p.parse_args()
    if a.pdk:
        require(not (a.admit or a.diagnostic), "dedicated build")
        build(a.mode, a.pdk.resolve(), a.fetch)
    else:
        data = verify(a.mode, a.fetch, a.admit)
        if a.diagnostic:
            require(
                not a.admit and a.diagnostic.suffix == ".gds", "review before export"
            )
            with a.diagnostic.open("xb") as f:
                f.write(data)
