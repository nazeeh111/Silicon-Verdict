"""Verify strictly spaced diagnostic copies and preserve every rule marker."""

import argparse
import json
from pathlib import Path

from manufacturing.records import REPOSITORY, digest, require, tree

from . import bounds, diagnostic, strict

ROOT = bounds.BASE / "scans"
REFLECTED = {
    "carryjoint60": {
        "run": "50644449856",
        "commit": "a706b408aa40b7d467b9bf87eeda5432a8f228b9",
        "source": "8528af71c0d8a1442e3347e881717e3981fd50b8",
        "manifest_sha256": "4a974fd1c8901af5c2eac9231f7683ef34c7d4f65957702630a6623557f5be36",
        "count": 3,
        "size": 47575,
    },
    "carryflipjoint60": {
        "run": "50644469442",
        "commit": "033d44831acdd18222c8ea0c06b77469b9ebaa91",
        "source": "8528af71c0d8a1442e3347e881717e3981fd50b8",
        "manifest_sha256": "cb7b612bc0af6d7b2403ba57b8aada8d57d61139df3657bbd55b4d8505cf2ba4",
        "count": 3,
        "size": 48147,
    },
}
TILE_RUNS = {
    "carrytile": {
        "run": "50679458891",
        "commit": "5bb09f852a90e2dcf1a084e82acea3c94f8fb551",
        "source": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
        "manifest_sha256": "68ef40fc7338bd00921ef37607505ed364f40ec2b517fb5cf7c9afe8002bcd3a",
        "count": 3,
        "size": 16049,
    },
    "carryfliptile": {
        "run": "50679463530",
        "commit": "248bc549a19e6284051fb05aa0f6f918e13dd445",
        "source": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
        "manifest_sha256": "933187c5a4b8ca7066856d4901c3bd39799dbf888de0a4e6eb48f2df9c7059be",
        "count": 3,
        "size": 16076,
    },
    "carryrace": {
        "run": "50679471212",
        "commit": "2c694e2ad61d96887c6d5b361325ec927c924b60",
        "source": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
        "manifest_sha256": "08b43c12a87355d4f1740f00e36962ba8841f477288e67e3ab5399fbb1e5d7b1",
        "count": 3,
        "size": 15457,
    },
    "carryfliprace": {
        "run": "50679477808",
        "commit": "ce67eb4df39415a440a1bf112da8bf93244734df",
        "source": "c013fb0e39ee7a699665ac1deb3ccbc93ae60eff",
        "manifest_sha256": "35587b13f2055d40cac07d4654f5761f7d479a702e33f85bd9d8b2c0930a30de",
        "count": 3,
        "size": 15939,
    },
    "carrybase": {
        "run": "50680354449",
        "commit": "66d52f9c9cc68e6d3ba17ceabdeae11dd9aef41a",
        "source": "dfd1bbd30657bf490399aa449a328184c67c1799",
        "manifest_sha256": "7edc82a7507033e2950c0e35b336f9f665a8628efe9c94960bf4a3231de1ea5b",
        "count": 3,
        "size": 15842,
    },
    "carryflipbase": {
        "run": "50680366648",
        "commit": "c8cb8089dd7efa76e52f12642e41e3d8e32bc48f",
        "source": "dfd1bbd30657bf490399aa449a328184c67c1799",
        "manifest_sha256": "fdc304ccb49c1cf16b4f7af25b8c463a337c8770f9e6c6a066fc30f547f74cc5",
        "count": 3,
        "size": 15983,
    },
}
PINS = {
    **TILE_RUNS,
    "carryjoint60": {
        "run": "50641181473",
        "commit": "ec3afe17c1b089ebf0df4524be01a01840048882",
        "source": "5e535b8ecb51dc9d2ecea76921f989bf0a133c48",
        "manifest_sha256": "1600abf8e0c56e33ee0b4d099dfe3af35fe78806a2ed978b88370c556fc72a46",
        "count": 3,
        "size": 46855,
    },
    "carryflipjoint60": {
        "run": "50641192189",
        "commit": "bda4dd91146bb163e8abea3f282126b1ad049bf7",
        "source": "5e535b8ecb51dc9d2ecea76921f989bf0a133c48",
        "manifest_sha256": "b884b65bcf333b800f7939cc5fdb32c160d4d5fa2bd618c8fbca1a213afa16f9",
        "count": 3,
        "size": 47501,
    },
    "carryjoint": {
        "run": "50639909978",
        "commit": "aa6c3707ead78773ae827a99e2c2b11fdd90b02f",
        "source": "89c6ddd0aa6f54ab596cd2e3e7bcfe7379061abe",
        "manifest_sha256": "9ee448dd736895b0ba1c642deff9703553963dca37dca8db6d4a127de973a0b2",
        "count": 3,
        "size": 46436,
    },
    "carryflipjoint": {
        "run": "50639928485",
        "commit": "7f74bed295f29c73df94366fb0653a2bfd8ff56e",
        "source": "89c6ddd0aa6f54ab596cd2e3e7bcfe7379061abe",
        "manifest_sha256": "7b0f1cf6734528d40758b2dfdb46c6b3d37d9238fa4bd82c5c1f72d08f6ff63a",
        "count": 3,
        "size": 45446,
    },
}


