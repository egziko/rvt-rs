"""Reacquire the one previously pinned Nordic HVAC public RVT; never whole ZIP."""
import hashlib, json, re, struct, subprocess, zlib
from pathlib import Path
P=Path(__file__).resolve().parent
URL='https://cdn2.gopublic.dk/socialboligstyrelsennordic/Media/638596535832776143/HVAC.zip'
TOTAL=869825296
ETAG='"1dd634f3a04ef90"'
MEMBER='HVAC/MAGICAD-FOR-REVIT/HVAC_NordicLCA_Housing_Concrete_BuildingPermit.rvt'
SIZE=89026560; SHA='7b8fec73381b87f4d44d6265ec0ac568deefd641ad93df796ca0f4eac47e24ba'
COMPRESSED=85414098; CRC=0x26e12394; OFF=361918779
def fetch(begin,end,tag):
    assert 0<=begin<=end<TOTAL and end-begin+1<=COMPRESSED
    out=P/(tag+'.range'); hdr=P/(tag+'.headers')
    r=subprocess.run(['curl','--fail','--no-progress-meter','--show-error','--connect-timeout','20','--max-time','240','--max-filesize',str(end-begin+1),'--range',f'{begin}-{end}','--header','If-Match: '+ETAG,'--header','Accept-Encoding: identity','--dump-header',str(hdr),'--output',str(out),'--write-out','%{url_effective}',URL],check=True,capture_output=True)
    assert r.stdout.decode()==URL
    lines=hdr.read_text().strip().split('\n\n')[-1].splitlines()
    assert re.fullmatch(r'HTTP/(?:1\.1|2|3) 206(?: .*)?',lines[0])
    kv={}
    for k in lines[1:]:
        a,b=k.split(':',1); assert a.lower() not in kv; kv[a.lower()]=b.strip()
    assert kv['content-range']==f'bytes {begin}-{end}/{TOTAL}' and kv['etag']==ETAG
    assert int(kv['content-length'])==end-begin+1 and kv.get('content-encoding','identity')=='identity'
    assert out.stat().st_size==end-begin+1
    return out
h=fetch(OFF,OFF+511,'header').read_bytes()
row=struct.unpack_from('<4s5H3L2H',h)
assert row[0]==b'PK\x03\x04' and row[2]==0 and row[3]==8 and row[6:9]==(CRC,COMPRESSED,SIZE)
assert h[30:30+row[-2]].decode()==MEMBER and 30+row[-2]+row[-1]<=len(h)
start=OFF+30+row[-2]+row[-1]; end=start+COMPRESSED-1
print('member range validated',start,end,flush=True)
# Explicitly bound range requests to 16 MiB; cumulative budget never above one pinned member.
d=zlib.decompressobj(-15); digest=hashlib.sha256(); crc=0; count=0; out=P/Path(MEMBER).name
with out.with_suffix('.partial').open('xb') as dst:
    for i,b in enumerate(range(start,end+1,16<<20)):
        p=fetch(b,min(b+(16<<20)-1,end),f'member{i}')
        with p.open('rb') as f:
            while data:=f.read(1<<20):
                data=d.decompress(data,SIZE-count+1); count+=len(data); assert count<=SIZE and not d.unconsumed_tail
                digest.update(data); crc=zlib.crc32(data,crc); dst.write(data)
        p.unlink(); print('received range',i,count,flush=True)
    assert d.eof and not d.unused_data and not d.unconsumed_tail
    assert count==SIZE and crc==CRC and digest.hexdigest()==SHA
out.with_suffix('.partial').rename(out)
(P/'restore.json').write_text(json.dumps({'archive_url':URL,'total':TOTAL,'etag':ETAG,'member':MEMBER,'sha256':SHA,'size':SIZE,'compressed_bytes':COMPRESSED,'crc32':f'{CRC:08x}','license':'CC-BY-SA-4.0','range':[start,end],'full_archive_retrieved':False},indent=2)+'\n')
print('verified exact public member',SHA,flush=True)
