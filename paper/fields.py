"""Prepare copyable arXiv fields from the exact source bundle and published PDF."""

import argparse
import hashlib
import re
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "silicon-verdict-source.tar.gz"
PDF = HERE.parent / "output" / "pdf" / "silicon-verdict.pdf"
FIELDS = HERE / "arxiv-fields.md"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(tex, values, pages):
    (title,) = re.findall(r"pdftitle=\{([^{}]+)\}", tex)
    (text,) = re.findall(r"\\begin\{abstract\}(.+?)\\end\{abstract\}", tex, re.DOTALL)
    abstract = " ".join(text.split())
    for name in ("jointLead", "jointLoss"):
        (value,) = re.findall(r"\\newcommand\{\\" + name + r"\}\{([^{}]+)\}", values)
        abstract = abstract.replace("\\" + name + "{}", value)
    abstract = re.sub(r"\$(\d+(?:\.\d+)?)\\ps\$", r"\1 ps", abstract)
    require(0 < len(abstract) <= 1920, "arXiv abstract length")
    require(
        all(s.isascii() and not set(s) & set("\\$${}") for s in (title, abstract)),
        "unexpanded metadata macro",
    )
    tables = tex.count(r"\begin{table}")
    figures = tex.count(r"\begin{figure}")
    require(
        tables == tex.count(r"\end{table}") and figures == tex.count(r"\end{figure}"),
        "float counts",
    )
    return (
        title,
        abstract,
        f"{pages} pages, {figures} figures, {tables} tables. Pre-silicon study. Code and data at https://github.com/nazeeh111/Silicon-Verdict",
    )


def prepare():
    allowed = {
        "main.tex",
        "main.bbl",
        "references.bib",
        "reproduction.tex",
        "values.tex",
        "placement.tex",
        "visibility.tex",
        "samples.tex",
        "compressors.tex",
        "search.tex",
        "instrument.tex",
        "contrasts.tex",
    }
    with tarfile.open(ARCHIVE, "r:gz") as archive:
        names = archive.getnames()
        require(
            len(names) == len(allowed) and set(names) == allowed,
            "unexpected upload files",
        )
        body = {}
        for item in archive:
            require(item.isfile() and item.size < 4000000, "invalid upload member")
            data = archive.extractfile(item).read()
            if item.name != "main.bbl":
                require(
                    data == (HERE / item.name).read_bytes(),
                    "archive differs from source",
                )
            body[item.name] = data.decode()
    info = subprocess.check_output(["pdfinfo", str(PDF)], text=True)
    (pages,) = re.findall(r"^Pages:\s+(\d+)$", info, re.MULTILINE)
    article = "\n".join(body[k] for k in ("main.tex", "reproduction.tex", "compressors.tex"))
    title, abstract, comments = fields(article, body["values.tex"], int(pages))
    (author,) = re.findall(r"^Author:\s+(.+)$", info, re.MULTILINE)
    require(
        re.search(r"^Title:\s+" + re.escape(title) + r"$", info, re.MULTILINE),
        "PDF title mismatch",
    )
    require("pdfauthor={" + author + "}" in article, "PDF author mismatch")
    checksum = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    return f"""# arXiv submission fields

Use the [source package](silicon-verdict-source.tar.gz) with `main.tex` at the root and pdfLaTeX. Keep this worksheet outside the upload. Read the [TeX instructions](https://info.arxiv.org/help/submit_tex.html) and [metadata requirements](https://info.arxiv.org/help/prep.html) before using the submission preview. No submission has been made by this workflow.

## Title

{title}

## Abstract

{abstract}

## Comments

{comments}

## Author review

The PDF credits **{author}**. Confirm the complete list of responsible human authors, order, affiliations and consent in the paper and submission form. Confirm the distribution license, category and any endorsement. The [hardware architecture category](https://arxiv.org/category_taxonomy) (cs.AR) is a candidate for author review. The paper discloses automated assistance.

## Source identity

The SHA-256 digest of the upload archive is `{checksum}`. Run `python3 -B paper/fields.py` to compare these fields with the exact package and the published PDF. The source and PDF are independently rebuilt by the [TeX checks](README.md).
"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--record", action="store_true", help="regenerate the worksheet after review"
    )
    args = p.parse_args()
    body = prepare()
    if args.record:
        FIELDS.write_text(body)
    require(FIELDS.read_text() == body, "different arXiv fields")
    print(
        "Checked title, expanded abstract, page and float counts, byline and source identity"
    )
