#!/usr/bin/env python3
"""Reproduce exact pinned public-fixture cold section4 attribution only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time

FILES = ("model.ifc", "diagnostics.json", "takeoff.json", "color.json")
PINS = json.loads(Path(__file__).with_name("RESULTS.json").read_text())

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def run(binary, model, out, instrumented):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith("RVT_") and k != "LD_PRELOAD"}
    env["SOURCE_DATE_EPOCH"] = "0"
    args = [str(binary), str(model), "-o", "model.ifc", "--mode", "geometry",
            "--diagnostics", "diagnostics.json", "--element-provenance",
            "--export-decisions", "--takeoff-report", "takeoff.json",
            "--color-report", "color.json", "--recover-quantities", "--profile-timings"]
    def alarm(*_):
        raise TimeoutError("conversion exceeded 120 seconds")
    with (out / "cli.log").open("xb") as log:
        start = time.monotonic_ns()
        p = subprocess.Popen(args, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True)
        old = signal.signal(signal.SIGALRM, alarm)
        signal.setitimer(signal.ITIMER_REAL, 120)
        try:
            _, status, usage = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old)
            if p.returncode is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _, status, _ = os.wait4(p.pid, 0)
                p.returncode = os.waitstatus_to_exitcode(status)
        wall = (time.monotonic_ns() - start) / 1e9
    require(p.returncode == 0, "conversion failed; retain local logs")
    lines = (out / "cli.log").read_text().splitlines()
    def parsed(prefix):
        return [json.loads(l[len(prefix):]) for l in lines if l.startswith(prefix)]
    stages = parsed("rvt-ifc-profile: ")
    probe = parsed("m57-cold-reader: ")
    require(len(stages) == 1 and len(probe) == int(instrumented), "unexpected profile scope")
    hashes = {name: sha(out / name) for name in FILES}
    return {"wall_s":wall, "cpu_s":usage.ru_utime + usage.ru_stime,
            "rss_kib":usage.ru_maxrss, "stages":stages[0],
            "probe":probe[0] if probe else None, "hashes":hashes}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--instrumented", type=Path, required=True)
    p.add_argument("--source", action="append", metavar="LABEL=PATH", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--confirm-quiet", action="store_true")
    args = p.parse_args()
    if not args.confirm_quiet:
        print("No execution: quiet-host confirmation required.")
        return
    bins = {"A":args.baseline.resolve(strict=True), "B":args.instrumented.resolve(strict=True)}
    require(sha(bins["A"]) != sha(bins["B"]), "baseline and probe must differ")
    sources = {}
    for spec in args.source:
        label,sep,raw = spec.partition("=")
        require(sep and label in PINS["source_sha256"] and label not in sources,
                "require unique pinned public source labels")
        model = Path(raw).resolve(strict=True)
        require(sha(model) == PINS["source_sha256"][label], "public model digest mismatch")
        sources[label]=model
    out = args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    digests = {k:sha(v) for k,v in bins.items()}
    results={"binary_sha256":digests, "matches_original_binary_digests":digests==PINS["binary_sha256"],
             "source_sha256":{k:sha(v) for k,v in sources.items()}, "cases":{}}
    for name,model in sources.items():
        runs=[]
        results["cases"][name]=runs
        for i,order in enumerate(("AB","BA","AB")):
            pair={}
            for k in order:
                require(sha(model)==PINS["source_sha256"][name] and sha(bins[k])==digests[k],
                        "input drift before CLI")
                dest=out/name/f"{i}-{k}"
                row=run(bins[k],model,dest,k=="B")
                require(sha(model)==PINS["source_sha256"][name] and sha(bins[k])==digests[k],
                        "input drift after CLI")
                require(row["hashes"] == PINS["cases"][name]["artifact_sha256"],
                        "artifact drift; retain local outputs")
                pair[k]=row
                if i:
                    for name_ in FILES:
                        (dest/name_).unlink()
            runs.append(pair)
            temp=out/"results.tmp"
            temp.write_text(json.dumps(results,indent=2)+"\n")
            temp.replace(out/"results.json")
    print("Exact artifacts verified; local timing attribution only.")

if __name__=="__main__":
    main()
