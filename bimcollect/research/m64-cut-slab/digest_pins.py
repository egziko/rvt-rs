"""Generate canonical graph hashes from the existing selected public probe.
Input JSONL is the exact serde_json output (hash original bytes, never parse
and reserialize floats). No raw records are emitted.
"""
import hashlib,json,argparse
from pathlib import Path
PINS={1240492,1240491,1240518,1240523,441449}
def main():
 p=argparse.ArgumentParser();p.add_argument('graphs',type=Path);a=p.parse_args();out={}
 for name in ('floors.local.jsonl','linked.local.jsonl'):
  for line in (a.graphs/name).read_bytes().splitlines():
   j=json.loads(line)
   if j['id'] not in PINS:continue
   key=(j['id'],j['channel']);assert j['status']=='complete_bounded_graph' and key not in out and j['objects']
   out[key]=hashlib.sha256(line).hexdigest()
 assert len(out)==10 and set(out)=={(i,c) for i in PINS for c in (102,103)}
 print(json.dumps([{'owner':i,'channel':c,'canonical_graph_sha256':h} for (i,c),h in sorted(out.items())],indent=2))
if __name__=='__main__':main()
