"""Offline checks of four original GitHub Actions archives on the main branch.

Only bounded, named regular responses enter the data readers. Nothing in
the archives is executed. The independent model readers rebuild the byte
predictions from the operands and compare the decompressed observations.
"""

import argparse
import io
import zipfile
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import responses

HOME = Path(__file__).resolve().parent / "records/replays"
REVISION = "7385a370976386c4177002c293b8e5119f226115"
RUNS = {
    "fpga": {
        "run": "52139702111",
        "id": 17987882922,
        "sha256": "ca9efb0fca35e1de90ef01c5d8419772893674b28f176506f3bf6052d158f35c",
        "bytes": 714367,
    },
    "matched": {
        "run": "52139863641",
        "id": 17989142531,
        "sha256": "00cb59f04476a71225771d9cad9473554da9966acbe2bae0b7e5e982c0d33925",
        "bytes": 504972,
    },
    "transfer": {
        "run": "52139930657",
        "id": 17988263286,
        "sha256": "d1804a9cff78cce4204644432c14936771dcfda3bcb22ef745fa747bf52d8ab6",
        "bytes": 639948,
    },
    "six": {
        "run": "52139964706",
        "id": 17988254418,
        "sha256": "3386d2ac738219211fb47c51ac53d770758b8651540f89060ede832fa97dfe27",
        "bytes": 1915203,
    },
}
PREFIX = "carryline-reports/"
COUNTS = {"six": 9917748, "transfer": 3276396, "matched": 3919104, "fpga": 3198312}


def read(group, base=HOME):
    require(group in RUNS, "unknown job")
    pin = RUNS[group]
    source = base / (group + ".zip")
    require(
        source.stat().st_size == pin["bytes"] and not source.is_symlink(),
        "file size or type",
    )
    raw = source.read_bytes()
    require(digest(raw) == pin["sha256"], "archive digest")
    names = {
        name
        for mode in responses.inventory(group)[0]
        for _, name in responses.pairs(group, mode)
    }
    names.add("summary.json")
    with zipfile.ZipFile(io.BytesIO(raw)) as package:
        require(
            set(package.namelist()) == {PREFIX + k for k in names}
            and len(package.infolist()) == len(names)
            and sum(i.file_size for i in package.infolist()) < 32 * 1024**2,
            "archive inventory",
        )
        return {k: package.read(PREFIX + k) for k in names}


def compare(group, files, local):
    """A different simulator version can give the same bit trace."""
    count = 0
    for mode in responses.inventory(group)[0]:
        folder = local / group / mode if group in ("six", "transfer") else local / mode
        for key, published in responses.pairs(group, mode):
            if key.endswith(".z"):
                other = (folder / key).read_bytes()
                observed = zlib.decompress(files[published])
                instance = zlib.decompressobj()
                raw = instance.decompress(other, len(observed) + 1)
                require(
                    instance.eof and not instance.unused_data and raw == observed,
                    "different local stream " + mode + "/" + key,
                )
                if key != "pins.hex.z":
                    count += len(raw)
    require(count == COUNTS[group], "comparison size")
    return count


def inspect(group, base=HOME, *, full=False):
    files = read(group, base)
    summary = responses.overview(
        group, {k: v for k, v in files.items() if k != "summary.json"}
    )
    require(
        formatted(summary) == files["summary.json"]
        and summary["response_bytes"] == COUNTS[group],
        "simulation receipt",
    )
    if full:
        require(responses.replay(group, files) == summary, "functional replay")
    return files


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--group", choices=RUNS)
    cli.add_argument(
        "--full",
        action="store_true",
        help="run all independent readers, including the matching Liberty checks for mapped gates",
    )
    cli.add_argument(
        "--compare",
        type=Path,
        help="compare original outputs from a fresh local simulation of one group",
    )
    opt = cli.parse_args()
    if opt.compare and not opt.group:
        cli.error("--compare requires one group")
    for group in [opt.group] if opt.group else RUNS:
        files = inspect(group, full=opt.full)
        if opt.compare:
            compare(group, files, opt.compare)
        print(
            group,
            RUNS[group]["run"],
            COUNTS[group],
            "simulated response bytes",
            "replayed" if opt.full else "hash checked",
            "and independently compared" if opt.compare else "",
            flush=True,
        )
    print("No board or silicon measurements. HOLD.")


if __name__ == "__main__":
    main()
