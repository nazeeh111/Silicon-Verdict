"""Rehearse the full reader with artificial HDF5 panels and a known answer."""

import copy
import tempfile
from pathlib import Path

import h5py
import numpy as np

from manufacturing.records import formatted, require

from . import analysis, issue
from . import rule as r
from . import source as src


def fixture(folder, include_outcomes):
    paths = {}
    for key, (tag, w) in enumerate(r.WIDTHS.items()):
        path = folder / (tag + ".hdf5")
        boards = np.roll(np.arange(50, dtype=np.int64), 4 * key)
        assigned = r.order(boards.tolist())
        perm = np.array(r.quartets(tag)).reshape(-1)
        with h5py.File(path, "w") as f:
            f["axis/board_serialnumbers"] = boards
            f["axis/temperatures"] = np.array(r.TEMPERATURES, np.float64)
            counts = f.create_dataset(
                "data/ro_counts",
                (1, 50, 6, w, 101),
                compression="lzf",
                chunks=(1, 1, 1, w, 101),
                dtype="uint32",
                fillvalue=0,
            )
            for t, degrees in enumerate(r.TEMPERATURES):
                # A at calibration, B for each target. Regret of A is exactly 25%.
                local = [10, 11, 6, 8]
                measured = [8, 11, 10, 12]
                row = np.empty((w, 101), dtype="uint32")
                row[perm] = np.tile(local if degrees == 25 else measured, w // 4)[
                    :, None
                ]
                row[:, :10] -= 2
                row[:, -10:] += 3
                for b in (
                    assigned if include_outcomes or degrees == 25 else assigned[: r.N]
                ):
                    counts[0, b, t, :, :] = row
        paths[tag] = path
    return paths


def run():
    src.BASE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=src.BASE, ignore_cleanup_errors=True) as tmp:
        # Empty receiver endpoints would invalidate the issue if read.
        doc, _ = issue.generate(fixture(Path(tmp), False))
        issue.audit(doc)
        require(doc["issue_quality"]["zero"] == 0, "read withheld data")
        paths = fixture(Path(tmp), True)
        repeated, estimates = issue.generate(paths)
        require(
            formatted(doc) == formatted(repeated), "future values changed estimates"
        )
        corrupt = copy.deepcopy(doc)
        corrupt["commitments"][src.NAMES[0]]["55"] = "f" * 64
        try:
            analysis.score({}, corrupt, estimates)
        except ValueError as err:
            require("forecast" in str(err), "wrong failure")
        else:
            raise AssertionError("changed issue accepted")
        result = analysis.score(paths, doc, estimates)
        for record in result["summary"].values():
            methods = record["rules"]
            require(
                methods["scaled"]["wins"] == 41200
                and methods["donor"]["errors"] == 0
                and methods["local"]["reversals"] == 41200
                and methods["always_a"]["regret_pct"] == "25.000000000"
                and methods["scaled"]["versus_local"]["paired_95_pp"]
                == ["-25.000000000"] * 2,
                "incorrect synthetic assessment",
            )
        require(
            result["summary"]["55"]["rules"]["nearer"]["errors"] == 0
            and result["complete"]
            and not result["approved"],
            "wrong trial classification",
        )
        print(
            "PASS artificial HDF5, 4 synthetic configurations, 41200 choices x 5, no observations"
        )


if __name__ == "__main__":
    run()
