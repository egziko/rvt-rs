#!/usr/bin/env python3
'''Fetch exactly one public HVAC RVT+IFC pair from ZIP byte ranges; never whole archive.
Verify exact URL response Content-Range and ETag, ZIP flags/header/name, ZIP CRC32,
uncompressed size, and compute member SHA256. No actual model conversion.'''
import collections, concurrent.futures, hashlib, json, re, struct, urllib.request, zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DISC=json.loads((ROOT/'NORDIC-HVAC-DISCOVERY.json').read_text());URL=DISC['archive_url'];TOTAL=DISC['archive_bytes'];ETAG=DISC['etag']
FILES=[r for r in DISC['models'] if 'HVAC_NordicLCA_Housing_Concrete_BuildingPermit.' in r['path']];assert len(FILES)==2

def req(start,end):
    assert 0<=start<=end<TOTAL and end-start+1<=max(r['compressed_bytes'] for r in FILES)+512
    return urllib.request.Request(URL,headers={'Range':f'bytes={start}-{end}','If-Match':ETAG,'User-Agent':'rvt-rs public corpus exact member'})
def checked_response(start,end):
    r=urllib.request.urlopen(req(start,end),timeout=60)
    if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {start}-{end}/{TOTAL}' or r.headers.get('ETag')!=ETAG:
        r.close();raise RuntimeError('archive changed or server did not honor exact byte range')
    return r

def fetch(row):
    offset=row['zip_local_offset'];p=ROOT/Path(row['path']).name;tmp=p.with_suffix(p.suffix+'.partial')
    assert not p.exists() and not tmp.exists()
    with checked_response(offset,offset+511) as r: h=r.read(513);assert len(h)==512
    sig,ver,flags,method,tm,dt,crc0,cs0,us0,n,e=struct.unpack_from('<IHHHHHIIIHH',h);assert sig==0x04034b50 and not(flags&1) and method==row['method']==8
    assert 30+n+e<=len(h) and h[30:30+n].decode()==row['path']
    begin=offset+30+n+e;expected_size=row['uncompressed_bytes'];expected_crc=int(row['crc32'],16);remaining=row['compressed_bytes']
    sh=hashlib.sha256();crc=0;size=0;dec=zlib.decompressobj(-15)
    try:
        with checked_response(begin,begin+remaining-1) as r, tmp.open('xb') as f:
            while remaining:
                data=r.read(min(1<<20,remaining));assert data;remaining-=len(data)
                out=dec.decompress(data)
                size+=len(out);assert size<=expected_size
                sh.update(out);crc=zlib.crc32(out,crc);f.write(out)
            assert not r.read(1) and dec.eof and not dec.unused_data and not dec.unconsumed_tail
            out=dec.flush();size+=len(out);sh.update(out);crc=zlib.crc32(out,crc);f.write(out)
        assert size==expected_size and crc==expected_crc
        tmp.rename(p)
    except Exception:
        tmp.unlink(missing_ok=True);raise
    return {'path':row['path'],'bytes':size,'sha256':sh.hexdigest(),'zip_crc32':row['crc32']}
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex: pins=list(ex.map(fetch,FILES))
result={'archive_url':URL,'archive_bytes':TOTAL,'etag':ETAG,'official_url':DISC['official_url'],'license':DISC['license'],'source_native_application':'MagiCAD for Revit 2024 (official specification)','reference_exporter':'BSProLib 2023.7.0.17 (IFC header, MagiCAD exporter; NOT native Autodesk Revit Qto truth)','same_save_status':'official corresponding design version; exact native revision not demonstrated','members':pins,'note':'Only selected members fetched and verified, not full archive; ETag and archive byte counts are observations, SHA256 pins member content; archive hash unmeasured.'}
# Read only a bounded 2 MiB RVT prefix for saved-release metadata and stream
# the IFC declaration names; this is not source element extraction or an IFC
# parse. No model IDs, paths or authored geometry are put in the report.
rvt=ROOT/'HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt'
with rvt.open('rb') as f: prefix=f.read(2<<20)
metadata=None
for alignment in (0,1):
    txt=prefix[alignment:].decode('utf-16le','replace');pos=txt.find('Format: 20')
    if pos<0:continue
    snip=txt[pos:pos+650];r=re.search(r'Format: ([0-9]{4})',snip);b=re.search(r'Build: ([^\r\n]+)',snip);i=re.search(r'Unique Document Increments: ([0-9]+)',snip)
    if r and b and i: metadata={'format':int(r[1]),'build':b[1],'unique_document_increments':int(i[1])};break
c=collections.Counter();pattern=re.compile(rb'^\s*#\d+\s*=\s*(IFC[A-Z0-9]+)\s*\(',re.I)
with (ROOT/'HVAC_NordicLCA_Housing_Concrete_BuildingPermit.ifc').open('rb') as f:
    for line in f:
        m=pattern.match(line)
        if m:c[m[1].decode().upper()]+=1
result['bounded_rvt_basic_file_info']=metadata
result['ifc_streaming_step_declaration_counts']={k:c[k] for k in ('IFCPIPESEGMENT','IFCDUCTSEGMENT','IFCPIPEFITTING','IFCDUCTFITTING','IFCSANITARYTERMINAL','IFCAIRTERMINAL','IFCWASTETERMINAL','IFCVALVE','IFCFLOWMETER','IFCELEMENTQUANTITY','IFCDISTRIBUTIONPORT','IFCRELCONNECTSPORTS')}
result['limits']='Streaming declaration census only, not semantic validation. No native Autodesk Qto/connectivity reference. No conversion performed.'
(ROOT/'NORDIC-HVAC-HOUSING-CONCRETE-PINS.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
