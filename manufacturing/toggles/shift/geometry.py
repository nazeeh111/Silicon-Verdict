"""Generate each signed displacement from immutable bare and filler inputs."""

import argparse
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from asic.accumulator.study import unpack
from manufacturing.density import combine, place, stream
from manufacturing.devices.sources import GATES, GDS, PNL
from manufacturing.panels import bounds, diagnostic, vault
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
PIN = "798b88fcfdbdb100c216731448a1b8b4fb4245847ad007627c12177db9c92bd3"
REV = "f9489bbb8d22273570083430847632a6287f3f14"
LAYOUTS = ("mixed", "swapped")
SHIFT = {"west": -5, "east": 5}
RECORD = HERE / "layouts.json"
WIDTH, HEIGHT = 202080, 313740


def bare(mode):
    require(
        mode in LAYOUTS and digest((HERE / "plan.md").read_bytes()) == PIN,
        "invalid design",
    )
    records = vault.read(mode)
    manifest = json.loads(records["signoff/" + mode + "-manifest.json"])
    prior = json.loads((bounds.locations(mode)[0] / (mode + ".json")).read_bytes())
    with (
        ZipFile(BytesIO(records["signoff/records.zip"])) as z,
        ZipFile(BytesIO(records["original/tt_submission.zip"])) as kit,
    ):
        selected = {}
        for key, tag in ((GDS, "gds"), (PNL, "pnl"), (GATES, "gates")):
            pin = manifest["files"][key]
            require(pin == prior[tag], "mismatched physical identity")
            blob = (
                kit.read("tt_submission/" + Path(key).name)
                if key in (GDS, GATES)
                else z.read(pin)
            )
            require(digest(blob) == pin, "changed input")
            selected[key] = blob
    return selected, prior, records


def move(rectangles, delta):
    require(
        delta in SHIFT.values() and set(rectangles) == set(place.LEVELS),
        "unknown treatment",
    )
    return {
        key: [[x + delta, y, u + delta, v] for x, y, u, v in group]
        if key == "M2"
        else [list(r) for r in group]
        for key, group in rectangles.items()
    }


def validate(raw, original, data, stamp, delta):
    require(delta in SHIFT.values(), "unregistered motion")
    recovered = diagnostic.recover(raw, data, {"insert": stamp})
    require(recovered.keys() == original.keys(), "layer loss")
    for key, boxes in original.items():
        d = delta if key == "M2" else 0
        for source, dest in zip(boxes, recovered[key], strict=True):
            x, y, u, v = dest
            require(
                0 < x < u < WIDTH
                and 0 < y < v < HEIGHT
                and all(t % 5 == 0 for t in dest),
                "off grid or outside",
            )
            require(
                [x - d, y, u - d, v] == source
                and place.square_area(source) == place.square_area(dest),
                "different shift",
            )
    return recovered


def render(mode):
    selected, prior, _ = bare(mode)
    raw = selected[GDS]
    folder = bounds.BASE / mode
    manifest = (folder / "manifest.json").read_bytes()
    require(digest(manifest) == diagnostic.PINS[mode], "unknown filler record")
    for file in diagnostic.FILES:
        require(
            digest((folder / file).read_bytes())
            == json.loads(manifest)["files"]["audit/" + file],
            "unbound rectangle archive",
        )
    initial = diagnostic.validate(mode, folder, raw=raw)
    density = json.loads((folder / "density.json").read_bytes())
    original = unpack(json.loads((folder / "rectangles.json").read_bytes()))
    copy = density["copy"]
    require(
        copy["rules"]["violations"] == {}
        and copy["layers"]["M2"]["policy"] == "manual"
        and bounds.size(mode) == (WIDTH, HEIGHT),
        "unmatched seed",
    )
    cases = {}
    streams = {}
    metal = stream.boxes(raw)
    for key, d in SHIFT.items():
        data, stamp = place.insert(raw, move(original, d))
        regions = validate(raw, original, data, stamp, d)
        combine.verify(regions["M2"], metal, WIDTH, HEIGHT, setback=420)
        report = {}
        for name, group in regions.items():
            edge = min(min(x, y, WIDTH - u, HEIGHT - v) for x, y, u, v in group)
            area = sum(place.square_area(rect) for rect in group)
            drawn = density["original"]["metals_nm2"][name]
            require(
                drawn + area == copy["layers"][name]["total_nm2"], "changed total area"
            )
            require(name != "M2" or edge >= 420, "clearance")
            report[name] = {
                "drawn_nm2": drawn,
                "fill_nm2": area,
                "count": len(group),
                "min_edge_nm": edge,
                "coordinates": digest(formatted(group)),
            }
        streams[key] = data
        cases[key] = {
            "shift_nm": d,
            "gds": digest(data),
            "insert": stamp,
            "layers": report,
        }
        print(mode, key, cases[key]["gds"], report["M2"], flush=True)
    require(len({raw, initial, *streams.values()}) == 4, "identical streams")
    summary = {
        "plan": PIN,
        "registration": REV,
        "mode": mode,
        "bare": prior["gds"],
        "gates": prior["gates"],
        "pnl": prior["pnl"],
        "devices": prior["devices"],
        "original_fill": digest(initial),
        "drawing_extent_nm": [WIDTH, HEIGHT],
        "variants": cases,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    return streams, summary


def check(mode):
    streams, summary = render(mode)
    require(summary == json.loads(RECORD.read_bytes())[mode], "different layout")
    return streams, summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--out", type=Path)
    arg = p.parse_args()
    items = {k: render(k) for k in LAYOUTS}
    raw = formatted({k: v[1] for k, v in items.items()})
    if arg.record:
        with RECORD.open("xb") as f:
            f.write(raw)
    require(RECORD.read_bytes() == raw, "new geometry")
    if arg.out:
        arg.out.mkdir(parents=True, exist_ok=False)
        for mode, (streams, _) in items.items():
            for label, data in streams.items():
                with (arg.out / (mode + "-" + label + ".gds")).open("xb") as f:
                    f.write(data)
    print("HOLD. Four equal-area test copies", digest(raw))


if __name__ == "__main__":
    main()
