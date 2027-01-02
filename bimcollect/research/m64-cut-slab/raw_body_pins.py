"""Independent raw native body pin extraction for the exact public RVT.
No generic Revit parser: marker tags and source schema are fixed by the
measured public fixture, with strict continuation, member, dual-length,
count and partition-terminal checks. Only validated unkeyed current
record bodies are hashed; raw bytes and offsets are never emitted.
"""
import argparse,json,struct,zlib,hashlib,collections
from pathlib import Path
import olefile
SOURCE='401eb1c3445f1bbbded0fc305a5751058f688df8d6407507808ff47461fcbfae'
SCHEMA='6459a9a93ebde32c26e4190de2756bf7a4592e63a0d142feca43c392ecdf8ac2'
OWNERS={1240492,1240491,1240518,1240523,441449}
CONTENT=931;CONTENT_KEY=930;SEGMENT=3880;CHECKBACK=3873;SIGNATURE=3903

def sha(b):return hashlib.sha256(b).hexdigest()
def strip(b):return b''.join(b[i:i+64896] for i in range(0,len(b),65249))
def member(b):
 assert b[:3]==b'\x1f\x8b\x08';d=zlib.decompressobj(31);out=d.decompress(b,268435457);assert d.eof and len(out)<=268435456 and not d.unconsumed_tail and not d.unused_data;return out

def raw(path):
 assert olefile.__version__=="0.47" and sha(path.read_bytes())==SOURCE
 with olefile.OleFileIO(str(path)) as o:
  sb=strip(o.openstream('Formats/Latest').read());d=zlib.decompressobj(31);schema=d.decompress(sb,2000000);assert d.eof and sha(schema)==SCHEMA
  part=[n for n in o.listdir() if n[0]=='Partitions'];assert part==[['Partitions','0']]
  b=strip(o.openstream(part[0]).read());assert b[:8]==b'\x09'+b'\x00'*7
 p=8;active=None;content=None;last=None;result={};counts=collections.Counter();raw_bytes=0
 def get(fmt):
  nonlocal p
  vals=struct.unpack_from('<'+fmt,b,p);p+=struct.calcsize('<'+fmt);return vals
 def take(n):
  nonlocal p
  assert 0<=n<=len(b)-p;v=b[p:p+n];p+=n;return v
 while True:
  (tag,)=get('H')
  if tag==CONTENT:
   assert active is None and last is None;token,=get('I')
   if token==0:
    content=None;cnt,=get('I')
    if cnt==0xffffffff:
     assert len(b)-p<=65249;break
   else:
    assert token==0xffffffff
    keytag,count=get('HI');assert keytag==CONTENT_KEY;content=take(16)
   counts['content_sections']+=1
  elif tag==SEGMENT:
   flags,cnt,size,rawlen=get('IIII')
   if size==0:assert flags==cnt==rawlen==0 and active is None;continue
   assert flags>>2==1 and last is None and size>=18 and bool(flags&1)==(active is not None)
   ch,=get('Q');assert ch in (101,102,103);z=member(take(size-8));counts['segments']+=1;last=size
   if active is None:active=[ch,content,0,0,bytearray()]
   assert active[:2]==[ch,content];active[2]+=cnt;active[3]+=rawlen;active[4].extend(z);assert len(active[4])<=268435456
   if not(flags&2):
    ch,key,num,declared,data=active;at=0;records=body_sum=0;header=12 if ch==101 else 16
    while at<len(data):
     assert len(data)-at>=header+4;i,=struct.unpack_from('<Q',data,at);length,=struct.unpack_from('<I',data,at+header-4);start=at+header;end=start+length;assert end+4<=len(data) and struct.unpack_from('<I',data,end)[0]==length
     if key is None and i in OWNERS and ch in (102,103):
      assert (i,ch) not in result;result[i,ch]=(length,sha(data[start:end]))
     at=end+4;records+=1;body_sum+=length
    assert (records,body_sum)==(num,declared);active=None;counts['groups']+=1
  elif tag==CHECKBACK:
   n,=get('I');assert last==n;last=None
  elif tag==SIGNATURE:
   assert active is None and last is None;n,=get('I');assert n<=1000000;take(n);n,=get('I');assert n<=1000000;take(n*2).decode('utf-16le','strict');counts['signature_markers']+=1
  else:
   raise AssertionError(('unknown marker',tag,p-2))
 assert counts==dict(content_sections=634,segments=2815,groups=2763,signature_markers=634)
 assert len(result)==10 and set(result)=={(i,c) for i in OWNERS for c in (102,103)} and sha(path.read_bytes())==SOURCE
 return {'source_sha256':SOURCE,'schema_sha256':SCHEMA,'physical_census':dict(counts),'records':[{'owner':i,'channel':c,'body_bytes':n,'body_sha256':h} for (i,c),(n,h) in sorted(result.items())]}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('source',type=Path);print(json.dumps(raw(p.parse_args().source),indent=2))
