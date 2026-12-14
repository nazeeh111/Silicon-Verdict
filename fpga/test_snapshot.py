"""Simulate fragmented serial replies over a socket pair. No real port is opened."""
import contextlib
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

import demo
import snapshot
import snapshot_audit as audit


class SerialReplay(unittest.TestCase):
    def test_crc_and_data(self):
        for panel in snapshot.PANELS:
            meta=audit.check_host("linux-x64",panel)[1]
            records=snapshot.frames(panel)
            self.assertEqual(len(records),meta["uart_frames"])
            for i,(m,v) in enumerate(snapshot.corpus(panel)):
                tx,rx=[bytes.fromhex(records[i][field]) for field in ("request_hex","reply_hex")]
                audit.validate(panel,i,m,v,tx,rx)
                for lane in range(16):
                    bad=bytearray(rx[:-1])
                    bad[7+lane]^=1
                    self.assertRaises(ValueError,audit.validate,panel,i,m,v,tx,demo.framed(bad))
                self.assertRaises(ValueError,audit.validate,panel,i,m,v,tx,rx[:-1]+bytes([rx[-1]^1]))
                self.assertRaises(ValueError,audit.validate,panel,i,m,v,tx,rx[:-1])

    def test_serial(self):
        class Capture(io.StringIO):
            def close(self):
                pass

        for panel in snapshot.PANELS:
            folder=audit.HERE/"linux-x64"/panel
            sim=[json.loads(l) for l in (folder/"frames.jsonl").read_text().splitlines()]
            for fail in (False,True):
                with contextlib.ExitStack() as resources:
                    host,board=socket.socketpair()
                    resources.enter_context(host)
                    resources.enter_context(board)
                    board.settimeout(4)
                    def exercise():
                        for i,r in enumerate(sim):
                            packet=b""
                            while len(packet)<8:
                                part=board.recv(8-len(packet))
                                self.assertTrue(part)
                                packet+=part
                            self.assertEqual(packet.hex(),r["request_hex"])
                            reply=bytes.fromhex(r["reply_hex"])
                            if i==3 and fail:
                                board.sendall(reply[:-1]+bytes([reply[-1]^0x40]))
                                return
                            board.sendall(reply[:7])
                            board.sendall(reply[7:])
                    store=Capture()
                    with ThreadPoolExecutor(max_workers=1) as pool, \
                        patch.object(demo,"uart",return_value=contextlib.nullcontext(host.fileno())):
                        job=pool.submit(exercise)
                        dest=unittest.mock.Mock(spec=Path)
                        dest.open.return_value=store
                        args=(panel,"linux-x64","simulation","fixture",dest)
                        if fail:
                            self.assertRaises(ValueError,audit.collect,*args)
                        else:
                            audit.collect(*args)
                        job.result()
                    out=store.getvalue().splitlines()
                    self.assertEqual(len(out),4 if fail else len(sim))
                    # The only strings identifying a port declaration exist in memory.
                    dest.read_text.return_value=store.getvalue()
                    if fail:
                        self.assertRaises(ValueError,audit.replay,panel,"linux-x64",dest)
                    else:
                        with contextlib.redirect_stdout(None):
                            audit.replay(panel,"linux-x64",dest)
                        dest.read_text.return_value="\n".join(out[:-1])
                        self.assertRaises(ValueError,audit.replay,panel,"linux-x64",dest)
                        last=json.loads(out[-1])
                        last["device_id"]="unrelated"
                        dest.read_text.return_value="\n".join(out[:-1]+[json.dumps(last)])
                        self.assertRaises(ValueError,audit.replay,panel,"linux-x64",dest)


if __name__=="__main__":
    unittest.main()
