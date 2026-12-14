"""Independent CRC and arithmetic checks. Serial data remain operator declarations."""
import argparse
import contextlib
import json
from pathlib import Path
import re
import snapshot as design
import demo
from manufacturing.records import digest, require
from asic.recurrence.archives import raw as retrieve
from asic.recurrence.gates import expected as closed

HERE=Path("fpga/snapshot-evidence")
RECEIPT="fcd4ab677d6f1becbbb9a89a470d82c6215c1daa665b53873770063715e3f916"
IMAGES={"linux-x64":{"dsp":"06254029729b7f3ac73868a5e960561f6b304c15fe26761dfecb2c9d693e9fe6",
                     "legacy":"b34970dc043113ac3d2600ec5d975091183660b2d62418942b84b66d9b900a8d"},
        "darwin-arm64":{"dsp":"534d1ccd6ab07479ff5ef45c1e4c2ac45601b63bf17f97b411b5a339a079b859",
                        "legacy":"4c7d84ab8e72dc79485ef67f0ae6a82e8ea0e26d4d891d863c66b0c104939e32"}}


def crc(packet):
    word=int.from_bytes(packet,"big")
    while word.bit_length()>8:
        word^=0x107<<(word.bit_length()-9)
    return word==0


def validate(panel,i,mode,v,tx,rx):
    require(type(i) is int and 0<=i<=255 and panel in ("legacy","dsp") and
            mode in [64,65,66,67,*range(80,95)] and len(tx)==8 and len(rx)==24
            and tx[:7]==bytes([211,i,mode,*v]) and tx[3]==tx[5]
            and (mode>=80 or tx[4]==tx[6]) and rx[:7]==bytes([92,*tx[1:7]])
            and crc(tx) and crc(rx),"UART format, echo or CRC")
    count=2 if mode>=80 else mode-64
    row=closed(panel,tx[3],tx[4],count)
    if mode>=80:
        slot=mode-80
        row[slot]=closed(panel,tx[3],tx[6],count)[slot]
    require(row==list(rx[7:23]),"status or arithmetic")


def check_host(host,panel,root=HERE):
    folder=root/host/panel
    if host=="linux-x64":
        receipt=(root/"snapshot-board.json").read_bytes()
        require(digest(receipt)==RECEIPT,"Linux workflow receipt")
        files=json.loads(receipt)["manifest"]["files"]
        require({f"audit/fpga-snapshot/{panel}/"+x.name:digest(x.read_bytes()) for x in folder.iterdir()}
                =={k:v for k,v in files.items() if k.startswith("audit/fpga-snapshot/"+panel+"/")},
                "archive differs")
    with contextlib.redirect_stdout(None):
        result=design.verify(panel,folder)
    require(result["files"][design.image(panel)]==IMAGES[host][panel],"wrong board image")
    data=(folder/"frames.jsonl").read_bytes()
    records=[json.loads(r) for r in data.splitlines()]
    for i,((m,v),r) in enumerate(zip(design.corpus(panel),records,strict=True)):
        validate(panel,i,m,v,bytes.fromhex(r["request_hex"]),bytes.fromhex(r["reply_hex"]))
    return data,result


def collect(panel,host,port,device,dest):
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,40}",device),"use a device pseudonym")
    check_host(host,panel)
    with dest.open("x") as out, demo.uart(port) as serial:
        for i,(mode,v) in enumerate(design.corpus(panel)):
            tx=demo.framed(bytes([211,i,mode,*v]))
            rx=demo.transact(serial,tx)
            record=dict(evidence="declared_fpga_serial",panel=panel,device_id=device,
                        image_sha256=IMAGES[host][panel],request_hex=tx.hex(),reply_hex=rx.hex())
            # Preserve incorrect replies and timeouts before refusing the rest.
            out.write(json.dumps(record,sort_keys=True)+"\n")
            out.flush()
            validate(panel,i,mode,v,tx,rx)


def replay(panel,host,path):
    check_host(host,panel)
    records=[json.loads(s) for s in path.read_text().splitlines()]
    device=None
    for i,((mode,v),row) in enumerate(zip(design.corpus(panel),records,strict=True)):
        require(set(row)=={"evidence","panel","device_id","image_sha256","request_hex","reply_hex"}
                and row["evidence"]=="declared_fpga_serial" and row["panel"]==panel
                and re.fullmatch("[A-Za-z0-9_-]{1,40}",row["device_id"])
                and row["image_sha256"]==IMAGES[host][panel],"serial declaration")
        if device is None:
            device=row["device_id"]
        require(device==row["device_id"],"mixed devices")
        validate(panel,i,mode,v,bytes.fromhex(row["request_hex"]),bytes.fromhex(row["reply_hex"]))
    print("Verified",len(records),"declared serial replies. Origin unverified. No timing result.")


def audit(raw=False,fetch=False):
    if raw or fetch:
        receipt=json.loads((HERE/"snapshot-board.json").read_bytes())
        require(digest((HERE/"snapshot-board.json").read_bytes())==RECEIPT,"unbound evidence")
        require(len(retrieve(receipt,"snapshot-board",fetch))==10,"workflow inventory")
    for panel in design.PANELS:
        linux,mac=[check_host(host,panel) for host in IMAGES]
        require(linux[0]==mac[0] and linux[1]["rtl"]==mac[1]["rtl"]
                and linux[1]["inputs"]==mac[1]["inputs"],"incompatible host experiments")
        print(panel,len(linux[0].splitlines()),"identical simulated frames on two host builds.",
              "Different images. No board observations.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",action="store_true")
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--panel",choices=design.PANELS)
    parser.add_argument("--host",choices=IMAGES)
    parser.add_argument("--device")
    parser.add_argument("--output",type=Path)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--port")
    group.add_argument("--replay",type=Path)
    args=parser.parse_args()
    if args.port is not None:
        require(args.host and args.panel and args.device and args.output,
                "supply the host image, panel, device pseudonym and fresh file")
        collect(args.panel,args.host,args.port,args.device,args.output)
        replay(args.panel,args.host,args.output)
    elif args.replay:
        require(args.host and args.panel,"specify the host image and panel")
        replay(args.panel,args.host,args.replay)
    else:
        audit(args.raw,args.fetch)
