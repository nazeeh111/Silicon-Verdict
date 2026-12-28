"""Check the signed table entries against the actual PDF and prepare arXiv metadata."""

import argparse
import hashlib
import json
import re
import subprocess
import tarfile
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "adder-rankings-source.tar.gz"
PDF = HERE.parents[1] / "output/pdf/adder-rankings.pdf"
FIELDS = HERE / "arxiv-fields.md"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def text_key(s):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKC", s).lower())


def table_key(s):
    """Do not normalize away signs, withheld stars, decimal places or column order."""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("−", "-").replace("∗", "*").replace("–", "--").replace("—", "--")
    s = s.replace("^{*}", "*").replace(r"\%", "%").replace("$", "")
    return "".join(s.split())


def contents():
    record = json.loads((HERE / "publication.json").read_bytes())
    require(
        record["measurements"] == 0 and record["fabrication_approval"] is False, "scope"
    )
    for p, field in ((SOURCE, "source_sha256"), (PDF, "published_pdf_sha256")):
        require(hashlib.sha256(p.read_bytes()).hexdigest() == record[field], p.name)
    with tarfile.open(SOURCE, "r:gz") as bundle:
        require(
            bundle.getnames() == ["main.tex", "values.tex"]
            and all(f.isfile() and 0 < f.size < 65536 for f in bundle.getmembers()),
            "archive",
        )
        files = {name: bundle.extractfile(name).read() for name in bundle.getnames()}
    require(
        {k: hashlib.sha256(v).hexdigest() for k, v in files.items()} == record["files"],
        "members",
    )
    main = files["main.tex"].decode("ascii")
    require(main == (HERE / "main.tex").read_text("ascii"), "manuscript")
    blocks = files["values.tex"].decode("ascii").strip().split("\\newcommand{\\sv")[1:]
    values = {}
    for entry in blocks:
        name, value = entry.rstrip().split("}{", 1)
        require(
            name.isalpha() and name not in values and value.endswith("}"), "value macro"
        )
        values[name] = value[:-1]
    return record, main, values


def row_lines(words):
    """Recover baselines from glyph coordinates, including raised holdout marks.

    Data rows are about 14 points apart. A superscript can be printed as its
    own text line by Poppler. Never discard it or infer it from the TeX.
    """
    bands = []
    for y, x, word in sorted(words):
        if not bands or y - bands[-1][0] > 5.9:
            bands.append((y, []))
        bands[-1][1].append((x, word))
    return [" ".join(w for _, w in sorted(band)) for _, band in bands]


def positioned(pdf):
    raw = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
    data = ET.fromstring(raw)
    pages = []
    for page in data.iterfind(".//{*}page"):
        words = []
        for w in page.iterfind(".//{*}word"):
            x = float(w.attrib["xMin"])
            y = (float(w.attrib["yMin"]) + float(w.attrib["yMax"])) / 2
            words.append((y, x, w.text or ""))
        pages.append(row_lines(words))
    require(len(pages) == 12, "missing PDF word positions")
    return pages


