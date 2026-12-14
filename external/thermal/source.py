"""Inspect public dataset axes only, with no access to measured counter values."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "build/thermal"
LOCK = "ef175331a58f0991c50af19143d1995e5ffbbb79c53c7e38c33056d15a38090f"
AXES = (
    "evaluation_times",
    "board_serialnumbers",
    "temperatures",
    "ro_ids",
    "repetitions",
)
NAMES = ("LEFT-LOWER", "LEFT-UPPER", "RIGHT-LOWER", "RIGHT-UPPER")


def catalog():
    raw = (HERE / "catalog.json").read_bytes()
    require(digest(raw) == LOCK, "altered catalog")
    meta = json.loads(raw)
    require(tuple(meta["files"]) == NAMES, "wrong bitstream population")
    for v in meta["files"].values():
        blob = (
            "version https://git-lfs.github.com/spec/v1\noid sha256:"
            + v["sha256"]
            + "\nsize "
            + str(v["bytes"])
            + "\n"
        ).encode()
        oid = hashlib.sha1(f"blob {len(blob)}\0".encode() + blob).hexdigest()
        require(oid == v["pointer"], "pointer disagreement")
    return meta


def verify_file(path, row):
    require(
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size == row["bytes"],
        "byte count",
    )
    with path.open("rb") as f:
        require(
            hashlib.file_digest(f, "sha256").hexdigest() == row["sha256"], "file hash"
        )


def retrieve(folder, fetch=False):
    meta = catalog()
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    errors = {}
    for key, row in meta["files"].items():
        target = folder / (key + ".hdf5")
        if fetch and not target.exists():
            url = (
                "https://media.githubusercontent.com/media/"
                + meta["source"]
                + "/"
                + meta["commit"]
                + "/"
                + row["path"]
            )
            p = target.with_suffix(".part")
            require(not p.exists(), "choose a new folder")
            status = subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--proto",
                    "=https",
                    "--location",
                    "--max-time",
                    "300",
                    "--retry",
                    "2",
                    "--max-filesize",
                    str(row["bytes"]),
                    "--output",
                    str(p),
                    "--write-out",
                    "%{http_code}",
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=990,
                check=False,
            )
            if status.returncode:
                errors[key] = {
                    "download": status.returncode,
                    "http": int(status.stdout.strip() or 0),
                }
                continue
            try:
                verify_file(p, row)
            except ValueError:
                errors[key] = {"unverified_bytes": p.stat().st_size}
                continue
            p.rename(target)
        if not target.exists():
            errors[key] = {"absent": True}
            continue
        verify_file(target, row)
        paths[key] = target
    return paths, errors


def inspect(path):
    import h5py
    import numpy as np

    with h5py.File(path, "r") as f:
        # Shape and dtype are metadata. Never slice the counter dataset here.
        counter = f["data/ro_counts"]
        info = {
            "data_shape": list(counter.shape),
            "counts_dtype": str(counter.dtype),
            "axes": {},
            "placements": {},
        }
        boards = None
        for name in AXES:
            series = f["axis/" + name]
            report = {"shape": list(series.shape), "dtype": str(series.dtype)}
            if series.ndim == 1 and 0 < len(series) <= 10_000:
                a = series[:]
                labels = [str(x) for x in a]
                report["unique"] = len(set(labels))
                if name == "board_serialnumbers":
                    boards = labels
                if name in ("evaluation_times", "temperatures") and len(a) <= 10:
                    report["values"] = [str(x) for x in a]
                if name in ("ro_ids", "repetitions") and np.issubdtype(
                    a.dtype, np.number
                ):
                    report["ends"] = [str(x) for x in (a[0], a[-1], a.min(), a.max())]
            info["axes"][name] = report
        for k in ("slice_types", "x_coordinates", "y_coordinates"):
            node = f.get("placement/" + k)
            info["placements"][k] = list(node.shape) if node is not None else None
    return info, boards


def frame(folder, fetch):
    paths, missing = retrieve(folder, fetch)
    rows = {}
    seen = {}
    for k, path in paths.items():
        try:
            rows[k], seen[k] = inspect(path)
        except (KeyError, TypeError, ValueError, OSError, RuntimeError) as e:
            missing[k] = {"schema_error": type(e).__name__}
    complete = tuple(rows) == NAMES and not missing
    aligned = complete and all(
        a and len(set(a)) == len(a) == 50 and set(a) == set(seen[NAMES[0]])
        for a in seen.values()
    )
    return {
        "schema": "sv-temperature-axes-v1",
        "silicon_verdict_devices": 0,
        "forecast_issued": False,
        "read_counter_values": False,
        "catalog": LOCK,
        "metadata": rows,
        "problems": missing,
        "same_50_boards": aligned,
        "complete_axes": complete,
        "approved": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--data", type=Path, default=BASE / "data")
    cli.add_argument("--save", action="store_true")
    opts = cli.parse_args()
    summary = formatted(frame(opts.data, opts.fetch))
    if opts.save:
        folder = BASE / "reports"
        folder.mkdir(parents=True, exist_ok=False)
        with (folder / "frame.json").open("xb") as stream:
            stream.write(summary)
    print(summary.decode())
