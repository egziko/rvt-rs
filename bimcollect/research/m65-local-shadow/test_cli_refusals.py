"""Adversarial CLI regression on an explicitly disposable, fresh local stage.

Never use on a real deployment. Only local test files are modified and
restored; an interrupted case leaves the stage pinned/refusing. No converter
or gate is supposed to execute in any of these cases.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))  # trusted local test module only
import stage_shadow as s


def check(condition):
    if not condition:
        raise SystemExit("CLI refusal control failed")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("stage","fixture","repo","converter","wheelhouse","work"):
        p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--manifest-sha256",required=True)
    p.add_argument("--fixture-sha256",required=True)
    p.add_argument("--disposable-local-test-stage",action="store_true",required=True)
    a=p.parse_args()
    stage=s.directory(a.stage)
    work=s.fresh_path(a.work)
    work.mkdir(mode=0o700)
    check(not work.is_relative_to(stage) and not stage.is_relative_to(work))
    manifest=stage/s.MANIFEST
    m0=manifest.read_bytes()
    check(hashlib.sha256(m0).hexdigest()==a.manifest_sha256)
    old=s.verify_stage(stage,a.manifest_sha256,work)
    check(old["binary_lane"]=="exact_m64")
    script=Path(s.__file__).resolve()
    fixture=a.fixture.absolute()
    results={}
    def invoke(name, argv, reason, expected=1, job_may_exist=False):
        cp=subprocess.run([sys.executable,"-I","-B",script,*argv],cwd=work,
                          stdin=subprocess.DEVNULL,capture_output=True,timeout=90,
                          env=s.environment(work))
        check(cp.returncode==expected)
        if expected==2:
            check(b"unrecognized arguments" in cp.stderr)
        else:
            result=json.loads(cp.stdout)
            check(result=={"status":"refused","reason":reason} and not cp.stderr)
        job=work/name
        check(not job.exists() or (job_may_exist and not list(job.iterdir())))
        results[name]={"exit":cp.returncode,"reason":reason,"no_output_or_converter_execution":True}
    def smoke(name,digest=a.manifest_sha256,source=fixture,source_sha=a.fixture_sha256):
        return ["smoke","--stage",stage,"--manifest-sha256",digest,"--source",source,
                "--source-sha256",source_sha,"--job",work/name]
    def prepare(name,wh=a.wheelhouse.absolute(),binary_pin=s.CONVERTER):
        return ["prepare","--repo",a.repo.absolute(),"--converter",a.converter.absolute(),
                "--converter-sha256",binary_pin,"--wheelhouse",wh,"--output",work/name]
    invoke("wrong-manifest",smoke("wrong-manifest","0"*64),"digest_mismatch",job_may_exist=True)
    invoke("wrong-source",smoke("wrong-source",source_sha="0"*64),"digest_mismatch")
    linked=work/"linked.rvt"
    linked.symlink_to(fixture)
    invoke("symlink-source",smoke("symlink-source",source=linked),"OSError")
    occupied=work/"existing-job";occupied.mkdir()
    marker=occupied/"untouched";marker.write_bytes(b"keep")
    cp=subprocess.run([sys.executable,"-I","-B",script,*smoke("existing-job")],
                      cwd=work,env=s.environment(work),capture_output=True,timeout=90)
    check(cp.returncode==1 and json.loads(cp.stdout)["reason"]=="destination_exists"
          and marker.read_bytes()==b"keep" and list(occupied.iterdir())==[marker])
    results["existing-job"]={"exit":1,"reason":"destination_exists","no_output_or_converter_execution":True}
    invoke("admit-flag",smoke("admit-flag")+["--admit-qualified"],"unrecognized_arguments",expected=2)
    invoke("wrong-converter",prepare("wrong-converter",binary_pin="0"*64),"digest_mismatch")
    bad=work/"bad-wheelhouse";bad.mkdir()
    (bad/"extra.whl").write_bytes(b"bad")
    invoke("extra-or-missing-wheel",prepare("extra-or-missing-wheel",wh=bad),"wheelhouse_membership_mismatch")
    (bad/"extra.whl").unlink()
    for name in s.WHEELS:
        (bad/name).write_bytes(b"bad")
    invoke("wrong-wheel-bytes",prepare("wrong-wheel-bytes",wh=bad),"digest_mismatch")

    def edit(p,data):
        p.chmod(0o600);p.write_bytes(data);p.chmod(0o400)
    # Alter a disposable source file. Original external manifest digest must
    # fail before invocation. Restore the exact bytes and mode.
    wrapper=stage/s.WRAPPER
    orig=wrapper.read_bytes()
    try:
        edit(wrapper,orig+b"\n")
        invoke("changed-stage",smoke("changed-stage"),"stage_inventory_mismatch",job_may_exist=True)
    finally:
        edit(wrapper,orig)
    # Stronger control: even an operator hash of a self-consistently
    # re-manifested nonempty policy cannot authorize this shadow-only recipe.
    policy=stage/"policy.shadow.json"
    old_policy=policy.read_bytes()
    try:
        obj=json.loads(old_policy);obj["qualified_sources"]={a.fixture_sha256:{"fake":True}}
        altered=s.canonical_json(obj)
        edit(policy,altered)
        m=json.loads(m0);m["policy_sha256"]=hashlib.sha256(altered).hexdigest()
        m["inventory"]=s.inventory(stage)
        newer=s.canonical_json(m);edit(manifest,newer)
        new_digest=hashlib.sha256(newer).hexdigest()
        invoke("rehashed-nonempty-policy",smoke("rehashed-nonempty-policy",new_digest),
               "policy_not_exact_empty",job_may_exist=True)
    finally:
        edit(policy,old_policy);edit(manifest,m0)
    check(s.verify_stage(stage,a.manifest_sha256,work)==old)
    print(json.dumps({"tests":len(results),"all_refused_before_conversion":True,
                      "stage_restored_exact":True,"results":results},sort_keys=True))


if __name__=="__main__":
    main()