def compare(values, pages):
    expected = {
        "Chart": (1, 3),
        "Panel": (3, 3),
        "Choices": (4, 6),
        "Cells": (6, 3),
        "Report": (7, 4),
        "Boundary": (7, 4),
        "Writes": (8, 4),
        "Costs": (9, 4),
        "Logic": (10, 4),
    }
    for key, (page, count) in expected.items():
        lines = {table_key(line) for line in pages[page - 1]}
        data = values[key].splitlines()
        require(len(data) == count, "row count " + key)
        for src in data:
            require(src.endswith("\\\\"), "row terminator")
            fields = src[:-2].split(" & ")
            if key == "Chart":
                label, bar, num = fields
                match = re.fullmatch(r"\\(left|right)bar\{([0-9]+\.[0-9]+)\}", bar)
                require(match and (match[1] == "left") == ("-" in num), "bar direction")
                require(
                    abs(float(match[2]) - abs(float(num.strip("$"))) * 0.57) < 0.006,
                    "bar magnitude",
                )
                fields = [label, num]
            require(table_key("".join(fields)) in lines, f"changed {key} row {fields}")
    identity = {table_key(line) for line in pages[10]}
    require(
        "SettingCheckInitialcarryOriginalExchanged" in identity,
        "settings must not be labeled as opcodes",
    )
    require(
        all(
            x in text_key(" ".join(pages[10]))
            for x in ("opcodec0", "c1withdataad", "enablewiring")
        ),
        "bypass protocol",
    )
    for label in (
        "9F Invert lane zero 1 10 10",
        "AF Invert lane one 1 01 01",
        "81 Enable bit zero 0 10 01",
        "82 Enable bit one 0 01 10",
    ):
        require(table_key(label) in identity, "identity challenge " + label)
    for key, page in (
        ("AreaA", 2),
        ("AreaB", 2),
        ("InteractA", 3),
        ("InteractB", 3),
        ("ExampleOld", 6),
        ("ExampleNew", 6),
        ("StepA", 7),
        ("StepB", 7),
        ("Crossing", 7),
        ("CostN", 9),
        ("CostD", 9),
        ("PathCount", 10),
        ("Bytes", 11),
        ("Shots", 11),
    ):
        require(
            table_key(values[key]) in table_key(" ".join(pages[page - 1])),
            "value " + key,
        )


def worksheet(pdf=PDF):
    record, main, values = contents()
    (title,) = re.findall(r"pdftitle=\{([^{}]+)\}", main)
    (body,) = re.findall(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", main, re.DOTALL)
    abstract = " ".join(re.sub(r"\\sv(\w+)\{\}", lambda m: values[m[1]], body).split())
    require(
        500 < len(abstract) <= 1920 and set(abstract).isdisjoint("\\$}{"), "abstract"
    )
    pages = [
        s
        for s in subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"])
        .decode()
        .split("\f")
        if s.strip()
    ]
    require(
        len(pages) == record["pages"] == 12 and len(record["references"]) == 9,
        "inventory",
    )
    require(
        main.count(r"\begin{figure}") == 2 and main.count(r"\begin{table}") == 9,
        "illustrations",
    )
    require(
        "SG13CMOS5L" in pages[1]
        and "SG13G2" not in main
        and "??" not in "".join(pages),
        "process or citation",
    )
    for part in [title, abstract]:
        require(text_key(part) in text_key(pages[0]), "front matter")
    compare(values, positioned(pdf))
    return f"""# arXiv worksheet for the timing-query study

[TeX source archive](adder-rankings-source.tar.gz) · [Rendered PDF](../../output/pdf/adder-rankings.pdf) · [arXiv TeX guide](https://info.arxiv.org/help/submit_tex.html) · [Metadata instructions](https://info.arxiv.org/help/prep.html)

## Title

{title}

## Abstract

{abstract}

## Comments

12 pages, 2 figures, 9 tables. Pre-silicon study of extracted timing models and functional simulations. Code and data at https://github.com/nazeeh111/Silicon-Verdict/tree/{record["analysis"]}

## Submission checks

Use the two root files with main.tex as the entry point and pdfLaTeX as the processor. No generated PDF, Python environment, bibliography file or network access is required to typeset the manuscript. The worksheet stays outside the archive.

The project credit is provisional. Confirm the human authors, order, affiliations, consent, license, any endorsement and subject category before submitting. A candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). Check the conversion preview. No arXiv submission or identifier is claimed.

Source SHA-256 is {record["source_sha256"]}. Run python3 -B paper/controls/fields.py to check the package, title, abstract, signed data, held-out marks and bypass table against the PDF.
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write", action="store_true", help="Create a worksheet in a fresh location"
    )
    mode.add_argument(
        "--also", type=Path, help="Check a second PDF rendered from this archive"
    )
    args = parser.parse_args()
    data = worksheet().encode()
    if args.write and not FIELDS.exists():
        with FIELDS.open("xb") as stream:
            stream.write(data)
    require(FIELDS.read_bytes() == data, "stale worksheet")
    if args.also is not None:
        require(worksheet(args.also).encode() == data, "second PDF failed")
    print("Verified 12 pages, 2 figures, 9 tables, signed values and arXiv worksheet.")
