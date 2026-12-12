"""Cross-check additive fill experiments against the original runs without CAD tools."""

import json
import re

from manufacturing.devices.drc import MAIN, RUNNER
from manufacturing.devices.run import TOOL
from manufacturing.devices.schematic import HERE as DEVICES
from manufacturing.devices.sources import binding
from manufacturing.records import REV, TOP, digest, formatted, require

from . import conservative, local
from .audit import audit as bounds
from .compute import HERE, NAMES, TARGET
from .refine import OPEN

CONSERVATIVE = "db2230f17cf073d04225cd66f7d9d3132d3866e6bcb2f6ef28cf354709bbe991"
LOCKS = {
    "diagnostics": "7bbce375eedc3c97c6658fc3db7e43c27bede181b0013979b911e1aee7d21c7c",
    "refined": "fa1674025dbc669d0b06f51f62cfa820ff3ff55976b3ee2cfa0678e4ce43096b",
    "local": "8fb92559ec32766133f2d4e20aa73e02a2d30dbe273569f513d13a15b1fa21c2",
}
CATEGORIES = (
    "9877fe405abb2ef39af5706132b708a51aeaf1e411ca0352cd9776ce5c0540a6",
    "a2c5944b4e124d66542ce5e06a3b4e93f8b176c2b5aa79434095a49d3b135753",
)


def sha(s):
    return type(s) is str and re.fullmatch("[0-9a-f]{64}", s) is not None


def check(key, row, envelope, prior=None):
    require(
        row["design"] == key == envelope["design"]
        and row["original"] == envelope["gds"]
        and sha(row["diagnostic"])
        and row["diagnostic"] != row["original"]
        and row["policy"] == digest((HERE / "placement.md").read_bytes()),
        "different GDS or policy",
    )
    require(
        row["approved"]
        is row["operational"]
        is row["physical"]
        is row["postfill_pex"]
        is False
        and row["diagnostic_only"] is True,
        "status escalation",
    )
    layers = row["layers"]
    require(set(layers) == {"M2", "M3", "M4", "TM1"}, "metal coverage")
    area = envelope["width_nm"] * envelope["height_nm"]
    count = 0
    for name, layer in layers.items():
        proposal = layer["total_nm2"]
        top = name == "TM1"
        m2 = name == "M2"
        policy = layer["policy"]
        require(
            type(layer["count"]) is int
            and layer["count"] > 0
            and sha(layer["rectangles_sha256"])
            and type(proposal) is int
            and proposal % 25 == 0
            and envelope["metals_nm2"][name] < proposal
            and 100 * proposal <= (70 if top else 60) * area
            and (m2 or 100 * proposal >= (25 if top else 35) * area),
            "area or island accounting",
        )
        count += layer["count"]
        if prior is not None and m2 and "local" in row:
            seed = prior["layers"][name]
            require(
                key in local.OPEN
                and policy == "combined"
                and row["local"] == digest((HERE / "local.md").read_bytes())
                and row["refinement"] == prior["refinement"]
                and layer["seed"] == digest(formatted(seed)),
                "different neighborhood study",
            )
            schedule = [(w, i) for times, w in local.SCHEDULE for i in range(times)]
            require(
                [(entry[0], entry[1]) for entry in layer["updates"]] == schedule,
                "wrong schedule",
            )
            old = seed["total_nm2"]
            size = seed["count"]
            for _, _, changes, num, score in layer["updates"]:
                require(
                    0 <= changes <= size <= num <= size + changes
                    and old <= score
                    and (score > old) == (changes > 0),
                    "impossible update",
                )
                old, size = score, num
            require(
                layer["extra"] == 0 and old == proposal and size == layer["count"],
                "unknown insertions",
            )
        elif prior is not None and m2:
            history = layer["unthinned_nm2"]
            scans = layer["per_scan_nm2"]
            require(
                key in OPEN
                and policy == "combined"
                and sha(layer["candidates_sha256"])
                and len(scans) == 26
                and len(history) in (26, 52, 78)
                and history == sorted(history)
                and history[-1] >= max(scans)
                and history[-1] >= proposal >= prior["layers"]["M2"]["total_nm2"]
                and row["refinement"] == digest((HERE / "refinement.md").read_bytes()),
                "refinement mismatch",
            )
        else:
            trials = layer["unthinned_nm2"]
            require(
                policy in ({"top"} if top else {"strict", "manual"})
                and (prior is None or layer == prior["layers"][name])
                and len(trials[policy]) == 2
                and layer["axis"] in (0, 1)
                and max(trials[policy]) == trials[policy][layer["axis"]] >= proposal,
                "changed scan",
            )
    proof = row["insert"]
    require(
        type(proof["position"]) is int
        and proof["position"] > 0
        and proof["length"] == count * 64
        and sha(proof["sha256"]),
        "added stream accounting",
    )
    metal = layers["M2"]["total_nm2"]
    require(metal <= envelope["upper_nm2"], "disagrees with M2 theorem")
    n = int(100 * metal < 35 * area)
    if key == "accumulator_area":
        run = json.loads(TARGET.read_bytes())["run"]
        path = TARGET.with_suffix("")
    else:
        run = binding(key)[1]["run"]
        path = DEVICES / "suite" / key
    original = json.loads((path / "deep.json").read_bytes())["results"]
    digest_pairs = digest(formatted(original))
    lvs = row["lvs"]
    require(
        lvs["original_pairs"] == lvs["new_pairs"] == digest_pairs
        and lvs["identical"] is True
        and lvs["outcomes"] == {k: v["match"] for k, v in original.items()}
        and lvs["outcomes"] == {"reference": True, "width": False, "flipflop": False},
        "device or fault mismatch",
    )
    result = row["rules"]
    require(
        result["decision"] == "HOLD"
        and result["diagnostic_only"] is True
        and result["physical"] is result["authorized"] is False
        and result["tool"] == TOOL
        and result["revision"] == REV
        and result["runner"] == RUNNER
        and result["main_deck"] == MAIN
        and result["design"] == key
        and result["run"] == run
        and result["gds"] == row["diagnostic"]
        and result["protocol"] == digest((DEVICES / "drc-plan.md").read_bytes())
        and result["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"],
        "DRC provenance",
    )
    require(
        result["markers_present"] is bool(n)
        and type(result["runner_exit"]) is int
        and result["markers"] == n == result["runner_exit"]
        and result["category_instances"] == 575 + n
        and result["category_names_sha256"] == CATEGORIES[n]
        and sha(result["marker_sha256"])
        and result["violations"] == ({"M2.j": {TOP: 1}} if n else {})
        and result["descriptions"]
        == (
            {"M2.j": "5.17. M2.j: Min. global Metal2 density [%]: 35.00."} if n else {}
        ),
        "deck disagrees with independently computed threshold",
    )
    return n


