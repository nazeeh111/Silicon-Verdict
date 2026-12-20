"""Read the portable post-fill network certificates from Git.

The portable graph never enters the default working tree. Receipts are
small, and each network can be recomputed without retaining a second copy.
"""

import argparse
import json

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import carry, check_carry

TILES = {
    "strict-carrytile": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688522405",
        "b092bc0a424906556ee7695696457b15765ca3d0",
        "4ce97ff389fd4432f82c32e6c8cb738075b5d8e75c6d6baffab4338f371018d8",
        2930729,
        "766aadba7d2461c8883c4083401611638f9f4830e2187889f5b4c06a63067968",
    ],
    "strict-carryfliptile": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688671484",
        "5da1905d09b76dccce383f8e90eb0417625cba19",
        "21f5aa4abb1a871156086c852a2220673f8ed0dd19c53a6526e1428277afd45d",
        2926954,
        "a26e7b136c5ca43047e6b6eb8ceb3844f3a6cc31057e92612b6a2cb40d419a89",
    ],
    "strict-carryrace": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688689153",
        "84369303fa364544d66f2fee75820661e5945925",
        "f50a7238aea6d6adb9f53e13edc017ce7d922641c01a67decd035c343a16e9ef",
        2920120,
        "5a6c9b9472e48521239afbd6ffc005f2621c04ff60be46f66b6713d5dde9245b",
    ],
    "strict-carryfliprace": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688706204",
        "903936218df7be9132a90148e6056c932fd098ef",
        "aaee2a34242f1b0d9ebf6c0f8a22fefe93efc65d36c03dec589e0a848dd1eeb0",
        2939918,
        "35e9583de0733e952e2f261e06d5a2826a76a755cbb8a92107009c3bcd7f9ed5",
    ],
    "strict-carrybase": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688719611",
        "320801d1742c8e3261b06afaacdfa2c48c402dac",
        "33097d718e7d547b8dabcc014e01bcb0150736bb5e7cb8e45e1498154631f15f",
        2948297,
        "2d97bf8aa2190dbda370c86f83aa1b97f9807c3ab16d82aefe43cc7df7ccf52e",
    ],
    "strict-carryflipbase": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688733003",
        "0e1f0183135c33f103cf64793c123f9eeec7cbe2",
        "c13bf76beb786ceba95de644106b188839e9668dc9eb9ba9f146db1350dce6a0",
        2921305,
        "1f24be63739fe931fed1150b49d67a7b9764f0ca825d397b76165b54f30de39a",
    ],
    "manual-carrytile": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688749273",
        "7bf51eb5e33eb098f146f3ed81ad6e7ad6780fb6",
        "fed30c1801a91f8cb9c8bc9b157e816fd7c17733a36f81f7bfc8beb4ccdac61a",
        3072486,
        "0548e062c8a3112d6407bdf6d561f57af763d284b8a87de22d6a272e7ca26067",
    ],
    "manual-carryfliptile": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688761058",
        "d3ee70b8d2c98f141471d958a73fbddbfa7a0067",
        "2fda96788738bf583b107719270e552f39bb4662acb81667fa5a3881f5041831",
        3064624,
        "e8a5409df115afa92fdd40efa59e14ba66fbb8b5d7146f3c45ea679bb22365de",
    ],
    "manual-carryrace": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688770074",
        "af0dbd724b900a780dca723b5bb058df5893f5b5",
        "450e27036a670fee371e07a53406d98719ee74ec460d9d0446672b83663e11d5",
        3059731,
        "629684a042df411f0667e0a7eeaf27cb5217e493ecc56a9c39ded56c7142c88b",
    ],
    "manual-carryfliprace": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688782655",
        "6ff22e53fef71a3565119d675367f1ec8b111fa3",
        "b7dc573994c4802077f6167a3dbf64c89a9223df8a5692c88960be9005248849",
        3082398,
        "0c9bcf0022c385ab7cbcd90d1005903d8e1e80b94031bbd7d98dc2a8d3d3c58b",
    ],
    "manual-carrybase": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688796045",
        "c548776e75a582ca8e837255c643fa46eeab901f",
        "5fe154aa05d86d80feb49ac09e70a164ba159ff710d12f9cad18176346e4f1ef",
        3063463,
        "b346c0181b0e885951b19478eeb33e13cab88b1d24eb8840523644d078931cde",
    ],
    "manual-carryflipbase": [
        "bda42a34245f87ec85dc1d8830ca1e456d85c27e",
        "50688813271",
        "208dc197ff4bfbe0cac98394df77092ae671eadc",
        "10422492674b18faae629100ffb6118648633cb11b6970ca9b2f2f5f7e3e7765",
        3055617,
        "ab339ec8bd8a157a9d522ee6755c65f1fb7f0835a6830191bb26ce478b552efb",
    ],
}
STRICT = {
    "strict-carryjoint": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655744759",
        "856f1f97419a0abd9f50b1ec913b96df061abd43",
        "435181d3278a6deae1db5928ce7d66801d46f118487810043be0b4a0fcc5a13d",
        8437032,
        "f4c3ff80cb48bfc6ace6e899f036d0eb34c09c28d66bd799e57fec681ff2e1fc",
    ],
    "strict-carryflipjoint": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655758687",
        "299f92cc8191f3f5f0eea459d5111cfde8d0f485",
        "2b41d04516964ad98a5d7039d40a2c33e03800a1e176dd2787b49072cc53b7ff",
        8385465,
        "160675d3df44fde179d427c0ade40442fc85d6e3592ee196bd2d4af108dbfb21",
    ],
    "strict-carryjoint60": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655782904",
        "96468e843b722062c19acabb6978d6ac99b51f21",
        "33c813c9635ff559b4448a98c9d874a3cb067f52b8a3a44613b68a800a16e6a9",
        8470230,
        "80a86a16556401138f51ab20238be5029f40159d2cf552a651f5e9e85a43747d",
    ],
    "strict-carryflipjoint60": [
        "aad594578b0c99f1fe226468d36e65792886debc",
        "50655794847",
        "74786af4dec7b21e2680ee5e354c8b05986ddb33",
        "01526fa5452f926904e97f24193077f635faf55fde9474360c299df8fe91ba50",
        8449326,
        "0fda44d04609c9eb5926c57fd8dc2a0456257ae6641bd99c0d1180c9f63a622a",
    ],
}
JOINT = {
    "carryjoint60": [
        "db1906b7ed4b16b9286f1d324b7958268342d687",
        "50645808886",
        "5a83867b7ee3100e561b73a3ad17bc9cf0302ebd",
        "6cfc1b8eaeff4b1b24077ab559edac068294713291fb89c7dd4ae8f725267a34",
        8455059,
        "0140b2b2629e6668453da5de73d7de543403768c2e68447efd2ac5c256ef41fe",
    ],
    "carryflipjoint60": [
        "db1906b7ed4b16b9286f1d324b7958268342d687",
        "50645832564",
        "3c884fa47ba71c14f6e9bdadfd76a05d268965af",
        "5260697b31fed445965fa5c8771eda59775cfd03383685f54ae5c613661f7d6f",
        8662033,
        "0d9984a4436896a47a1d836af24e6f7ca37dd1e741cade823b89c15b0f79487f",
    ],
    "carryjoint": [
        "3194c7de9928209f8969ae96fa2450e50e9b9cef",
        "50643680369",
        "37ee3831e6c5df4de7b2e5bad9e5f4751e5d6e00",
        "e7ae5223b2970b5b234d81cad24fc9a8ee8d045ae9b77777af44d2c3e37b266c",
        8459105,
        "b03cf4108b99c21b65a4772dcb04f01c7053e02a9b9416132b60458503647f19",
    ],
    "carryflipjoint": [
        "3194c7de9928209f8969ae96fa2450e50e9b9cef",
        "50643701730",
        "33d6e4d7c0a992b85ad5d6cad7f7af81ecb7f99c",
        "0b195d565e2005fb0be2b20bc9cced86235e8ee0a0c3a3af866198232e32d995",
        8618727,
        "ae2e36c40fec15d47ea7c18d586c54b883231d199b58288fc740f46510e9bfc4",
    ],
}
PINS = {
    "carryspan": [
        "50609152365",
        "642f3e79e941af38d2dda65bdc9c6152b294a29f",
        "68e5732199ea704b4a10232685311807c417be8be24df9306002bfab99920b12",
        5033385,
        "2cebdd0ae3592fc8413310d7ac3888819d46c6a3897638468f837c9f553ad2ca",
    ],
    "carryflipspan": [
        "50609162178",
        "f971ea773dd5e668e9aa974bbb8f794acb2a0891",
        "8536ab7b61a95b39344b820a8885c2e19651ccc2a21e3f09f2f3c85b7dafaf08",
        5040507,
        "93d5b4cd0a082a5f481815adc18ac3005cdee19fcab7e8606bc8ff70662efa91",
    ],
    "carryspace": [
        "50609191791",
        "8d5e89e790e282e6db2e8b021e364d0614bd15f6",
        "fd9584ca89fa902d5412b733e4150b5240e269cc38ac6a3f45f62f1cdc4efc8c",
        8387158,
        "258c3e9667b362c3367db21331914191109f31c57f242a782692f6e85e50dca7",
    ],
    "carryflipspace": [
        "50609204361",
        "20c25e5cc45c780ad7b953da9d6642b2a7e213ca",
        "a1335836ec92b349809728396bb1758cc54c7faa0309f40e0fbbf052ca69742b",
        8333596,
        "3b47c45b3a97e1dbe3f1c6e579113b897614ffe730a019819f282176dae3c88d",
    ],
}
JOB = "feedback-carry-verify-load"
SOURCE = "f258209854d0a9efe06f3cd65ca3c5e47e762b87"


