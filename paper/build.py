"""Rebuild the upload source, compile from its extracted contents, then render pages."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
FILES=("main.tex","references.bib","paired.png","swapped.png","layout.tex","supplement.tex","extension.tex","routed.tex","historical.tex","measurement.tex","exercise.tex","paired.tex","toggle.tex","power.tex","repro.tex",
       "benchmarks.tex","shortlist.tex","activation.tex","coupled.tex","engineering.tex","charges.tex","crossover.tex","bias.tex",
       "split-test.tex","word-grid.tex","fourway.tex","carrier27.tex","transport.tex","process.tex","sampling.tex","perimeter.tex","fill-cost.tex","stopped.tex","probes.tex","carrier-bounds.tex","carry-transfer.tex","transfer.tex","thermal.tex","representation.tex",
       "mixed-cells.png","swapped-cells.png")
ARCHIVE=HERE/"silicon-verdict-source.tar.gz"
REPORT=BASE/"output"/"pdf"/"silicon-verdict.pdf"


# The typesetting clock is a file format choice. Prediction times are in Git.
TEX_ENV={**os.environ,"SOURCE_DATE_EPOCH":"1797292800",
         "FORCE_SOURCE_DATE":"1","TZ":"UTC"}


def run(argv,folder):
    subprocess.run(argv,cwd=folder,check=True,timeout=3600,env=TEX_ENV)


def build(folder,offline):
    opts=["tectonic","--keep-logs","--keep-intermediates"]
    bundle=os.environ.get("SV_TEX_BUNDLE")
    if bundle:
        opts.extend(["--bundle",str(Path(bundle).resolve())])
    if offline:
        opts.append("-C")
    run(opts+["main.tex"],folder)
    log=(folder/"main.log").read_text(errors="replace")
    bad=[s for s in log.splitlines() if any(p in s for p in (
        "undefined references","undefined citations","Overfull","Missing character:","LaTeX Error:"))]
    if bad:
        print("Audit",bad,flush=True)
    return bad


def pack(sources,folder):
    with ARCHIVE.open("wb") as stream:
        with gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0) as gz:
            with tarfile.open(fileobj=gz,mode="w") as archive:
                for name in sorted(sources):
                    payload=(folder/name).read_bytes()
                    info=tarfile.TarInfo(name)
                    info.size=len(payload)
                    info.mode=0o644
                    archive.addfile(info,io.BytesIO(payload))


def unpack(archive,folder):
    with tarfile.open(archive,"r:gz") as data:
        names=data.getnames()
        if len(set(names))!=len(names) or set(names)!=set(FILES+("main.bbl",)):
            raise ValueError("unexpected source archive contents")
        for member in data:
            if not member.isfile() or member.size>4_000_000:
                raise ValueError("invalid archive entry")
            (folder/member.name).write_bytes(data.extractfile(member).read())


def verify(folder):
    src="\n".join((folder/x).read_text() for x in FILES if x.endswith(".tex"))
    cited={k for group in re.findall(r"\\cite\{([^}]+)\}",src) for k in group.split(",")}
    records=set(re.findall(r"@\w+\{([^,]+),",(folder/"references.bib").read_text()))
    printed=set(re.findall(r"\\bibitem\{([^}]+)\}",(folder/"main.bbl").read_text()))
    if not cited or cited!=printed or cited-records:
        raise ValueError((cited-printed,printed-cited,cited-records))
    print(f"{len(cited)} cited references verified against the BBL and BibTeX source",flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--offline",action="store_true")
    p.add_argument("--from-package",action="store_true")
    p.add_argument("--check",action="store_true",
                   help="rebuild archive contents and verify the PDF without changing published files")
    p.add_argument("--render",action="store_true")
    p.add_argument("--strict",action="store_true")
    args=p.parse_args()
    work=BASE/"build"/"paper"
    work.mkdir(exist_ok=True,parents=True)
    if not args.from_package and not args.check:
        first=Path(tempfile.mkdtemp(dir=work,prefix="sources-"))
        for name in FILES:
            shutil.copyfile(HERE/name,first/name)
        build(first,args.offline)
        verify(first)
        pack(FILES+("main.bbl",),first)
    clean=Path(tempfile.mkdtemp(dir=work,prefix="extracted-"))
    print("Compiling the extracted upload package in",clean,flush=True)
    unpack(ARCHIVE,clean)
    verify(clean)
    warnings=build(clean,args.offline)
    verify(clean)
    if warnings and args.strict:
        raise ValueError("resolve layout or reference warnings")
    if args.check:
        if any((clean/k).read_bytes() != (HERE/k).read_bytes() for k in FILES):
            raise ValueError("source bundle differs from the checkout")
        if (clean/"main.pdf").read_bytes() != REPORT.read_bytes():
            raise ValueError("different PDF bytes. Compare the engine, bundle, and build settings")
        print("Matched published source files and exact PDF")
    else:
        REPORT.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(clean/"main.pdf",REPORT)
    if args.render:
        run(["pdfinfo",str(REPORT)],clean)
        pages=Path(tempfile.mkdtemp(dir=work,prefix="pages-"))
        run(["pdftoppm","-scale-to","1150","-png",str(REPORT),str(pages/"p")],clean)
        if len(list(pages.glob("*.png")))<5:
            raise ValueError("missing rendered pages")
        (work/"latest.txt").write_text(pages.name+"\n")
        print("Rendered",pages)
    for f in (ARCHIVE,REPORT):
        print(hashlib.sha256(f.read_bytes()).hexdigest(),f.name)


if __name__=="__main__":
    main()
