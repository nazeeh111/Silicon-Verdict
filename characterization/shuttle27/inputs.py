"""Retrieve pinned public 27a simulation files and compare the two technology inputs."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha1
from pathlib import Path

from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "build/carrier27"
DATA = BASE / "sources"
MANIFEST = HERE / "inputs.json"
PIN = "3d455e25b2b1c3ec58416fa27fb6c229416c3b38f9566e086d2685ac1a8982e5"
OLD = HERE.parent / "cmos5l.json"
CFG = "ihp-sg13cmos5l-25.yaml"
GDS_MAP = "pdk/ihp-sg13cmos5l/libs.tech/klayout/tech/sg13cmos5l.map"
TECH = "lef/sg13cmos5l_tech.lef"
SIZE = "tools/tech/ihp-sg13cmos5l/tile_sizes.yaml"
TECH_RESULT = HERE / "comparison.json"


def snapshot():
    content = MANIFEST.read_bytes()
    require(digest(content) == PIN, "carrier lock changed")
    doc = json.loads(content)
    require(
        len(doc["files"]) == 56 and len(doc["repositories"]) == 4, "incomplete roster"
    )
    return doc


def verify_bytes(b, entry):
    require(
        len(b) == entry["bytes"]
        and digest(b) == entry["sha256"]
        and sha1(f"blob {len(b)}\x00".encode() + b).hexdigest() == entry["blob"],
        "different public object",
    )


def download(org, commit, path, entry):
    """Accept only the locked public bytes, whichever GitHub service answered."""
    cmd = [
        "curl",
        "-fsSL",
        "--proto",
        "=https",
        "--proto-redir",
        "=https",
        "--retry",
        "4",
        "--max-time",
        "180",
        "--max-filesize",
        str(entry["bytes"] + 10000),
    ]
    url = f"https://raw.githubusercontent.com/{org}/{commit}/{path}"
    try:
        payload = subprocess.check_output([*cmd, url], timeout=960)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        # Connection failure, timeout, incomplete transfer or HTTP error.
        # Local errors and overlarge responses must not trigger a retry.
        if isinstance(
            error, subprocess.CalledProcessError
        ) and error.returncode not in (5, 6, 7, 18, 22, 28, 52, 56):
            raise
        object_url = f"https://api.github.com/repos/{org}/git/blobs/{entry['blob']}"
        print("Reading pinned Git object", org, entry["blob"], flush=True)
        payload = subprocess.check_output(
            [*cmd, "-H", "Accept: application/vnd.github.raw+json", object_url],
            timeout=960,
        )
    verify_bytes(payload, entry)
    return payload


def one(name, entry, repos, fetch):
    k, path = name.split("/", 1)
    org, commit = repos[k]
    loc = DATA / name
    require(
        not loc.is_symlink() and loc.resolve().is_relative_to(DATA.resolve()),
        "unexpected source location",
    )
    if not loc.exists():
        require(fetch, "use --fetch to restore " + name)
        b = download(org, commit, path, entry)
        loc.parent.mkdir(exist_ok=True, parents=True)
        with loc.open("xb") as stream:
            stream.write(b)
    verify_bytes(loc.read_bytes(), entry)


@lru_cache(maxsize=2)
def sources(fetch=False):
    book = snapshot()

    def retrieve(item):
        one(*item, book["repositories"], fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(retrieve, book["files"].items()))
    return book


def compare(fetch=False):
    book = sources(fetch)
    reference = json.loads(OLD.read_bytes())
    current = book["files"]
    base = "pdk/" + reference["path"] + "/"
    different = [
        k for k, c in reference["files"].items() if current[base + k]["sha256"] != c
    ]
    require(
        different == [TECH] and len(reference["files"]) == 9, "technology comparison"
    )
    body = (DATA / (base + TECH)).read_bytes()
    marker = b"Via Via1_DC2L DEFAULT"
    left, section = body.split(marker)
    via, right = section.split(b"END Via1_DC2L")
    fragment = b"LAYER Metal1 ;\n        RECT -0.1 -0.145 0.52 0.145 ;"
    require(via.count(fragment) == 1 and b"RESISTANCE 20.0 ;" in via, "changed via")
    back = via.replace(fragment, fragment.replace(b"-0.1 ", b"-0.105 "))
    old = left + marker + back + b"END Via1_DC2L" + right
    require(digest(old) == reference["files"][TECH], "other LEF changes")
    shuttle = (DATA / "shuttle/config.yaml").read_text()
    for definition in (
        "id: 'ttihp27a'",
        "pdk: 'ihp-sg13cmos5l'",
        "top_level_macro: 'tt_ihp_wrapper'",
    ):
        require(definition in shuttle, "carrier technology")
    for step in ("verification", "gds"):
        require(
            "TT_CONFIG: " + CFG
            in (DATA / f"shuttle/.github/workflows/{step}.yaml").read_text(),
            "upstream grid",
        )
    sizes = (DATA / SIZE).read_text().splitlines()
    require('1x1: "0 0 202.08 154.98"' in sizes, "inconsistent one-tile dimensions")
    config = (DATA / "mux/cfg" / CFG).read_text()
    for item in [
        "x: 16 ",
        "y: 24 ",
        "mux_id: [ 2 ]",
        "mux_id: [ 5 ]",
        "mux_id: [ 8 ]",
        "mux_id: [ 10 ]",
    ]:
        require(item in config, "different grid")
    mapped = (DATA / GDS_MAP).read_text().splitlines()
    for layer, gds in [("Metal1", 8), ("Metal2", 10), ("Via1", 19)]:
        require(
            any(
                len(parts) == 4
                and parts[0] == layer
                and "VIA" in parts[1].split(",")
                and parts[2:] == [str(gds), "0"]
                for parts in map(str.split, mapped)
            ),
            "layer map",
        )
    return {
        "schema": "sv-carrier-27a-comparison-1",
        "inputs": PIN,
        "physical": False,
        "approved": False,
        "evidence": "source_comparison",
        "project": reference["commit"],
        "carrier": book["repositories"]["pdk"][1],
        "identical": [k for k in reference["files"] if k != TECH],
        "old": digest(old),
        "new": digest(body),
        "different": TECH,
        "via": "Via1_DC2L",
        "layer": "Metal1",
        "xlo_nm": [-105, -100],
        "line": len(left.splitlines()) + 1 + via.split(fragment)[0].count(b"\n") + 1,
        "grid": [16, 24],
        "mask": [2, 5, 8, 10],
        "size_nm": [202080, 154980],
    }


def save(file, record, body):
    content = formatted(body)
    if record:
        with file.open("xb") as stream:
            stream.write(content)
    require(content == file.read_bytes(), "evidence drift " + file.name)
    print(file.name, digest(content), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    report = compare(args.fetch)
    save(TECH_RESULT, args.record, report)
    print(report)
