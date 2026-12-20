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
PINS = {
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
