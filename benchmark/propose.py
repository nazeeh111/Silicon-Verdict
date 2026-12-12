"""Offline interchange with a user-selected local, human or model generator."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from entry import COLLECTION, TASKS, compile_graph, exhaustive, decode, sha, OPS, read_bytes


def prompt(task):
    x,y=TASKS[task]
    return (f"Design a low-delay circuit for ({x}*a + {y}*b) modulo 256 on unsigned bytes. "
            "Output only one JSON object with keys nodes and forecast. "
            "Use 1 to 64 straight-line nodes. Number the inputs a=0, b=1. Each successive "
            "result is 2, 3, etc. The last result is the output. Use both inputs and every node. "
            f"Each node is [operator,earlier_index,earlier_index]. Allowed operators {list(OPS)}. "
            "For shl and shr, third field is a literal 1..7. All results truncate to 8 bits, "
            "shifts zero-fill. Prefer alternative factorizations over multiplying constants. "
            "Forecast fields are stage (ice40_route), period_ps and direct_ps (positive integer "
            "median periods for your graph and direct operator over seeds 11,29,47 with "
            "synth_ice40 and nextpnr UP5K SG48 registered wrapper), win_ppm (0..1000000 "
            "probability your period is strictly smaller). Do not use measurements or execute tools.\n")


def make(task,raw,identity,source,creator,version):
    result=decode(raw)
    if type(result) is not dict or set(result)!={"nodes","forecast"}:
        raise ValueError("response must contain only nodes and forecast")
    entry=dict(schema="sv-open-01",task=task,id=identity,creator=creator,version=version,
               source=source,license="Apache-2.0",**result)
    compile_graph(entry)
    exhaustive(entry)
    return entry


def main():
    p=argparse.ArgumentParser()
    p.add_argument("task",choices=COLLECTION)
    p.add_argument("--id")
    p.add_argument("--creator")
    p.add_argument("--version")
    p.add_argument("--source",default="model")
    p.add_argument("--out",type=Path)
    src=p.add_mutually_exclusive_group()
    src.add_argument("--reply",type=Path)
    src.add_argument("--local",nargs=argparse.REMAINDER)
    args=p.parse_args()
    question=prompt(args.task)
    if args.reply is None and args.local is None:
        sys.stdout.write(question)
        return
    if not (args.id and args.creator and args.version and args.out):
        p.error("--id, --creator, --version and --out are required to import a response")
    if args.reply is not None:
        raw=read_bytes(args.reply)
    else:
        if not args.local:
            p.error("provide a reviewed, local executable")
        raw=subprocess.run(args.local,input=question.encode(),stdout=subprocess.PIPE,
                           check=True,timeout=300).stdout
    entry=make(args.task,raw,args.id,args.source,args.creator,args.version)
    out=args.out
    out.mkdir(exist_ok=False,parents=True)
    (out/"prompt.txt").write_text(question)
    (out/"reply.json").write_bytes(raw)
    (out/"entry.json").write_text(json.dumps(entry,indent=2,sort_keys=True)+"\n")
    print("prompt_sha256",sha(question.encode()),"response_sha256",sha(raw))


if __name__=="__main__":
    main()