def load(mode, record=False, raw=False, fetch=False):
    if mode in TILES:
        revision, run, sha, manifest, size, h = TILES[mode]
    elif mode in STRICT:
        revision, run, sha, manifest, size, h = STRICT[mode]
    elif mode in JOINT:
        revision, run, sha, manifest, size, h = JOINT[mode]
    else:
        revision = SOURCE
        run, sha, manifest, size, h = PINS[mode]
    key = carry.PREFIX + mode + "/network.json"
    p = check_carry.STORE / mode / "network-receipt.json"
    if record:
        pin, files = archives.seal(run, sha, JOB)
    else:
        pin = json.loads(p.read_bytes())
    info = archives.check(pin, JOB)
    require(
        pin["pin"] == {"run": run, "commit": sha, "manifest_sha256": manifest}
        and info["head_sha"] == revision
        and info["files"] == {key: h},
        "unregistered network",
    )
    if raw or fetch or record:
        if not record:
            files = archives.raw(pin, JOB, fetch)
        data = files[key]
        require(len(data) == size and digest(data) == h, "network digest")
        obj = json.loads(data)
        require(
            obj["mode"] == mode
            and obj["schema"] == "sv-carry-loads-1"
            and obj["physical"] is obj["approved"] is False
            and obj["plan"] == carry.protocol(mode),
            "incorrect projection",
        )
    if record:
        if not p.exists():
            with p.open("xb") as target:
                target.write(formatted(pin))
        require(p.read_bytes() == formatted(pin), "different retained receipt")
    return obj if raw or fetch or record else None


