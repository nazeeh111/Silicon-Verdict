"""Additional OpenSTA diagnostic. Neither design enters the qualified pair."""

import argparse
from pathlib import Path

from asic.carryline import repaired, timing
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, require

from . import stage

PLAN = "fcc1bb5caa4c049bc93feda38d17ac85ab3dd0b27dcd016ea0a7d3ec2164881c"
TARGETS = {
    "carryseven": (
        "430719789ecb1bdba9e39d45f7604bcbebf22ffab9689305df74024a4c99c4bf",
        "af8d7dcd583958baa83cf3dcb838b782e4160bb39d8394aaaf838b90250b7f52",
    ),
    "carryflipseven": (
        "17ef9309584f8ed29a4ade11aa97c1de217d5f4743c35b925013d892afe3ea46",
        "240e3a91a892bd618a6760a1f5c5a8d8cda6674656e9540121034675ebb1586d",
    ),
}


def bind(mode, doc):
    net, spef = TARGETS[mode]
    require(
        digest((stage.HERE / "cover-plan.md").read_bytes()) == PLAN
        and doc["mode"] == mode
        and doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved_for_submission"] is False
        and doc["net_sha256"] == net
        and doc["spef_sha256"] == spef
        and doc["applied_max_fanout"] == 7
        and doc["electrical_exception"] is (mode == "carryflipseven")
        and doc["fanout"]["violations"] == int(mode == "carryflipseven"),
        "different diagnostic",
    )


def run(sta, fetch):
    verify(fetch)
    timing.REPORTS.mkdir(exist_ok=False, parents=True)
    for mode in TARGETS:
        files = repaired.read("seven", mode, fetch)
        bind(mode, files[0])
        for corner in CORNERS:
            try:
                timing.record(mode, files, corner, sta)
            except Exception as err:
                print(
                    "::error title=Holdout timing::",
                    mode,
                    corner,
                    " ".join(str(err).split())[-530:],
                    flush=True,
                )
                raise
    print("Both variants remain on HOLD. The adverse layout fails the fanout limit.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sta", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.sta.resolve(), args.fetch)
