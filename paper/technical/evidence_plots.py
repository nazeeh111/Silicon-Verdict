"""Build the paper's plots from exact model tables and archived voltage samples.

The optional renderer uses Matplotlib. Rechecking source and image hashes needs
only the standard library. No network or physical instrument is accessed.
"""

import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = {
    "choices": "benchmark/unmapped/records/choices.csv",
    "integration": "asic/deployment/records/changes.csv",
    "samples": "docs/register/samples.js",
}
LOCKS = {
    "choices": "57727281e4eb4d6a925fffd757d0933f716763fb55f87b71933c62cf86f6b3aa",
    "integration": "b135f13e8a76f8028d69c2f32b49a019a53b0f3fe27d169ba16658b63a4dfc10",
    "samples": "df96783ebb1a035d7da4376e6c9fee41f74f6ced4077d360f532e6a68aeccd10",
}
INK = "#162d47"
BLUE = "#145ea6"
GOLD = "#ad430d"
GREEN = "#0a7864"
MUTE = "#4a5b70"
PALE = "#d7dfe6"
INDEX = HERE / "evidence-plots.json"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def key(buf):
    return hashlib.sha256(buf).hexdigest()


def load(repo):
    docs = {}
    for k, name in FILES.items():
        b = (repo / name).read_bytes()
        require(key(b) == LOCKS[k], "different input " + name)
        docs[k] = b.decode()
    costs = defaultdict(dict)
    regrets = defaultdict(dict)
    for r in csv.DictReader(docs["choices"].splitlines()):
        require(r["complete"] == "True", "incomplete choice")
        t = r["task"]
        i = r["policy"]
        require(i not in costs[t], "duplicate")
        costs[t][i] = int(r["selected_fs"])
        if r["cohort"] == "sample":
            regrets[t][i] = float(
                100 * (F(costs[t][i], int(r["best_available_fs"])) - 1)
            )
    require(len(regrets) == 24 and len(costs) == 32, "task frame")
    table = {}
    rows = list(csv.DictReader(docs["integration"].splitlines()))
    for r in rows:
        if r["corner"] != "tt" or r["copy"] != "worst":
            continue
        t = r["task"]
        group = table.setdefault(
            t, {"methods": (r["first"].capitalize(), r["second"].capitalize())}
        )
        a, b = costs[t][r["first"]], costs[t][r["second"]]
        group["isolated"] = (a - b) / 1000
        peers = [
            v
            for v in rows
            if v["task"] == t
            and v["assignment"] == r["assignment"]
            and v["corner"] == "tt"
            and v["copy"] in ("1", "2")
        ]
        require(
            len(peers) == 2
            and max(int(v["first_fs"]) for v in peers)
            - max(int(v["second_fs"]) for v in peers)
            == int(r["first_minus_second_fs"]),
            "different pair",
        )
        group[r["assignment"]] = int(r["first_minus_second_fs"]) / 1000
    require(
        len(table) == 3
        and sum(z["base"] * z["isolated"] < 0 for z in table.values()) == 2,
        "integration comparison",
    )
    prefix = "window.SV_REGISTER="
    s = docs["samples"]
    require(s.startswith(prefix), "wrong voltage data")
    doc = json.loads(s[len(prefix) :].removesuffix("\n").removesuffix(";"))
    record = doc["records"]["conventional/ff/center"]
    lanes = record["lanes"][:2]
    require(
        doc["physical"] is False
        and [(r["lane"], r["D_fs"], r["bit"]) for r in lanes]
        == [(2, -18026, 0), (7, -95871, 1)],
        "voltage provenance",
    )
    return table, regrets, lanes


def save(fig, name):
    import matplotlib.pyplot as plt

    fig.savefig(
        HERE / (name + ".png"),
        dpi=340,
        facecolor="white",
        metadata={"Software": "Matplotlib"},
    )
    plt.close(fig)


