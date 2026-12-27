"""Check the arXiv worksheet and the printed tables against the upload and PDF."""

import argparse
import hashlib
import json
import re
import subprocess
import tarfile
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "joint-observation"
PDF = HERE.parents[1] / "output/pdf" / (NAME + ".pdf")
SOURCE = HERE / (NAME + "-source.tar.gz")
FIELD = HERE / "arxiv-fields.md"


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def readable(s):
    # Ignore soft line wrapping, ligatures and hyphenation in the typeset copy.
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKC", s).lower())


def worksheet():
    receipt = json.loads((HERE / "publication.json").read_bytes())
    for p, field in ((PDF, "published_pdf_sha256"), (SOURCE, "source_sha256")):
        require(hashlib.sha256(p.read_bytes()).hexdigest() == receipt[field], p.name)
    with tarfile.open(SOURCE, "r:gz") as bundle:
        members = bundle.getmembers()
        require(
            [m.name for m in members] == ["main.tex", "values.tex"]
            and all(m.isfile() and 0 < m.size < 65536 for m in members),
            "unexpected members",
        )
        raw = {m.name: bundle.extractfile(m).read() for m in members}
    require(
        {k: hashlib.sha256(b).hexdigest() for k, b in raw.items()} == receipt["files"],
        "member hashes",
    )
    main = raw["main.tex"].decode("ascii")
    values = dict(
        re.findall(
            r"\\newcommand\{\\(\w+)\}\{([0-9,]+)\}", raw["values.tex"].decode("ascii")
        )
    )
    (title,) = re.findall(r"pdftitle=\{([^{}]+)\}", main)
    (body,) = re.findall(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", main, re.DOTALL)
    abstract = " ".join(re.sub(r"\\(sv\w+)\{\}", lambda m: values[m[1]], body).split())
    require(
        500 < len(abstract) <= 1920 and set(abstract).isdisjoint("\\$}{"),
        "incomplete abstract",
    )
    pages = [
        s
        for s in subprocess.check_output(["pdftotext", "-layout", str(PDF), "-"])
        .decode()
        .split("\f")
        if s.strip()
    ]
    require(len(pages) == receipt["pages"] == 10, "wrong number of pages")
    require("SG13CMOS5L" in pages[1] and "SG13G2" not in main, "wrong cell library")
    for passage in (
        title,
        abstract,
        "Six, 77 00100111 01011111 4F 5F One hidden",
        "Eight, 1605 10100011 01011111 4F 5B Both visible",
        "17171727 and E8E8E8A3",
    ):
        require(
            readable(passage) in readable(pages[0]), "page one mismatch " + passage[:32]
        )
    for prefix, label in (
        ("Old", "Earlier schedule"),
        ("Six", "Fit to six"),
        ("Eight", "Fit to eight"),
        ("All", "All positions"),
    ):
        cells = [
            values["sv" + prefix + s]
            for s in ("Pairs", "Commands", "First", "Next", "Hits")
        ]
        require(
            readable(label + " " + " ".join(cells)) in readable(pages[4]),
            "coverage table " + prefix,
        )
    for name in ("Commands", "Ordinary", "Selections", "Overrides", "Extra", "Pins"):
        require(values["sv" + name] in pages[5], "missing simulator count " + name)
    for row in (
        "Zero 22 22 20 18 12 20 20 0",
        "Alternating 17 17 16 19 10 10 0 0",
        "One 0 0 0 0 0 0 0 0",
    ):
        require(readable(row) in readable(pages[7]), "candidate count " + row)
    for prefix, label in (
        ("Six", "Fit to six"),
        ("Eight", "Fit to eight"),
        ("All", "All positions"),
    ):
        cells = [
            values["sv" + prefix + suffix]
            for suffix in ("Pairs", "Before", "After", "Rows", "Last", "Limit")
        ]
        require(
            readable(label + " " + " ".join(cells)) in readable(pages[8]),
            "contrast table " + prefix,
        )
    for name in ("NewScheduled", "NewUnique", "NewBytes", "Identities"):
        require(values["sv" + name] in pages[8], "missing gate count " + name)
    require(
        main.count("\\begin{figure}") == 1 and main.count("\\begin{table}") == 4,
        "illustration count",
    )
    return f"""# arXiv metadata for the methods supplement

[Source archive](joint-observation-source.tar.gz) · [Compiled PDF](../../output/pdf/joint-observation.pdf) · [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) · [Metadata requirements](https://info.arxiv.org/help/prep.html)

## Title

{title}

## Abstract

{abstract}

## Comments

10 pages, 1 figure, 4 tables. Functional gate simulations and a retrospective study of timing reports. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Before submission

The main file is `main.tex`. Select pdfLaTeX. Confirm the human authors, order, affiliations, consent, distribution license, endorsement and category. The byline in this draft is provisional. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). No submission has been made.

The source archive has SHA-256 `{receipt["source_sha256"]}`. Run `python3 -B paper/visibility/fields.py` to verify this worksheet, the worked example and the rendered tables.
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="create a new worksheet without overwriting",
    )
    args = parser.parse_args()
    data = worksheet().encode()
    if args.write and not FIELD.exists():
        with FIELD.open("xb") as f:
            f.write(data)
    require(FIELD.read_bytes() == data, "stale metadata")
    print("Verified the archive, abstract, worked example and four printed tables.")
