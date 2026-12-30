#!/usr/bin/env python3
"""Compare actual saved TextNote source strings/anchors to #1117 generator."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

from audit_m12_sheet_layout import PIN, digest, require


def generator_expected(source, api):
    # Reconstruct exact expected inputs independently from the pinned generator,
    # not from the native probe. Literal paragraph strings are C# simple JSON-
    # compatible quoted strings on this fixture (hash-matched above).
    points = {}
    # The source calls ConfigureAnnotationCrop for E1/E2/E3 in that order.
    e_views=[r["view_id"] for r in api["viewports"] if r["case_id"]=="E"]
    annotated = re.findall(r'ConfigureAnnotationCrop\(doc, e([123]), "[A-Z]+", new AnnotationOffsets \{[^}]+\}, new XYZ\(([^)]*)\), ("[^"]+")\);',source)
    require(len(annotated)==3 and len(e_views)==3,"generator annotated-view contract mismatch")
    for n,p,s in annotated:
        points[(e_views[int(n)-1],json.loads(s))] = [float(x) for x in p.split(",")]
    sheet = api["sheet"]["id"]
    # Isolate only the generator's sheet label creation block.
    start=source.index('InTx(doc, "1117: sheet labels only (no title block elements)"')
    stop=source.index('Log("SHEET_LABELS_OK")',start)
    code=source[start:stop]
    static=re.findall(r'TextNote\.Create\(doc, sheet\.Id, new XYZ\(([^)]*)\),\s*("[^"]+"),\s*opts\);',code)
    require(len(static)==2,"generator static sheet label count mismatch")
    for p,s in static:
        points[(sheet,json.loads(s))] = [float(x) for x in p.split(",")]
    dyn=re.search(r'TextNote\.Create\(doc, sheet\.Id, new XYZ\(([^)]*)\),\s*("[^"]+") \+ _fullApp\.VersionNumber \+ ("[^"]+") \+ w \+\s*("[^"]+"),\s*opts\);',code)
    require(dyn is not None,"generator dynamic sheet label absent")
    p,begin,middle,end=dyn.groups()
    width = f"{api['document']['geometry_summary']['masonry_wall_type_width_ft']:.3f}".rstrip("0").rstrip(".")
    dynamic = json.loads(begin)+api["revit"]["version_number"]+json.loads(middle)+width+json.loads(end)
    points[(sheet,dynamic)] = [float(x) for x in p.split(",")]
    rows=re.search(r'string\[\] rows =\s*\{(.*?)\};',code,re.S)
    tops=re.search(r'double\[\] rowTop = \{([^}]+)\}',code)
    require(rows is not None and tops is not None,"generator row labels absent")
    labels=[json.loads(q) for q in re.findall(r'"[^"]+"',rows.group(1))]
    y=[float(x) for x in tops.group(1).split(",")]
    require(len(labels)==len(y)==5 and "new XYZ(0.55, rowTop[i], 0)" in code,"generator row coordinates absent")
    for text,top in zip(labels,y):
        points[(sheet,text)]=[0.55,top,0.]
    require(len(points)==11,"expected eleven independently specified TextNotes")
    return points


def audit(fixture, report_path):
    for name,pin in PIN.items():
        require(digest(fixture/name)==pin,f"wrong independent fixture: {name}")
    api=json.loads((fixture/"api-truth.json").read_text())
    expected=generator_expected((fixture/"App.cs").read_text(),api)
    report=json.loads(report_path.read_text())
    require(report["source_sha256"]==PIN["model.rvt"] and report["requested_textnotes"]==11
            and len(report["rows"])==11,"wrong native source or selected note count")
    seen=set(); ids=set(); unique=set(); worst=0.
    for row in report["rows"]:
        key=(row["owner_view_id"],row["single_simple_fragment_text"])
        require(key in expected and key not in seen and row["id"] not in ids and row["unique_id"] not in unique,
                "missing, duplicate or mismatched native owner/string/identity")
        seen.add(key);ids.add(row["id"]);unique.add(row["unique_id"])
        require(row["status"]=="observed_native_fragments" and
                len(row["native_fragments"])==1 and
                row["native_fragments"][0]["m_text"]==key[1] and
                row["simple_ascii_rtf_text_projection"]==key[1] and
                row["rtf_projection_agrees_simple_fragment"] is True and
                row["not_rendered_printed_annotation"] is True,
                "native string/RTF or uncertainty mismatch")
        origin=row["native_origin_as_stored"]
        require(len(origin)==3 and all(math.isfinite(v) for v in origin),"invalid native anchor")
        error=max(abs(a-b) for a,b in zip(origin,expected[key]))
        require(error<=1e-12,"native anchor differs from generator")
        worst=max(worst,error)
    require(seen==set(expected),"generator note omitted")
    return {
        "valid":True,"schema_version":1,"source_sha256":PIN["model.rvt"],
        "exact_native_owner_and_fragment_matches":len(seen),
        "exact_simple_rtf_projection_matches":len(seen),
        "native_anchor_matches":len(seen),"max_stored_anchor_error_ft":worst,
        "sheet_notes":8,"placed_view_notes":3,
        "limitations":"Matches independent generator's literal text and original source anchors. Not glyph/style or plotted annotation verification.",
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture",type=Path);p.add_argument("text_report",type=Path)
    a=p.parse_args()
    try:
        print(json.dumps(audit(a.fixture,a.text_report),indent=2,allow_nan=False))
        return 0
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(f"error: {exc}",file=sys.stderr);return 1


if __name__=="__main__":
    raise SystemExit(main())
