#!/usr/bin/env python3
"""Stage an explicit, data-free worker image context from a reviewed build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = {
    "bimcollect/production/host_convert.py": "bimcollect/production/host_convert.py",
    "bimcollect/production/acceptance_gate.py": "bimcollect/production/acceptance_gate.py",
    "bimcollect/rvt_ifc_quality.py": "bimcollect/rvt_ifc_quality.py",
    "bimcollect/quantity_oracle.py": "bimcollect/quantity_oracle.py",
    "bimcollect/verify_colors.py": "bimcollect/verify_colors.py",
    "bimcollect/production/Dockerfile.worker": "Dockerfile",
    "tools/ci/requirements-ifc.txt": "requirements-ifc.txt",
    "LICENSE": "LICENSE", "NOTICE": "NOTICE",
}
SHA = re.compile(r"^[0-9a-f]{64}$")

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def check_file(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_size <= 0:
        raise ValueError("expected a nonempty regular file")

def stage(converter, expected_sha, wheelhouse, output, commit, *, root=ROOT):
    if not SHA.fullmatch(expected_sha) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("invalid release pin")
    check_file(converter)
    if sha(converter) != expected_sha:
        raise ValueError("converter digest mismatch")
    if not stat.S_ISDIR(wheelhouse.lstat().st_mode):
        raise ValueError("wheelhouse must be a real directory")
    wheels = sorted(wheelhouse.iterdir())
    if not wheels or any(not p.name.endswith(".whl") for p in wheels):
        raise ValueError("wheelhouse must contain only wheel files")
    lock = (root / "tools/ci/requirements-ifc.txt").read_text()
    allowed = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", lock))
    for w in wheels:
        check_file(w)
        if sha(w) not in allowed:
            raise ValueError("wheel hash not in requirements lock")
    if os.path.lexists(output):
        raise FileExistsError("staging destination already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".worker-context-") as tmp:
        context = Path(tmp) / "context"
        context.mkdir()
        files = {root / src: dst for src, dst in FILES.items()}
        files[converter] = "bin/rvt-ifc"
        for w in wheels:
            files[w] = "wheels/" + w.name
        hashes = {}
        for src, dst in files.items():
            check_file(src)
            dest = context / dst
            dest.parent.mkdir(parents=True, exist_ok=True)
            before = sha(src)
            shutil.copyfile(src, dest)
            if sha(dest) != before or sha(src) != before:
                raise ValueError("file changed during staging")
            hashes[dst] = before
        if hashes["bin/rvt-ifc"] != expected_sha:
            raise ValueError("converter changed during staging")
        (context / "bin/rvt-ifc").chmod(0o555)
        (context / "RELEASE-MANIFEST.json").write_text(json.dumps({
            "schema_version": 1, "source_commit": commit,
            "converter_sha256": expected_sha, "files": hashes,
            "qualification": "not asserted: stage from a reviewed normal build and verify on test worker",
        }, indent=2, sort_keys=True) + "\n")
        if os.path.lexists(output):
            raise FileExistsError("staging destination already exists")
        # Caller-controlled isolated parent; don't place it in a shared workdir.
        context.rename(output)
    return hashes

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--converter", type=Path, required=True)
    p.add_argument("--converter-sha256", required=True)
    p.add_argument("--wheelhouse", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--commit", required=True)
    a = p.parse_args()
    try:
        files = stage(a.converter, a.converter_sha256, a.wheelhouse, a.output, a.commit)
    except (OSError, ValueError):
        p.exit(1, "worker staging refused: check paths, pinned hashes and fresh output\n")
    print(json.dumps({"status":"staged","file_count":len(files),"converter_sha256":a.converter_sha256}))

if __name__ == "__main__":
    main()
