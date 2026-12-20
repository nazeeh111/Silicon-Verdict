"""Check an adaptive M2-only packing on the single-tile copies."""

import argparse
import json
import re
from pathlib import Path

from manufacturing.density import combine, local, refine, stream
from manufacturing.records import digest, formatted, require

from . import bounds, diagnostic

ROOT = bounds.BASE / "refined"
TILE_REPAIR = tuple(m for m in bounds.TILES if m != "carrybase")
ELIGIBLE = bounds.SINGLE + ("offset",) + TILE_REPAIR
PINS = {
    "carrytile": "16a898fa45bf1b37a8f855e5e44f77a2c19ab1ec3d25b210f95beeeec88b0e01",
    "carryfliptile": "199941dc6a8cf78fc6480dc5f9623a853e64ea7282ffd988a36de4642d0bd5da",
    "carryrace": "c56b220f327f6fe47475f3394dbef8940697d8a863db6429caffb3c0666b35f4",
    "carryfliprace": "f55e254043b27ca71785ce9e92407680914993dc533285c5f41d7d1b30234d05",
    "carryflipbase": "d3bc144cfc29c456840c2e85a1d88420670247392750f5a6b321e094b99309ed",
    "offset": "07e0bbd8f9846e1877fd7b1ffef75b5a75701e161a1a6c30aa656aa7d8468101",
    "exchange4": "bca6885282334c7d3f5f50580d95c44f83609468bffef902f92fec99f088849d",
    "four": "35fef95111b3379267ca6dcc31b1a26e372b0489362e99fb26ff74731734310b",
}


def prior(mode):
    require(mode in ELIGIBLE, "only the M2 follow-up")
    path = bounds.BASE / mode
    receipt = (path / "manifest.json").read_bytes()
    body = (path / "density.json").read_bytes()
    require(
        digest(receipt) == diagnostic.PINS[mode]
        and digest(body) == json.loads(receipt)["files"]["audit/density.json"],
        "original fill identity",
    )
    data = json.loads(body)
    diagnostic.identity(mode, data)
    require(
        data["copy"]["rules"]["violations"] == {"M2.j": {"tt_um_silicon_verdict": 1}},
        "first attempt",
    )
    return data["copy"]


def protocol(mode):
    plan = "filter-repair.md" if mode == "offset" else "repair.md"
    if mode in TILE_REPAIR:
        plan = "tile-repair.md"
    return {
        "proposal": digest((bounds.BASE / plan).read_bytes()),
        "seed": diagnostic.PINS[mode],
        "search": digest((refine.HERE / "refinement.md").read_bytes()),
        "local": digest((refine.HERE / "local.md").read_bytes()),
    }


def prepare(mode, work, report):
    prior(mode)
    report["followup"] = protocol(mode)
    refined = work / "refine"
    relax = work / "relax"
    refine.build(refined)
    local.build(relax)
    return {"fine": refined, "solver": relax}


def check_scan(mode, stats):
    earlier = prior(mode)["layers"]["M2"]
    history = stats["unthinned_nm2"]
    scores = stats["per_scan_nm2"]
    require(
        stats["policy"] == "combined"
        and len(scores) == 26
        and len(history) in (26, 52, 78)
        and history == sorted(history)
        and min(scores) > 0
        and history[-1] >= max(scores)
        and history[-1] >= stats["total_nm2"] >= earlier["total_nm2"]
        and scores[-2:] == earlier["unthinned_nm2"]["manual"]
        and re.fullmatch("[0-9a-f]{64}", stats["candidates_sha256"]),
        "scan mismatch",
    )


def compare(mode, layers):
    old = prior(mode)["layers"]
    require(
        set(layers) == set(old)
        and all(old[name] == layers[name] for name in ("M3", "M4", "TM1")),
        "changed upper layers",
    )
    state = layers["M2"]
    scan = state["scan"]
    check_scan(mode, scan)
    require(
        state["policy"] == "combined"
        and state["seed"] == digest(formatted(scan))
        and digest(formatted(state["seed_rectangles"])) == scan["rectangles_sha256"]
        and scan["count"] == len(state["seed_rectangles"]),
        "different seed",
    )
    history = state["updates"]
    expected = [(pad, step) for n, pad in local.SCHEDULE for step in range(n)]
    last = scan["total_nm2"]
    for (pad, step, changes, count, total), expected_step in zip(
        history, expected, strict=True
    ):
        require(
            (pad, step) == expected_step
            and changes >= 0
            and count > 0
            and total >= last
            and (changes > 0) == (total > last),
            "relaxation history",
        )
        last = total
    require(
        state["extra"] >= 0
        and history[-1][3] + state["extra"] == state["count"]
        and 1000000 * state["extra"]
        <= state["total_nm2"] - last
        <= 25000000 * state["extra"],
        "unaccounted holes",
    )


def check_geometry(mode, doc, groups, raw):
    item = doc["copy"]
    study = protocol(mode)
    require(
        doc["followup"] == study
        and item["refinement"] == study["search"]
        and item["local"] == study["local"],
        "wrong refinement protocol",
    )
    compare(mode, item["layers"])
    state = item["layers"]["M2"]
    w, h = bounds.size(mode)
    metal = list(stream.boxes(raw))
    for shapes, stats in [
        (state["seed_rectangles"], state["scan"]),
        (groups["M2"], state),
    ]:
        combine.verify([tuple(x) for x in shapes], metal, w, h)
        require(
            doc["original"]["metals_nm2"]["M2"] + combine.measure(shapes)
            == stats["total_nm2"]
            <= doc["bounds"]["manual"]["upper_nm2"],
            "M2 area",
        )


def verify(mode, fetch=False, admit=False):
    root = ROOT / mode
    receipt = (root / "manifest.json").read_bytes()
    m = json.loads(receipt)
    require(
        digest(receipt) == PINS.get(mode) or (admit and mode not in PINS),
        "unreviewed run",
    )
    require(
        m["path"] == ".github/workflows/fill-demo.yml"
        and m["conclusion"] == "success"
        and m["run_attempt"] == 1
        and len(m["artifacts"]) == 1
        and m["artifacts"][0]["name"] == "audit-dsp-density-" + m["head_sha"]
        and m["files"]
        == {
            "audit/" + name: digest((root / name).read_bytes())
            for name in diagnostic.FILES
        },
        "refinement manifest",
    )
    diagnostic.verify(mode, fetch)
    data = diagnostic.validate(
        mode, root, raw=bounds.package(mode)[0][bounds.GDS], refined=True
    )
    print("REFINED", mode, digest(receipt), digest(data))
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=ELIGIBLE)
    cli.add_argument("--pdk", type=Path)
    cli.add_argument("--admit", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    a = cli.parse_args()
    if a.pdk:
        require(not a.admit, "fresh build only")
        diagnostic.build(a.mode, a.pdk.resolve(), a.fetch, refined=True)
    else:
        verify(a.mode, a.fetch, a.admit)
