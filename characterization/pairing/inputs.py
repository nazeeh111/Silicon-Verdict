"""Fetch only the schematics, models and timing tables in our public manifest."""

import argparse
import hashlib
import json
import re
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT = ROOT / "build/sv-conditioned-pdk-v1"
UPSTREAM = (
    "google/skywater-pdk-libs-sky130_fd_pr",
    "google/skywater-pdk-libs-sky130_fd_sc_hd",
)


def check(ok, problem):
    if not ok:
        raise ValueError(str(problem))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def inputs(root=DEFAULT, fetch=False, *, extra=False):
    manifest = HERE / ("transfer/devices.json" if extra else "inputs.json")
    lock = json.loads(manifest.read_bytes())
    check(sorted(lock) == sorted(UPSTREAM), "Unexpected source")
    loaded = {}
    for repo, record in lock.items():
        rev = record["rev"]
        check(re.fullmatch("[0-9a-f]{40}", rev), rev)
        for path, expected in record["files"].items():
            check(
                re.fullmatch(r"(?:cells|models)/[A-Za-z0-9_./]+", path)
                and ".." not in path
                and re.fullmatch("[0-9a-f]{40}", expected),
                path,
            )
            name = Path(path).name
            check(name not in loaded, "Duplicate input name")
            target = root / name
            check(not target.is_symlink(), name)
            if not target.exists():
                if not fetch:
                    raise FileNotFoundError(f"Run inputs.py --fetch for {name}")
                url = f"https://raw.githubusercontent.com/{repo}/{rev}/{path}"
                with urllib.request.urlopen(url, timeout=60) as response:
                    data = response.read(3_000_001)
                    check(response.status == 200 and len(data) <= 3_000_000, url)
                check(blob(data) == expected, f"Unexpected contents at {url}")
                root.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as f:
                    f.write(data)
            data = target.read_bytes()
            check(blob(data) == expected, f"Unexpected cached input {name}")
            loaded[name] = data.decode("utf8")
    return loaded


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--cache", type=Path, default=DEFAULT)
    cli.add_argument(
        "--extra", action="store_true", help="also include transfer corners"
    )
    options = cli.parse_args()
    result = inputs(options.cache, options.fetch)
    if options.extra:
        more = inputs(options.cache, options.fetch, extra=True)
        check(not result.keys() & more.keys(), "Overlapping filenames")
        result.update(more)
    print(
        "Verified",
        len(result),
        "SKY130 sources,",
        sum(len(x) for x in result.values()),
        "characters.",
    )
