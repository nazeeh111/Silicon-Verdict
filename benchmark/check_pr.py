"""Validate only one new JSON from an untrusted checkout, using the base interpreter."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from entry import evaluate, decode, read_bytes, require


def validate_diff(files, name, body):
    require(type(files) is list and len(files)==1,"pull request must add just one file")
    item=files[0]
    require(item.get("status")=="added" and item.get("filename")=="entries/"+name,
            "entry change outside the round")
    blob=hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body).hexdigest()
    require(item.get("sha")==blob,"PR does not refer to the validated bytes")


def validate(folder,existing,changes=None):
    require(not folder.is_symlink() and folder.is_dir(),"missing entries directory")
    old={f.name:f for f in existing.iterdir()}
    files={f.name:f for f in folder.iterdir()}
    require(set(files)>=set(old) and len(files)==len(old)+1,"add one entry, leave previous entries alone")
    for name,f in files.items():
        require(f.is_file() and not f.is_symlink(),"invalid file type")
        if name in old:
            require(read_bytes(f)==read_bytes(old[name]),"existing entry modified")
    name,=set(files)-set(old)
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}\.json",name),"filename")
    target=files[name]
    if changes is not None:
        validate_diff(changes,name,read_bytes(target))
    obj=decode(read_bytes(target))
    require(obj["id"]+".json"==name,"identifier must match filename")
    return evaluate(target)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("entries",type=Path)
    p.add_argument("--diff",type=Path,required=True,help="GitHub pull-request files response")
    args=p.parse_args()
    print(validate(args.entries,Path("entries"),json.loads(args.diff.read_bytes())))
