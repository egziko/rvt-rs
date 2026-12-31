#!/usr/bin/env python3
'''Public archive discovery only: central-directory and bounded compressed IFC headers.
No complete model downloads; no inferred SHA256 pins for members.''' 
import concurrent.futures, hashlib, json, re, struct, urllib.request, zlib
from pathlib import Path
URL='https://cdn2.gopublic.dk/socialboligstyrelsennordic/Media/638596535832776143/HVAC.zip'
TOTAL=869825296
ETAG='"1dd634f3a04ef90"'
def fetch(start, end):
    assert 0<=start<=end<TOTAL and end-start+1<=65536
    q=urllib.request.Request(URL,headers={'Range':f'bytes={start}-{end}','If-Match':ETAG,'User-Agent':'rvt-rs public corpus metadata'})
    with urllib.request.urlopen(q,timeout=20) as r:
        if r.status!=206 or r.headers.get('Content-Range')!=f'bytes {start}-{end}/{TOTAL}' or r.headers.get('ETag')!=ETAG:
            raise RuntimeError('archive changed or server did not honor byte range')
        data=r.read(end-start+2)
        if len(data)!=end-start+1: raise RuntimeError('range size mismatch')
        return data
base=TOTAL-65536;tail=fetch(base,TOTAL-1);eo=tail.rfind(b'PK\x05\x06')
count,sz,off=struct.unpack('<10xHII',tail[eo:eo+20]);assert off>=base and off+sz==base+eo
rows=[];p=off-base
for i in range(count):
    sig,method,crc,cs,us,nlen,elen,clen,lho=struct.unpack('<I6xH4xIIIHHH8xI',tail[p:p+46]);assert sig==0x02014b50
    name=tail[p+46:p+46+nlen].decode('utf-8');p+=46+nlen+elen+clen
    if name.lower().endswith(('.rvt','.ifc')):
        rows.append(dict(path=name,uncompressed_bytes=us,compressed_bytes=cs,crc32=f'{crc:08x}',zip_local_offset=lho,method=method))
assert len(rows)==16

def probe(row):
    if not row['path'].endswith('.ifc'): return row
    off=row['zip_local_offset']; data=fetch(off,off+32767)
    sig=struct.unpack_from('<I',data)[0];assert sig==0x04034b50
    method=struct.unpack_from('<H',data,8)[0];assert method==row['method']==8
    n,e=struct.unpack_from('<HH',data,26);assert data[30:30+n].decode()==row['path']
    dec=zlib.decompressobj(-15); prefix=dec.decompress(data[30+n+e:],65536).decode('utf-8','replace');head=prefix.split('ENDSEC;',1)[0]
    assert prefix.startswith('ISO-10303-21;') and 'ENDSEC;' in prefix
    row['ifc_header']=head+'ENDSEC;';row['prefix_only']=True
    return row
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex: rows=list(ex.map(probe,rows))
result={'archive_url':URL,'official_url':'https://www.nordicsustainableconstruction.com/Media/638596535832776143/HVAC.zip','archive_bytes':TOTAL,'etag':ETAG,'directory_tail_sha256':hashlib.sha256(tail).hexdigest(),'license':'CC-BY-SA-4.0','member_sha256':'not measured; full member fetch and hash required before admission','models':rows}
Path(__file__).with_name('NORDIC-HVAC-DISCOVERY.json').write_text(json.dumps(result,indent=2)+'\n')
for r in rows:
    if 'ifc_header' in r: print(r['path'],r['ifc_header'])
