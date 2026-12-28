"""Check or rebuild the two-file arXiv package for the retention paper."""

import argparse
import hashlib
import json
import re
import subprocess
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from paper import paired_build as latex

from . import numbers as n

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PDF = ROOT / "output/pdf" / (n.NAME + ".pdf")
SOURCE = HERE / (n.NAME + "-source.tar.gz")
STATE = HERE / "publication.json"
FIELDS = HERE / "arxiv-fields.md"
STAMP = int(datetime(2026, 12, 28, tzinfo=UTC).timestamp())


def normalize(text):
    value = unicodedata.normalize("NFKC", text).replace("−", "-").replace("–", "-")
    return "".join(value.split())


def compare(path):
    pages = subprocess.check_output(
        ["pdftotext", "-layout", str(path), "-"], text=True
    ).split("\f")
    pages = [p for p in pages if p.strip()]
    n.require(
        len(pages) == 10 and "??" not in "".join(pages), "page count or reference"
    )
    for page, anchor in zip(pages, n.ANCHORS, strict=True):
        n.require(normalize(anchor) in normalize(page), "page anchor " + anchor)
    positions = {
        "BudgetRows": 4,
        "PrefixRows": 5,
        "CostRows": 6,
        "PanelRows": 7,
        "SignatureRows": 8,
        "SensitivityRows": 9,
    }
    tables, values = n.rows()
    n.require(tables.keys() == positions.keys(), "table names")
    checked = 0
    for key, rows in tables.items():
        page = pages[positions[key] - 1]
        lines = [normalize(line) for line in page.splitlines()]
        indexes = []
        for row in rows:
            label = "".join(row).replace(r"\%", "%").replace("$", "")
            label = re.sub(r"\\code\{([A-F0-9]+)\}", r"\1", label)
            matches = [i for i, line in enumerate(lines) if line == normalize(label)]
            n.require(len(matches) == 1, f"{key}: missing or ambiguous row {label}")
            indexes += matches
            checked += 1
        n.require(indexes == sorted(set(indexes)), key + " row order")
    fonts = subprocess.check_output(["pdffonts", str(path)], text=True).splitlines()[2:]
    n.require(
        fonts and all(l.split()[-5] == "yes" and "Type 3" not in l for l in fonts),
        "fonts",
    )
    n.require(normalize(values["AllocationCount"]) in normalize(pages[3]), "count")
    n.require(values["RecordID"] in normalize(pages[-1]), "data identifier")
    links = subprocess.check_output(["pdfinfo", "-url", str(path)], text=True)
    urls = set(re.findall(r"https?://\S+", links))
    prefix = "https://github.com/nazeeh111/Silicon-Verdict/"
    expected = set(n.REFS.values()) | {
        prefix + "tree/" + n.PIN + "/asic/carrytile/encoded",
        prefix + "blob/main/asic/carrytile/bypass/records/directions/classes.csv",
        prefix + "blob/main/asic/carrytile/encoded/mapped_proof.py",
        prefix + "blob/main/asic/carrytile/encoded/README.md",
    }
    n.require(urls == expected, "PDF link inventory")
    print(
        "Checked",
        checked,
        "signed table rows on",
        len(pages),
        "pages.",
        len(fonts),
        "embedded fonts.",
    )


