"""Render the two real placement records as reproducible, lossless plots."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import zlib

WIDTH,HEIGHT=202080,313740
CELL_H=3780
OUT=Path(__file__).resolve().parent
SOURCE=OUT.parent/"data"/"asic"
COLORS={2:(16,68,149),7:(76,152,228),15:(196,202,209)}


def chunk(tag,data):
    return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))


def plot(rows):
    w,h=842,1308
    pixels=[bytearray([248,249,250])*w for _ in range(h)]
    bound=[(0,0,0)]*w
    for x,y,span,owner in rows:
        assert 0<=x<x+span<=WIDTH and 0<=y<y+CELL_H<=HEIGHT
        color=bytes(COLORS.get(owner,(117,128,142)))
        x0,x1=round(x/240),round((x+span)/240)-1
        for v in range(h-round((y+CELL_H)/240)+1,h-round(y/240)):
            pixels[v][3*x0:3*x1]=color*(x1-x0)
    header=struct.pack(">IIBBBBB",w,h,8,2,0,0,0)
    raw=b"".join(b"\0"+r for r in pixels)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(raw,9))+chunk(b"IEND",b"")


def materialize(source,name):
    where=source/name
    layout=json.loads((where/"design.json").read_text())
    proof=json.loads((where/"integrity.json").read_text())
    digest=hashlib.sha256((where/"study.gds").read_bytes()).hexdigest()
    if proof["sha256"]!=digest or proof["foundry_signoff"] is not False or proof["screen_errors"]!=0:
        raise ValueError("stale or unverified layout")
    cells=layout["instances"]
    if len(cells)+proof["fillers"]!=proof["physical_instances"]:
        raise ValueError("cell count mismatch")
    with (SOURCE/(name+".csv")).open("w",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(["x_nm","y_nm","width_nm","lane"])
        for k,c in sorted(cells.items()):
            writer.writerow([c["x"],c["y"],c["w"],c["owner"]])
    (SOURCE/(name+".json")).write_text(json.dumps(proof,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--layouts",type=Path)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    for name in ("paired","swapped"):
        if args.layouts:
            materialize(args.layouts,name)
        with (SOURCE/(name+".csv")).open(newline="") as f:
            rows=list(csv.reader(f))
        assert rows.pop(0)==["x_nm","y_nm","width_nm","lane"]
        image=plot([[int(v) for v in r] for r in rows])
        dest=OUT/(name+".png")
        if args.check:
            if dest.read_bytes()!=image:
                raise ValueError("plot differs from placement record")
        else:
            dest.write_bytes(image)
            (OUT.parent/"docs"/dest.name).write_bytes(image)
