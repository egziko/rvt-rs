#!/usr/bin/env python3
"""Reproduce selected-plan preview tests on pinned public 2020 API fixture."""
import argparse,json,hashlib,os,shutil,subprocess,sys
from pathlib import Path
from verify_m9_selected_svg import parse_svg,audit_ifc

def sha(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture-root',type=Path,required=True);p.add_argument('--binary',type=Path,required=True);p.add_argument('--nonzero',action='store_true');a=p.parse_args()
    base=a.fixture_root.resolve();binary=a.binary.resolve();source=base/'views-2020/model.rvt'; old=base/'preview-baseline';d=base/'preview-candidate';d.mkdir(exist_ok=True)
    catalog=json.loads((base/'candidate-views/views-2020-api.versioned.json').read_text());results={}
    def run(label,*args):
        out=d/(label+'.stdout');err=d/(label+'.stderr')
        with out.open('w') as stdout,err.open('w') as stderr:
            proc=subprocess.run([str(binary),*map(str,args)],stdout=stdout,stderr=stderr,env={**os.environ,'SOURCE_DATE_EPOCH':'946684800'})
        return proc.returncode
    generic=d/'generic.svg';generic.unlink(missing_ok=True)
    assert run('generic',source,'-o',generic)==0 and sha(generic)==sha(old/'generic.svg'),'default generic SVG changed'
    for view in (2563,2652,2672):
        out=d/f'view-{view}.svg';out.unlink(missing_ok=True)
        assert run(f'view-{view}',source,'--view-id',view,'-o',out,'--verbose')==0,f'positive view {view} refused'
        groups,frame,cut,bounds=parse_svg(out,catalog,view);r=audit_ifc(groups,frame,cut,old/'model.ifc',bounds)
        if view==2563:
            # API generator's 16 exterior walls all cross Z=4 ft and lie
            # within A1; interior wall 2492 ends exactly at the cut plane.
            assert set(groups)=={str(i) for i in range(2476,2492)},'A1 exterior wall coverage or boundary-withhold changed'
            assert sum(len(g['segments']) for g in groups.values())==64,'A1 rectangle section count changed'
        r.update(view_id=view,artifact_sha256=sha(out),cut_elevation_ft=cut,native_crop_ft=bounds,drawn_segments=sum(len(g['segments']) for g in groups.values()),all_crop_and_metadata_verified=True)
        results[str(view)]=r
    if a.nonzero:
        # The independently emitted IFC storey provides a nonzero native
        # Level witness: housing Level_02 =54.93 m, raw native cut 56.13 m.
        import ifcopenshell
        name='housing';view=695
        src=base/'nordic/ARK_NordicLCA_Housing_Concrete_As-Built.rvt'
        c=json.loads((base/'candidate-views/housing.versioned.json').read_text())
        out=d/'housing-view-695.svg';out.unlink(missing_ok=True)
        assert run('housing-view-695',src,'--view-id',view,'-o',out,'--verbose')==0,'nonzero Level_02 preview refused'
        groups,frame,cut,bounds=parse_svg(out,c,view);ifc=base/'prior-off/housing/model.ifc'
        ifc_model=ifcopenshell.open(str(ifc));level=next(x for x in ifc_model.by_type('IfcBuildingStorey') if x.Name=='Level_02')
        assert abs(cut*.3048-56.13)<1e-5 and abs(level.Elevation-54.93)<1e-5
        r=audit_ifc(groups,frame,cut,ifc,bounds);r.update(view_id=view,fixture=name,artifact_sha256=sha(out),cut_elevation_ft=cut,native_crop_ft=bounds,drawn_segments=sum(len(g['segments']) for g in groups.values()),all_crop_and_metadata_verified=True,independent_ifc_storey_elevation_m=level.Elevation)
        results['housing-695']=r
    refusals={}
    for view in (2622,2594,2705,999999999):
        out=d/f'refused-{view}.svg';out.unlink(missing_ok=True)
        code=run(f'refused-{view}',source,'--view-id',view,'-o',out)
        assert code!=0 and not out.exists(),f'unsupported view {view} wrote an SVG'
        refusals[str(view)]={'exit_code':code,'no_artifact':True}
    protected=d/'protected-model.rvt';shutil.copyfile(source,protected);before=sha(protected)
    assert run('protected-input',protected,'--view-id',2563,'-o',protected)!=0 and sha(protected)==before,'selected preview overwrote input'
    protected.unlink()
    report={'binary_sha256':sha(binary),'baseline_generic_svg_sha256':sha(old/'generic.svg'),'candidate_generic_svg_sha256':sha(generic),'default_generic_svg_exact':True,'previews':results,'refusals':refusals,'input_preserved':True}
    # Separate independent Revit API and original generator reference oracles.
    scripts=Path(__file__).resolve().parent
    for label,script,artifact in (
        ('api_reference','audit_viewports_api.py',base/'candidate-views/views-2020-api.versioned.json'),
        ('generator_reference','audit_selected_plan_generator.py',d/'view-2563.svg'),
    ):
        checked=subprocess.run([sys.executable,str(scripts/script),str(base/'views-2020'),str(artifact)],capture_output=True,text=True)
        value=json.loads(checked.stdout)
        (d/f'{label}.json').write_text(json.dumps(value,indent=2)+'\n')
        assert checked.returncode==0 and value['all_passed'],f'{label} oracle failed: {value}'
        report[label]=value
    report['all_passed']=all(not r['geometry_errors'] for r in results.values())
    (d/'preview-results.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));return not report['all_passed']
if __name__=='__main__':raise SystemExit(main())
