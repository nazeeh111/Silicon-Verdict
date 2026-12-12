"""Prospective rewrite selection. No device, network, synthesis or routing calls."""
import argparse
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from designs import TASKS
from transfer import frame as previous

MODEL = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
METHODS = ("direct", "binary", "signed", "skew")
LABELS = "ABCD"
ARCHIVE = HERE / "choices.json"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha_file(path):
    with path.open("rb") as f:
        h = sha256()
        while data := f.read(1 << 20):
            h.update(data)
    return h.hexdigest()


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def frame():
    old = {tuple(sorted(t)) for t in (*TASKS.values(), *previous().values())}
    pairs = sorted((p for p in combinations(range(3,32,2),2) if p not in old),
                   key=lambda p: sha256(f"sv3-recoding|{p[0]}|{p[1]}".encode()).digest())
    return {f"k{x:02d}x{y:02d}": (x,y) for x,y in pairs[:12]}


def prompts():
    for task, (x,y) in frame().items():
        opts = dict(direct=f"direct {x}*a+{y}*b",
                    binary="balanced sum of binary shifts",
                    signed="nonadjacent signed digits: balanced sums then subtract",
                    skew=f"a+b+(({x//2}*a+{y//2}*b)<<1)")
        for offset in range(4):
            order = METHODS[offset:]+METHODS[:offset]
            lines = [f"Which 8-bit rewrite of ({x}*a+{y}*b) mod 256 minimizes delay after "
                     "Yosys and iCE40 FPGA routing? Give one letter only. /no_think"]
            lines.extend(f"{k}: {opts[m]}" for k,m in zip(LABELS, order))
            yield task, offset, order, "\n".join(lines)


def summarize(raw):
    lines = raw.splitlines()
    require(len(lines) == 48, "need all 48 model replies")
    data = {}
    for line, (task, i, order, prompt) in zip(lines, prompts()):
        fields = line.split()
        require(len(fields) == 9 and 0 < int(fields[0]) <= 1024, "incorrect token count")
        require([int(x) for x in fields[1::2]] == [32,33,34,35], "unexpected letter tokenizer")
        values = [float(x) for x in fields[2::2]]
        require(all(map(math.isfinite, values)), "nonfinite logit")
        pick = max(range(4), key=values.__getitem__)
        data.setdefault(task, []).append(dict(rotation=i, prompt=prompt,
            prompt_sha256=sha256(prompt.encode()).hexdigest(), response=line,
            top_letter=LABELS[pick], pick=order[pick], logits=dict(zip(order, values))))
    out = {}
    for task, rows in data.items():
        totals = {m: math.fsum(r["logits"][m] for r in rows) for m in METHODS}
        out[task] = dict(scores=totals, chosen=max(METHODS,key=totals.get),
                         stable=len({r["pick"] for r in rows}) == 1, replies=rows)
    return dict(schema="sv3-recoding-1", gguf_sha256=MODEL,
                driver_sha256=sha_file(HERE/"score.cpp"), device_tested=False,
                protocol_sha256=sha_file(HERE/"protocol.md"), tasks=out)


def verify(archive=ARCHIVE):
    data = json.loads(archive.read_bytes())
    lines = [r["response"] for t in frame() for r in data["tasks"][t]["replies"]]
    require(archive.read_bytes() == encoded(summarize("\n".join(lines))), "model receipt differs")
    return data


def generate(args):
    require(args.backend and args.model and args.score, "pass --score, --model and --backend")
    require(sha_file(args.model) == MODEL, "model digest differs")
    folder = args.out
    folder.mkdir(exist_ok=False, parents=True)
    paths = []
    for task, i, _, prompt in prompts():
        p = folder / f"{task}-{i}.txt"
        p.write_bytes(prompt.encode())
        paths.append(p)
    with (folder/"responses.txt").open("xb") as out, (folder/"engine.log").open("xb") as log:
        subprocess.run([args.score, args.model, args.backend, *paths],
                       stdout=out, stderr=log, check=True)
    dest = folder/"choices.json"
    dest.write_bytes(encoded(summarize((folder/"responses.txt").read_text())))
    verify(dest)
    return dest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--score", type=Path)
    p.add_argument("--model", type=Path)
    p.add_argument("--backend")
    p.add_argument("--out", type=Path, help="new directory. Without --out, verify the public file.")
    a = p.parse_args()
    path = generate(a) if a.out else ARCHIVE
    result = verify(path)
    print(sha_file(path), path)
    print("Unanimous", sum(r["stable"] for r in result["tasks"].values()), "of 12")
