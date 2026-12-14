"""Verify an entire published run, then expose only named, hash-bound files."""
import json
import re
from manufacturing.records import REPOSITORY, tree, digest, require, formatted
from .stage import BASE

RECORDS=BASE/"records"


def check(receipt,stage):
    pin=receipt["pin"]
    m=receipt["manifest"]
    require(re.fullmatch("[0-9a-f]{40}",pin["commit"]) and
            re.fullmatch("[0-9a-f]{64}",pin["manifest_sha256"]) and
            re.fullmatch("[0-9a-f]{40}",m["head_sha"]) and
            m["html_url"]==REPOSITORY+"/actions/runs/"+pin["run"] and
            re.fullmatch("[0-9]+",pin["run"]) and m["run_attempt"]==1 and
            m["conclusion"]=="success" and m["path"]==".github/workflows/reproduce.yml"
            and len(m["artifacts"])==1 and
            m["artifacts"][0]["name"]=="audit-"+stage+"-"+m["head_sha"],"workflow provenance")
    require(receipt["physical"] is receipt["approved"] is False and
            all(k.startswith("audit/") and re.fullmatch("[0-9a-f]{64}",v)
                for k,v in m["files"].items()),"bad evidence class")
    return m


def raw(receipt,stage,fetch=False):
    m=check(receipt,stage)
    files=tree(receipt["pin"]["commit"],fetch)
    body=files.pop("manifest.json")
    files.pop("README.md")
    require(json.loads(body)==m and digest(body)==receipt["pin"]["manifest_sha256"]
            and {k:digest(b) for k,b in files.items()}==m["files"],"archive drift")
    return files


def seal(run,sha,stage):
    """Make a receipt only from a previously verified Git branch, never HEAD."""
    require(re.fullmatch("[0-9a-f]{40}",sha),"explicit public commit required")
    meta=tree(sha)["manifest.json"]
    receipt=dict(pin=dict(run=run,commit=sha,manifest_sha256=digest(meta)),manifest=json.loads(meta),
                 physical=False,approved=False)
    return receipt,raw(receipt,stage)


def read(stage,files,*,prefix="audit/recurrence/analysis/",root=RECORDS):
    receipt=json.loads((root/(stage+".json")).read_bytes())
    m=check(receipt,stage)
    values={}
    for name in files:
        buf=(root/name).read_bytes()
        require(digest(buf)==m["files"][prefix+name],"different retained copy "+name)
        values[name]=json.loads(buf)
    return values,receipt


def retain(receipt,stage,files,names,*,prefix="audit/recurrence/analysis/",root=RECORDS):
    """Append only. Full raw reports remain in the pinned public tree."""
    m=check(receipt,stage)
    items={name:files[prefix+name] for name in names}
    require(all(digest(buf)==m["files"][prefix+name] for name,buf in items.items()),"archive selection")
    items[stage+".json"]=formatted(receipt)
    root.mkdir(exist_ok=True,parents=True)
    require(not any((root/k).exists() for k in items),"would replace an existing receipt")
    for k,v in items.items():
        with (root/k).open("xb") as f:
            f.write(v)
