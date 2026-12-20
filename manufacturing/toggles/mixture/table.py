"""Publish exact budget counts and outward-rounded workload percentages."""

import argparse
import json

from .reader import COUNT, HERE, KEYS, verify


def percent(k, upper):
    num = 10**6 * k
    den = COUNT + k
    units = (num + den - 1 if upper else num) // den
    return f"{units // 10000}.{units % 10000:04d}%"


def summary(mode):
    doc = json.loads((HERE / (mode + ".json")).read_bytes())
    lines = [
        f"## {mode.title()}",
        "",
        "| Common ppm | Separate ppm | West through | Share through | East possible | Share by | Extra word | Open |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in doc["conditions"]:
        a, b = row["strict_through"], row["reversed_at"]
        w = row["repeated_word"]
        verify(
            (a is None and not b and w is None) or (0 <= a < b and w is not None),
            "unexpected boundaries",
        )
        verify(
            row["open_integers"] == b - (a + 1 if a is not None else 0), "integer gap"
        )
        cells = (
            row["common_ppm"],
            row["differential_ppm"],
            f"{a:,}" if a is not None else "none",
            percent(a, False) if a is not None else "—",
            f"{b:,}",
            percent(b, True),
            f"{w:,}" if w is not None else "—",
            row["open_integers"],
        )
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    lines.append("")
    return lines


def write():
    lines = [
        "# How much repetition changes a choice",
        "",
        "Each launch occurs once before any repeats. A budget of $k$ additional launches means an extra share $k/(65{,}536+k)$, excluding the first occurrence. **West through** certifies all allocations up to that budget. **East possible** gives a specific counterexample at the indicated count. The share through is rounded down to four decimal places in percent. The share by is rounded up. Counts are exact.",
        "",
        "A dash in the word column means the original uniform sweep can already favor East. Open counts lie strictly between the two endpoints. The original launch is $w=A+256B$. Both operands are bytes. Reinitialize for each launch as in the [test definition](plan.md).",
        "",
    ]
    for mode in KEYS:
        lines += summary(mode)
    lines += [
        "[Read the assumptions and verification steps](README.md). These are deterministic score comparisons on extracted models. No physical measurement or approval is implied.",
        "",
    ]
    return "\n".join(lines).encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    opt = cli.parse_args()
    dest = HERE / "counts.md"
    content = write()
    if opt.write:
        dest.write_bytes(content)
    verify(content == dest.read_bytes(), "different workload percentages")
    print("Checked all thirty workload fractions. HOLD")