def check(mode, record=False, raw=False, fetch=False, solve=False):
    projected = load(mode, record, raw or solve, fetch)
    files = check_carry.load(mode, fetch=fetch, raw=raw)
    summary = check_carry.verify(mode, files)
    if projected is not None:
        require(
            len(projected["membership"]["paths"]) == summary["paths"]
            and len(projected["mapping"]) == summary["nodes"]
            and projected["source"] == summary["source"]
            and set(projected["models"]) == set(carry.MODELS),
            "source disagreement",
        )
        if mode in TILES:
            require(
                carry.terminal_record(mode, projected) == summary["terminals"],
                "unverified two-lane terminal projection",
            )
    if solve:
        pnl, receipt, info = carry.source(mode, fetch)
        require(
            carry.solve(mode, projected, pnl, info, receipt) == files,
            "reduction changed",
        )
    return summary


def main(
    record=False,
    raw=False,
    fetch=False,
    solve=False,
    joint=False,
    strict=False,
    tiles=False,
):
    require(sum((joint, strict, tiles)) <= 1, "pick one cohort")
    require(set(TILES) == set(carry.TILE_CASES), "incomplete tile projections")
    cases = TILES if tiles else STRICT if strict else JOINT if joint else PINS
    counts = {"higher": 0, "lower": 0, "equal": 0}
    for mode in cases:
        result = check(mode, record, raw, fetch, solve)
        for k, value in result["populations"]["data"]["directions"].items():
            counts[k] += value
    print("Layout-specific data wires", sum(counts.values()), counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cohort = cli.add_mutually_exclusive_group()
    cohort.add_argument(
        "--tiles",
        action="store_true",
        help="check both fills for the six two-lane layouts",
    )
    cohort.add_argument(
        "--strict",
        action="store_true",
        help="check the repeated layouts with strict fill",
    )
    cohort.add_argument(
        "--joint", action="store_true", help="check the repeated isolated layouts"
    )
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument(
        "--raw",
        action="store_true",
        help="open the selected local archived Git objects",
    )
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve missing public evidence"
    )
    cli.add_argument(
        "--solve",
        action="store_true",
        help="recompute sparse and exact charge solutions",
    )
    main(**vars(cli.parse_args()))
