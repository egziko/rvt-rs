import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from stage_worker import FILES, stage, sha

class StageWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name); self.root=self.p/"root"; self.root.mkdir()
        self.w=self.p/"wheels"; self.w.mkdir(); self.bin=self.p/"rvt-ifc"; self.bin.write_bytes(b"test binary")
        self.whl=self.w/"example-1.0-py3-none-any.whl"; self.whl.write_bytes(b"test wheel")
        for rel in FILES:
            f=self.root/rel; f.parent.mkdir(parents=True,exist_ok=True); f.write_text(rel)
        (self.root/"tools/ci/requirements-ifc.txt").write_text("example==1.0 --hash=sha256:"+sha(self.whl))
        (self.root/"private.rvt").write_bytes(b"private model deliberately not staged")
        self.out=self.p/"context"
    def run_stage(self, digest=None):
        return stage(self.bin,digest or sha(self.bin),self.w,self.out,"a"*40,root=self.root)
    def test_manifest_whitelist(self):
        entries=self.run_stage()
        manifest=json.loads((self.out/"RELEASE-MANIFEST.json").read_text())
        self.assertEqual(entries,manifest["files"])
        self.assertEqual(set(entries),set(FILES.values())|{"bin/rvt-ifc","wheels/"+self.whl.name})
        self.assertFalse(any(p.suffix==".rvt" for p in self.out.rglob("*")))
        for name,digest in entries.items(): self.assertEqual(sha(self.out/name),digest)
        with self.assertRaises(FileExistsError): self.run_stage()
    def test_bad_binary_pin(self):
        with self.assertRaises(ValueError): self.run_stage("0"*64)
        self.assertFalse(self.out.exists())
    def test_unpinned_wheel(self):
        self.whl.write_bytes(b"modified")
        with self.assertRaises(ValueError): self.run_stage()
        self.assertFalse(self.out.exists())
    def test_nonwheel_refused(self):
        (self.w/"private.rvt").write_text("no")
        with self.assertRaises(ValueError): self.run_stage()
    def test_symlink_refused(self):
        self.whl.unlink(); self.whl.symlink_to(self.bin)
        with self.assertRaises(ValueError): self.run_stage()
if __name__ == "__main__": unittest.main()
