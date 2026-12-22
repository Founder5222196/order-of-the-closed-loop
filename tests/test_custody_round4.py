# SPDX-License-Identifier: MPL-2.0
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import creation_custody as cc
import custody_broker as cb
import custody_verifier as cv

class CustodyRound4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.base=Path(self.tmp.name)
        self.root=self.base/"project"
        self.broker=cb.CustodyBroker.init(self.root,creator="Creator",title="Work",files={"work.md":"base\n"})
    def tearDown(self): self.tmp.cleanup()
    def manifest(self, files=None, base=None):
        path=self.base/"creation.json"
        cc.create_manifest(path,creator="Creator",title="Work",intent="Finish",permitted_use="Task only",prohibited_use="Training",state_architecture="Local broker",files=files or ["work.md"],base=base or self.root/"canonical")
        return path
    def test_attach_rejects_inventory_mismatch(self):
        other=self.base/"other.md"; other.write_text("base\n")
        path=self.manifest(files=["other.md"],base=self.base)
        with self.assertRaises(cb.BrokerError): self.broker.attach_creation_manifest(path,"Creator")
    def test_attach_rejects_broken_event_chain(self):
        path=self.manifest(); data=json.loads(path.read_text())
        data["events"][0]["description"]="tampered"
        data["manifest_hash"]=cb._hash({k:v for k,v in data.items() if k!="manifest_hash"})
        path.write_text(json.dumps(data))
        with self.assertRaises(cb.BrokerError): self.broker.attach_creation_manifest(path,"Creator")
    def test_init_allows_windows_lock_file(self):
        root=self.base/"win"; root.mkdir(); (root/".custody.lock").write_bytes(b"\0")
        broker=cb.CustodyBroker.init(root,creator="Creator",title="Work")
        self.assertTrue((root/"custody-state.json").is_file())
    def test_verifier_malformed_finalization_details(self):
        packet=self.broker.build_return_packet(self.base/"packet","Creator")
        receipt=json.loads((packet/"finalization-receipt.json").read_text())
        receipt["finalization_event"]["details"]=[]
        (packet/"finalization-receipt.json").write_text(json.dumps(receipt))
        ok,problems=cv.verify_return_packet(packet)
        self.assertFalse(ok); self.assertTrue(problems)
if __name__=="__main__": unittest.main()
