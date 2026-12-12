"""Check the public V1 inventory. The standalone command inspects DUT 01 only."""
from collections import Counter
from hashlib import md5, sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
DATA=HERE.parents[1]/"build/darus"
FILES=json.loads((HERE/"inputs.json").read_bytes())
BASE="https://darus.uni-stuttgart.de/api/access/datafile/"


def require(ok,why):
    if not ok:
        raise ValueError(why)


def hashes(path):
    weak,strong=md5(usedforsecurity=False),sha256()
    with path.open("rb") as f:
        while b:=f.read(1<<20):
            weak.update(b)
            strong.update(b)
    return dict(md5=weak.hexdigest(),sha256=strong.hexdigest(),size=path.stat().st_size)


def fetch(index,base=DATA):
    name=f"dut-5-{index:02d}"
    spec=FILES[name]
    require(type(spec["file_id"]) is int and 498646<=spec["file_id"]<=498655, "unexpected file")
    base.mkdir(parents=True,exist_ok=True)
    dest=base/name
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            path=Path(tmp)/name
            subprocess.run(["curl","--silent","--show-error","--fail","--location",
                            "--proto","=https","--proto-redir","=https","--retry","2",
                            "--max-filesize","100000000","--max-time","300",
                            "--output",str(path),BASE+str(spec["file_id"])],check=True)
            require(hashes(path)["md5"]==spec["publisher_md5"],"wrong published bytes "+name)
            path.rename(dest)
    record=hashes(dest)
    require(record["md5"]==spec["publisher_md5"],"cache changed "+name)
    if "sha256" in spec:
        require(record["sha256"]==spec["sha256"],"wrong revision "+name)
    return dest,record


def shape(path):
    # Summarize structure only. Keep instrument files local and omit arbitrary
    # free text, paths, network locations and any operation or operator metadata.
    forms=Counter()
    units=Counter()
    samples={}
    allowed=re.compile(r'(?i)^(?:[.+\-]?\d[0-9.e+\-]*|[pnumk]?(?:A|V|W|s)|[kmg]?Hz|'
                       r'freq(?:uency)?|jitter|current|bias|supply|vdd|vss|vbn|vbp|'
                       r'ro|dut|osc|[vl]?[pn]well|time|index|data|meas|value|site|test|'
                       r'pass|fail|[vif][a-z_0-9]{0,14})$')
    with path.open("rb") as f:
        for raw in f:
            fields=re.findall(r"[A-Za-z0-9._+\-]+|[^A-Za-z0-9._+\-\s]",raw[:600].decode("ascii","replace"))
            simple=[s if allowed.fullmatch(s) and len(s)<24 else "?" if s[0].isalnum() else
                    s if s in (",",":",";","=","(",")","[","]","|") else "?" for s in fields]
            key=" ".join("#" if any(c.isdigit() for c in v) else v for v in simple)[:200]
            forms[key]+=1
            if len(samples)<200 and key not in samples:
                samples[key]=" ".join(simple)[:220]
            units.update(t for t in simple if t and t[0].isalpha())
    print("lines",sum(forms.values()),"shapes",len(forms))
    for k,n in forms.most_common(15):
        print(n,k,"| first record",samples.get(k,"withheld"))
    print("Frequent electrical labels", units.most_common(32))


if __name__=="__main__":
    path,record=fetch(1)
    print(path.name,record,flush=True)
    shape(path)
