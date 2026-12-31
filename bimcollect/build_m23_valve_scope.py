#!/usr/bin/env python3
"""Select exact public baseline root IDs from pinned *native converter* sidecars.
No vendor IFC tags used. The 16 controls are deterministic evenly spaced
actual non-box saved-graphics valves with unique native source record metadata.
"""
import argparse,hashlib,json
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("baseline",type=Path);ap.add_argument("output",type=Path);a=ap.parse_args()
    d=a.baseline/"diagnostics.json";c=a.baseline/"colors.json"
    if sha(d)!="a7615df6fdeed41915682859398192c8fde136d1c29c33cea2b2b40feb392a41" or sha(c)!="a5eb1d206b5e642996aba3595c6c18909e6358b9453794f83f4fcc30307cc5e9":raise ValueError("not exact public M21 HVAC baseline sidecars")
    d=json.load(d.open());c=json.load(c.open());p=d["decoded"]["element_provenance"]["elements"]
    boxes={e["element_id"]:e["detail"] for e in d["export_decisions"]["entries"] if e["class"]=="IFCVALVE" and e["reason"]=="saved_mesh_not_used"}
    controls=sorted(int(e["element_id"]) for e in c["elements"] if e["ifc_class"]=="IFCVALVE" and int(e["element_id"]) not in boxes and p[e["element_id"]].get("native",{}).get("copy")=="only" and any(v["reader"]=="saved_graphics" for v in p[e["element_id"]].get("value_sources",[])))
    if len(boxes)!=86 or len(controls)!=284:raise ValueError("baseline scope mismatch")
    negatives=controls[::max(1,len(controls)//16)][:16]
    root={str(k):{"class":"valve_box","reason":v,"native_provenance":p[str(k)]["native"],"element_class":p[str(k)]["class_name"],"category":p[str(k)]["builtin_category"]} for k,v in boxes.items()}
    root.update({str(k):{"class":"valve_saved","native_provenance":p[str(k)]["native"],"element_class":p[str(k)]["class_name"],"category":p[str(k)]["builtin_category"]} for k in negatives})
    if not all(x["native_provenance"]["copy"]=="only" and x["native_provenance"]["copies"]==1 and x["element_class"]=="FamilyInstance" and x["category"]==-2008055 for x in root.values()):raise ValueError("not unique native valve scope")
    a.output.write_text(json.dumps(root,indent=2))
if __name__=="__main__":main()
