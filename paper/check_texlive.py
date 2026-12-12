"""Independently compile the upload bundle with standard TeX Live and BibTeX."""
from pathlib import Path
import hashlib
import os
import re
import subprocess
import tempfile

from build import BASE, HERE, ARCHIVE, FILES, verify, unpack


def run(directory, *args):
    process = subprocess.run(args, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, timeout=300,
                             env={**os.environ,"SOURCE_DATE_EPOCH":"1797033600",
                                  "FORCE_SOURCE_DATE":"1","TZ":"UTC"})
    if process.returncode:
        raise RuntimeError(process.stdout[-1700:])
    return process.stdout


def main():
    work=BASE/"build"/"paper"
    work.mkdir(exist_ok=True,parents=True)
    directory=Path(tempfile.mkdtemp(dir=work,prefix="texlive-"))
    unpack(ARCHIVE,directory)
    verify(directory)
    for k in FILES:
        if (directory/k).read_bytes() != (HERE/k).read_bytes():
            raise ValueError("source and archive differ "+k)
    cmd=("pdflatex","-no-shell-escape","-interaction=nonstopmode","-halt-on-error","main.tex")
    run(directory,*cmd)
    run(directory,"bibtex","main")
    run(directory,*cmd)
    run(directory,*cmd)
    verify(directory)
    log=(directory/"main.log").read_text(errors="replace")
    problems=[row for row in log.splitlines() if any(token in row for token in
        ("undefined references","undefined citations","Overfull","Missing character:",
         "LaTeX Error:","multiply defined","Rerun to get"))]
    if problems:
        raise ValueError(problems[:15])
    fonts=run(directory,"pdffonts","main.pdf").splitlines()[2:]
    if not fonts or any(row.split()[-5]!="yes" or "Type 3" in row for row in fonts):
        raise ValueError("unembedded or bitmap font")
    output=run(directory,"pdftotext","-layout","main.pdf","-")
    pages=[x.strip() for x in output.split("\f") if x.strip()]
    if any(len(x)<200 for x in pages):
        raise ValueError("unexpected short page")
    print("Archive SHA-256",hashlib.sha256(ARCHIVE.read_bytes()).hexdigest())
    print("pdfLaTeX",len(pages),"pages,",len(fonts),"embedded fonts")
    for i,page in enumerate(pages,1):
        print("Page",i,len(page),page.splitlines()[0][:60])
    (work/"texlive.pdf").write_bytes((directory/"main.pdf").read_bytes())


if __name__=="__main__":
    main()
