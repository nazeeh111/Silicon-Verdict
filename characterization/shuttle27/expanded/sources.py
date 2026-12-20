"""Restore only the locked public files for IHP-27a's 560-position revision."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from manufacturing.records import digest, require

from .. import inputs as old

HERE = old.HERE / "expanded"
CACHE = old.ROOT / "build" / "tt560" / "sources"
CFG = "ihp-sg13cmos5l-36.yaml"
CARRIER = "73ee85b216df5b258818d6c47f979b5ff3204c77"
PIN = "1c5b332f026358d987e13858b3b65367c8ba8fba06e61ac9014a60206d524525"
PG2 = "mux/pg/ihp-sg13cmos5l/tt_pg_1v5_ll_2/src/tt_pg_1v5_ll_2.v"


def snapshot():
    raw = (HERE / "inputs.json").read_bytes()
    require(digest(raw) == PIN, "changed public source manifest")
    now = json.loads(raw)
    prior = old.snapshot()
    expected = {
        **prior["repositories"],
        "shuttle": ["TinyTapeout/tinytapeout-ihp-27a", CARRIER],
    }
    require(
        now["repositories"] == expected and len(now["files"]) == 61,
        "different submodules",
    )
    changes = {k for k, row in prior["files"].items() if row != now["files"].get(k)}
    require(
        changes
        == {
            "mux/cfg/" + old.CFG,
            "shuttle/.github/workflows/verification.yaml",
            "shuttle/.github/workflows/gds.yaml",
        },
        "untracked dependency changes",
    )
    return now


@lru_cache(maxsize=2)
def restore(fetch=False):
    manifest = snapshot()

    def get(pair):
        k, row = pair
        path = CACHE / k
        require(
            path.resolve().is_relative_to(CACHE.resolve()) and not path.is_symlink(),
            "invalid location",
        )
        if not path.exists():
            require(fetch, "restore public dependencies using --fetch")
            prior = old.DATA / k
            if (
                old.snapshot()["files"].get(k) == row
                and prior.is_file()
                and not prior.is_symlink()
            ):
                b = prior.read_bytes()
            else:
                kind, part = k.split("/", 1)
                repo, rev = manifest["repositories"][kind]
                url = f"https://raw.githubusercontent.com/{repo}/{rev}/{part}"
                b = subprocess.check_output(
                    [
                        "curl",
                        "-fsSL",
                        "--proto",
                        "=https",
                        "--retry",
                        "4",
                        "--max-time",
                        "180",
                        "--max-filesize",
                        str(row["bytes"] + 10000),
                        url,
                    ],
                    timeout=950,
                )
            old.verify_bytes(b, row)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(b)
        old.verify_bytes(path.read_bytes(), row)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(get, manifest["files"].items()))
    for workflow in ("gds", "project_submission", "tt_datasheet", "verification"):
        require(
            "TT_CONFIG: " + CFG
            in (CACHE / "shuttle/.github/workflows" / (workflow + ".yaml")).read_text(),
            "stale build workflow",
        )
    require(
        "export TT_CONFIG=" + CFG in (CACHE / "shuttle/BUILDING.md").read_text(),
        "wrong grid",
    )
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    print(len(restore(args.fetch)["files"]), "public sources checked", CARRIER, "HOLD")
