"""Release and replay a separate local product screen without machine-specific paths."""

import argparse
import json
import re
from collections import defaultdict

from . import io, issue, logic, truth
from .sources import DATA, LABELS, dump, need, put, sha

MACHINE = DATA / "macos"
LOCAL_PIN = "5849d07ec6e9c411335c82481aed3753a7a127aecd55463de7c9f0430a7bbf01"
RAW = "d16d2b781d8630f0f0f99257a1614fe409c7c20cde8d4d74eb807e045cb6b15e"


def portable(files):
    output = {}
    replacements = {}
    for k, text in files.items():
        changed, n = re.subn(
            r'/Users/[^:"|\n]+?/oss-cad-20261025/\b',
            "oss-cad-20261025/",
            text,
        )
        need(
            not re.search(
                r"/(?:Users|home|private|Volumes|var/folders)/|[A-Za-z0-9_.-]+@[a-zA-Z0-9]+[.]",
                changed.replace(
                    "Claire Xenia Wolf <claire@yosyshq.com>", "Yosys copyright"
                ),
            ),
            "local path or contact",
        )
        output[k] = changed
        if n:
            replacements[k] = n
    need("ice.json" in replacements, "expected compiler paths")
    return output, replacements


def publish():
    origin = io.RECORDS / "logic.json"
    need(sha(origin.read_bytes()) == RAW, "unknown run")
    summary = json.loads(origin.read_bytes())
    need(summary["programs"] == sha(issue.SOURCE.read_bytes()), "different sources")
    manifest = {}
    for k in LABELS:
        name = io.filename("logic", k)
        buf = (io.RECORDS / name).read_bytes()
        meta, contents = io.decode("logic", k, buf)
        observation = summary["rows"][k]["observation"]
        need(
            sha(contents["ice.json"].encode()) == observation["ice_sha256"]
            and summary["rows"][k]["success"] is True,
            "local raw provenance",
        )
        files, n = portable(contents)
        digest = sha(files["ice.json"].encode())
        dest = io.encode("logic", k, meta, files)
        put(MACHINE / name, dest)
        manifest[k] = {
            "original": sha(buf),
            "posted": sha(dest),
            "ice_portable": digest,
            "replacements": n,
        }
    put(MACHINE / "logic.json", origin.read_bytes())
    put(MACHINE / "paths.json", dump(manifest))
    print("LOCAL_PIN", sha(dump(manifest)), flush=True)


def structure(files):
    """A strict ordered cone signature. Different signatures can still be equivalent."""
    top = json.loads(files["ice.json"])["modules"]["wrapper"]
    ports = truth.interface(top, True)
    labels = {n: tag + str(i) for tag in ("a", "b") for i, n in enumerate(ports[tag])}
    names = {"0": "0", "1": "1"}
    graph = {}
    outputs = {}
    for cell in top["cells"].values():
        t = cell["type"]
        c = truth.scalar(cell)
        if t == "SB_DFF":
            if c["D"] in labels:
                names[c["Q"]] = labels[c["D"]]
            else:
                outputs[c["Q"]] = c["D"]
        elif t == "SB_CARRY":
            graph[c["CO"]] = ("carry", [c[p] for p in ("I0", "I1", "CI")])
        elif t == "SB_LUT4":
            graph[c["O"]] = (
                cell["parameters"]["LUT_INIT"],
                [c["I" + str(i)] for i in range(4)],
            )
        else:
            need(t == "$scopeinfo" and not c, "primitive")

    def value(w):
        if w not in names:
            title, args = graph.pop(w)
            names[w] = sha(dump([title, *[value(x) for x in args]]))
        return names[w]

    return sha(dump([value(outputs[w]) for w in ports["y"]]))


def aliases(labels):
    names = defaultdict(list)
    for k, v in labels.items():
        names[v].append(k)
    return [x for x in names.values() if len(x) > 1]


def replay(admit=False, verify_sources=False, fetch=False):
    origin = MACHINE / "logic.json"
    references = MACHINE / "paths.json"
    need(
        sha(origin.read_bytes()) == RAW
        and (
            sha(references.read_bytes()) == LOCAL_PIN or (admit and LOCAL_PIN is None)
        ),
        "local manifest",
    )
    book = json.loads(origin.read_bytes())
    refs = json.loads(references.read_bytes())
    original = issue.verified(fetch=fetch) if (fetch or verify_sources) else None
    sources = issue.check(original)["source"]
    need(
        book["physical"] is book["approved"] is False
        and book["programs"] == sha(issue.SOURCE.read_bytes())
        and set(refs) == set(book["rows"]) == set(sources),
        "different scope",
    )
    generic = {}
    signatures = {}
    for k, row in book["rows"].items():
        ref = refs[k]
        b = (MACHINE / io.filename("logic", k)).read_bytes()
        need(sha(b) == ref["posted"], "altered raw archive")
        m, files = io.decode("logic", k, b)
        expected = row["observation"]
        # The original byte digest changes when cell library paths are shortened.
        # The route and gate calculations must match in every other field.
        need(
            row["success"] is m["success"] is True
            and m["source"] == expected["source"] == sources[k],
            "source",
        )
        if original is not None:
            result = logic.inspect(k, original[k], files)
            need(
                result == dict(expected, ice_sha256=ref["ice_portable"]),
                "different complete product report " + k,
            )
        else:
            result = truth.logic(files)
            required = {
                key: expected[key] for key in ("generic", "ice", "seeds", "route_ps")
            }
            need(
                result == dict(required, ice_sha256=ref["ice_portable"])
                and expected["swapped"] == expected["stimuli"] == 65536
                and "PASS 65536 products in both orders"
                in files["products.log"].splitlines(),
                "different product grid " + k,
            )
        signatures[k] = structure(files)
        generic[k] = result["generic"]["fingerprint"]
    print(
        "logic",
        len(generic),
        "aliases",
        aliases(generic),
        "FPGA ordered cones",
        len(set(signatures.values())),
        aliases(signatures),
    )
    return book, signatures


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--publish", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--sources", action="store_true")
    a = p.parse_args()
    if a.publish:
        publish()
    replay(a.publish, a.sources, a.fetch)
