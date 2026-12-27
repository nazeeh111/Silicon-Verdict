"""Compile the two-file submission in isolation and audit its rendered output."""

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

HERE = Path(__file__).resolve().parent
ROOT = tables.ROOT
WORK = ROOT / "build/queries"
TEX = HERE / "layout-queries-source.tar.gz"
PDF = ROOT / "output/pdf/layout-queries.pdf"
INDEX = HERE / "publication.json"
EPOCH = 1797379200
need = tables.need


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source(revision):
    material = (HERE / "study.tex").read_bytes()
    refs = set(re.findall(rb"\\bibitem\{([a-z]+)\}", material))
    used = {
        q for v in re.findall(rb"\\cite\{([^}]+)\}", material) for q in v.split(b",")
    }
    need(used == refs and len(refs) == 8, "unresolved source")
    need(material.count(b"SG13CMOS5L") == 2 and b"SG13G2" not in material,
         "wrong process or cell library")
    return {"main.tex": material, "values.tex": tables.export(revision)}


def package(files):
    stream = io.BytesIO()
    with (
        gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as compressed,
        tarfile.open(
            fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT
        ) as output,
    ):
        for path, blob in sorted(files.items()):
            info = tarfile.TarInfo(path)
            info.size = len(blob)
            info.mode = 0o644
            info.mtime = EPOCH
            output.addfile(info, io.BytesIO(blob))
    return stream.getvalue()


def unpack(raw):
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as bundle:
        need(
            bundle.getnames() == ["main.tex", "values.tex"],
            "unexpected source inventory",
        )
        members = bundle.getmembers()
        need(all(m.isfile() and 0 < m.size < 80000 for m in members), "invalid member")
        return {m.name: bundle.extractfile(m).read() for m in members}


def run(folder, *args):
    env = {
        **os.environ,
        "SOURCE_DATE_EPOCH": str(EPOCH),
        "FORCE_SOURCE_DATE": "1",
        "TZ": "UTC",
    }
    output = subprocess.run(
        args,
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        env=env,
    )
    if output.returncode:
        print(output.stdout.decode(errors="replace")[-1600:])
        raise ValueError("command failed " + args[0])
    return output.stdout.decode(errors="replace")


def metadata(revision, buff, pdf):
    return {
        "source_commit": revision,
        "evidence": tables.digest(tables.DATA / "index.json"),
        "base_replay": tables.digest(tables.OLD / "repeats/comparison.json"),
        "tex": sha(buff),
        "pdf": sha(pdf),
        "source_date_epoch": EPOCH,
        "files": {name: sha(value) for name, value in unpack(buff).items()},
        "physical": False,
        "approved": False,
    }


def assemble(archive, opts):
    data = unpack(archive)
    WORK.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(dir=WORK, prefix="rebuild-"))
    print("Extracted into", target.relative_to(ROOT), flush=True)
    for name, body in data.items():
        (target / name).write_bytes(body)
    if opts.texlive:
        for _ in range(3):
            run(
                target,
                "pdflatex",
                "-no-shell-escape",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "main.tex",
            )
    else:
        cmd = ["tectonic", "--keep-intermediates", "--keep-logs"]
        if os.environ.get("SV_TEX_BUNDLE"):
            cmd.extend(["--bundle", str(Path(os.environ["SV_TEX_BUNDLE"]).resolve())])
        if opts.offline:
            cmd.append("-C")
        run(target, *cmd, "main.tex")
    log = (target / "main.log").read_text(errors="replace")
    warnings = [
        k
        for k in log.splitlines()
        if any(
            w in k
            for w in (
                "Overfull",
                "undefined references",
                "undefined citations",
                "Missing character:",
                "LaTeX Warning: Citation",
                "LaTeX Error:",
                "multiply defined",
                "Rerun to get",
            )
        )
    ]
    text = run(target, "pdftotext", "-layout", "main.pdf", "-")
    (target / "text.txt").write_text(text)
    pages = [k for k in text.split("\f") if k.strip()]
    fonts = run(target, "pdffonts", "main.pdf").splitlines()[2:]
    if opts.render:
        run(target, "pdftoppm", "-scale-to", "1080", "-png", "main.pdf", "page")
        need(len(list(target.glob("page-*.png"))) == len(pages), "images missing")
    print(
        "Pages",
        len(pages),
        "lengths",
        [len(z.strip()) for z in pages],
        "fonts",
        len(fonts),
        flush=True,
    )
    if warnings:
        print(*warnings[:14], sep="\n")
    need(not warnings and len(pages) == 8, "check typesetting")
    need(all(len(k) > 1100 for k in pages), "unexpected thin page")
    need(
        fonts and all(k.split()[-5] == "yes" and "Type 3" not in k for k in fonts),
        "unembedded font",
    )
    need(
        all(
            word in text
            for word in ("Abstract", "References", "Adaptive", "Historical", "124,416")
        ),
        "missing evidence",
    )
    return (target / "main.pdf").read_bytes()


def main(opts):
    issue = bool(opts.publish)
    current = {} if issue else json.loads(INDEX.read_bytes())
    revision = opts.publish if issue else current["source_commit"]
    expected = source(revision)
    archive = package(expected) if issue else TEX.read_bytes()
    need(unpack(archive) == expected, "source package drift")
    if opts.check:
        pdf = PDF.read_bytes()
    else:
        pdf = assemble(archive, opts)
    info = metadata(revision, archive, pdf)
    print("Source", sha(archive), "PDF", sha(pdf))
    if issue:
        need(
            not opts.texlive and opts.render,
            "issue a visually checkable Tectonic edition",
        )
        for k in ["index.json", "results.json", "proofs.json", "forecast.json"]:
            path = tables.DATA / k
            frozen = subprocess.check_output(
                ["git", "show", revision + ":" + path.relative_to(ROOT).as_posix()],
                cwd=ROOT,
            )
            need(frozen == path.read_bytes(), "source revision mismatch")
        TEX.write_bytes(archive)
        PDF.write_bytes(pdf)
        INDEX.write_text(json.dumps(info, sort_keys=True, indent=2) + "\n")
    else:
        need(
            current == metadata(revision, archive, PDF.read_bytes()),
            "published evidence mismatch",
        )
        if opts.exact:
            need(info == current, "rebuild differs")
    print(
        "Verified all eight references and the matched numerical inputs. No device measurements."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--publish", metavar="RESULT_COMMIT")
    target.add_argument("--from-package", action="store_true")
    target.add_argument("--check", action="store_true")
    cli.add_argument("--render", action="store_true")
    cli.add_argument("--texlive", action="store_true")
    cli.add_argument("--offline", action="store_true")
    cli.add_argument("--exact", action="store_true")
    opts = cli.parse_args()
    need(not opts.exact or opts.from_package, "exact requires a rebuild")
    need(not opts.render or not opts.check, "render with a TeX engine")
    main(opts)
