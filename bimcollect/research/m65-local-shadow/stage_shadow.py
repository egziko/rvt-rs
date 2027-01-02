#!/usr/bin/env python3
"""M64 source-only, local shadow harness. Never admits or distributes a model."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import subprocess
import sys
import zipfile

SOURCE = "04e5b1da1400710f7f3e0c6af7b217b51f5f42dd"
TREE = "c14168473cf4dc5ad8b1f1033ecdf7d1dbc6ea39"
CONVERTER = "7616a57f16dd2b2f6b777fa48ca9b1420cc60441e5827e248637b73439f67ce9"
FILES = {
    "bimcollect/production/host_convert.py": "e934848346a9c3fcb70b86da40871301fcdd2d728e8c2aca1491e0b26ac088e9",
    "bimcollect/production/acceptance_gate.py": "eb822321062e832ae9f91323f784d5feadae1b1b17dfee50ceaf36584d49f604",
    "bimcollect/rvt_ifc_quality.py": "a36a14beff0790c1350ceabd5603763268dd92332b5941742ff68f988bd2bc5a",
    "bimcollect/quantity_oracle.py": "9d094bab0880df39e0c6a681156d37bae487de89f8211de68723a41a595ce16a",
    "bimcollect/verify_colors.py": "2711647138c63a8aa96cd3b1eaa76709cc6d6ad76cd59ade8523489257aa7ca0",
    "bimcollect/production/policy.shadow.example.json": "e628b06831e7e89a8f3c0dc0e5b0894f4b1866298684797f67363366635d1ab8",
    "tools/ci/requirements-ifc.txt": "ebd8ab57da1b3996badcdfbfc167a3b224520f1b2f6004ef62ffa6cc4dabc377",
    "Cargo.lock": "6d0f4ea431c8e30ab57fbf079783f6ddd5434516dc33b23b189294203ca981c1",
}
WHEELS = {
    "ifcopenshell-0.9.0.post1-py312-none-manylinux_2_31_x86_64.whl": "39fb69217fca787264ada575e10b46b2c038c96f85810bc5275b6b505fa91f7e",
    "iniconfig-2.3.1-py3-none-any.whl": "9121e2c1fdb355232495be3194c8dfe87ccc2d5dee45947b78e68f499790d7a7",
    "isodate-0.7.2-py3-none-any.whl": "28009937d8031054830160fce6d409ed342816b543597cece116d966c6d99e15",
    "lark-1.3.1-py3-none-any.whl": "c629b661023a014c37da873b4ff58a817398d12635d3bbb2c5a03be7fe5d1e12",
    "numpy-2.5.4-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl": "fbde6962867ee75b48b0ee29b2b9372ec5d617799dbaf38e82dc0596f2f7738a",
    "packaging-26.3-py3-none-any.whl": "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c",
    "pluggy-1.7.0-py3-none-any.whl": "7dd7b0d8832ba3cb632c306926ded123429211b83641b35dc5c41ad2d34f9bec",
    "pygments-2.21.0-py3-none-any.whl": "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9",
    "pyparsing-3.3.3-py3-none-any.whl": "ece8c00a69cf01b45d0b1dedabb469c90d8caf996d4fda40f147627a122849a4",
    "pytest-9.2.0-py3-none-any.whl": "07acdcf88ec174f907dc01af70bf52d49b014bbab03faeeade31c96b18c2e588",
    "python_dateutil-2.9.0.post0-py2.py3-none-any.whl": "a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427",
    "shapely-2.2.0-cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl": "650a5f4d8a8e3c96982079d8c99b6ddbe6602bbd1e34c75c2b95dbc0d28ac997",
    "six-1.17.0-py2.py3-none-any.whl": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
    "typing_extensions-4.16.0-py3-none-any.whl": "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8",
}
ORIGINAL = "9b05409415c849308d0c244a1fa5b36791f67ec7eb72e1a3dd10089e6755a19d"
CANDIDATE = "02fa90d919da7ebd2b39cddb9b86f9aa971a50be1292b3f1f060a3635cfac139"
GENERATOR = "a420e813479532c3e9e85d3caa54a7c291698d6572cc964dfd2864d42e2de3d2"
PATCH = "0c6d19feb8336e61114ee66d68e1043ddf258e6ca3200a6744cbba28ad84115f"
CORE_VERSION = "0.9.0post1+b5e509b"
RUST = "rustc 1.101.0 (4fe83d837 2026-12-22)"
CARGO = "cargo 1.101.0 (6b5fa4792 2026-12-16)"
GATE = "bimcollect/production/acceptance_gate.py"
WRAPPER = "bimcollect/production/host_convert.py"
TEMPLATE = "bimcollect/production/policy.shadow.example.json"
LOCK = "tools/ci/requirements-ifc.txt"
SITE = "venv/lib/python3.12/site-packages"
VALIDATOR = SITE + "/ifcopenshell/validate.py"
MANIFEST = "LOCAL-SHADOW-MANIFEST.json"
MAX_INPUT = 512 * 1024**2
MAX_ARTIFACT = 512 * 1024**2
MAX_CONVERTER = 256 * 1024**2


class Refusal(Exception):
    pass


def need(condition, reason):
    if not condition:
        raise Refusal(reason)


def hex_sha(value):
    need(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value), "invalid_sha256")
    return value


def open_regular(path, bound=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and (bound is None or 0 < st.st_size <= bound),
             "invalid_regular_file")
        return os.fdopen(fd, "rb"), st
    except BaseException:
        os.close(fd)
        raise


def signature(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def regular_sha(path, bound=None):
    f, before = open_regular(path, bound)
    with f:
        h = hashlib.sha256()
        n = 0
        while chunk := f.read(1024 * 1024):
            n += len(chunk)
            need(n <= before.st_size, "file_changed")
            h.update(chunk)
        need(n == before.st_size and signature(os.fstat(f.fileno())) == signature(before), "file_changed")
    return h.hexdigest()


def pinned(path, value, bound=None):
    need(regular_sha(path, bound) == value, "digest_mismatch")


def directory(path):
    need(stat.S_ISDIR(path.lstat().st_mode), "not_real_directory")
    return path.resolve(strict=True)


def private_parent(path):
    path = directory(path)
    s = path.stat()
    need(s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) == 0o700,
         "private_parent_required")
    return path


def fresh_path(path):
    parent = private_parent(path.absolute().parent)
    need(path.name not in ("", ".", ".."), "invalid_destination")
    out = parent / path.name
    need(not os.path.lexists(out), "destination_exists")
    return out


def environment(home):
    return {
        "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
        "TZ": "UTC", "HOME": str(home), "TMPDIR": str(home),
        "PIP_CONFIG_FILE": os.devnull, "SOURCE_DATE_EPOCH": "946684800",
    }


def run(argv, home, timeout, failure):
    result = subprocess.run([str(x) for x in argv], cwd=home, env=environment(home),
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    need(result.returncode == 0, failure)
    return result.stdout.decode("utf-8", errors="strict").strip()


def host_check():
    need(sys.platform == "linux" and platform.machine() == "x86_64"
         and platform.python_implementation() == "CPython"
         and sys.version_info[:2] == (3, 12) and os.getuid() != 0
         and sys.flags.isolated == 1 and sys.dont_write_bytecode,
         "linux_x86_64_cpython312_isolated_no_bytecode_unprivileged_required")
    glibc = os.confstr("CS_GNU_LIBC_VERSION")
    need(isinstance(glibc, str) and re.fullmatch(r"glibc [0-9]+\.[0-9]+", glibc)
         and tuple(map(int, glibc.split()[1].split("."))) >= (2, 35),
         "glibc_235_or_later_required")
    return {"python": platform.python_version(), "glibc": glibc, "machine": platform.machine()}


def exact_wheels(wheelhouse):
    need({p.name for p in wheelhouse.iterdir()} == set(WHEELS), "wheelhouse_membership_mismatch")
    for name, digest in WHEELS.items():
        pinned(wheelhouse / name, digest, 128 * 1024**2)


def strict_lock_text():
    return "".join(
        f"{name.split('-')[0].replace('_', '-')}=={name.split('-')[1]} --hash=sha256:{digest}\n"
        for name, digest in sorted(WHEELS.items())
    )


def stage_copy(src, dst, digest, executable=False):
    dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fr, before = open_regular(src, MAX_INPUT)
    with fr, dst.open("xb") as to:
        h = hashlib.sha256()
        n = 0
        while chunk := fr.read(1024 * 1024):
            n += len(chunk)
            need(n <= before.st_size, "file_changed")
            h.update(chunk)
            to.write(chunk)
        need(n == before.st_size and h.hexdigest() == digest
             and signature(os.fstat(fr.fileno())) == signature(before), "source_copy_mismatch")
    pinned(dst, digest)
    pinned(src, digest, MAX_INPUT)
    dst.chmod(0o500 if executable else 0o400)


def check_tracked_blob(repo, entry):
    meta, name = entry.split("\t", 1)
    mode, kind, oid = meta.split(" ")
    rel = PurePosixPath(name)
    need(kind == "blob" and mode in ("100644", "100755", "120000")
         and re.fullmatch(r"[a-f0-9]{40}", oid) and rel.parts
         and not rel.is_absolute() and ".." not in rel.parts and "\\" not in name,
         "unsupported_tracked_tree_entry")
    parent = repo
    for part in rel.parts[:-1]:
        parent = parent / part
        need(stat.S_ISDIR(parent.lstat().st_mode), "tracked_parent_not_directory")
    p = repo / rel
    if mode == "120000":
        need(p.is_symlink(), "tracked_symlink_mismatch")
        content = os.fsencode(os.readlink(p))
        actual = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
    else:
        f, before = open_regular(p)
        with f:
            need(bool(before.st_mode & stat.S_IXUSR) == (mode == "100755"), "tracked_file_mode_mismatch")
            h = hashlib.sha1(f"blob {before.st_size}\0".encode())
            n = 0
            while chunk := f.read(1024 * 1024):
                n += len(chunk)
                need(n <= before.st_size, "tracked_file_changed")
                h.update(chunk)
            need(n == before.st_size and signature(os.fstat(f.fileno())) == signature(before), "tracked_file_changed")
        actual = h.hexdigest()
    need(actual == oid, "tracked_blob_mismatch")
    return name


def clean_checkout(repo, toolchain, home):
    # This proves the checked-out pinned Git tree and known compiler versions,
    # not what produced arbitrary operator-supplied executable bytes. The
    # trusted operator must keep all build output outside the clean checkout.
    git = ["/usr/bin/git", "--no-replace-objects", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-C", repo]
    top = run(git + ["rev-parse", "--show-toplevel"], home, 15, "git_root_failed")
    need(Path(top).resolve() == repo, "not_checkout_root")
    head = run(git + ["rev-parse", "HEAD"], home, 15, "git_head_failed")
    status = run(git + ["status", "--porcelain", "--untracked-files=all",
                       "--ignored=matching", "--ignore-submodules=none"],
                 home, 60, "git_status_failed")
    need(head == SOURCE and not status, "pinned_clean_checkout_required")
    tree_sha = run(git + ["rev-parse", "HEAD^{tree}"], home, 15, "git_tree_pin_failed")
    need(tree_sha == TREE, "git_tree_pin_mismatch")
    flags = run(git + ["ls-files", "-v", "-z"], home, 30, "git_index_failed").split("\0")
    need(flags[-1] == "" and len(flags) > 1 and all(x.startswith("H ") for x in flags[:-1]),
         "unexpected_git_index_flags")
    tree = run(git + ["ls-tree", "-r", "-z", "HEAD"], home, 30, "git_tree_failed").split("\0")
    need(tree[-1] == "" and len(tree) == len(flags), "git_tree_index_mismatch")
    names = {check_tracked_blob(repo, x) for x in tree[:-1]}
    need(len(names) == len(tree)-1 and names == {x[2:] for x in flags[:-1]}, "git_tree_index_mismatch")
    rust = run([toolchain / "rustc", "--version"], home, 15, "rustc_version_failed")
    cargo = run([toolchain / "cargo", "--version"], home, 15, "cargo_version_failed")
    need(rust == RUST and cargo == CARGO, "toolchain_version_mismatch")
    return {"head": head, "tree": tree_sha, "rustc": rust, "cargo": cargo, "tracked_blobs_verified": len(names),
            "build_command_operator_attested_not_verified": "cargo build --locked --offline --profile ci --bin rvt-ifc -j4"}


def verify_installed(stage, wheelhouse):
    # Exact wheel bytes are separately pinned. For these 14 specific wheels
    # all installable members are pure wheel-root paths, not .data schemes.
    # pip regenerates RECORD; all other wheel members must match exactly.
    root = stage / SITE
    checked = set()
    for name in WHEELS:
        with zipfile.ZipFile(wheelhouse / name) as z:
            for info in z.infolist():
                path = PurePosixPath(info.filename)
                need(not path.is_absolute() and ".." not in path.parts and "\\" not in info.filename
                     and all(not x.endswith(".data") for x in path.parts), "unexpected_wheel_path")
                if info.is_dir():
                    continue
                key = path.as_posix()
                need(key not in checked, "duplicate_installed_wheel_member")
                checked.add(key)
                if path.name == "RECORD" and len(path.parts) == 2 and path.parts[0].endswith(".dist-info"):
                    continue
                with z.open(info) as member:
                    expect = hashlib.file_digest(member, "sha256").hexdigest()
                pinned(root / key, expect)
    return len(checked) - len(WHEELS)


IMPORT_CHECK = """
from pathlib import Path
import sys, ifcopenshell, ifcopenshell.validate as validation
import importlib.metadata as metadata
root=Path(sys.argv[1])
if Path(sys.prefix) != root/'venv' or Path(validation.__file__).resolve() != root/sys.argv[2]:
    raise SystemExit('wrong isolated import origin')
