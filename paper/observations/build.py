"""Prepare, compile or check the two-file archive for the clock wire access paper."""

import argparse
import json
import os
import re
import subprocess
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from paper import paired_build as source

from . import numbers as n

BASE = n.HERE
PDF = n.ROOT / "output" / "pdf" / (n.NAME + ".pdf")
ARCHIVE = BASE / (n.NAME + "-source.tar.gz")
DATE = int(datetime(2027, 1, 1, tzinfo=UTC).timestamp())
FIELDS = BASE / "arxiv-fields.md"
PROOF = BASE / "publication.json"


def norm(data):
    return "".join(
        unicodedata.normalize("NFKC", data).replace("−", "-").replace("–", "-").split()
    )


def inspect(pdf):
    text = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
    pages = [p.strip() for p in text.split("\f") if p.strip()]
    for num, page in enumerate(pages, 1):
        lines = [s for s in page.splitlines() if s.strip()]
        print(
            num, len(page), len(lines), lines[0].strip()[:65], lines[-2].strip()[-55:]
        )
    n.check(
        len(pages) == len(n.ANCHORS) and "??" not in text,
        "wrong pagination or missing citations",
    )
    for anchor, page in zip(n.ANCHORS, pages, strict=True):
        n.check(
            norm(anchor) in norm(page) and len(page) > 1400, "page anchor " + anchor
        )
    tables, _ = n.build_rows()
    n.check(tables.keys() == n.PAGES.keys(), "table list")
    checked = 0
    for name, rows in tables.items():
        lines = [norm(x) for x in pages[n.PAGES[name] - 1].splitlines()]
        indexes = []
        for row in rows:
            label = norm("".join(row))
            n.check(lines.count(label) == 1, "unmatched numerical row " + str(row))
            indexes.append(lines.index(label))
            checked += 1
        n.check(indexes == sorted(set(indexes)), "row order " + name)
    links = set(
        re.findall(
            r"https?://\S+",
            subprocess.check_output(["pdfinfo", "-url", str(pdf)], text=True),
        )
    )
    expected = {n.BASE, n.LINK, n.TOOLS} | set(n.REFS.values())
    n.check(links == expected, "different references " + str(links ^ expected))
    fonts = subprocess.check_output(["pdffonts", str(pdf)], text=True).splitlines()[2:]
    n.check(
        fonts and all(l.split()[-5] == "yes" and "Type 3" not in l for l in fonts),
        "fonts",
    )
    n.check(n.identity()[:16] in norm(pages[-1]), "wrong study ID")
    print(
        "Checked", checked, "rows,", len(fonts), "embedded fonts,", len(links), "URLs"
    )


def compile_pdf(members, texlive):
    env = {
        **os.environ,
        "SOURCE_DATE_EPOCH": str(DATE),
        "FORCE_SOURCE_DATE": "1",
        "TZ": "UTC",
    }
    with tempfile.TemporaryDirectory(prefix="sv-typeset-wires-") as d:
        root = Path(d)
        for name, raw in members.items():
            with (root / name).open("xb") as f:
                f.write(raw)
        if texlive:
            calls = [
                [
                    "pdflatex",
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "main.tex",
                ]
            ] * 3
        else:
            args = ["tectonic", "--keep-logs", "-C"]
            if env.get("SV_TEX_BUNDLE"):
                args.extend(["--bundle", str(Path(env["SV_TEX_BUNDLE"]).resolve())])
            calls = [[*args, "main.tex"]]
        for cmd in calls:
            proc = subprocess.run(
                cmd, cwd=d, env=env, capture_output=True, check=False, timeout=2400
            )
            n.check(
                proc.returncode == 0,
                (proc.stderr + proc.stdout)[-1100:].decode(errors="replace"),
            )
        log = (root / "main.log").read_text(errors="replace").splitlines()
        flags = (
            "Overfull",
            "undefined references",
            "undefined citations",
            "LaTeX Error:",
            "Missing character:",
            "LaTeX Warning: Citation",
            "multiply defined",
            "Rerun to get",
            "Token not allowed in a PDF string",
        )
        errors = [l for l in log if any(k in l for k in flags)]
        if errors:
            print(errors[:8])
        target = root / "main.pdf"
        inspect(target)
        n.check(not errors, "typesetting warnings")
        return target.read_bytes()


