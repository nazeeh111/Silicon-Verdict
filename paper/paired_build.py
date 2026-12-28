"""Rebuild a standalone transfer study from the exact two files in its archive."""

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import runpy
import subprocess
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
DATE = int(datetime(2026, 12, 19, tzinfo=UTC).timestamp())


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def bundle(files, stamp=DATE):
    buf = io.BytesIO()
    with (
        gzip.GzipFile(
            fileobj=buf, filename="", mode="wb", compresslevel=9, mtime=0
        ) as outer,
        tarfile.open(fileobj=outer, mode="w", format=tarfile.USTAR_FORMAT) as tar,
    ):
        for name, raw in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(raw)
            entry.mtime = stamp
            entry.mode = 0o644
            tar.addfile(entry, io.BytesIO(raw))
    return buf.getvalue()


def read(blob):
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        check(
            tar.getnames() == ["main.tex", "values.tex"], "unexpected LaTeX inventory"
        )
        check(
            all(f.isfile() and 0 < f.size < 65536 for f in tar.getmembers()),
            "invalid submission file",
        )
        return {k: tar.extractfile(k).read() for k in tar.getnames()}


def included(spec, path):
    text = (path / "main.tex").read_text("ascii")
    label_list = re.findall(
        r"\\bibitem\{(\w+)\}(.+?)(?=\\bibitem|\\end\{thebibliography\})",
        text,
        re.DOTALL,
    )
    citations = {
        k for block in re.findall(r"\\cite\{([^{}]+)\}", text) for k in block.split(",")
    }
    refs = spec["REFS"]
    check(
        len(label_list) == len(refs)
        and {k for k, _ in label_list} == set(refs) == citations,
        "unreferenced or duplicate citation",
    )
    for key, body in label_list:
        check(refs[key] in body, "unverified link " + key)
    check(spec["PIN"] in text and "\\input{values}" in text, "missing study link")
    return {"main.tex": text.encode("ascii"), "values.tex": spec["generate"]()}


def build(files, opts, spec, stamp=DATE):
    location = ROOT / "build" / ("paper-" + opts.study)
    location.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(dir=location, prefix="submission-"))
    print("Compiling", path.relative_to(ROOT), flush=True)
    for name, buf in files.items():
        (path / name).write_bytes(buf)
    env = {
        **os.environ,
        "SOURCE_DATE_EPOCH": str(stamp),
        "FORCE_SOURCE_DATE": "1",
        "TZ": "UTC",
    }

    def command(*args):
        p = subprocess.run(
            args,
            cwd=path,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=3600,
            check=False,
        )
        log = p.stdout.decode(errors="replace")
        if p.returncode:
            raise ValueError(log[-1800:])
        return log

    if opts.texlive:
        for _ in range(3):
            command(
                "pdflatex",
                "-no-shell-escape",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "main.tex",
            )
    else:
        cmd = ["tectonic", "--keep-logs", "--keep-intermediates"]
        if opts.offline:
            cmd.append("-C")
        if os.environ.get("SV_TEX_BUNDLE"):
            cmd.extend(("--bundle", str(Path(os.environ["SV_TEX_BUNDLE"]).resolve())))
        command(*cmd, "main.tex")
    issues = [
        "Overfull",
        "Missing character:",
        "undefined references",
        "undefined citations",
        "LaTeX Warning: Citation",
        "LaTeX Error:",
        "multiply defined",
        "Rerun to get",
        "Token not allowed in a PDF string",
    ]
    flags = [
        s
        for s in (path / "main.log").read_text(errors="replace").splitlines()
        if any(k in s for k in issues)
    ]
    text = command("pdftotext", "-layout", "main.pdf", "-")
    (path / "pages.txt").write_text(text)
    pages = [s.strip() for s in text.split("\f") if s.strip()]
    print("Pages", len(pages), "characters", list(map(len, pages)), flush=True)
    if opts.render:
        command("pdftoppm", "-scale-to", "1160", "-png", "main.pdf", "page")
        check(len(list(path.glob("page-*.png"))) == len(pages), "rendered count")
    fonts = command("pdffonts", "main.pdf").splitlines()[2:]
    bad_fonts = [
        line for line in fonts if line.split()[-5] != "yes" or "Type 3" in line
    ]
    check(fonts and not bad_fonts, "unembedded or bitmap fonts " + str(bad_fonts))
    check(not flags, "layout or citation warnings " + str(flags[:10]))
    anchors = spec["ANCHORS"]
    check(
        len(pages) == len(anchors) and "??" not in text,
        "wrong length or unresolved label",
    )
    for j, (page, anchor) in enumerate(zip(pages, anchors, strict=True), 1):
        check(
            anchor in page and len(page) > 1150,
            f"misplaced or short page {j}, expected {anchor}",
        )
    return (path / "main.pdf").read_bytes()


