"""Compose the main submission with the supporting methods and compile only the archive."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAR = HERE / "silicon-verdict-full.tar.gz"
CORE = "94cae467a0f4139a0db7515ac7a2e2758214729c98e252c4dc443899bd7455dc"
COMMIT = "02474faae10fe49943b863d6b23453c3a6d1cb44"
GROUPS = {
    "A": [
        "recode",
        "portability",
        "mirror",
        "budget",
        "selection",
        "query",
        "annotation",
        "intervals",
        "stability",
        "compiler",
        "choices",
        "perturb",
        "cost",
        "censored",
        "recovery",
        "secondmap",
        "products",
        "deployment",
        "mask",
        "split",
    ],
    "B": [
        "common",
        "feedback",
        "panel",
        "maps",
        "devices",
        "fill",
        "diagnostics",
        "extraction",
        "intermediate",
        "wires",
        "footprint",
        "switching",
        "recurrence",
        "active",
        "transient",
        "capture",
        "carrier",
        "coupled",
        "boards",
        "serial",
        "serialpanel",
        "assignment",
        "robust",
    ],
    "C": [
        "controls",
        "activation",
        "period",
        "executed",
        "registers",
        "sample",
        "stored",
        "tiles",
        "capacitance",
        "ports",
        "resistance",
        "modelwindow",
        "reportorder",
        "capturetransfer",
        "spacing",
        "headroom",
        "transfer",
        "refine",
        "sampling",
        "rateband",
        "timestamp",
    ],
    "D": ["learning", "temperature", "temperaturefig", "skygrid"],
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def read(path):
    files = {}
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            name = entry.name
            need(
                entry.isfile()
                and 0 < entry.size < 4_000_000
                and name not in files
                and re.fullmatch(r"[\w-]+\.(tex|png|bbl|bib)", name, re.ASCII),
                "unexpected package member " + name,
            )
            files[name] = archive.extractfile(entry).read()
    return files


def pack(contents):
    output = io.BytesIO()
    with (
        gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as dest,
        tarfile.open(fileobj=dest, mode="w") as t,
    ):
        for k, v in sorted(contents.items()):
            item = tarfile.TarInfo(k)
            item.size = len(v)
            item.mode = 0o644
            t.addfile(item, io.BytesIO(v))
    return output.getvalue()


def verify_bib(bodies, require_bbl=True):
    tex = "\n".join(v.decode() for k, v in bodies.items() if k.endswith(".tex"))
    cites = {
        key.strip()
        for line in re.findall(r"\\cite\{([^}]+)\}", tex)
        for key in line.split(",")
    }
    bib = re.findall(r"@\w+\{([^,]+),", bodies["references.bib"].decode())
    need(
        len(bib) == len(set(bib)) and cites == set(bib),
        f"citation or duplicated reference {sorted(cites ^ set(bib))}",
    )
    if require_bbl:
        printed = re.findall(r"\\bibitem\{([^}]+)\}", bodies["main.bbl"].decode())
        need(
            len(printed) == len(cites) and set(printed) == cites,
            "stale compiled references",
        )
    inputs = re.findall(r"\\input\{([^}]+)\}", tex)
    need(
        len(inputs) == len(set(inputs))
        and set(inputs)
        == {k for k in bodies if k.endswith(".tex") and k != "main.tex"},
        "TeX input roster",
    )
    images = set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex))
    need(images == {k for k in bodies if k.endswith(".png")}, "different plot list")
    print(
        len(cites),
        "distinct cited references,",
        len(inputs) + 1,
        "TeX files,",
        len(images),
        "figures",
    )


def replace_once(src, anchor, insert):
    need(src.count(anchor) == 1, "expected one " + anchor)
    return src.replace(anchor, insert)


def merge_references(files):
    """Use a single published entry for papers common to the two studies."""
    body = files["references.bib"].decode()
    for original, key, identifier in (
        ("kurokawa2005", "kurokawa", "10.1093/ietfec/e88-a.11.3180"),
        ("kron2011", "kron", "1102.2950"),
    ):
        if not re.search(r"@\w+\{" + original + ",", body):
            continue

        def entry(k, identifier=identifier, body=body):
            found = re.findall(
                r"^@\w+\{" + re.escape(k) + r",.*?^\}\n", body, re.MULTILINE | re.DOTALL
            )
            need(
                len(found) == 1 and identifier in found[0],
                "unverified bibliography alias " + k,
            )
            return found[0]

        remove = entry(original)
        keep = entry(key)
        need("doi =" in keep and "journal =" in keep, "missing published record")
        body = body.replace(remove, "")

        def rewrite(m, key=key, original=original):
            return (
                r"\cite{"
                + ",".join(
                    key if z.strip() == original else z.strip() for z in m[1].split(",")
                )
                + "}"
            )

        for name in (n for n in files if n.endswith(".tex")):
            files[name] = re.sub(
                r"\\cite\{([^}]+)\}", rewrite, files[name].decode()
            ).encode()
    files["references.bib"] = body.encode()
    dois = [q.lower() for q in re.findall(r"(?im)^\s*doi\s*=\s*\{([^}]+)\}", body)]
    need(len(dois) == len(set(dois)), "duplicate DOI")


def compose(repo):
    paper = repo / "paper"
    # The short edition may be updated independently. Reconstruct this
    # publication against the immutable short version used by its authors.
    parent = HERE / "parent.tar.gz"
    need(sha(parent.read_bytes()) == CORE, "changed parent archive")
    base = read(parent)
    verify_bib(base)
    del base["main.bbl"]
    original = base["main.tex"].decode()
    additions = [
        "guide",
        "overview",
        "context",
        *(n for group in GROUPS.values() for n in group),
    ]
    files = ["tech-" + k + ".tex" for k in additions]
    interlude = "tech-guard.tex"
    base[interlude] = (HERE / interlude).read_bytes()
    need(
        set(files) | {interlude} == {k.name for k in HERE.glob("tech-*.tex")},
        "incomplete technical sources",
    )
    for name in files:
        base[name] = (HERE / name).read_bytes()
    for name in ("placement-order", "choice-loss", "same-clock", "temperature-change"):
        base[name + ".png"] = (HERE / (name + ".png")).read_bytes()
    for name in ("decision-area.png", "decision-area3.png"):
        base[name] = (paper / name).read_bytes()
    extra = "\n".join(
        (HERE / k).read_text() for k in ("additional.bib", "new-sources.bib")
    )
    base["references.bib"] += b"\n" + extra.encode()
    # Preserve every primary section. Only its navigation, abstract wrapper,
    # edition identifier and incoming references change in the combined file.
    main = replace_once(
        original,
        r"\begin{document}",
        r"\renewenvironment{abstract}{\head{Abstract}}{\par}"
        + "\n"
        + r"\begin{document}"
        + "\n"
        + r"\pdfbookmark[0]{Silicon Verdict}{front}",
    )
    main = replace_once(
        main, "\n" + r"\head{Abstract}" + "\n", "\n" + r"\begin{abstract}" + "\n"
    )
    main = replace_once(
        main,
        r"\head{1 \quad What is the decision?}",
        r"\end{abstract}" + "\n" + r"\head{1 \quad What is the decision?}",
    )
    main = replace_once(
        main,
        r"\page}[2]{\clearpage\noindent",
        r"\page}[2]{\clearpage\pdfbookmark[1]{#2}{study\thepage}\noindent",
    )
    main = replace_once(
        main,
        "Open hardware research " + r"\enspace / \enspace Pre-silicon study",
        "Pre-silicon study " + r"\enspace / \enspace Extended edition",
    )
    # Insert 07p between the measurement and layout studies.
    marker = r"\input{engineering.tex}"
    need(
        not any(
            b"\\page{07p " in data
            for name, data in base.items()
            if name.endswith(".tex") and name != interlude
        ),
        "duplicate interlude label",
    )
    main = replace_once(main, marker, r"\input{tech-guard.tex}" + "\n" + marker)
    anchor = r"\input{repro.tex}"
    appendix = "\n".join(r"\input{" + k + "}" for k in files)
    main = replace_once(main, anchor, anchor + "\n" + appendix)
    main = replace_once(
        main,
        r"\bibliographystyle{plain}",
        r"\pdfbookmark[0]{References}{bibliography}"
        + "\n"
        + r"\bibliographystyle{plain}",
    )
    base["main.tex"] = main.encode()
    merge_references(base)
    verify_bib(base, False)
    return base


def commands(folder, *argv):
    env = {
        **os.environ,
        "SOURCE_DATE_EPOCH": "1797292800",
        "TZ": "UTC",
        "FORCE_SOURCE_DATE": "1",
    }
    proc = subprocess.run(
        argv,
        cwd=folder,
        check=False,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=2400,
    )
    output = proc.stdout.decode(errors="replace")
    if proc.returncode:
        print(output[-1950:])
        raise RuntimeError("typesetting check failed " + argv[0])
    return output


def typeset(folder, packages, engine, offline):
    for f, v in packages.items():
        (folder / f).write_bytes(v)
    if engine == "texlive":
        opts = (
            "pdflatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-no-shell-escape",
            "main.tex",
        )
        commands(folder, *opts)
        commands(folder, "bibtex", "main")
        for _ in range(3):
            commands(folder, *opts)
    else:
        opts = ["tectonic", "--keep-logs", "--keep-intermediates"]
        loc = os.environ.get("SV_TEX_BUNDLE")
        if loc:
            opts.extend(["--bundle", str(Path(loc).resolve())])
        if offline:
            opts.append("-C")
        commands(folder, *opts, "main.tex")
    log = (folder / "main.log").read_text(errors="replace")
    bad = [
        s
        for s in log.splitlines()
        if any(
            t in s
            for t in (
                "undefined references",
                "undefined citations",
                "Overfull",
                "Missing character:",
                "LaTeX Error:",
                "multiply defined",
                "Rerun to get",
                "LaTeX Warning: Citation",
            )
        )
    ]
    if bad:
        print("Audit", bad[:16])
        raise ValueError("typesetting problems")
    result = {**packages, "main.bbl": (folder / "main.bbl").read_bytes()}
    verify_bib(result)
    return result


def inspect(folder, render):
    fonts = commands(folder, "pdffonts", "main.pdf").splitlines()[2:]
    need(
        fonts and not any(row.split()[-5] != "yes" or "Type 3" in row for row in fonts),
        "font coverage",
    )
    text = commands(folder, "pdftotext", "-layout", "main.pdf", "-")
    (folder / "rendered.txt").write_text(text)
    pages = text.strip().split("\f")
    short = [(k, len(p)) for k, p in enumerate(pages, 1) if len(p.strip()) < 200]
    need(
        not short and "??" not in text,
        "short page or unresolved reference " + repr(short),
    )
    print(
        "Pages",
        len(pages),
        "embedded fonts",
        len(fonts),
        "printed text",
        folder / "rendered.txt",
    )
    main = (folder / "main.tex").read_text()
    joined = re.sub(
        r"\\input\{([a-z0-9-]+\.tex)\}", lambda m: (folder / m[1]).read_text(), main
    )
    labels = re.findall(r"\\page\{([A-Z0-9]+[a-z]?)\s", joined)
    need(
        len(labels) == joined.count(r"\page{") == len(set(labels)),
        "duplicated or absent section",
    )
    need(len(pages) > len(labels) + 1, "missing bibliography")
    for n, label in enumerate(labels, 2):
        lines = [v.strip() for v in pages[n - 1].splitlines() if v.strip()]
        need(
            lines[1].split()[0] == label and lines[-1].split()[-1] == str(n),
            f"wrong section on page {n}, expected {label}, got {lines[1][:40]}",
        )
    need("References" in pages[len(labels) + 1][:220], "misplaced reference section")
    if render:
        command = ("pdftoppm", "-scale-to", "1120", "-png", "main.pdf", "p")
        commands(folder, *command)
        need(len(list(folder.glob("p-*.png"))) == len(pages), "missing page rendering")
    return len(pages)


def publication(body, pages):
    return {
        "archive": sha(TAR.read_bytes()),
        "pages": pages,
        "pdf": sha(body),
        "parent_sha256": CORE,
        "parent_commit": COMMIT,
        "physical": False,
        "approved": False,
        "engine": "tectonic",
    }


def validate_publication(pdf, record):
    need(
        isinstance(record["pages"], int) and record["pages"] > 100, "invalid page count"
    )
    need(pdf.startswith(b"%PDF-") and pdf.strip().endswith(b"%%EOF"), "PDF truncated")
    need(
        publication(pdf, record["pages"]) == record, "publication differs from release"
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, default=HERE.parents[1])
    cli.add_argument("--out", type=Path)
    cli.add_argument("--engine", choices=("tectonic", "texlive"), default="tectonic")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--from-package",
        action="store_true",
        help="compile a fresh copy of the published tarball",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="reconstruct and verify the source package and publication without TeX",
    )
    mode.add_argument(
        "--publish",
        action="store_true",
        help="compose the source, then build from the archive",
    )
    for name in ("offline", "exact", "render"):
        cli.add_argument("--" + name, action="store_true")
    opts = cli.parse_args()
    need(
        not opts.publish or opts.engine == "tectonic",
        "use Tectonic to issue a new edition",
    )
    need(not opts.exact or opts.from_package, "exact comparison needs --from-package")
    repo = opts.repo.resolve()
    dest = opts.out.resolve() if opts.out else repo
    root = dest / "build/technical"
    target = dest / "output/pdf/silicon-verdict-full.pdf"
    release = HERE / "publication.json"
    content = compose(repo)
    if opts.publish:
        root.mkdir(exist_ok=True, parents=True)
        tmp = Path(tempfile.mkdtemp(dir=root, prefix="sources-"))
        prepared = typeset(tmp, content, opts.engine, opts.offline)
        TAR.write_bytes(pack(prepared))
    current = read(TAR)
    verify_bib(current)
    need(
        {k: b for k, b in current.items() if k != "main.bbl"} == content,
        "archive differs from evidence",
    )
    need(pack(current) == TAR.read_bytes(), "noncanonical source archive")
    print(sha(TAR.read_bytes()), TAR.name)
    if not opts.publish:
        record = json.loads(release.read_text())
        validate_publication(target.read_bytes(), record)
        print(record["pdf"], "published", target.name)
    if opts.check:
        return
    root.mkdir(exist_ok=True, parents=True)
    folder = Path(tempfile.mkdtemp(dir=root, prefix="archive-"))
    print("Compiling extracted archive in", folder, flush=True)
    compiled = typeset(folder, current, opts.engine, opts.offline)
    pages = inspect(folder, opts.render)
    pdf = (folder / "main.pdf").read_bytes()
    if opts.publish:
        need(
            compiled["main.bbl"] == current["main.bbl"],
            "stale bibliography after packaging",
        )
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(pdf)
        record = publication(pdf, pages)
        release.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        validate_publication(target.read_bytes(), json.loads(release.read_text()))
    else:
        if opts.exact:
            need(
                pdf == target.read_bytes() and pages == record["pages"],
                "different PDF bytes",
            )
        target = root / (opts.engine + ".pdf")
        target.write_bytes(pdf)
    print(sha(pdf), target.name)
    (root / ("latest-" + opts.engine + ".json")).write_text(
        json.dumps(
            {"directory": folder.name, "pages": pages, "sha256": sha(pdf)},
            sort_keys=True,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
