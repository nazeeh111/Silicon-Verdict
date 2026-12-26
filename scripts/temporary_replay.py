"""Verify retained hardware evidence in a disposable Git database.

The current checkout supplies the code and compact results. Its object store,
refs, index and work tree are never targets of these evidence downloads.
"""

import argparse
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
AUDITS = {
    "compressors": ("benchmark.sparse.choices", "--raw", "--fetch"),
    "clocks": ("benchmark.sparse.fanout.audit", "--raw", "--fetch"),
    "accumulators": ("benchmark.sparse.accumulate.forecast", "--raw", "--fetch"),
    "accumulator-routes": ("benchmark.sparse.accumulate.placement", "--raw", "--fetch"),
    "metal-control": (
        "manufacturing.panels.full_setback.verify_control",
        "--raw",
        "--fetch",
    ),
    "cut-search": ("manufacturing.panels.full_setback.patches", "--fetch"),
    "placement-repeat": ("asic.carrytile.density78.audit", "--raw", "--fetch"),
    "fill-transfer": (
        "asic.carrytile.density82.process_check",
        "--raw",
        "--fetch",
        "--solve",
    ),
    "fill-repeat": (
        "asic.carrytile.density78.process_check",
        "--raw",
        "--fetch",
        "--solve",
    ),
    "placement-transfer": ("asic.carrytile.density82.audit", "--raw", "--fetch"),
    "complement-sweep": ("bench.carrytile.complement.full_report", "--fetch"),
    "complement-gates": (
        "bench.carrytile.complement.archive", "--fetch", "--netlists"
    ),
    "filter-interruptions": ("benchmark.sparse.fir.partial", "--fetch"),
    "filter-routes-export": ("benchmark.sparse.fir.routes", "--fetch", "--export"),
    "filter-fanout": ("benchmark.sparse.fir.fanout", "--fetch"),
    "filter-routes": ("benchmark.sparse.fir.routes", "--fetch"),
    "filter-maps": ("benchmark.sparse.fir.evidence", "maps", "--fetch"),
    "filter-screen": ("benchmark.sparse.fir.evidence", "maps", "--fetch", "--export"),
    "placement-panel": ("asic.carrytile.density82.neighbors", "--raw", "--fetch"),
    "transfer-networks": ("asic.carrytile.density82.verify_loads", "--raw", "--fetch"),
}


@contextmanager
def temporary():
    """Supply an environment for child processes only. No in-process chdir."""
    with TemporaryDirectory(prefix="sv-object-review-") as folder:
        base = Path(folder).resolve()
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "GIT_DIR",
                "GIT_WORK_TREE",
                "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY",
                "GIT_INDEX_FILE",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                "GIT_QUARANTINE_PATH",
                "GIT_NAMESPACE",
            }
        }
        subprocess.run(
            ["git", "init", "--quiet", "--bare", "--initial-branch=review", str(base)],
            env=env,
            cwd=ROOT,
            check=True,
        )
        env.update(GIT_DIR=str(base), GIT_TERMINAL_PROMPT="0")
        actual = subprocess.check_output(
            ["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, env=env, text=True
        ).strip()
        if Path(actual).resolve() != base:
            raise RuntimeError("unexpected object store")
        yield env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=sorted(AUDITS))
    args = parser.parse_args()
    with temporary() as env:
        subprocess.run(
            [sys.executable, "-Bu", "-m", *AUDITS[args.study]],
            cwd=ROOT,
            env=env,
            check=True,
        )
        temp = Path(env["GIT_DIR"])
        size = sum(
            f.stat().st_size for f in (temp / "objects").rglob("*") if f.is_file()
        )
    if temp.exists():
        raise RuntimeError("temporary archive retained")
    print(
        "Verified", args.study, "and released", size, "bytes of temporary Git objects."
    )


if __name__ == "__main__":
    main()
