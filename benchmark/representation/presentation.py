"""Two reversible serializations of a restricted, mapped Yosys netlist."""

import re
from hashlib import sha256

AUTO = re.compile(r"(?<![A-Za-z_0-9$\\./])_[0-9]+_(?![A-Za-z_0-9$./])")
CELL = re.compile(
    r"^  sg13cmos5l_[A-Za-z0-9_]+ (?:_[0-9]+_|bank[ABZ][0-7]) \(\n"
    r"(?:    \..+\n)+  \);\n",
    re.MULTILINE,
)
TREATMENTS = ("base", "names", "order", "both")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def order(prefix, n):
    q = sorted(
        range(n), key=lambda j: sha256((prefix + str(j)).encode("ascii")).digest()
    )
    if q == list(range(n)):
        q = q[1:] + q[:1]
    return q


def inverse(indices):
    return sorted(range(len(indices)), key=indices.__getitem__)


def permute(text, names, blocks):
    cells = CELL.findall(text)
    need(len(cells) == len(blocks), "lost a cell")
    it = iter(blocks)
    result = CELL.sub(lambda _: cells[next(it)], text)
    return AUTO.sub(lambda m: names[m[0]], result)


def transform(text, task, mode):
    need(
        mode in TREATMENTS and re.fullmatch(r"k[0-9]+x[0-9]+", task),
        "unknown assignment",
    )
    # Only pinned write_verilog -noexpr results are admissible inputs.
    need(
        text.isascii()
        and text.count("module ") == 1
        and text.count("endmodule") == 1
        and "module wrapper(" in text
        and not re.search(r"\\_[0-9]+_|\balways\b|\binitial\b|\x60", text),
        "unexpected module or procedural construct",
    )
    all_names = sorted(set(AUTO.findall(text)))
    declared = re.findall(
        r"^  (?:wire|sg13cmos5l_\w+) (_\d+_)(?:;| \()$", text, re.MULTILINE
    )
    need(
        len(all_names) > 1 and sorted(declared) == all_names,
        "different automatic name set",
    )
    cells = CELL.findall(text)
    banks = re.findall(
        r"^  sg13cmos5l_dfrbpq_1 (bank[ABZ][0-7]) \($", text, re.MULTILINE
    )
    need(
        len(cells) == len(re.findall("^  sg13cmos5l_", text, re.MULTILINE)) > 24
        and sorted(banks) == [f"bank{p}{k}" for p in "ABZ" for k in range(8)],
        "incomplete cell inventory",
    )
    key = task + "|" + sha256(text.encode()).hexdigest() + "|"
    # The original index in lexicographic label order identifies a name.
    move = (
        order(key + "name|", len(all_names))
        if mode in ("names", "both")
        else range(len(all_names))
    )
    names = {v: all_names[move[i]] for i, v in enumerate(all_names)}
    indices = (
        order(key + "cell|", len(cells))
        if mode in ("order", "both")
        else list(range(len(cells)))
    )
    changed = permute(text, names, indices)
    need(
        permute(changed, {v: k for k, v in names.items()}, inverse(indices)) == text,
        "inverse changed source",
    )
    need((changed == text) == (mode == "base"), "collapsed intervention")
    return changed


def verify(text, task, mode, actual):
    need(transform(text, task, mode) == actual, "unassigned representation")