if Path(ifcopenshell.__file__).resolve() != (root/sys.argv[2]).parent/'__init__.py':
    raise SystemExit('wrong IfcOpenShell origin')
if ifcopenshell.version != '0.9.0.post1' or ifcopenshell.version_core != sys.argv[3]:
    raise SystemExit('wrong dependency native version')
if metadata.version('ifcopenshell') != '0.9.0.post1':
    raise SystemExit('wrong dependency metadata version')
if hasattr(validation,'_compile_positive_check') != (sys.argv[4] == 'research'):
    raise SystemExit('wrong validator mode')
print('ok')
"""


def isolated_python(stage):
    return stage / "venv/bin/python"


def imports(stage, mode, home):
    pin = CANDIDATE if mode == "research" else ORIGINAL
    pinned(stage / VALIDATOR, pin)
    got = run([isolated_python(stage), "-I", "-B", "-c", IMPORT_CHECK, stage, VALIDATOR, CORE_VERSION, mode],
              home, 30, "dependency_import_failed")
    need(got == "ok", "dependency_import_unexpected")


def canonical_json(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def policy_bytes(template, converter):
    pinned(template, FILES[TEMPLATE])
    raw = template.read_bytes()
    token = b'"converter_sha256": "' + b"0"*64 + b'"'
    need(raw.count(token) == 1, "policy_template_mismatch")
    result = raw.replace(token, b'"converter_sha256": "' + converter.encode("ascii") + b'"')
    p = json.loads(result)
    need(p["qualified_sources"] == {} and p["converter_sha256"] == converter, "policy_not_empty")
    return result


def inventory(stage):
    out = {}
    for p in sorted(stage.rglob("*")):
        key = str(p.relative_to(stage))
        if key == MANIFEST:
            continue
        s = p.lstat()
        if stat.S_ISLNK(s.st_mode):
            need(key == "venv/lib64" and os.readlink(p) == "lib", "unexpected_stage_symlink")
            out[key] = {"link": "lib"}
        elif stat.S_ISDIR(s.st_mode):
            out[key] = {"mode": stat.S_IMODE(s.st_mode), "directory": True}
        elif stat.S_ISREG(s.st_mode):
            need(s.st_nlink == 1, "linked_stage_file")
            out[key] = {"mode": stat.S_IMODE(s.st_mode), "size": s.st_size,
                        "sha256": regular_sha(p)}
        else:
            raise Refusal("unexpected_stage_file")
    return out


def freeze(stage):
    for p in sorted(stage.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        s = p.lstat()
        if stat.S_ISLNK(s.st_mode):
            continue
        if stat.S_ISDIR(s.st_mode):
            p.chmod(0o500)
        elif stat.S_ISREG(s.st_mode):
            p.chmod(0o500 if s.st_mode & 0o111 else 0o400)
        else:
            raise Refusal("unexpected_stage_file")


def prepare(args):
    host = host_check()
    repo, wh = directory(args.repo), directory(args.wheelhouse)
    converter = args.converter.absolute()
    converter_sha = hex_sha(args.converter_sha256)
    need(os.access(converter, os.X_OK), "converter_not_executable")
    pinned(converter, converter_sha, MAX_CONVERTER)
    if args.local_build:
        need(args.toolchain is not None and args.schema_generator is None, "local_build_flags_invalid")
    else:
        need(args.toolchain is None and converter_sha == CONVERTER, "known_converter_required")
    if args.schema_generator is not None:
        pinned(args.schema_generator.absolute(), GENERATOR)
    for name, digest in FILES.items():
        pinned(repo / name, digest)
    exact_wheels(wh)
    stage = fresh_path(args.output)
    stage.mkdir(mode=0o700)
    # An unsuccessful stage has no usable final manifest; never overwrite or
    # reuse it. Leave private partial data for operator diagnosis/cleanup.
    temp = stage / ".build-private"
    temp.mkdir(mode=0o700)
    build = clean_checkout(repo, directory(args.toolchain), temp) if args.local_build else None
    for name, digest in FILES.items():
        stage_copy(repo / name, stage / name, digest)
    stage_copy(converter, stage / "bin/rvt-ifc", converter_sha, executable=True)
    (stage / "policy.shadow.json").write_bytes(policy_bytes(stage / TEMPLATE, converter_sha))
    lock = stage / "requirements-exact.txt"
    lock.write_text(strict_lock_text())
    run([sys.executable, "-I", "-B", "-m", "venv", "--copies", stage / "venv"],
        temp, 120, "venv_creation_failed")
    py = isolated_python(stage)
    run([py, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check",
         "install", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-compile",
         "--no-cache-dir", "--find-links", wh, "-r", lock],
        temp, 300, "offline_install_failed")
    run([py, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check", "check"],
        temp, 60, "pip_check_failed")
    exact_wheels(wh)
    members = verify_installed(stage, wh)
    imports(stage, "upstream", temp)
    mode = "upstream"
    if args.schema_generator is not None:
        # This is a separate fresh local research env, not a repacked wheel
        # or an in-place modification of any prior stage/dependency.
        generator = temp / "create_candidate.py"
        stage_copy(args.schema_generator.absolute(), generator, GENERATOR)
        candidate = temp / "validate_candidate.py"
        run([py, "-I", "-B", generator, candidate], temp, 60, "research_generation_failed")
        pinned(candidate, CANDIDATE)
        pinned(candidate.with_suffix(".patch"), PATCH)
        pinned(stage / VALIDATOR, ORIGINAL)
        os.replace(candidate, stage / VALIDATOR)
        mode = "research"
    imports(stage, mode, temp)
    exact_wheels(wh)
    pinned(converter, converter_sha, MAX_CONVERTER)
    for name, digest in FILES.items():
        pinned(repo / name, digest)
    if args.local_build:
        need(clean_checkout(repo, directory(args.toolchain), temp) == build, "checkout_changed")
    shutil.rmtree(temp)
    freeze(stage)
    manifest = {
        "schema_version": 1, "source_pin": SOURCE,
        "converter_sha256": converter_sha, "binary_lane": "local_build_unqualified" if args.local_build else "exact_m64",
        "local_build": build, "host": host, "validator_lane": mode,
        "validator_sha256": CANDIDATE if mode == "research" else ORIGINAL,
        "wheel_hashes": WHEELS, "wheel_members_verified_before_patch": members,
        "policy_sha256": regular_sha(stage / "policy.shadow.json"),
        "admission_enabled": False, "qualified_sources": 0,
        "inventory": inventory(stage),
    }
    # The final manifest is emitted only after the above complete stages.
    with (stage / MANIFEST).open("xb") as f:
        f.write(canonical_json(manifest))
    (stage / MANIFEST).chmod(0o400)
    stage.chmod(0o500)
    print(json.dumps({"status": "local_shadow_staged", "manifest_sha256": regular_sha(stage / MANIFEST),
                      "binary_lane": manifest["binary_lane"], "validator_lane": mode,
                      "verified_wheel_members": members, "admission_enabled": False}))


def verify_stage(stage, manifest_sha, home):
    s = stage.stat()
    need(s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) == 0o500, "stage_not_readonly")
    pinned(stage / MANIFEST, hex_sha(manifest_sha))
    m = json.loads((stage / MANIFEST).read_bytes())
    need(type(m["schema_version"]) is int and m["schema_version"] == 1
         and m["source_pin"] == SOURCE and m["admission_enabled"] is False
         and type(m["qualified_sources"]) is int and m["qualified_sources"] == 0
         and m["wheel_hashes"] == WHEELS and m["host"] == host_check(), "manifest_contract_invalid")
    conv = hex_sha(m["converter_sha256"])
    lane = m["binary_lane"]
    need((lane == "exact_m64" and conv == CONVERTER and m["local_build"] is None)
         or (lane == "local_build_unqualified" and isinstance(m["local_build"], dict)
             and m["local_build"]["head"] == SOURCE and m["local_build"]["tree"] == TREE
             and m["local_build"]["rustc"] == RUST
             and m["local_build"]["cargo"] == CARGO), "manifest_binary_lane_invalid")
    mode = m["validator_lane"]
    need(mode in ("upstream", "research") and (mode != "research" or lane == "exact_m64")
         and m["validator_sha256"] == (CANDIDATE if mode == "research" else ORIGINAL),
         "manifest_validator_lane_invalid")
    need(inventory(stage) == m["inventory"], "stage_inventory_mismatch")
    for name, digest in FILES.items():
        pinned(stage / name, digest)
    pinned(stage / "bin/rvt-ifc", conv, MAX_CONVERTER)
    pinned(stage / "policy.shadow.json", hex_sha(m["policy_sha256"]))
    need((stage / "policy.shadow.json").read_bytes() == policy_bytes(stage / TEMPLATE, conv),
         "policy_not_exact_empty")
    imports(stage, mode, home)
    return m


def smoke(args):
    host_check()
    stage = directory(args.stage)
    source = args.source.absolute()
    source_sha = hex_sha(args.source_sha256)
    need(source.suffix.lower() == ".rvt", "source_extension_invalid")
    pinned(source, source_sha, MAX_INPUT)
    job = fresh_path(args.job)
    need(not job.is_relative_to(stage) and not stage.is_relative_to(job), "isolated_job_required")
    job.mkdir(mode=0o700)
    m = verify_stage(stage, args.manifest_sha256, job)
    local = job / "input.rvt"
    stage_copy(source, local, source_sha)
    output = job / "output.ifc"
    argv = [isolated_python(stage), "-I", "-B", stage / WRAPPER,
            "--input", local, "--output", output, "--converter", stage / "bin/rvt-ifc",
            "--converter-sha256", m["converter_sha256"],
            "--gate", stage / GATE, "--gate-sha256", FILES[GATE],
            "--policy", stage / "policy.shadow.json", "--policy-sha256", m["policy_sha256"],
            "--max-input-bytes", str(MAX_INPUT), "--max-artifact-bytes", str(MAX_ARTIFACT),
            "--converter-timeout-seconds", "180", "--gate-timeout-seconds", "240",
            "--job-timeout-seconds", "450"]
    proc = subprocess.Popen([str(x) for x in argv], cwd=job, env=environment(job),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        stdout, stderr = proc.communicate(timeout=465)
    except subprocess.TimeoutExpired:
        proc.terminate()  # host wrapper catches SIGTERM and stops its active child group
        try:
            proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate(timeout=10)
        raise Refusal("wrapper_timeout_quarantine_job")
    # No publication or stage residue is acceptable, even on unexpected
    # exit/error. Never auto-delete files from an incomplete or failed job.
    need({p.name for p in job.iterdir()} == {"input.rvt"}, "job_residue_quarantine")
    pinned(source, source_sha, MAX_INPUT)
    pinned(local, source_sha, MAX_INPUT)
    verify_stage(stage, args.manifest_sha256, job)
    need(proc.returncode == 2 and len(stdout) < 65536 and not stderr, "wrapper_unexpected_result")
    ev = [json.loads(line) for line in stdout.splitlines()]
    events = {e["event"]: e for e in ev}
    need(len(events) == len(ev) and all(e.get("schema_version") == 1 and e.get("provider") == "rvt-rs" for e in ev),
         "unexpected_wrapper_events")
    need(events["started"]["shadow"] is True and events["converter_finished"]["exit_code"] == 0
         and events["gate_finished"]["exit_code"] == 2 and events["not_admitted"]["code"] == 2
         and "source_not_qualified" in events["gate_refusal"]["reason_codes"],
         "not_a_successful_unqualified_shadow")
    need({p.name for p in job.iterdir()} == {"input.rvt"}, "job_residue_quarantine")
    print(json.dumps({"status": "verified_shadow_refusal", "binary_lane": m["binary_lane"],
                      "validator_lane": m["validator_lane"], "converter_exit": 0, "gate_exit": 2,
                      "wrapper_exit": 2, "refusal_reasons": events["gate_refusal"]["reason_codes"],
                      "converter_ms": events["converter_finished"]["duration_ms"],
                      "gate_ms": events["gate_finished"]["duration_ms"],
                      "source_unchanged_no_output_or_staging": True,
                      "admission_enabled": False}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("print-lock", help="emit exact 14-wheel requirements metadata; no download")
    p = sub.add_parser("prepare", help="fresh private stage from local verified build and official wheels")
    for name in ("repo", "converter", "wheelhouse", "output"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--converter-sha256", required=True)
    p.add_argument("--local-build", action="store_true")
    p.add_argument("--toolchain", type=Path, help="trusted Rust 1.101.0 bin directory")
    p.add_argument("--schema-generator", type=Path, help="explicit research-only; separate new stage")
    p = sub.add_parser("smoke", help="invoke exact host wrapper against immutable empty policy")
    for name in ("stage", "source", "job"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--manifest-sha256", required=True)
    p.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if args.command == "print-lock":
        print(strict_lock_text(), end="")
        return 0
    try:
        (prepare if args.command == "prepare" else smoke)(args)
    except Refusal as e:
        print(json.dumps({"status": "refused", "reason": str(e)}))
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        # Do not echo potentially private paths or subprocess/model diagnostics.
        print(json.dumps({"status": "refused", "reason": type(e).__name__}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
