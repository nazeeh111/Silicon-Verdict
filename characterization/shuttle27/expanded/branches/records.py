"""Check the fixed-branch placement, two workloads and all logged controls.

The canonical copy uses byte-identical streams already under version control.
Compare to original Actions ZIPs, where available, without extracting them.
"""

import argparse
import io
import json
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import digest, formatted, require

from .. import checker, independent, panel, simulation
from ..relocation import harness, scan
from ..relocation import records as earlier
from . import assemble, menu, menu_check, place, trial

SOURCE = "b4032a343c50c4e1d2dce647378b32d8dcc65b99"
RUN = 51909787936
LOG = "285e902ddb7ad9ccd3f3149576470586da123284deac0afe17ab1ee1156094b6"
NAMES = ("menu", *panel.MODELS)


def read(name, sha):
    buf = (place.ROOT / name).read_bytes()
    data = json.loads(buf)
    require(formatted(data) == buf and digest(buf) == sha, "changed " + name)
    return data


def identity(body, placement):
    table = assemble.selected()
    footprints = menu_check.verify(table)
    chosen = table["preferred"]
    require(
        body["addresses"] == chosen == list(trial.CODES)
        and body["protocol"] == menu.PLAN
        and body["placement"] == menu.PROOF
        and body["commit"] == menu.REGISTERED
        and body["templates"] == panel.s.PIN
        and body["sites"] == sorted(menu.coverage(chosen, place.free_grid())),
        "assembly identity",
    )
    require(
        [m["address"] for m in body["modules"]] == chosen,
        "role order",
    )
    independent.assemble(
        [
            {**r, "address": old}
            for r, (old, _, _) in zip(body["modules"], independent.PANELS, strict=True)
        ]
    )
    require(
        placement["placement"] == menu.PROOF and placement["menu"] == assemble.SCHEDULE,
        "wrong certificate",
    )
    for row, codes, footprint in zip(
        placement["templates"],
        [chosen, *table["disjoint"]],
        [body["sites"], *footprints],
        strict=True,
    ):
        require(
            row["roles"] == codes
            and row["sites"] == sorted(footprint)
            and row["local"]["probe.svh"] == digest(panel.probes(codes))
            and row["local"]["tt_defs.vh"] == body["files"]["tt_defs.vh"]
            and set(row["local"])
            == {"probe.svh", "tt_defs.vh", "tt_user_module.v", "modules.yaml"}
            and row["original"]["tt_defs.vh"] == earlier.NATIVE["tt_defs.vh"]
            and len(row["original"]["tt_user_module.v"]) == 64,
            "selector configuration",
        )
    require(
        all(
            body["files"][k] == v for k, v in placement["templates"][0]["local"].items()
        ),
        "unrelated assembly",
    )


def files(doc, body, streams):
    """Reconstitute the exact public experiment files, including the three empty compiler logs."""
    require(
        doc["source"] == SOURCE
        and doc["run"] == RUN
        and set(doc["archives"]) == set(doc["jobs"]) == set(NAMES)
        and set(doc["trials"]) == set(panel.MODELS),
        "origin or model list",
    )
    placement = doc["placement"]
    for item in (placement, body, *doc["trials"].values()):
        require(
            all(
                item[k] == v and type(item[k]) is type(v) for k, v in place.HOLD.items()
            ),
            "evidence class",
        )
    require(digest(formatted(body)) == trial.INPUTS, "assembly hash")
    require(
        set(streams) == set(harness.RAW.values())
        and body["reference"] == digest(streams["observed.bin"])
        and body["preload"] == digest(streams["preload.bin"]),
        "unexpected data streams",
    )
    result = {"menu": {"placement.json": formatted(placement)}}
    for name, run in doc["trials"].items():
        require(
            run["model"] == name
            and run["flags"] == simulation.DEFINES[name]
            and run["assembly"] == trial.INPUTS
            and run["registered"] == menu.REGISTERED
            and run["plan"] == menu.PLAN
            and run["simulator"] == checker.VERSION
            and run["templates"] == placement["templates"][0],
            "trial attribution",
        )
        data = {
            "assembly.json": formatted(body),
            "run.json": formatted(run),
            "build.log": b"",
            **streams,
        }
        for phase, key in harness.RAW.items():
            value = run[phase]
            require(
                value["bytes"] == len(data[key])
                and value["sha256"] == digest(data[key])
                and set(value["logs"])
                == {str(i) for i in range(1 + len(harness.CONTROL[phase]))},
                "process coverage or stream identity",
            )
            for idx, entry in value["logs"].items():
                trial.check_log(phase, int(idx), entry)
                data[f"{phase}-{idx}.log"] = ("\n".join(entry["lines"]) + "\n").encode(
                    "ascii"
                )
        result[name] = data
    # The offline check regenerates project-owned probes. Reproduce both
    # upstream templates for every assignment with --native.
    identity(body, placement)
    require(digest(formatted(doc)) == LOG, "original receipt changed")
    return result


def compare(blob, pin, data):
    require(len(blob) == pin["bytes"] and digest(blob) == pin["sha256"], "ZIP identity")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = set(data)
        require(
            set(z.namelist()) == names
            and len(z.infolist()) == len(names)
            and sum(f.file_size for f in z.infolist()) < 4_000_000,
            "ZIP members",
        )
        for file, expected in data.items():
            require(z.read(file) == expected, "archive differs in " + file)
        return digest(z.read("build.log")) if "build.log" in names else None


def audit(*, raw=None, export=None, rebuild=False, native=False, fetch=False):
    require(not fetch or native or rebuild, "fetch requires a rebuild")
    doc = read("receipts.json", LOG)
    body = read("assembly.json", trial.INPUTS)
    streams = earlier.expected_streams()
    groups = files(doc, body, streams)
    independent.validate(streams["observed.bin"])
    counts = scan.validate(streams["preload.bin"])
    if raw is not None:
        for name, expected in groups.items():
            pin = doc["archives"][name]
            archive = (raw / (name + ".zip")).read_bytes()
            build = compare(archive, pin, expected)
            print("ZIP", name, pin["artifact"], digest(archive), "build.log", build)
    with TemporaryDirectory() as tmp:
        if rebuild:
            built, _, ref, ext = assemble.build(Path(tmp) / "assembly", fetch)
            require(
                built == body and streams == {"observed.bin": ref, "preload.bin": ext},
                "carrier rebuild",
            )
        if native:
            regenerated = assemble.prepared(Path(tmp) / "tool", fetch)
            require(regenerated == doc["placement"], "upstream template comparison")
    if export is not None:
        export.mkdir(parents=True, exist_ok=False)
        for key, data in groups.items():
            assemble.write(export / key, data)
    return counts


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", type=Path, help="directory of original <model>.zip files")
    cli.add_argument(
        "--export", type=Path, help="new directory for verified observations"
    )
    cli.add_argument(
        "--rebuild", action="store_true", help="also rebuild the test assembly"
    )
    cli.add_argument(
        "--native", action="store_true", help="also regenerate all 11 placements"
    )
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve missing build inputs"
    )
    n = audit(**vars(cli.parse_args()))
    print(
        "Eleven placements. Three digital simulations, each with 384 trials, seven expected failures and",
        n,
    )
    print("No assignment, purchase, submission or hardware observation. HOLD.")