def worksheet(tex, manifest):
    title = re.search(r"\\bfseries (.*?)\}\n\\author", tex, re.DOTALL)[1].replace(
        r"\\", " "
    )
    abstract = " ".join(
        tex.split(r"\begin{abstract}")[1].split(r"\end{abstract}")[0].split()
    )
    n.require(len(abstract) < 1900 and "\\" not in abstract, "metadata")
    return f"""# Submission worksheet

[Paper](../../output/pdf/{n.NAME}.pdf) · [Source archive]({SOURCE.name}) · [TeX guidance](https://info.arxiv.org/help/submit_tex.html) · [Metadata requirements](https://info.arxiv.org/help/prep.html)

## Title

{title}

## Abstract

{abstract}

## Comments

10 pages, 2 figures, 6 tables. Finite-population bounds, standard-cell mapping and register fault simulations. No silicon measurements. Code and data at https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/carrytile/encoded

## Before submission

The credit to Silicon Verdict contributors is provisional. Confirm human authors, order, affiliations, consent, licensing, category and endorsement before submission. Consider Hardware Architecture (cs.AR). No preprint identifier or submission is claimed.

Use the archive containing only main.tex and values.tex, with main.tex as the root and pdfLaTeX as the processor. The bibliography and diagrams are inline. Check the conversion preview. Do not include this worksheet in the source upload.

Source SHA-256 is {manifest["source_sha256"]}. The published PDF uses the offline Tectonic build. Rebuilding with TeX Live may change the PDF bytes.
""".encode()


def save(path, data):
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)
    n.require(path.read_bytes() == data, "different existing file " + str(path))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--inventory",
        action="store_true",
        help="check all source bytes, tables and digests without parsing the PDF",
    )
    action.add_argument(
        "--check", action="store_true", help="verify archive, source inputs and PDF"
    )
    action.add_argument(
        "--trial",
        action="store_true",
        help="compile candidate bytes without publishing",
    )
    action.add_argument(
        "--save", action="store_true", help="write new files locally after checks"
    )
    action.add_argument(
        "--from-package",
        action="store_true",
        help="compile the existing archived sources",
    )
    cli.add_argument("--render", action="store_true")
    cli.add_argument("--texlive", action="store_true")
    cli.add_argument("--exact", action="store_true")
    args = cli.parse_args()
    args.study = "retention"
    args.offline = True
    n.require(
        not args.save or args.render and not args.texlive,
        "render the reference edition",
    )
    n.require(not args.exact or args.from_package, "exact requires a rebuild")
    files = latex.included(vars(n), HERE)
    doc = files["main.tex"].decode("ascii")
    n.require(
        doc.count(r"\begin{table}") == 6 and doc.count(r"\begin{figure}") == 2,
        "figure or table count",
    )
    source = (
        latex.bundle(files, STAMP) if args.trial or args.save else SOURCE.read_bytes()
    )
    actual = latex.read(source)
    n.require(actual == files, "different archived sources")
    verify = args.check or args.inventory
    pdf = PDF.read_bytes() if verify else latex.build(actual, args, vars(n), STAMP)
    if not verify:
        import tempfile

        with tempfile.TemporaryDirectory(prefix="sv-typeset-") as tmp:
            path = Path(tmp) / "candidate.pdf"
            path.write_bytes(pdf)
            compare(path)
    if args.trial:
        print("Candidate archive verified.", n.sha(source))
        return
    if args.save:
        save(SOURCE, source)
        save(PDF, pdf)
    if args.exact:
        n.require(pdf == PDF.read_bytes(), "non-identical PDF")
    if not args.inventory:
        compare(PDF)
    manifest = {
        "registration": n.PIN,
        "inputs": n.inputs(),
        "inputs_sha256": n.identity(),
        "files": {k: n.sha(v) for k, v in files.items()},
        "measurements": 0,
        "fabrication_approval": False,
        "published_pdf_sha256": n.sha(PDF.read_bytes()),
        "references": n.REFS,
        "source_date_epoch": STAMP,
        "pages": 10,
        "figures": 2,
        "tables": 6,
        "source_sha256": hashlib.sha256(source).hexdigest(),
    }
    recorded = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    fields = worksheet(doc, manifest)
    if args.save:
        save(STATE, recorded)
        save(FIELDS, fields)
    n.require(
        STATE.read_bytes() == recorded and FIELDS.read_bytes() == fields,
        "stale metadata",
    )
    if args.inventory:
        print("Source inventory and PDF digest only. Use --check for PDF text.")
    print(
        len(manifest["inputs"]),
        "source inputs, archive",
        n.sha(source),
        "PDF",
        n.sha(PDF.read_bytes()),
    )


if __name__ == "__main__":
    main()
