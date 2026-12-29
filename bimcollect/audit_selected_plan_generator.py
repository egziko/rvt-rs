#!/usr/bin/env python3
"""Cross-check the original #2502 synthetic A1 plan geometry against its generator.

Checks each drawn wall's independent source centerline/corridor and extents,
not just its presence in another RVT-RS output. This does not evaluate Revit's
view-range rules: the generator does not record API view range, and the cut
at 4 ft is an explicit preview input/output. Revit joins can trim ends; permit
a conservative one wall width per end. Report uncovered physically-intersecting
walls instead of silently claiming complete view membership.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from audit_viewports_api import pin_fixture, eid, near, finite_vector

APP_PIN = (51656, "277639dbbc35fd387bbb9545c075c83cccf15fc19643f4e7b8b63bebc7cd3fcf")
NS = "{http://www.w3.org/2000/svg}"
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
SEGMENT = re.compile(rf"M({NUMBER})\s+({NUMBER})L({NUMBER})\s+({NUMBER})\s*")


def generator_walls(source):
    # Parse the literal method invocations in pinned original generator;
    # these are source coordinates, never decoded IFC/RVT extents.
    pattern = re.compile(r'AddWallLoop\(doc, customWall, l1, "([^"]+)",\s*([\d.,\s-]+)\);')
    walls = {}
    for label, params in pattern.findall(source):
        x0, y0, x1, y1, height = map(float, params.split(","))
        points = [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
        for i,(a,b) in enumerate(zip(points, points[1:]+points[:1])):
            walls[f"{label} side {i+1}"]=(a,b,height)
    interior = re.search(r'Wall\.Create\(doc, Line\.CreateBound\(new XYZ\(([^)]+)\), new XYZ\(([^)]+)\)\),\s*customWall\.Id, l1\.Id, ([\d.]+), 0\.0, false, false\)', source)
    if interior is None:
        raise ValueError("Pinned source interior wall unexpectedly absent")
    a,b,height=interior.groups()
    a,b=tuple(map(float,a.split(","))),tuple(map(float,b.split(",")))
    if a[2]!=0 or b[2]!=0:
        raise ValueError("Expected first-level generator")
    walls["Interior wall"]=(a[:2],b[:2],float(height))
    if len(walls)!=17:
        raise ValueError(f"Unexpected generator wall count: {len(walls)}")
    return walls


def segment_points(d):
    p=0
    points=[]
    segments=0
    while p<len(d):
        m=SEGMENT.match(d,p)
        if not m:
            raise ValueError("Path must consist only of absolute M/L line segments")
        x0,sy0,x1,sy1=map(float,m.groups())
        a,b=finite_vector([x0,-sy0],2),finite_vector([x1,-sy1],2)
        if math.dist(a,b)<=1e-9:
            raise ValueError("Degenerate SVG segment")
        points.extend([a,b]);segments+=1;p=m.end()
    if not segments:
        raise ValueError("Empty SVG linework")
    return points,segments


def matches_wall(points, wall, width):
    a,b,_=wall
    vec=[b[i]-a[i] for i in range(2)]
    length=math.hypot(*vec)
    tangent=[v/length for v in vec]
    normal=[-tangent[1], tangent[0]]
    along=[sum((p[i]-a[i])*tangent[i] for i in range(2)) for p in points]
    across=[sum((p[i]-a[i])*normal[i] for i in range(2)) for p in points]
    # Revit joins and location-line conventions can trim or extend the plan
    # corners by at most a wall width at these simple right-angle corners.
    tol=width+1e-6
    span=max(along)-min(along)
    thickness=max(across)-min(across)
    if (min(along)>=-tol and max(along)<=length+tol
            and min(along)<=tol and max(along)>=length-tol
            and max(map(abs,across))<=tol and abs(thickness-width)<=1e-4):
        return {"longitudinal_span_ft":span,
                "source_centerline_length_ft":length,
                "cross_section_width_ft":thickness,
                "source_type_width_ft":width,
                "longitudinal_min_offset_ft":min(along),
                "longitudinal_max_offset_ft":max(along)-length}
    return None


def audit(svg_path, truth, source):
    walls=generator_walls(source)
    width=float(truth["document"]["geometry_summary"]["masonry_wall_type_width_ft"])
    if not math.isclose(width,2/3,rel_tol=1e-12):
        raise ValueError("Unexpected wall type width")
    root=ET.parse(svg_path).getroot()
    if root.tag!=NS+"svg":
        raise ValueError("Not SVG")
    a=root.attrib
    if a.get("data-view-id")!="2563" or a.get("data-preview-kind")!="native-plan-cut-geometry-preview":
        raise ValueError("Only known A1 view2563 native-plan preview admitted")
    if a.get("data-model-unit")!="ft" or a.get("data-visibility")!="not_evaluated" or a.get("data-annotations")!="not_rendered" or a.get("data-sheet-layout")!="not_rendered":
        raise ValueError("Unsupported geometry preview semantics")
    crop=list(map(float,a["viewBox"].split()))
    if not near(crop,[-30,-50,130,75]):
        raise ValueError("A1 crop or SVG Y inversion does not match API")
    cut=float(a["data-cut-elevation-ft"])
    if abs(cut-4.)>1e-9 or abs(float(a["data-level-elevation-ft"]))>1e-9:
        raise ValueError("Expected source level 0 and preview cut elevation 4; no assertion about API cut plane")
    seen,guids,matched=set(),set(),{}
    failures=[]
    segment_count=0
    groups=root.findall(".//"+NS+"g")
    active={k:v for k,v in walls.items() if v[2]>cut}
    for g in groups:
        try:
            ident=eid(g.attrib["data-element-id"])
            if ident in seen:
                raise ValueError("Duplicate native wall identity")
            seen.add(ident)
            guid=g.attrib.get("data-ifc-guid")
            if guid is not None:
                if not re.fullmatch(r"[0-9A-Za-z_$]{22}",guid) or guid in guids:
                    raise ValueError("Duplicate or malformed IFC GUID")
                guids.add(guid)
            if g.attrib.get("data-ifc-type") not in ("IFCWALL","IFCWALLSTANDARDCASE"):
                raise ValueError("Unexpected non-wall cut at 4ft; slabs/plinth are below")
            paths=g.findall(NS+"path")
            if len(paths)!=1:
                raise ValueError("Expected one section path per group")
            points,count=segment_points(paths[0].attrib["d"])
            segment_count+=count
            if any(not (-30-1e-8<=x<=100+1e-8 and -25-1e-8<=y<=50+1e-8) for x,y in points):
                raise ValueError("Linework escapes native A1 crop")
            options=[(key,res) for key,wall in active.items() if (res:=matches_wall(points,wall,width)) is not None]
            if len(options)!=1:
                raise ValueError("No unique measured generator exterior wall corridor")
            label,res=options[0]
            if label in matched:
                raise ValueError("Multiple groups match one source wall")
            matched[label]={"element_id":ident,**res}
        except (ValueError,KeyError,TypeError) as e:
            failures.append({"element_id":g.attrib.get("data-element-id"),"error":str(e)})
    if not matched:
        failures.append({"error":"No source wall geometric witness"})
    if int(a["data-drawn-elements"])!=len(groups) or int(a["data-drawn-segments"])!=segment_count:
        failures.append({"error":"SVG declared counts disagree with geometry"})
    return {
        "schema":"bimcollect-rvt-a1-generator-geometry-audit/1",
        "all_passed":not failures,
        "view_id":2563,
        "independent_generator_expected_physically_intersecting_exterior_walls":len(active),
        "matched_emitted_walls":len(matched),
        "withheld_or_absent_generator_walls":sorted(set(active)-set(matched)),
        "generator_interior_wall_on_exact_cut_not_required":True,
        "section_segments":segment_count,
        "matched_walls":matched,
        "failures":failures,
        "evidence_boundary":"Generator coordinates, type width, native A1 crop and level only; cut at 4 feet is preview metadata, not independently API measured actual Revit range/visibility.",
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixture_dir",type=Path)
    p.add_argument("selected_a1_svg",type=Path)
    a=p.parse_args()
    try:
        truth=pin_fixture(a.fixture_dir)
        raw=(a.fixture_dir/"App.cs").read_bytes()
        if (len(raw),hashlib.sha256(raw).hexdigest())!=APP_PIN:
            raise ValueError("Generator source hash/length mismatch")
        result=audit(a.selected_a1_svg,truth,raw.decode("utf8"))
    except (TypeError,ValueError,KeyError,OSError,ET.ParseError) as exc:
        result={"all_passed":False,"fatal":str(exc)}
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result["all_passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
