"""Validate only one new JSON from an untrusted checkout, using the base interpreter."""
import argparse
from pathlib import Path
import re
from entry import evaluate, decode, read_bytes, require


def validate(folder,existing):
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
    obj=decode(read_bytes(target))
    require(obj["id"]+".json"==name,"identifier must match filename")
    return evaluate(target)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("entries",type=Path)
    print(validate(p.parse_args().entries,Path("entries")))