def inspect(mode, fetch=False, *, capture=False, rebuild=None, reflected=False):
    group = REFLECTED if reflected else PINS
    require(mode in group, "unknown placement")
    info = group[mode]
    folder = (ROOT / "reflections" if reflected else ROOT) / mode
    files = ("manifest.json", *diagnostic.FILES)
    if capture:
        packet = tree(info["commit"], fetch)
        values = {k: packet[k if k == "manifest.json" else "audit/" + k] for k in files}
    else:
        values = {k: (folder / k).read_bytes() for k in files}
    body = values["manifest.json"]
    doc = json.loads(body)
    require(
        digest(body) == info["manifest_sha256"]
        and doc["conclusion"] == "success"
        and doc["html_url"] == REPOSITORY + "/actions/runs/" + info["run"]
        and doc["run_attempt"] == 1
        and doc["head_sha"] == info["source"]
        and doc["path"] == ".github/workflows/fill-demo.yml"
        and [v["name"] for v in doc["artifacts"]]
        == ["audit-dsp-density-" + info["source"]]
        and doc["files"] == {"audit/" + k: digest(values[k]) for k in diagnostic.FILES},
        "wrong full verification run",
    )
    if capture:
        folder.mkdir(exist_ok=True, parents=True)
        for k, blob in values.items():
            dest = folder / k
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(blob)
            require(dest.read_bytes() == blob, "refuse to replace a receipt")
    report = json.loads(values["density.json"])
    groups = diagnostic.unpack(json.loads(values["rectangles.json"]))
    raw = bounds.package(mode, fetch)[0][bounds.GDS]
    diagnostic.devices.audit(mode)
    data = diagnostic.validate(mode, folder, raw=raw)
    if reflected:
        from . import reflections as method
    else:
        method = strict
    method.geometry(mode, report, groups, raw)
    case = report["copy"]
    if rebuild is not None:
        selected, facts = method.select(mode, raw, rebuild)
        require(
            facts == case["layers"]["M2"]
            and selected == list(map(tuple, groups["M2"])),
            "different regenerated fill",
        )
    print(
        "Strict scans",
        mode,
        digest(data),
        case["rules"]["markers"],
        "markers. HOLD.",
        flush=True,
    )
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", nargs="?", choices=PINS)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    p.add_argument(
        "--rebuild", type=Path, help="fresh directory for a new scan executable"
    )
    p.add_argument(
        "--reflect",
        action="store_true",
        help="check the six extra raster passes on both retry layouts",
    )
    a = p.parse_args()
    exe = None
    if a.rebuild:
        a.rebuild.mkdir(parents=True, exist_ok=False)
        exe = a.rebuild.resolve() / "placer"
        strict.place.compile_placer(exe)
    for layout in [a.mode] if a.mode else (REFLECTED if a.reflect else PINS):
        inspect(layout, a.fetch, capture=a.capture, rebuild=exe, reflected=a.reflect)