def write(path, raw):
    if not path.exists():
        with path.open("xb") as f:
            f.write(raw)
    n.check(
        path.is_file() and not path.is_symlink() and path.read_bytes() == raw,
        "different file " + path.name,
    )


def worksheet(text, manifest):
    abstract = " ".join(
        text.split(r"\begin{abstract}")[1].split(r"\end{abstract}")[0].split()
    )
    n.check(
        len(abstract) <= 1800 and "\\" not in abstract,
        "abstract unsuitable for metadata",
    )
    return f"""# Submission worksheet

[Paper](../../output/pdf/wire-access.pdf) · [LaTeX source](wire-access-source.tar.gz) · [TeX guidance](https://info.arxiv.org/help/submit_tex.html) · [Metadata](https://info.arxiv.org/help/prep.html)

## Title

Clock Wire Access Under Bounded Error and a Known Outage

## Abstract

{abstract}

## Comments

{len(n.ANCHORS)} pages, two figures and six tables. Retrospective capacitor models and exact proofs for a bounded observation problem. Project at {n.BASE}.

## Author decisions before any submission

The contributor credit is provisional. Confirm all human authors, order, affiliations, consent, licensing, category and endorsement. Consider cs.AR and the relevance of cs.DM. Review overlap with the timing and implementation papers. Four layouts are shared. The present article studies observation failure, mathematical worst cases and a model of charge. No paper has been submitted.

Use the two-file source archive, with main.tex as root and pdfLaTeX as processor. The bibliography and drawings are inline. Check the converted PDF in the submission preview. Keep this worksheet out of the source archive.

Archive SHA-256 is {manifest["archive_sha256"]}. Reference PDF SHA-256 is {manifest["pdf_sha256"]}.
""".encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    for flag in ("trial", "save", "check", "inventory", "from-package"):
        group.add_argument("--" + flag, action="store_true")
    cli.add_argument("--texlive", action="store_true")
    cli.add_argument("--exact", action="store_true")
    a = cli.parse_args()
    n.check(
        not a.texlive or a.trial or a.from_package, "choose a trial or archive rebuild"
    )
    n.check(not a.exact or a.from_package, "exact needs archive rebuild")
    current = source.included(vars(n), BASE)
    text = current["main.tex"].decode("ascii")
    n.check(
        text.count(r"\begin{figure}") == 2
        and text.count(r"\begin{table}") == len(n.PAGES),
        "floats",
    )
    archive = (
        source.bundle(current, DATE) if a.save or a.trial else ARCHIVE.read_bytes()
    )
    files = source.read(archive)
    n.check(files == current, "the deposited source differs")
    if a.inventory or a.check:
        pdf = PDF.read_bytes()
        if a.check:
            inspect(PDF)
    else:
        pdf = compile_pdf(files, a.texlive)
    print(
        "Rebuilt PDF" if not a.check and not a.inventory else "Reference PDF",
        len(pdf),
        source.sha(pdf),
    )
    if a.trial:
        return
    if a.save:
        write(ARCHIVE, archive)
        write(PDF, pdf)
    if a.exact:
        n.check(PDF.read_bytes() == pdf, "PDF bytes differ")
    doc = {
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "measurements": 0,
        "evidence": "isolated_capacitor_models_and_exact_access_certificates",
        "schema": "sv-wire-access-article-1",
        "date_epoch": DATE,
        "pages": len(n.ANCHORS),
        "tables": len(n.PAGES),
        "figures": 2,
        "references": n.REFS,
        "base_revision": n.PIN,
        "solver_revision": n.SOLVER,
        "inputs": n.inputs(),
        "input_sha256": n.identity(),
        "pdf_sha256": source.sha(PDF.read_bytes()),
        "files": {k: source.sha(v) for k, v in files.items()},
        "archive_sha256": source.sha(archive),
    }
    for path, raw in [
        (PROOF, (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()),
        (FIELDS, worksheet(text, doc)),
    ]:
        if a.save:
            write(path, raw)
        n.check(path.read_bytes() == raw, "stale " + path.name)
    print("Archive", len(archive), source.sha(archive), len(n.inputs()), "study inputs")


if __name__ == "__main__":
    main()
