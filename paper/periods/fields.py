"""Read the text and metadata from the exact preprint bundle and PDF."""

import argparse
import hashlib
import json
import re
import subprocess
import tarfile
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "clock-coverage"
SOURCE = HERE / (NAME + "-source.tar.gz")
PDF = HERE.parents[1] / "output/pdf" / (NAME + ".pdf")
FIELD = HERE / "arxiv-fields.md"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalize(s):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKC", s).lower())


def content():
    lock = json.loads((HERE / "publication.json").read_bytes())
    require(
        sha(SOURCE.read_bytes()) == lock["source_sha256"]
        and sha(PDF.read_bytes()) == lock["published_pdf_sha256"],
        "package identity",
    )
    with tarfile.open(SOURCE, "r:gz") as archive:
        members = archive.getmembers()
        require(
            [m.name for m in members] == ["main.tex", "values.tex"]
            and all(m.isfile() and 0 < m.size < 65536 for m in members),
            "unexpected upload contents",
        )
        raw = {m.name: archive.extractfile(m).read() for m in members}
    require({k: sha(b) for k, b in raw.items()} == lock["files"], "member digest")
    tex = raw["main.tex"].decode("ascii")
    constants = raw["values.tex"].decode("ascii")
    (title,) = re.findall(r"pdftitle=\{([^{}]+)\}", tex)
    (abstract,) = re.findall(
        r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.DOTALL
    )
    for key, value in re.findall(
        r"\\newcommand\{\\([A-Za-z]+)\}\{%\s*([\d.]+)\}", constants
    ):
        abstract = abstract.replace("\\" + key + "{}", value)
    abstract = " ".join(abstract.split())
    require(
        len(abstract) < 1920
        and len(abstract) > 500
        and set(abstract).isdisjoint("\\$}{"),
        "unexpanded abstract",
    )
    text = subprocess.check_output(["pdftotext", "-layout", str(PDF), "-"]).decode()
    pages = [p for p in text.split("\f") if p.strip()]
    require(
        len(pages) == lock["pages"]
        and normalize(title) in normalize(pages[0])
        and normalize(abstract) in normalize(pages[0]),
        "rendered title or abstract",
    )
    refs = set(re.findall(r"\\bibitem\{([a-z]+)\}", tex))
    cues = {
        k for group in re.findall(r"\\cite\{([^{}]+)\}", tex) for k in group.split(",")
    }
    require(
        refs == cues == lock["references"].keys()
        and len(refs) == len(lock["references"]) > 0,
        "reference inventory",
    )
    figures, tables = (
        tex.count("\\begin{" + kind + "}") for kind in ("figure", "table")
    )
    source_hash = lock["source_sha256"]
    return f"""# arXiv metadata for the clock coverage study

[Download the LaTeX archive](clock-coverage-source.tar.gz) or [read the compiled PDF](../../output/pdf/clock-coverage.pdf). This worksheet stays outside the archive. The root file is `main.tex`. Use pdfLaTeX and check the [arXiv TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [field guide](https://info.arxiv.org/help/prep.html) before submission.

## Title

{title}

## Abstract

{abstract}

## Comments

{len(pages)} pages, {figures} figures, {tables} tables. Static timing estimates for two routed adder assignments and synthetic pulse records. Code and data at https://github.com/nazeeh111/Silicon-Verdict

## Required author decisions

The manuscript leaves the author line blank. The responsible human authors must confirm names, order, affiliations, consent, distribution license, category and any endorsement. The candidate category is [Hardware Architecture](https://arxiv.org/category_taxonomy) (cs.AR). This package has not been submitted.

## Identity

The SHA-256 digest of the LaTeX archive is `{source_hash}`. Run `python3 -B paper/periods/fields.py` from the project root to compare these fields with the archived sources and rendered abstract.
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    a = parser.parse_args()
    b = content().encode()
    if a.write and not FIELD.exists():
        with FIELD.open("xb") as stream:
            stream.write(b)
    require(FIELD.read_bytes() == b, "stale metadata")
    print(
        NAME,
        sha(SOURCE.read_bytes()),
        sha(PDF.read_bytes()),
        "metadata and abstract match",
    )
