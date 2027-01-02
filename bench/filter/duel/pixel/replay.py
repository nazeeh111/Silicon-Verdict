"""A late integration test outside the published tables. Run from this directory."""

import json
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[3] / "output/replication/compare.pyz"


def run(*words, hold=False):
    proc = subprocess.run(
        [sys.executable, "-IB", str(KIT), *map(str, words)],
        text=True,
        capture_output=True,
        check=False,
        timeout=120,
    )
    if hold:
        if proc.returncode != 1 or "all declared placements" not in proc.stderr:
            raise ValueError(proc)
    elif proc.returncode:
        raise ValueError(proc.stderr)
    return proc.stdout


def main():
    mode, names, seeds, points, history, settings = json.loads(
        (HERE / "complete.json").read_bytes()
    )
    initial = json.loads((HERE / "selection.json").read_bytes())
    if (
        mode != "wire-1"
        or names != ["Weighted", "FromLeft", "FromRight", "Split"]
        or seeds != [11, 43, 71]
        or settings != [200000, 10000, 0]
        or history[1] != 6
        or len(points) != 12
    ):
        raise ValueError("different case")
    expected = [
        cell if idx in history[0][:6] else [] for idx, cell in enumerate(points)
    ]
    if initial != [mode, names, seeds, expected, [history[0][:6], 6], settings]:
        raise ValueError("first observations changed")

    def cost(idx, x):
        return max(a + b * x for cell in points[3 * idx : 3 * idx + 3] for a, b in cell)

    gap = min(cost(j, Q(792, 1000)) for j in (1, 2, 3)) - cost(0, Q(1212, 1000))
    if gap != Q(581844, 1000):
        raise ValueError("separation changed")
    print("Gap in picoseconds", gap)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        if shutil.which("iverilog") and shutil.which("vvp"):
            for name in names:
                target = tmp / (name + ".vvp")
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-o",
                        str(target),
                        "-s",
                        "tb",
                        str(HERE / (name + ".sv")),
                        str(HERE / "pixels_tb.v"),
                    ],
                    check=True,
                )
                subprocess.run(["vvp", str(target)], check=True)
        else:
            print("Icarus unavailable. Skipped RTL simulation.")
        run(
            "import",
            HERE / "selection.json",
            tmp / "short.json",
            "--coupling",
            "separate",
            hold=True,
        )
        if (tmp / "short.json").exists():
            raise ValueError("partial import wrote output")
        for group in ("shared", "one-free", "separate"):
            p = tmp / (group + ".json")
            run("import", HERE / "complete.json", p, "--coupling", group)
            for action in ("adaptive", "fixed", "reserve"):
                d = tmp / (group + "-" + action + ".json")
                run("plan", p, action, d)
                run("verify", p, d)
                record = json.loads(d.read_bytes())
                if record["ratio"] != "1" or (
                    action != "reserve" and record["strategy"] != {"choose": 0}
                ):
                    raise ValueError("unexpected policy")
            if group == "separate":
                for lost in (0, 1):
                    d = tmp / f"data-{lost}.json"
                    opts = ["--ppm", "1000", "--lost", lost]
                    run("plan", p, "readings", d, *opts)
                    run("verify", p, d, *opts)
                    if json.loads(d.read_bytes())["cost"] != 0:
                        raise ValueError("unexpected measurement")
    print("Eleven proofs checked. All are timing model results.")


if __name__ == "__main__":
    main()
