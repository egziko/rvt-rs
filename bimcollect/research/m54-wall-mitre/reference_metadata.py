#!/usr/bin/env python3
"""Aggregate native revision verifier for the licensed Revit2025 architecture archive.
Requires olefile==0.47; no raw owner IDs, GUIDs, paths or author metadata are emitted.
"""
import argparse,hashlib,json,pathlib,re,uuid,zlib,zipfile,io
import olefile
ARCHIVE_SHA256='8673d803fb0b9b6aa20d08448eeed16eb34222566bfaf7a2dc761c064dc30d6a'
PREFIXES={'01','02','03','04','05','06','08','09','10','11','18'}
def digest(data):return hashlib.sha256(data).hexdigest()
def pair(rvt,ifc):
    with olefile.OleFileIO(io.BytesIO(rvt)) as f:
        assert 0 < f.get_size('BasicFileInfo') < 4*1024*1024
        assert 0 < f.get_size(['Global','History']) < 4*1024*1024
        bfi=f.openstream('BasicFileInfo').read()
        raw=f.openstream(['Global','History']).read()
    fields={}
    for key in ('Format','Unique Document GUID','Unique Document Increments',"Central model's version number corresponding to the last reload latest"):
        values=set()
        for i in (0,1):
            values.update(re.findall(r'(?:^|[\r\n])'+re.escape(key)+r': ([ -~]+)',bfi[i:].decode('utf-16-le',errors='replace')))
        assert len(values)==1,key
        fields[key]=values.pop()
    assert fields['Format']=='2025'
    assert raw[8:10]==b'\x1f\x8b'
    z=zlib.decompressobj(31);h=z.decompress(raw[8:],4*1024*1024)
    assert z.eof
    header=ifc[:8192].split(b'ENDSEC;',1)[0]
    assert b"FILE_SCHEMA(('IFC4'))" in header and b'ReferenceView_V1.2' in header and b'Autodesk Revit 25.0.2.419' in header
    matches=re.findall(rb'RevitIdentifiers \[VersionGUID: ([0-9a-fA-F-]+), NumberOfSaves: (\d+)\]',header)
    assert len(matches)==1
    v,s=matches[0];version=uuid.UUID(v.decode());native=uuid.UUID(fields['Unique Document GUID']);count=int(s)
    verified=version==native and count==int(fields['Unique Document Increments'])==int(fields["Central model's version number corresponding to the last reload latest"]) and version.bytes_le in h
    return {'rvt_bytes':len(rvt),'rvt_sha256':digest(rvt),'ifc_bytes':len(ifc),'ifc_sha256':digest(ifc),'native_release':2025,'reference_version_equals_unique_document_guid':version==native,'reference_saves_match_both_native_counters':count==int(fields['Unique Document Increments'])==int(fields["Central model's version number corresponding to the last reload latest"]),'reference_version_in_validated_history_member':version.bytes_le in h,'native_version_in_validated_history_member':native.bytes_le in h,'reference_contains_IfcElementQuantity':ifc.count(b'=IFCELEMENTQUANTITY(')>0,'matching_saved_revision':verified}

def census(archive):
    assert archive.stat().st_size==25563111 and digest(archive.read_bytes())==ARCHIVE_SHA256
    with zipfile.ZipFile(archive) as z:
        names=set(z.namelist());out={}
        for name in sorted(names):
            if name[:2] not in PREFIXES or not name.endswith('.rvt') or pathlib.Path(name).name!=name:continue
            i=name[:-4]+'.ifc'
            if i not in names:continue
            out[name[:-4]]=pair(z.read(name),z.read(i))
    assert len(out)==15
    return {'archive_sha256':ARCHIVE_SHA256,'pair_count':len(out),'exact_saved_revision_count':sum(x['matching_saved_revision'] for x in out.values()),'pairs':out}
def supplementary_census(archive,supplementary):
    expected='ff9b3946eddcaff52ba42e28d77ea556aa5df905a13402d7f25692758bf59559'
    assert supplementary.stat().st_size==1082655 and digest(supplementary.read_bytes())==expected
    assert archive.stat().st_size==25563111 and digest(archive.read_bytes())==ARCHIVE_SHA256
    with zipfile.ZipFile(archive) as a,zipfile.ZipFile(supplementary) as b:
        names=set(a.namelist());out={}
        for name in sorted(b.namelist()):
            if not name.endswith('_rvt.ifc') or pathlib.Path(name).name!=name:continue
            rv=name[:-8]+'.rvt'
            if rv not in names:continue
            out[rv[:-4]]=pair(a.read(rv),b.read(name))
    assert len(out)==19
    return {'archive_sha256':expected,'pair_count':len(out),'exact_saved_revision_count':sum(x['matching_saved_revision'] for x in out.values()),'pairs':out}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=pathlib.Path)
    p.add_argument('--supplementary',type=pathlib.Path)
    args=p.parse_args();report=census(args.archive)
    if args.supplementary:report['supplementary']=supplementary_census(args.archive,args.supplementary)
    print(json.dumps(report,indent=2))
