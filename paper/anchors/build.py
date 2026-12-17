"""Publish or verify the standalone two-file paper on calibration gains."""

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

import tables

ROOT = tables.ROOT
HERE = Path(__file__).resolve().parent
WORK = ROOT / "build/calibration-paper"
BUNDLE = HERE / "calibration-gains-source.tar.gz"
PDF = ROOT / "output/pdf/calibration-gains.pdf"
INDEX = HERE / "publication.json"
EPOCH = 1797465600
need = tables.need
REFS = {
    "spo": "10.1287/mnsc.2020.3922",
    "data": "10.18419/DARUS-5866",
    "schutte": "10.24963/ijcai.2024/538",
    "yamao": "proceedings.mlr.press/v337/yamao26a",
    "kilian": "10.1109/TVLSI.2023.3252471",
    "gum": "10.59161/JCGM100-2008E",
}


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def inputs():
    text = (HERE / "main.tex").read_text("ascii")
    refs = re.findall(
        r"\\bibitem\{([a-z]+)\}(.+?)(?=\\bibitem|\\end\{thebibliography\})",
        text,
        re.DOTALL,
    )
    used = {
        k
        for group in re.findall(r"\\cite(?:\[[^\]]+\])?\{([^}]+)\}", text)
        for k in group.split(",")
    }
    need(len(refs) == 6 and set(dict(refs)) == set(REFS) == used, "citation inventory")
    for key, citation in refs:
        need(REFS[key] in citation, "wrong reference link")
    need(tables.PIN in text, "data revision")
    return {"main.tex": text.encode("ascii"), "values.tex": tables.report()}


def pack(files):
    out = io.BytesIO()
    with (
        gzip.GzipFile(filename="", mode="wb", mtime=0, fileobj=out) as z,
        tarfile.open(mode="w", fileobj=z, format=tarfile.USTAR_FORMAT) as t,
    ):
        for name, raw in sorted(files.items()):
            row = tarfile.TarInfo(name)
            row.size = len(raw)
            row.mtime = EPOCH
            row.mode = 0o644
            t.addfile(row, io.BytesIO(raw))
    return out.getvalue()


def unpack(blob):
    with tarfile.open(mode="r:gz", fileobj=io.BytesIO(blob)) as t:
        need(t.getnames() == ["main.tex", "values.tex"], "invalid inventory")
        files = {}
        for member in t:
            need(member.isfile() and 0 < member.size < 65536, "unexpected member")
            files[member.name] = t.extractfile(member).read()
        return files


def compile_archive(files, config):
    WORK.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="extracted-", dir=WORK))
    print("Compiling in", directory.relative_to(ROOT), flush=True)
    for name, raw in files.items():
        (directory / name).write_bytes(raw)
    env = {
        **os.environ,
        "SOURCE_DATE_EPOCH": str(EPOCH),
        "FORCE_SOURCE_DATE": "1",
        "TZ": "UTC",
    }

    def run(*args):
        p = subprocess.run(
            args,
            cwd=directory,
            env=env,
            timeout=2400,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        log = p.stdout.decode(errors="replace")
        if p.returncode:
            print(log[-1300:])
            raise ValueError("failed " + str(args[0]))
        return log

    if config.texlive:
        for _ in range(3):
            run(
                "pdflatex",
                "-no-shell-escape",
                "-halt-on-error",
                "-interaction=nonstopmode",
                "main.tex",
            )
    else:
        command = ["tectonic", "--keep-intermediates", "--keep-logs"]
        if os.getenv("SV_TEX_BUNDLE"):
            command += ["--bundle", str(Path(os.environ["SV_TEX_BUNDLE"]).resolve())]
        if config.offline:
            command.append("-C")
        run(*command, "main.tex")
    log = (directory / "main.log").read_text(errors="replace")
    flags = [
        "Overfull",
        "undefined references",
        "undefined citations",
        "Missing character:",
        "LaTeX Warning: Citation",
        "LaTeX Error:",
        "multiply defined",
        "Rerun to get",
    ]
    bad = [s for s in log.splitlines() if any(key in s for key in flags)]
    need(not bad, str(bad[:10]))
    text = run("pdftotext", "-layout", "main.pdf", "-")
    pages = [t for t in text.split("\f") if t.strip()]
    fonts = run("pdffonts", "main.pdf").splitlines()[2:]
    print(
        "Pages",
        len(pages),
        "lengths",
        [len(t.strip()) for t in pages],
        "fonts",
        len(fonts),
        flush=True,
    )
    need(
        fonts
        and all(row.split()[-5] == "yes" and "Type 3" not in row for row in fonts),
        "missing embedded fonts",
    )
    need(len(pages) == 6 and all(len(p.strip()) > 1450 for p in pages), "page layout")
    for page, key in zip(
        pages,
        ["Abstract", "978.465", "365.859", "0.0665620997", "107.053", "References"],
        strict=True,
    ):
        need(key in page and "??" not in page, "evidence missing on " + key)
    if config.render:
        run("pdftoppm", "-scale-to", "1100", "-png", "main.pdf", "page")
        need(len(list(directory.glob("page-*.png"))) == 6, "page inventory")
    return (directory / "main.pdf").read_bytes()


def main(opts):
    original = inputs()
    raw = pack(original) if opts.publish else BUNDLE.read_bytes()
    files = unpack(raw)
    need(original == files, "package differs from source")
    report = PDF.read_bytes() if opts.check else compile_archive(files, opts)
    if opts.publish:
        for k in tables.INPUTS:
            source = tables.DATA / k
            expected = subprocess.check_output(
                [
                    "git",
                    "--no-replace-objects",
                    "show",
                    tables.PIN + ":" + source.relative_to(ROOT).as_posix(),
                ],
                cwd=ROOT,
            )
            need(expected == source.read_bytes(), "wrong result revision " + k)
    data = {
        "analysis": tables.PIN,
        "results_sha256": {
            name: tables.digest(tables.DATA / name) for name in tables.INPUTS
        },
        "bundle_sha256": sha(raw),
        "sources": {k: sha(s) for k, s in files.items()},
        "published_pdf_sha256": sha(report if opts.publish else PDF.read_bytes()),
        "source_date_epoch": EPOCH,
        "project_measurements": 0,
        "external_data": True,
        "approval": False,
        "references": REFS,
    }
    if opts.publish:
        BUNDLE.write_bytes(raw)
        PDF.write_bytes(report)
        INDEX.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    else:
        need(data == json.loads(INDEX.read_bytes()), "changed paper or evidence")
    if opts.exact:
        need(report == PDF.read_bytes(), "published bytes differ")
    print("Archive", sha(raw), "compiled PDF" if not opts.check else "PDF", sha(report))
    print(
        "Verified six citations, ten input files and the numerical tables. Historical external measurements only."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    kind = cli.add_mutually_exclusive_group(required=True)
    kind.add_argument("--check", action="store_true")
    kind.add_argument("--publish", action="store_true")
    kind.add_argument("--from-package", action="store_true")
    cli.add_argument("--render", action="store_true")
    cli.add_argument("--exact", action="store_true")
    cli.add_argument("--offline", action="store_true")
    cli.add_argument("--texlive", action="store_true")
    config = cli.parse_args()
    need(
        not config.publish or (config.render and not config.texlive),
        "publish rendered Tectonic only",
    )
    need(
        not config.check or not (config.render or config.texlive or config.exact),
        "rebuild required",
    )
    main(config)
