#!/usr/bin/env python3
"""Verify the exact public Villa pair's source revision metadata independently.
Requires olefile==0.47. Output contains aggregate booleans and hashes only;
never emits the underlying GUIDs, source paths, or saved author metadata.
"""
import argparse,hashlib,json,pathlib,re,uuid,zlib
import olefile

RVT_SHA='a7c15b99cf075087f0a3540d0603473b85c2f0a05a285765166d5489fea3e078'
IFC_SHA='09be4b008b095ff862408ac2f2b26c045e1fde181088a92b4352f710e2f70de5'

def verify(rvt,ifc):
    assert hashlib.sha256(rvt.read_bytes()).hexdigest()==RVT_SHA
    assert hashlib.sha256(ifc.read_bytes()).hexdigest()==IFC_SHA
    with olefile.OleFileIO(str(rvt)) as f:
        assert 0<f.get_size('BasicFileInfo')<4*1024*1024 and 0<f.get_size(['Global','History'])<4*1024*1024
        bfi=f.openstream('BasicFileInfo').read();raw=f.openstream(['Global','History']).read()
    fields={}
    for key in ('Format','Build','Unique Document GUID','Unique Document Increments',"Central model's version number corresponding to the last reload latest"):
        vals=set()
        for i in (0,1):
            s=bfi[i:].decode('utf-16-le',errors='replace');vals.update(re.findall(r'(?:^|[\r\n])'+re.escape(key)+r': ([ -~]+)',s,re.M))
        if len(vals)!=1:raise ValueError('ambiguous or unavailable native metadata '+key)
        fields[key]=vals.pop()
    assert raw[8:10]==b'\x1f\x8b';z=zlib.decompressobj(31);history=z.decompress(raw[8:],4*1024*1024);assert z.eof
    with ifc.open('rb') as stream:header=stream.read(8192).split(b'ENDSEC;',1)[0]
    matches=re.findall(rb'RevitIdentifiers \[ContentGUID: ([0-9a-fA-F-]+), VersionGUID: ([0-9a-fA-F-]+), NumberOfSaves: (\d+)\]',header)
    assert len(matches)==1;c,v,ns=matches[0];content=uuid.UUID(c.decode());version=uuid.UUID(v.decode());native=uuid.UUID(fields['Unique Document GUID']);count=int(ns)
    result={'reference_content_matches_native_history_offset22':history[22:38]==content.bytes_le,'reference_version_matches_native_basicfileinfo':version==native,'reference_saves_match_native_increments_and_central_version':count==int(fields['Unique Document Increments'])==int(fields["Central model's version number corresponding to the last reload latest"]),'reference_version_found_native_history':version.bytes_le in history,'native_version_found_native_history':native.bytes_le in history,'reference_save_count':count,'revit_release':int(fields['Format']),'native_basicfileinfo_sha256':hashlib.sha256(bfi).hexdigest(),'native_history_raw_sha256':hashlib.sha256(raw).hexdigest(),'native_history_gzip_member_sha256':hashlib.sha256(history).hexdigest()}
    assert result['reference_content_matches_native_history_offset22'] and result['reference_saves_match_native_increments_and_central_version'] and not result['reference_version_matches_native_basicfileinfo'] and not result['reference_version_found_native_history'] and result['native_version_found_native_history']
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('rvt','ifc'):p.add_argument(key,type=pathlib.Path)
    print(json.dumps(verify(**vars(p.parse_args())),indent=2))