def strict(baseline):
    raw = (HERE / "conservative.json").read_bytes()
    require(digest(raw) == CONSERVATIVE, "alternate bound record changed")
    data = json.loads(raw)
    require(
        set(data) == set(baseline) and formatted(data) == raw,
        "incomplete sensitivity panel",
    )
    for key, row in data.items():
        conservative.verify(key, baseline[key], row)
    require(
        {k for k, r in data.items() if r["decision"] == "inconclusive"}
        == {"phase_four", "phase_four_area"},
        "changed strict screen",
    )
    return data


def audit():
    baseline = bounds()
    strict(baseline)
    old = {}
    stages = {}
    for mode, lock in LOCKS.items():
        root = HERE / mode
        manifest = (root / "manifest.json").read_bytes()
        require(digest(manifest) == lock, "manifest changed")
        files = json.loads(manifest)["members"]
        expected = {"diagnostics": NAMES, "refined": OPEN, "local": local.OPEN}[mode]
        require(
            set(files) == set(expected)
            and {p.name for p in root.iterdir() if p.is_file()}
            == {"manifest.json", *(k + ".json" for k in expected)},
            "incomplete case set",
        )
        markers = {}
        for key, pin in files.items():
            data = (root / (key + ".json")).read_bytes()
            require(digest(data) == pin, "record drift")
            row = json.loads(data)
            require(formatted(row) == data, "ambiguous JSON")
            markers[key] = check(key, row, baseline[key], old.get(key))
            old[key] = row
        stages[mode] = markers
    return stages


if __name__ == "__main__":
    for label, values in audit().items():
        print(
            label,
            len(values),
            "scratch layouts, M2.j remains on",
            sorted(k for k, v in values.items() if v),
        )
    print("The alternate 2 micrometre minimum rules out ten fixed blocks.")
    print("HOLD. Original layouts and forecasts are unchanged. No submission approved.")
