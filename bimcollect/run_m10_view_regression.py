#!/usr/bin/env python3
"""Replay M9 native catalog and selected-plan SHA pins with final M10 binaries.
No native RVT contents are published. All input files are pinned public pairs.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from collections import Counter
from pathlib import Path

MANIFEST_SHA="8c9ed3d14d4c7877a02531beb0c0d9aee03ad65042993171b5d83bf9a936d903"
API_PINS={
 "model.rvt":"9aa3021285710954e4f822085753c10ad7df598572f93571cd9f46f38886d60a",
 "api-truth.json":"5ba402493eb5c4ebb2461f4380afa1e686c24eb6242dc663582eed54762f9c1f",
 "provenance.json":"778881922006f1f8df3c5b82602b5ad4fd44b5b84417fe400b5b6ff8405b753b",
 "views.json":"56a6874de6bfc59bf075c031d731c06ce98dc533b1baadf3ef60cb18fadb4912",
 "App.cs":"277639dbbc35fd387bbb9545c075c83cccf15fc19643f4e7b8b63bebc7cd3fcf",
 "LICENSE":"695b2081d14e924747438aa1ca7afb59a0f32a5d0948aa52240e37e0fcf4baf1",
 "README.md":"26d31cd14eeed2c4e5fbaaef1d12e2cb4badc47434025218e8b6790c3842f179"}
def sha(p:Path)->str:
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def digest_bytes(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def source(base:Path, name:str)->Path:
    if name=="views-2020-api":return base/"views-2020/model.rvt"
    if name in {"office","housing","timber"}:
        stem={"office":"Office_Concrete","housing":"Housing_Concrete","timber":"Office_Timber"}[name]
        return base/"nordic"/f"ARK_NordicLCA_{stem}_As-Built.rvt"
    if name.startswith("RE1-"):return base/"re1"/f"{name}.rvt"
    if name.startswith(("rvt-holdout-","bimspeed-")):return base/"holdout"/f"{name}.rvt"
    if name=="02_BIMcollab_Example_STR":return base/"bimcollab"/f"{name}.rvt"
    if name.startswith("walls-2019-"):return base/"legacy2019"/f"{name}.rvt"
    if name=="rooms-lshape-2020":return base/"legacy2020"/f"{name}.rvt"
    if name[:2].isdigit() and name[2]=="_":return base/"r2025"/f"{name}.rvt"
    raise ValueError(name)
def wait_mem():
    p=Path("/proc/meminfo")
    if p.exists():
        deadline=time.monotonic()+600
        while True:
            n=int(next(x for x in p.read_text().splitlines() if x.startswith("MemAvailable:")).split()[1])
            if n>=3*1024*1024:return
            if time.monotonic()>=deadline:raise RuntimeError("memory gate timeout")
            time.sleep(5)
def run(binary,src,args=()):
    wait_mem()
    env={k:v for k,v in os.environ.items() if not k.startswith(("RVT_2085_","RVT_RESEARCH_"))}
    env.pop("RVT_AGREEING_STRIP_PLAN",None)
    env["SOURCE_DATE_EPOCH"]="946684800"
    return subprocess.run([str(binary),str(src),*map(str,args)],capture_output=True,env=env,timeout=300)
def write_new(p,b):
    with p.open("xb") as f:f.write(b)
def check_pin(src,name,m):
    assert src.is_file(),f"missing {name}"
    if name=="views-2020-api":assert sha(src)==API_PINS["model.rvt"],name
    else:
        pin=m["quantity_artifacts"][name]["fixture_pin"]
        assert src.stat().st_size==pin["rvt_bytes"] and sha(src)==pin["rvt_sha256"],name
def api_pins(base):
    for name,pin in API_PINS.items():
        assert sha(base/"views-2020"/name)==pin,name
def call_json(script,*args):
    wait_mem()
    p=subprocess.run([sys.executable,str(script),*map(str,args)],capture_output=True,timeout=300,check=True)
    return json.loads(p.stdout)
def expected_output(proc):
    return {"returncode":proc.returncode,"stdout_sha256":digest_bytes(proc.stdout),"stderr_bytes":len(proc.stderr)}
def same_expected(proc,record):
    expected={k:record[k] for k in ("returncode","stdout_sha256","stderr_bytes")}
    return expected_output(proc)==expected
def exact_or_explain(proc,expect,label,old,src,args):
    if same_expected(proc,expect):return
    baseline=run(old,src,args)
    raise AssertionError(f"{label} differs: candidate={expected_output(proc)}, pinned={expected_output(baseline)} actual M9 matches historical={same_expected(baseline,expect)}")
def catalogs(a,m):
    sys.path.insert(0,str(a.repo/"bimcollect"))
    from verify_m9_views import read,verify
    from sheet_relationships import inspect_catalog
    from jsonschema import Draft202012Validator
    schema=json.loads((a.repo/"docs/schemas/view-catalog-v1.schema.json").read_text())
    Draft202012Validator.check_schema(schema); validator=Draft202012Validator(schema)
    assert sha(a.baseline/"rvt-views")==m["catalog_candidate_binary_sha256"]
    assert len(m["catalog_by_fixture"])==26
    d=a.out/"catalogs";d.mkdir(parents=True,exist_ok=False)
    out={};errors={};counts=Counter();kinds=Counter();versioned_counts=Counter()
    for name,pin in m["catalog_by_fixture"].items():
        try:
            src=source(a.fixtures,name);check_pin(src,name,m)
            raw=run(a.candidate/"rvt-views",src);versioned=run(a.candidate/"rvt-views",src,["--versioned"])
            exact_or_explain(raw,pin,name+" raw",a.baseline/"rvt-views",src,[])
            exact_or_explain(versioned,pin["versioned"],name+" versioned",a.baseline/"rvt-views",src,["--versioned"])
            if raw.returncode!=0 or versioned.returncode!=0:raise AssertionError("historically successful fixture refused")
            rp=d/f"{name}.json";vp=d/f"{name}.versioned.json"
            write_new(rp,raw.stdout);write_new(vp,versioned.stdout)
            r,v=read(rp),read(vp);validator.validate(v);c=verify(r,r,v);relation=inspect_catalog(v)
            assert relation["valid"] and c==pin["census"],f"census or independent relation drift on {name}"
            counts.update(c["counts"]);kinds.update(c["view_kinds"])
            for k in ("projected_crop_rectangles","turned_crop_rectangles","legacy_centers_withheld","annotation_crop_margins_read","plan_generated_level_ids_read"):
                versioned_counts[k]+=c[k]
            row={"input_sha256":sha(src),"raw":expected_output(raw),"versioned":expected_output(versioned),"schema_valid":True,"relationship_valid":True,"census_exact":True}
            if name in ("office","views-2020-api"):
                side=d/f"{name}.sidecar.json"; p=run(a.candidate/"rvt-views",src,["--output",side])
                assert p.returncode==0 and not p.stdout and sha(side)==sha(vp)
                p=run(a.candidate/"rvt-views",src,["--output",side])
                assert p.returncode!=0 and sha(side)==sha(vp)
                row["file_stdout_exact_existing_refused"]=True
            if name=="views-2020-api":
                protected=d/"protected.rvt";shutil.copyfile(src,protected);before=sha(protected)
                for kind in ("self","hardlink","symlink"):
                    dst=protected if kind=="self" else d/f"{kind}.json"
                    if kind=="hardlink":dst.hardlink_to(protected)
                    if kind=="symlink":dst.symlink_to(protected)
                    p=run(a.candidate/"rvt-views",protected,["--output",dst])
                    assert p.returncode!=0 and sha(protected)==before
                    if kind!="self":dst.unlink()
                protected.unlink();row["input_aliases_refused"]=True
            out[name]=row;print("PASS catalog",name,flush=True)
        except Exception as exc:
            errors[name]=str(exc);print("FAIL catalog",name,repr(exc),flush=True)
    unsupported=a.repo/"corpus/tier1/architectural-2024/architectural-2024.rvt"
    raw=run(a.candidate/"rvt-views",unsupported);side=d/"unsupported.sidecar.json"
    file=run(a.candidate/"rvt-views",unsupported,["--output",side])
    unsupported_ok=raw.returncode!=0 and not raw.stdout and file.returncode!=0 and not side.exists()
    if not unsupported_ok:errors["unsupported_synthetic"]="unexpected success/output"
    api_pins(a.fixtures)
    api_result=call_json(a.repo/"bimcollect/audit_viewports_api.py",a.fixtures/"views-2020",d/"views-2020-api.versioned.json") if "views-2020-api" in out else None
    api_exact=api_result==m["independent_revit_api_reference"]
    if not api_exact:errors["api_oracle"]="independent direct API reference audit drift"
    report={"all_passed":not errors,"manifest_sha256":MANIFEST_SHA,"candidate_binary_sha256":sha(a.candidate/"rvt-views"),"baseline_binary_sha256":sha(a.baseline/"rvt-views"),"catalogs":len(out),"raw_and_versioned_exact_count":2*len(out),"schema_and_relationships_valid_count":len(out),"counts":dict(counts),"view_kinds":dict(kinds),"versioned_counts":dict(versioned_counts),"unsupported_source_refused":unsupported_ok,"independent_api_reference_exact":api_exact,"api_checks":sum(api_result["check_pass_counts"].values()) if api_result else 0,"results":out,"errors":errors}
    (a.out/"catalog-report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("results",)},indent=2))
    return not errors
def previews(a,m):
    sys.path.insert(0,str(a.repo/"bimcollect"))
    from verify_m9_selected_svg import parse_svg
    prior=json.loads((a.out/"catalog-report.json").read_text())
    assert prior["all_passed"] and prior["candidate_binary_sha256"]==sha(a.candidate/"rvt-views")
    expect=m["selected_plan_preview"]
    assert sha(a.baseline/"rvt-sheet")==expect["binary_sha256"]
    api_pins(a.fixtures)
    d=a.out/"previews";d.mkdir(parents=True,exist_ok=False)
    source_api=source(a.fixtures,"views-2020-api")
    src_housing=source(a.fixtures,"housing");check_pin(src_housing,"housing",m)
    results={};errors={}
    def exact_svg(label,src,args,sha_expected,out):
        p=run(a.candidate/"rvt-sheet",src,[*args,"-o",out])
        if p.returncode!=0 or not out.is_file() or sha(out)!=sha_expected:
            previous=d/(label+".baseline.svg")
            q=run(a.baseline/"rvt-sheet",src,[*args,"-o",previous])
            raise AssertionError(f"{label}: drift candidate code={p.returncode} sha={sha(out) if out.exists() else None}; baseline code={q.returncode} sha={sha(previous) if previous.exists() else None}; expected={sha_expected}")
        return {"sha256":sha(out),"stderr_sha256":digest_bytes(p.stderr),"stdout_sha256":digest_bytes(p.stdout)}
    try:
        out=d/"generic.svg";generic=exact_svg("generic",source_api,[],expect["candidate_generic_svg_sha256"],out)
    except Exception as exc:errors["generic"]=str(exc);generic={}
    for key,old in expect["previews"].items():
        view=old["view_id"];name=old.get("fixture","views-2020-api");src=src_housing if name=="housing" else source_api
        if name=="housing" and a.housing_gate is not None:
            print("WAIT housing preview slot",flush=True)
            deadline=time.monotonic()+600
            while not a.housing_gate.exists():
                if time.monotonic()>deadline:raise RuntimeError("housing preview slot timeout")
                time.sleep(2)
        catalog=json.loads((a.out/"catalogs"/f"{name}.versioned.json").read_text())
        out=d/f"view-{key}.svg"
        try:
            row=exact_svg(key,src,["--view-id",view,"--verbose"],old["artifact_sha256"],out)
            groups,frame,cut,bounds=parse_svg(out,catalog,view)
            assert len(groups)==old["native_element_ids_verified"] and sum(len(g["segments"]) for g in groups.values())==old["drawn_segments"]
            assert sum(bool(g["guid"]) for g in groups.values())==old["actual_guids_verified"]
            assert cut==old["cut_elevation_ft"] and list(bounds)==old["native_crop_ft"]
            row.update(native_ids=len(groups),ifc_guids=sum(bool(g["guid"]) for g in groups.values()),segments=sum(len(g["segments"]) for g in groups.values()),structure_valid=True)
            if view==2563:
                assert set(groups)=={str(i) for i in range(2476,2492)} and "2492" not in groups
            results[key]=row;print("PASS preview",key,flush=True)
        except Exception as exc:
            errors[key]=str(exc);print("FAIL preview",key,repr(exc),flush=True)
    refusals={}
    for key,old in expect["refusals"].items():
        out=d/f"refused-{key}.svg";p=run(a.candidate/"rvt-sheet",source_api,["--view-id",key,"-o",out])
        refusals[key]={"exit_code":p.returncode,"no_artifact":not out.exists()}
        if refusals[key]!=old:errors["refused-"+key]="unsupported preview refusal changed"
    protected=d/"protected.rvt";shutil.copyfile(source_api,protected);before=sha(protected)
    p=run(a.candidate/"rvt-sheet",protected,["--view-id",2563,"-o",protected])
    input_preserved=p.returncode!=0 and sha(protected)==before
    if not input_preserved:errors["input_collision"]="input not protected"
    protected.unlink()
    generator=call_json(a.repo/"bimcollect/audit_selected_plan_generator.py",a.fixtures/"views-2020",d/"view-2563.svg") if "2563" in results else None
    generator_exact=generator==expect["generator_reference"]
    if not generator_exact:errors["generator_reference"]="generator oracle drift"
    report={"all_passed":not errors,"candidate_binary_sha256":sha(a.candidate/"rvt-sheet"),"baseline_binary_sha256":sha(a.baseline/"rvt-sheet"),"manifest_sha256":MANIFEST_SHA,"generic_svg_exact":bool(generic),"generic":generic,"selected_previews_exact_count":len(results),"native_id_instances":sum(r["native_ids"] for r in results.values()),"ifc_guid_instances":sum(r["ifc_guids"] for r in results.values()),"segments":sum(r["segments"] for r in results.values()),"previews":results,"refusals":refusals,"input_preserved":input_preserved,"generator_reference_exact":generator_exact,"errors":errors,"evidence_boundary":"Exact M9 public SVG hashes preserve previously independently measured cut geometry. Structural parse and generator API rerun here. No new claim of Revit view visibility or printed drawing fidelity; no IFC tessellation oracle rerun in this exact-hash regression."}
    (a.out/"preview-report.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report,indent=2))
    return not errors
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("phase",choices=("catalogs","previews"))
    for flag in ("repo","fixtures","baseline","candidate","out"):p.add_argument("--"+flag,required=True,type=lambda v:Path(v).resolve())
    p.add_argument("--housing-gate",type=lambda v:Path(v).resolve())
    a=p.parse_args();m_path=a.repo/"bimcollect/benchmark-results/M9-VIEW-RESULTS.json"
    assert sha(m_path)==MANIFEST_SHA,"historical manifest changed"
    m=json.loads(m_path.read_text());a.out.mkdir(parents=True,exist_ok=True)
    return 0 if (catalogs if a.phase=="catalogs" else previews)(a,m) else 1
if __name__=="__main__":raise SystemExit(main())
