"""Contribution of each held-out FPGA board to the temperature comparison."""

import argparse
import hashlib
import json
import os
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "4df9c43de43138a429ad39a007df75db708c1a8cf3e26fb41fca9152b4e701bb"
OUT = HERE / "temperature-change.png"
RECORD = HERE / "extra-figures.json"


def load(root):
    buf = (root / "external/thermal/assessment.json").read_bytes()
    if hashlib.sha256(buf).hexdigest() != PIN:
        raise ValueError("different FPGA table")
    d = json.loads(buf)
    out = {}
    for target in ("5", "15", "35", "45", "55"):
        blocks = d["records"][target]
        vals = []
        for k in range(25):
            delta = (
                sum(
                    Q(
                        group[k][1][3][0] - group[k][1][1][0],
                        400 if name.startswith("LEFT") else 424,
                    )
                    for name, group in blocks.items()
                )
                / 400000
            )
            vals.append(float(delta))
        if (
            abs(
                sum(vals) / 25
                - float(
                    d["summary"][target]["rules"]["scaled"]["versus_local"]["mean_pp"]
                )
                * 10000
            )
            > 0.000006
        ):
            raise ValueError("weighting or units")
        out[target] = vals
    return out


def figure(data):
    os.environ["MPL_IGNORE_SYSTEM_FONTS"] = "1"
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "build/matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.spines.top": False,
            "axes.spines.bottom": False,
            "axes.spines.left": False,
            "axes.spines.right": False,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
        }
    )
    fig, ax = plt.subplots(figsize=(8.8, 4.0))
    fig.subplots_adjust(left=0.103, right=0.990, top=0.92, bottom=0.178)
    ax.set_axisbelow(True)
    ax.set_xlim(-0.52, 4.52)
    ax.grid(axis="y", color="#d7dfe6", lw=0.7)
    ax.axhline(0, color="#41586f", lw=1.25)
    ax.axvspan(3.55, 4.45, color="#eff5f9", zorder=-1)
    for j, (t, values) in enumerate(data.items()):
        shift = [((13 * k) % 25 - 12) / 52 for k in range(25)]
        ax.scatter(
            [j + x for x in shift],
            values,
            s=28,
            edgecolors="white",
            linewidths=0.45,
            c=["#145ea6" if z < 0 else "#ac490e" for z in values],
        )
        ax.plot([j - 0.27, j + 0.27], [sum(values) / 25] * 2, color="#142437", lw=3.4)
    ax.set_xticks(range(len(data)), list(data))
    ax.set_xlabel("Ambient target temperature (°C)", labelpad=6)
    ax.set_ylabel("Change in excess period (ppm)", labelpad=7)
    ax.set_title(
        "Less loss below zero", loc="left", color="#145ea6", fontsize=10.6, pad=6
    )
    ax.set_title(
        "Primary target at 55 °C", loc="right", color="#142437", fontsize=10.6, pad=6
    )
    fig.savefig(OUT, dpi=340, facecolor="white", metadata={"Software": "Matplotlib"})
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--repo", type=Path, default=ROOT)
    args = cli.parse_args()
    table = load(args.repo)
    if args.write:
        figure(table)
    item = {
        "computed_from": PIN,
        "sample": "external_fpga",
        "project_devices": 0,
        "temperature-change.png": hashlib.sha256(OUT.read_bytes()).hexdigest(),
    }
    report = (json.dumps(item, indent=2, sort_keys=True) + "\n").encode()
    if args.write:
        RECORD.write_bytes(report)
    if RECORD.read_bytes() != report:
        raise ValueError("different image")
    print("Verified 125 external board effects and figure commitment.")
