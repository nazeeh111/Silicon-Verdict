"""Verify all frozen load columns and optionally rebuild the compact network."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from fractions import Fraction

from asic.recurrence import archives
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import carry, collect, rational

PINS = {
    "strict-carrytile": [
        "50687442851",
        "bda81e0400c37cc4d12635d15fec848d31f1df83",
        "0b225ed468386359ce46ca7ab9acad69c6c0797652d1952d6c8043725a685010",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "strict-carryfliptile": [
        "50687617730",
        "7a2a71eaf033c55960d4bed532b23e6e42454024",
        "d918ae08b2c4b2aab19b6591d415169b1bc7bb344bb83148ec63a046dc1a9a4e",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "strict-carryrace": [
        "50687627071",
        "16e15fb77782f5b6843de04b1904ddd17c8e7765",
        "943f0a865de17c8ca1131d82740dc9a24eeced88c4801ccadc4644a147d7b344",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "strict-carryfliprace": [
        "50687634784",
        "bbc4bc397e6f4ef742a33816267395505fda4564",
        "58bbd9cefa3b3d92d0a64498c616585e37cb03490bcf91c8611c843ad9146048",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "strict-carrybase": [
        "50687644583",
        "6e12188d6e8d6316494a3cc2e2d715968815f94a",
        "e3bf6b2143a595ca34a7ba39862f584a87903c542c7ab26fcaa2d86eb39d686f",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "strict-carryflipbase": [
        "50687652655",
        "82d023477a8710b9fb755de33bfb19a368f86d69",
        "49ab3d0c6f65737d36b8f38014bc949d1e98f2d5e885cae950798b1c136e9e84",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "manual-carrytile": [
        "50687676358",
        "2fbf56d54a7081ddd627018d7bb16c4f4536ff57",
        "f888ba37e85cdb259c60728a44e3f205e0976deab174b49fa7bea835934fe5ec",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "manual-carryfliptile": [
        "50687688244",
        "1aba91f8c3bffc48fb12be7b355e218cf4e2e085",
        "8a4eeb0e3886e11b132723196d1e972e9774dfd9f8478dcb8a75d505174ec35a",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "manual-carryrace": [
        "50687699338",
        "cfb939cbc72b4413c53cef8169f02eefc2b96f38",
        "e882ff9d7298acd8c3e1c38d81e26f155dbc98682f70ecac2803bab044ad17d1",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "manual-carryfliprace": [
        "50687711589",
        "2a070f23f89b3068c98d7bcebd14f3dba1d2e72e",
        "48d55a6cffae7e98ee874ec4e41deb5288c25d4a0439ed868557ba00c590c672",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "manual-carrybase": [
        "50687718423",
        "835f90836c1cf1f5daab97ce4831e7c128e8f0a3",
        "c4ab2f6624512fa2e7870843056e647a1db3ff750d247125e7f965a0ceb5812b",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "manual-carryflipbase": [
        "50687729700",
        "ec8361c85e6dc8e17d980d920b12ed925cfda9e5",
        "cf7160212fe8f76b5c40e36f6c7106bfc6f25f6489e09ac7d32d1cba653ceefb",
        "77ea242df4d6ad5bfccbbcb633663f677a0ec6cc",
    ],
    "strict-carryjoint": [
        "50653359508",
        "bf1b697484e9e49af0722b66f912d793d34f270e",
        "e0feb422413afb663c9ed72becfa5cf43bf25f4a018fbf69e544d96d37da887a",
        "3c70553815b282dca021cb1d7f7e2134798f95bd",
    ],
    "strict-carryflipjoint": [
        "50653364733",
        "6bc6472e31d789d3e2af12ac6e626439df23a256",
        "d9a5b735519af96ec07818d07611f2c206acf4a60cd8dea3a7d44104a1f162f4",
        "3c70553815b282dca021cb1d7f7e2134798f95bd",
    ],
    "strict-carryjoint60": [
        "50653368208",
        "9cf33527152c4a5068cd9df4fac92d8f867bfb5b",
        "1b41c373a31898588be1216c24305b8ddec555cea65e42190d1dee5f3fc7a6ea",
        "3c70553815b282dca021cb1d7f7e2134798f95bd",
    ],
    "strict-carryflipjoint60": [
        "50653373578",
        "cc5b3b67b3b61b69abbda300237339dbb17f4d6b",
        "eb7e2be0c611c322e7595b860873494e20b8f1bb86782355a7d728442e1fbe6c",
        "3c70553815b282dca021cb1d7f7e2134798f95bd",
    ],
    "carryjoint60": [
        "50644851019",
        "6c686f7ca1a31b1f638585b61abd0221292f1629",
        "5cced90736bea066946d689156c43082ab8a49df00129a6d446b5837b88cc21d",
        "86056c2c11c0bc77dc125918e4b0d912d77c9474",
    ],
    "carryflipjoint60": [
        "50644865409",
        "9af1441ddbcce546a3a15cd0abbe490e169f8034",
        "a2081f330c2f7438bc67a65fa9d6c9588c2a40528712521ba3dd41e00b970440",
        "86056c2c11c0bc77dc125918e4b0d912d77c9474",
    ],
    "carryjoint": [
        "50642535953",
        "ea09e1b6568011f6f99b3e8ff04cc0f905a88677",
        "df98d0dbcf1c06e651f2cd2e6f9cd4994ee24eeeaa47c21c82189cc6d96c37e8",
        "d8c48d075db710e0a3f8f4eb9b6a835f6d92039a",
    ],
    "carryflipjoint": [
        "50642580903",
        "e9cecc1207f90c59f940c69a570b557337e5e041",
        "d0d82e7a9fa8d124652ea832a29d11e3db994f2ed48534e322d490bdd529ed74",
        "d8c48d075db710e0a3f8f4eb9b6a835f6d92039a",
    ],
    "carryspan": [
        "50604623809",
        "0bcfd8a576f9a2d13788a93e5a49b24b1f95aaad",
        "8992c08a993e95063da091edd2cf4707484bea92433827965b2de012e7443215",
        "887245caed00d213c44302d24b887785a48be266",
    ],
    "carryflipspan": [
        "50604841372",
        "3d7c02cc8b83e4be7ab524bcf9edd48c1cfddbdf",
        "a493bc863a15450266ba668bad8459ebc1acda91bf2847c8e135d2dc7ef66594",
        "2f143c3cb029ffaea00d0ddbb41c3f5e7d420c84",
    ],
    "carryspace": [
        "50604636522",
        "3e5a6fe7aba0c4a101084f2188172e2bd436b891",
        "de29e095922380beafd9714ce71f5ea0f8b2922e90c2c0d27553885e3dc2a8ef",
        "887245caed00d213c44302d24b887785a48be266",
    ],
    "carryflipspace": [
        "50604874606",
        "797d0bd8ba30ca477882184ebe673f2e3f79bc60",
        "2f89a5a783ea65fc6021466bb10f0a6bbb1a5a82a8662fdfb293ea620bb3179a",
        "2f143c3cb029ffaea00d0ddbb41c3f5e7d420c84",
    ],
}
STORE = collect.HERE / "carry"
FILES = ("summary.json", "signals.csv", "exact.csv")
GROUPS = ("data", "arithmetic", "bypass", "bit31", "taps", "clocks")


def load(mode, record=False, fetch=False, raw=False):
    run, sha, expected, source = PINS[mode]
    prefix = carry.PREFIX + mode + "/"
    root = STORE / mode
    stage = carry.PROTOCOL
    if record:
        receipt, evidence = archives.seal(run, sha, stage)
    else:
        receipt = json.loads((root / "receipt.json").read_bytes())
        if fetch or raw:
            evidence = archives.raw(receipt, stage, fetch)
    entry = archives.check(receipt, stage)
    require(
        receipt["pin"] == {"run": run, "commit": sha, "manifest_sha256": expected}
        and entry["head_sha"] == source
        and set(entry["files"]) == {prefix + x for x in FILES},
        "unrecognized load run",
    )
    if record:
        root.mkdir(parents=True, exist_ok=True)
        path = root / "receipt.json"
        if not path.exists():
            with path.open("xb") as f:
                f.write(formatted(receipt))
        require(path.read_bytes() == formatted(receipt), "receipt collision")
    values = {}
    for name in FILES:
        compress = name.endswith(".csv")
        dest = root / (name + (".gz" if compress else ""))
        if record and not dest.exists():
            raw_value = evidence[prefix + name]
            with dest.open("xb") as f:
                f.write(
                    gzip.compress(raw_value, compresslevel=6, mtime=0)
                    if compress
                    else raw_value
                )
        data = dest.read_bytes()
        v = gzip.decompress(data) if compress else data
        require(digest(v) == entry["files"][prefix + name], "changed load report")
        if record or fetch or raw:
            require(evidence[prefix + name] == v, "source difference")
        values[name] = v
    return values


def verify(mode, files):
    result = json.loads(files["summary.json"])
    _, folder, _ = extract.stage(mode)
    receipt = (folder / (extract.STAGE + ".json")).read_bytes()
    require(
        digest(receipt) == extract.PINS[mode]
        and result["source"] == json.loads(receipt)["pin"]["commit"]
        and result["mode"] == mode
        and result["plan"] == carry.protocol(mode)
        and digest((collect.HERE / "carry-plan.md").read_bytes()) == carry.PLAN
        and result["physical"] is result["approved"] is False
        and result["units"] == "1e-24 F"
        and result["paths"] == 12 * (carry.bank_width(mode) + 16)
        and result["diodes"] == 2 * carry.ANTENNAS[carry.original(mode)]
        and set(result["controls"]) == {"gate", "width", "swap"},
        "unexpected interpretation",
    )
    rows, intervals = [
        list(csv.DictReader(io.StringIO(files[k].decode())))
        for k in ("exact.csv", "signals.csv")
    ]
    labels = [r["net"] for r in rows]
    require(
        sorted(set(labels)) == labels
        and len(rows)
        == len(intervals)
        == len({r["spice_node"] for r in intervals})
        == result["nets"],
        "wire bijection",
    )
    groups = {k: set() for k in GROUPS}
    delta = {}
    for exact, band in zip(rows, intervals, strict=True):
        name = exact["net"]
        require(name == band["signal"], "wire order")
        a, b = Fraction(exact["bare"]), Fraction(exact["filler"])
        d = b - a
        delta[name] = d
        require(
            a >= 0
            and b >= 0
            and d == Fraction(exact["difference"])
            and exact["direction"] == rational.sign(d),
            "exact sign",
        )
        for key, value in (("bare", a), ("filler", b)):
            rational.check(band, key, value)
        require(
            int(band["filler_change_lo"]) <= d <= int(band["filler_change_hi"]),
            "interval sign",
        )
        for group in GROUPS:
            require(
                exact[group] in ("0", "1") and exact[group] == band[group],
                "membership mismatch",
            )
            if exact[group] == "1":
                groups[group].add(name)
    require(
        groups["data"] == groups["arithmetic"] | groups["bypass"]
        and groups["bit31"] <= groups["data"]
        and set.union(*groups.values()) == set(labels),
        "group counts",
    )
    for group, nets in groups.items():
        block = result["populations"][group]
        peak = max(abs(delta[n]) for n in nets)
        require(
            block["count"] == len(nets)
            and block["directions"]
            == dict(Counter(rational.sign(delta[n]) for n in nets))
            and block["maximum"] == str(peak)
            and block["maximizers"] == sorted(n for n in nets if abs(delta[n]) == peak),
            "incorrect group counts",
        )
    require(
        result["overlap"]
        == {
            a + " / " + b: len(groups[a] & groups[b])
            for a in groups
            for b in groups
            if a < b
        },
        "overlap",
    )
    primary = result["populations"]["data"]
    require(
        result["two_signs"] is ({"higher", "lower"} <= set(primary["directions"])),
        "forecast",
    )
    print(
        mode,
        primary["count"],
        "result wires",
        primary["directions"],
        round(float(Fraction(primary["maximum"])) / 1e9, 6),
        "fF peak",
        flush=True,
    )
    return result


def rebuild(mode, files, fetch=False):
    # The first receipts archive the two CSVs and summary. Recompute the
    # projection from the original GDS-derived SPICE texts and gate graph.
    cert = carry.build(mode, fetch)
    pnl, receipt, info = carry.source(mode)
    packet = gzip.decompress(collect.packed(cert))
    require(
        len(packet) <= 64 * 1024 * 1024, "separate compact projections before archiving"
    )
    actual = carry.solve(mode, json.loads(packet), pnl, info, receipt)
    require(actual == files, "independent rebuild changed a wire")
    out = carry.OUT / mode
    out.mkdir(parents=True, exist_ok=False)
    with (out / "network.json").open("xb") as target:
        target.write(packet)
    print(
        "::notice title=Rebuilt network::",
        mode,
        digest(packet),
        len(packet),
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--rebuild", choices=PINS)
    args = cli.parse_args()
    for mode in [args.rebuild] if args.rebuild else PINS:
        try:
            material = load(mode, args.record, args.fetch, args.raw)
            verify(mode, material)
            if args.rebuild:
                rebuild(mode, material, args.fetch)
        except Exception as err:
            print(
                "::error title=Wire audit::",
                mode,
                type(err).__name__,
                " ".join(str(err).split())[-490:],
                flush=True,
            )
            raise
