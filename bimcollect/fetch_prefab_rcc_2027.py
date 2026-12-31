#!/usr/bin/env python3
"""Fetch explicitly pinned, public 2027 structural/MEP fixtures. No converter run.

The immutable Git blob SHA1, byte count and independently measured SHA256
are checked on every download. This script is only for a new isolated
directory, and never overwrites files.
"""
import argparse
import hashlib
import json
import os
import pathlib
import urllib.request

COMMIT = "589dbc293bb3eb2603dafc6487eebb8050daebe8"
BASE = f"https://raw.githubusercontent.com/The-Studio-of-Sadiq/Prefab-RCC-feasibility-in-BD/{COMMIT}/BIM/"
PINS = {
    "Prefab_RCC_10storey.rvt": (11177984, "9272c7b49388d94ca7d15b7d330b6ff131d25f84", "dbffd4f58536a3fa1617529e195a162979ed7bd6ba78ec2426195933a63c6d4f"),
    "Prefab_RCC_10storey.ifc": (3076330, "2e1db7a84904806e97adc050822bdf7d924d3918", "7356bad46853edaeb34f165d17b5cced5e6dfbec009bf56c6f84f9f36c90f62f"),
    "Prefab_RCC_10storey_MEP.rvt": (19509248, "3c98f15940eda02398071cf0aa87e0b17264988b", "5aaa07ae145a2edb6be275b10e1512f04088e144828925b34c21902d74d0d25c"),
    "Prefab_RCC_10storey_MEP.ifc": (405097, "e8d38c02b8b4c2da050cde9e3a7414e509632a75", "6da32b21e7d70c7d0cb742aba2cb2e45c9b487502b0b57ceccfb1cecc70c7b36"),
}


def fetch(path, metadata):
    n, git_sha, sha256 = metadata
    git = hashlib.sha1(f"blob {n}\0".encode())
    checksum = hashlib.sha256()
    total = 0
    tmp = path.with_name(path.name + ".partial")
    try:
        with urllib.request.urlopen(BASE + path.name, timeout=60) as r, tmp.open("xb") as f:
            while chunk := r.read(65536):
                total += len(chunk)
                if total > n:
                    raise ValueError("oversized response")
                git.update(chunk)
                checksum.update(chunk)
                f.write(chunk)
        if total != n or git.hexdigest() != git_sha or (sha256 and checksum.hexdigest() != sha256):
            raise ValueError("byte count or pinned hash differs")
        # Directory is created exclusively by this invocation.
        os.link(tmp, path)
        return {"name": path.name, "bytes": n, "git_blob_sha1": git_sha,
                "sha256": checksum.hexdigest(), "url": BASE + path.name}
    finally:
        if tmp.exists():
            tmp.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_output_dir", type=pathlib.Path)
    parser.add_argument("--scope", choices=("mep", "structure", "all"), default="all")
    args = parser.parse_args()
    args.new_output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    results = []
    for name, meta in PINS.items():
        is_mep = "_MEP" in name
        if args.scope == "all" or is_mep == (args.scope == "mep"):
            results.append(fetch(args.new_output_dir / name, meta))
    with (args.new_output_dir / "pin-results.json").open("x") as f:
        json.dump({"repository_commit": COMMIT, "files": results}, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