def main(opt):
    path = PAPER / opt.study
    spec = runpy.run_path(str(path / "numbers.py"))
    files = included(spec, path)
    filename = spec["NAME"]
    archive = path / (filename + "-source.tar.gz")
    pdf = ROOT / "output/pdf" / (filename + ".pdf")
    manifest = path / "publication.json"
    sources = {}
    for name in spec["INPUTS"]:
        payload = (ROOT / name).read_bytes()
        if opt.publish:
            original = subprocess.check_output(
                ["git", "--no-replace-objects", "show", spec["PIN"] + ":" + name],
                cwd=ROOT,
            )
            check(original == payload, "changed studies " + name)
        sources[name] = sha(payload)
    stamp = DATE + 86400 * {
        "mixture": 1,
        "preload": 1,
        "sites": 5,
        "screen": 7,
        "selection": 7,
        "visibility": 8,
        "scenarios": 8,
        "controls": 9,
        "periods": 9,
    }.get(opt.study, 0)
    raw = bundle(files, stamp) if opt.publish else archive.read_bytes()
    extracted = read(raw)
    check(extracted == files, "paper changed since compilation")
    product = pdf.read_bytes() if opt.check else build(extracted, opt, spec, stamp)
    if opt.publish:
        pdf.parent.mkdir(exist_ok=True, parents=True)
        archive.write_bytes(raw)
        pdf.write_bytes(product)
    state = {
        "analysis": spec["PIN"],
        "inputs": sources,
        "measurements": 0,
        "fabrication_approval": False,
        "source_sha256": sha(raw),
        "files": {k: sha(v) for k, v in files.items()},
        "published_pdf_sha256": sha(pdf.read_bytes()),
        "references": spec["REFS"],
        "source_date_epoch": stamp,
        "pages": len(spec["ANCHORS"]),
    }
    if opt.publish:
        manifest.write_text(json.dumps(state, sort_keys=True, indent=2) + "\n")
    check(json.loads(manifest.read_bytes()) == state, "changed PDF, references or data")
    if opt.exact:
        check(product == pdf.read_bytes(), "different PDF bytes")
    print(filename, "bundle", sha(raw), "PDF", sha(product), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "study",
        choices=(
            "cutmap",
            "toggles",
            "mixture",
            "preload",
            "sites",
            "screen",
            "selection",
            "visibility",
            "scenarios",
            "controls",
            "periods",
        ),
    )
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument("--publish", action="store_true")
    how.add_argument("--from-package", action="store_true")
    how.add_argument("--check", action="store_true")
    cli.add_argument("--offline", action="store_true")
    cli.add_argument("--render", action="store_true")
    cli.add_argument("--texlive", action="store_true")
    cli.add_argument("--exact", action="store_true")
    opts = cli.parse_args()
    check(
        not opts.publish or (not opts.texlive and opts.render),
        "publish rendered Tectonic version",
    )
    check(
        not opts.check or not (opts.render or opts.exact or opts.texlive),
        "compilation required",
    )
    main(opts)
