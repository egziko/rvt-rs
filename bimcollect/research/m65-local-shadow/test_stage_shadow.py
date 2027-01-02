"""Data-free safety controls; no wheel installation, model or deployment."""
from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import stage_shadow as s


class Guards(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)
        self.root.chmod(0o700)

    def tearDown(self):
        self.t.cleanup()

    def test_sha_explicit_under_optimized_python(self):
        for value in ("", "A"*64, "f"*63, "g"*64, None, 123):
            with self.subTest(value=value), self.assertRaises(s.Refusal):
                s.hex_sha(value)
        self.assertEqual(s.hex_sha("f"*64), "f"*64)

    def test_fresh_directory_contract(self):
        self.assertEqual(s.fresh_path(self.root/"fresh"), self.root/"fresh")
        (self.root/"old").mkdir()
        with self.assertRaises(s.Refusal):
            s.fresh_path(self.root/"old")
        (self.root/"dangling").symlink_to("missing")
        with self.assertRaises(s.Refusal):
            s.fresh_path(self.root/"dangling")
        bad = self.root/"badparent"
        bad.mkdir(mode=0o755)
        bad.chmod(0o755)
        with self.assertRaises(s.Refusal):
            s.fresh_path(bad/"new")

    def test_regular_pin_hash_and_size(self):
        p=self.root/"file"
        p.write_bytes(b"x")
        s.pinned(p, hashlib.sha256(b"x").hexdigest(), 1)
        with self.assertRaises(s.Refusal):
            s.pinned(p, "0"*64)
        with self.assertRaises(s.Refusal):
            s.regular_sha(p, 0)
        link=self.root/"link"
        link.symlink_to(p)
        with self.assertRaises(OSError):
            s.regular_sha(link)
        with self.assertRaises(s.Refusal):
            s.regular_sha(self.root)

    def test_wheelhouse_wrong_membership(self):
        (self.root/"extra.whl").write_bytes(b"x")
        with self.assertRaisesRegex(s.Refusal, "wheelhouse_membership_mismatch"):
            s.exact_wheels(self.root)

    def test_wheelhouse_exact_names_wrong_bytes(self):
        for name in s.WHEELS:
            (self.root/name).write_bytes(b"x")
        with self.assertRaisesRegex(s.Refusal, "digest_mismatch"):
            s.exact_wheels(self.root)

    def test_strict_lock_one_hash_per_exact_wheel(self):
        lines = s.strict_lock_text().splitlines()
        self.assertEqual(len(lines), 14)
        for name, digest in s.WHEELS.items():
            requirement = name.split("-")[0].replace("_","-")+"=="+name.split("-")[1]
            self.assertIn(requirement+" --hash=sha256:"+digest, lines)
        self.assertNotIn("https:", s.strict_lock_text())

    def test_policy_only_converter_placeholder_changed(self):
        raw = (
            b'{"schema_version": 1, "converter_sha256": "'+b"0"*64+
            b'", "qualified_sources": {}, "limits": {"max_input_bytes": 3}}\n'
        )
        template=self.root/"template"
        template.write_bytes(raw)
        with patch.dict(s.FILES,{s.TEMPLATE:hashlib.sha256(raw).hexdigest()}):
            actual=s.policy_bytes(template, "1"*64)
            self.assertEqual(actual, raw.replace(b"0"*64, b"1"*64))
        altered=raw.replace(b'"qualified_sources": {}', b'"qualified_sources": {"x": true}')
        template.write_bytes(altered)
        with self.assertRaises(s.Refusal):
            s.policy_bytes(template, "1"*64)
        with patch.dict(s.FILES,{s.TEMPLATE:hashlib.sha256(altered).hexdigest()}):
            with self.assertRaisesRegex(s.Refusal,"policy_not_empty"):
                s.policy_bytes(template,"1"*64)

    def test_stage_inventory_and_symlink_hardlink_refusals(self):
        f=self.root/"file"
        f.write_bytes(b"old")
        old = s.inventory(self.root)
        f.write_bytes(b"new")
        self.assertNotEqual(s.inventory(self.root), old)
        os.link(f,self.root/"hardlink")
        with self.assertRaisesRegex(s.Refusal,"linked_stage_file"):
            s.inventory(self.root)
        (self.root/"hardlink").unlink()
        (self.root/"symlink").symlink_to(f)
        with self.assertRaisesRegex(s.Refusal,"unexpected_stage_symlink"):
            s.inventory(self.root)
        (self.root/"symlink").unlink()
        (self.root/"venv/lib").mkdir(parents=True)
        (self.root/"venv/lib64").symlink_to("lib")
        self.assertEqual(s.inventory(self.root)["venv/lib64"],{"link":"lib"})

    def test_stage_copy_exclusive(self):
        p=self.root/"source";p.write_bytes(b"file")
        dst=self.root/"dest"
        digest=hashlib.sha256(b"file").hexdigest()
        s.stage_copy(p,dst,digest)
        self.assertEqual((stat.S_IMODE(dst.stat().st_mode), dst.read_bytes()),(0o400,b"file"))
        with self.assertRaises(FileExistsError):
            s.stage_copy(p,dst,digest)

    def test_checkout_declared_state(self):
        f = self.root/"tracked"
        f.write_bytes(b"test")
        oid=hashlib.sha1(b"blob 4\0test").hexdigest()
        indexed="H tracked\0"
        tree=f"100644 blob {oid}\ttracked\0"
        clean = [str(self.root),s.SOURCE,"",s.TREE,indexed,tree,s.RUST,s.CARGO]
        with patch.object(s,"run",side_effect=clean):
            result = s.clean_checkout(self.root,self.root,self.root)
            self.assertEqual(result["head"],s.SOURCE)
            self.assertEqual(result["tracked_blobs_verified"],1)
            self.assertIn("operator_attested_not_verified", next(k for k in result if "attested" in k))
        for failure in ([str(self.root),"0"*40,""],[str(self.root),s.SOURCE," M tracked"],
                        [str(self.root),s.SOURCE,"",s.TREE,"S tracked\0"],
                        [str(self.root),s.SOURCE,"",s.TREE,indexed,tree,"wrong",s.CARGO]):
            with self.subTest(failure=failure), patch.object(s,"run",side_effect=failure):
                with self.assertRaises(s.Refusal):
                    s.clean_checkout(self.root,self.root,self.root)
        f.write_bytes(b"edit")
        with patch.object(s,"run",side_effect=clean), self.assertRaisesRegex(s.Refusal,"tracked_blob_mismatch"):
            s.clean_checkout(self.root,self.root,self.root)

    def test_real_git_hidden_flags_and_ignored_override(self):
        repo=self.root/"repo";repo.mkdir()
        def git(*args):
            return subprocess.check_output(["/usr/bin/git","-C",repo,*args],
                                           stderr=subprocess.DEVNULL).decode().strip()
        git("init")
        git("config","user.email","unit@example.invalid")
        git("config","user.name","unit")
        (repo/"tracked").write_bytes(b"test")
        (repo/".gitignore").write_text("override.toml\n")
        git("add",".")
        git("commit","-m","synthetic test tree")
        head=git("rev-parse","HEAD")
        original_run=s.run
        def run(argv,home,timeout,failure):
            if str(argv[0]).endswith("/rustc"):
                return s.RUST
            if str(argv[0]).endswith("/cargo"):
                return s.CARGO
            return original_run(argv,home,timeout,failure)
        with patch.object(s,"SOURCE",head), patch.object(s,"TREE",git("rev-parse","HEAD^{tree}")), patch.object(s,"run",side_effect=run):
            self.assertEqual(s.clean_checkout(repo,self.root,self.root)["tracked_blobs_verified"],2)
            git("update-index","--assume-unchanged","tracked")
            (repo/"tracked").write_bytes(b"fake")
            with self.assertRaises(s.Refusal):
                s.clean_checkout(repo,self.root,self.root)
            git("update-index","--no-assume-unchanged","tracked")
            (repo/"tracked").write_bytes(b"test")
            git("update-index","--skip-worktree","tracked")
            with self.assertRaises(s.Refusal):
                s.clean_checkout(repo,self.root,self.root)
            git("update-index","--no-skip-worktree","tracked")
            (repo/"override.toml").write_text("ignored")
            with self.assertRaisesRegex(s.Refusal,"pinned_clean_checkout_required"):
                s.clean_checkout(repo,self.root,self.root)
            (repo/"override.toml").unlink()
            self.assertEqual(s.clean_checkout(repo,self.root,self.root)["tracked_blobs_verified"],2)


if __name__=="__main__":
    unittest.main()