def draw(table, regrets, lanes):
    os.environ["MPL_IGNORE_SYSTEM_FONTS"] = "1"
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "build/matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    plt.rcParams.update(
        {
            "font.size": 10,
            "font.family": "DejaVu Sans",
            "axes.labelcolor": MUTE,
            "text.color": INK,
            "xtick.color": MUTE,
            "ytick.color": MUTE,
            "axes.spines.top": False,
            "axes.spines.bottom": False,
            "axes.spines.left": False,
            "axes.spines.right": False,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "path.simplify": False,
        }
    )

    fig, ax = plt.subplots(1, 3, figsize=(8.8, 3.94), sharey=True)
    fig.subplots_adjust(left=0.089, right=0.985, top=0.80, bottom=0.16, wspace=0.13)
    for j, (t, z) in enumerate(table.items()):
        a = ax[j]
        a.set_ylim(-600, 500)
        a.set_xlim(-0.31, 2.31)
        a.set_xticks([0, 1, 2], ["Isolated", "Base", "Swap"])
        a.set_yticks(range(-500, 401, 250))
        a.axhline(0, color=MUTE, lw=1.1)
        a.grid(axis="y", color=PALE, lw=0.7)
        a.set_title(t[1:].replace("x", "A + ") + "Q", weight="bold", size=12, y=1.125)
        a.text(
            0.5,
            1.032,
            " minus ".join(z["methods"]),
            ha="center",
            va="bottom",
            transform=a.transAxes,
            color=MUTE,
            fontsize=10,
        )
        for i, entry in enumerate(("isolated", "base", "exchange")):
            value = z[entry]
            color = BLUE if value < 0 else GOLD
            a.bar(i, value, color=color, width=0.53, zorder=3)
            a.text(
                i,
                value + (19 if value > 0 else -22),
                f"{value:+.0f}".replace("-", "−"),
                ha="center",
                va="bottom" if value >= 0 else "top",
                weight="bold",
                color=color,
            )
        if j == 0:
            a.set_ylabel("Period difference (ps)")
    save(fig, "placement-order")

    tasks = sorted(
        regrets, key=lambda t: (regrets[t]["learned"] - regrets[t]["analytic"], t)
    )
    fig, axes = plt.subplots(3, 1, sharex=True, sharey=True, figsize=(8.8, 5.4))
    fig.subplots_adjust(left=0.10, right=0.984, bottom=0.105, top=0.91, hspace=0.42)
    for ax, k, label in zip(
        axes,
        ("analytic", "signed", "mapped_fs"),
        ("Analytic", "Signed", "Best ideal-wire estimate"),
        strict=True,
    ):
        gaps = [regrets[t]["learned"] - regrets[t][k] for t in tasks]
        ax.set_xlim(0.35, 24.65)
        ax.grid(axis="y", lw=0.65, color=PALE)
        ax.axhline(0, color=INK, lw=0.75)
        ax.set_title("Learned minus " + label, loc="left", weight="bold", pad=6)
        ax.set_title(
            f"Mean {sum(gaps) / 24:+.2f} pp".replace("-", "−"),
            loc="right",
            size=11,
            pad=5,
            color=MUTE,
        )
        for i, y in enumerate(gaps, 1):
            color = BLUE if y < 0 else GOLD if y > 0 else MUTE
            ax.plot([i, i], [0, y], color=color, lw=1.8, solid_capstyle="round")
            ax.plot(
                [i], [y], "o", ms=5, mew=1.4, mfc=color if y else "white", mec=color
            )
        ax.set_xticks([1, 4, 8, 12, 16, 20, 24])
    axes[1].set_ylabel("Difference in excess period (percentage points)")
    axes[-1].set_xlabel("Task, sorted by the first comparison", labelpad=7)
    save(fig, "choice-loss")

    fig, axes = plt.subplots(2, 1, figsize=(8.8, 4.6), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.09, right=0.982, bottom=0.14, top=0.83, hspace=0.53)
    palette = [(MUTE, (0, (3, 2))), (BLUE, "-"), (GOLD, "-")]
    handles = [
        Line2D([0], [0], color=color, ls=dash, lw=2.2) for color, dash in palette
    ]
    fig.legend(
        handles,
        ["Clock at register", "Data input D", "Stored output Q"],
        ncol=3,
        loc="upper center",
        frameon=False,
        fontsize=11,
        handlelength=3,
    )
    for ax, lane in zip(axes, lanes, strict=True):
        t, clock, d, q = zip(*lane["points"], strict=True)
        ax.set_xlim(-280, 395)
        ax.set_ylim(-0.11, 1.47)
        ax.set_xticks(range(-200, 301, 100))
        ax.set_yticks([0, 0.66, 1.32], ["0", "0.66", "1.32"])
        ax.set_ylabel("Volts")
        ax.grid(color=PALE, lw=0.62)
        ax.axvline(0, color=MUTE, lw=0.85)
        ax.axhline(0.66, color=PALE, lw=0.77)
        for signals, (color, dash) in zip([clock, d, q], palette, strict=True):
            ax.plot(
                [x / 1000 for x in t],
                [v / 10000 for v in signals],
                color=color,
                ls=dash,
                lw=1.95,
            )
        ax.plot(lane["D_fs"] / 1000, 0.66, "o", ms=6, mec="white", mfc=BLUE, mew=1)
        ax.set_title(
            f"Direct copy at lane {lane['lane']}", loc="left", weight="bold", pad=6
        )
        state = "new" if lane["bit"] else "old"
        ax.set_title(
            f"D leads by {-lane['D_fs'] / 1000:.2f} ps     Q stores {state} bit",
            loc="right",
            size=10.7,
            pad=5,
            color=INK,
        )
    axes[-1].set_xlabel("Time relative to the local capture edge (ps)", labelpad=7)
    save(fig, "same-clock")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--repo", type=Path, default=ROOT)
    options = ap.parse_args()
    data = load(options.repo)
    if options.write:
        draw(*data)
    names = ["placement-order.png", "choice-loss.png", "same-clock.png"]
    result = {
        "inputs": LOCKS,
        "images": {k: key((HERE / k).read_bytes()) for k in names},
        "status": "software_models",
        "physical": False,
    }
    blob = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    if options.write:
        INDEX.write_bytes(blob)
    require(INDEX.read_bytes() == blob, "plot mismatch")
    print("Three figures match the compiler, integration and voltage records.")
