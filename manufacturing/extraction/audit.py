"""Check saved extraction responses and controls, without a process kit or extractor."""

import json
import re
from collections import Counter
from decimal import Decimal

from manufacturing.records import REV, digest, formatted, require

from . import full, macro, network, pairs, repeat
from .probe import HERE, LAYERS, MAGIC, PINS, fixture

FIXTURES = "82e0bd50365408f4cb57e00ac4872a0b8088c8691febd2ff8bc81283a6d6f985"


STACK = "9fed42ad47cf827f25c14b6931b7d66af1fdc7d8e21f86e6d46980df780b547e"
MACRO = "d4797401c3cfaf899722e7b9082a00a7545abc9271e0742b189c1861adb46661"
COUNTS = "8b878916a3c9e5696247d86cc812a864698e6a1d2af97c7cc4b034abcb5bd493"


def saved(stem, pin):
    doc = (HERE / (stem + ".json")).read_bytes()
    obj = json.loads(doc)
    require(formatted(obj) == doc and digest(doc) == pin, "changed " + stem)
    return obj


def metadata(data):
    require(
        data["physical"] is data["authorization"] is False
        and data["technology"] == PINS
        and data["revision"] == REV
        and data["tool"] == MAGIC,
        "wrong scope",
    )


def fixtures(data):
    metadata(data)
    require(
        data["mode"] == "public_magic_pex_fixture"
        and data["plan"] == digest((HERE / "plan.md").read_bytes()),
        "wrong fixture plan",
    )
    expected = {
        str(n) + "-" + kind for n in LAYERS for kind in ("bare", "filler", "drawing")
    }
    results = data["result"]
    require(expected == set(results), "incomplete fixture grid")
    counts = {}
    for n in LAYERS:
        variants = {}
        for kind in ("bare", "filler", "drawing"):
            result = results[str(n) + "-" + kind]
            require(
                result["gds"] == digest(fixture(n, kind))
                and result["diagnostic_messages"] == 2
                and result["mos_count"] == 0,
                "different fixture or log",
            )
            rows = result["sample"]
            network = result["detailed"]
            require(
                network == sorted(network)
                and rows == sorted(rows)
                and digest(formatted(network)) == result["spice_cap_sha256"]
                and digest(formatted(rows)) == result["extraction_sha256"]
                and Counter(x.split()[0] for x in rows) == result["ext_counts"]
                and len(network) == result["capacitors"] > 0,
                "inconsistent capacitor record",
            )
            nodes = {
                r.split()[1].strip('"'): r.split()
                for r in rows
                if r.startswith("node ")
            }
            require(
                len(nodes)
                == result["ext_counts"]["node"]
                == (2 if kind == "bare" else 22)
                and {"LOW", "HIGH"} <= nodes.keys(),
                "fixture nodes",
            )
            for line in network:
                x, y, c, *suffix = line.split()
                require(
                    x != y
                    and {x, y} <= nodes.keys() | {"sub"}
                    and re.fullmatch(r"([0-9]+(\.[0-9]+)?)f", c)
                    and Decimal(c[:-1]) > 0
                    and suffix in ([], [";", "**FLOATING"]),
                    "invalid capacitance entry",
                )
            added = [
                fields for name, fields in nodes.items() if name not in ("LOW", "HIGH")
            ]
            require(
                all(v[6].endswith("fill") == (kind == "filler") for v in added),
                "wrong datatype interpretation",
            )
            if kind == "filler":
                require(
                    all(v[2:4] == ["0", "0"] for v in added), "unexpected node response"
                )
            variants[kind] = network
        bare = variants["bare"]
        drawn = variants["drawing"]
        require(
            variants["filler"] == bare
            and len(bare) == (2 if n == 126 else 3)
            and len(drawn) == len(bare) + 79
            and drawn != bare,
            "capacitor sensitivity changed",
        )
        counts[n] = [len(variants[k]) for k in ("bare", "filler", "drawing")]
    return counts


def routed(data, counts):
    """Cross-check nine views with placement manifests and multiset receipts."""
    metadata(data)
    panel = data["result"]
    require(
        data == macro.record(panel) and set(panel) == set(counts) == set(macro.CASES),
        "wrong macro study",
    )
    total = 0
    for name, row in panel.items():
        r = macro.reference(name)
        added = r["insert"]["length"] // 64
        names = {"M2": "m2fill", "M3": "m3fill", "M4": "m4fill", "TM1": "m5fill"}
        islands = {names[k]: v["count"] for k, v in r["layers"].items()}
        require(
            added == sum(islands.values()) > 0
            and set(row) == set(full.VARIANTS)
            and row["bare"]["gds"] == r["original"]
            and row["filler"]["gds"] == r["diagnostic"]
            and set(counts[name]) == {"drawing", "filler"},
            "macro identities",
        )
        base = row["bare"]
        for tag in ("gds", "spice_cap_sha256", "extraction_sha256", "values_sha256"):
            digests = {z[tag] for z in row.values()}
            require(
                len(digests) == 3
                and all(re.fullmatch(r"[a-f0-9]{64}", d) for d in digests),
                "distinct digests required",
            )
        for kind, x in row.items():
            filled = kind == "filler"
            ext = x["ext_counts"]
            require(
                set(ext) == {"port", "node", "cap", "merge", "substrate"}
                and ext["node"]
                == base["ext_counts"]["node"] + (0 if kind == "bare" else added)
                and all(
                    ext[k] == base["ext_counts"][k] > 0
                    for k in ("port", "merge", "substrate")
                )
                and ext["cap"] > 0
                and x["node_types"] == (islands if filled else {})
                and x["fill_terms"] == ({"zero": added} if filled else {}),
                "lost islands or changed hierarchy",
            )
            require(
                x["diagnostic_messages"] == 6
                and x["mos_count"] == 0
                and len(x["sample_values"]) == 4
                and x["detailed"] == x["sample"] == []
                and set(x["signs"]) == {"zero", "positive"}
                and min(x["signs"].values()) > 0
                and sum(x["signs"].values()) == x["capacitors"]
                and x["elements"] == {"C": x["capacitors"], "X": base["elements"]["X"]}
                and x["elements"]["X"] > 0,
                "macro counts",
            )
            total += x["capacitors"]
            if kind != "bare":
                delta = counts[name][kind]
                require(
                    set(delta) == {"value", "network"}
                    and delta["value"][1] >= delta["network"][1],
                    "intersection order",
                )
                for left, common, right in delta.values():
                    require(
                        min(left, common, right) > 0
                        and left + common == base["capacitors"]
                        and right + common == x["capacitors"],
                        "lost multiplicity",
                    )
        require(
            row["drawing"]["capacitors"]
            > base["capacitors"]
            > row["filler"]["capacitors"]
            and row["drawing"]["signs"]["positive"]
            > base["signs"]["positive"]
            > row["filler"]["signs"]["positive"],
            "different sign pattern",
        )
    require(total == 3703311, "total panel size")
    return total


def retry():
    doc = saved(
        "retry", "286055f735695495e3f87a3dd75091c0ad16a062541a0435d00a54a44769a884"
    )
    previous = saved("macro", MACRO)["result"]
    matching = repeat.check_panel(doc)
    changes = {}
    for name in full.MACROS:
        delta = []
        for kind in full.VARIANTS:
            row = matching[name][kind]
            require(row["original_strict"] is False, "lost strict mismatch")
            delta.append(
                row["ext_counts"]["cap"] - previous[name][kind]["ext_counts"]["cap"]
            )
        changes[name] = delta
    require(
        changes
        == {
            "sv1": [-1, 3, -1],
            "toggle_area": [7, -12, -12],
            "accumulator_area": [6, -7, -24],
        },
        "changed intermediate discrepancy",
    )
    return changes


def main():
    full.bound()
    source = saved("probe", FIXTURES)
    print("Magic fixture counts, bare / filler / drawing", fixtures(source))
    require(
        network.table(source, saved("stack", STACK))
        == (HERE / "networks.csv").read_bytes(),
        "changed reduced circuit table",
    )
    print("PASS 27 EXT/SPICE fixtures, dual elimination and terminal charge checks")
    total = routed(saved("macro", MACRO), saved("counts", COUNTS))
    print(f"PASS nine macro receipts accounting for {total} raw entries")
    print(
        "Preserved failed strict check, nine matched SPICE exports. EXT count changes",
        retry(),
    )
    twins=pairs.verify()
    print("Checked",len(twins),"pairs of extractions and",sum(k[-1] for k in twins.values()),"different printed EXT endpoint sums")
    print("No post-fill delay or energy evidence. HOLD.")


if __name__ == "__main__":
    main()
