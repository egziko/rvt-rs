#!/usr/bin/env python3
"""Independent geometry check for opt-in proxy surface quantities.

Uses the reference IFC's own body tessellation (IfcOpenShell), not the
candidate body, quantity parameters, profile selection, or candidate mesh.
The generic takeoff audit separately checks actual reference Qto agreement.
"""
from __future__ import annotations
import argparse
import json
import math
from collections import Counter

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape

METHOD = "native_proxy_closed_planar_surface_with_held_volume"
METHODS = {
    METHOD, "native_proxy_disjoint_closed_planar_surfaces_with_held_volume",
}
KEY = ("Qto_BuildingElementProxyQuantities", "NetSurfaceArea")
# Pinned RE1 IFC2X3 Coordination View export contains no dimensional Qto
# anywhere. Only this independently observed source convention can use a
# geometry-only proxy score. Explicit and unresolved Qto are never bypassed.
GEOMETRY_ONLY_EXPORTER = "Autodesk Revit 26.2.0.20 (ENU) - IFC 26.2.0.20"


def closed_triangle_surface_area(geometry):
    """Require a nondegenerate closed consistently oriented triangle mesh."""
    try:
        verts, faces = tuple(geometry.verts), tuple(geometry.faces)
        if len(verts) < 12 or len(verts) % 3 or len(faces) < 12 or len(faces) % 3:
            return None
        if not all(math.isfinite(v) for v in verts):
            return None
        points = [verts[i:i+3] for i in range(0, len(verts), 3)]
        edges = Counter()
        areas, volumes = [], []
        origin = points[0]
        for i in range(0, len(faces), 3):
            a, b, c = faces[i:i+3]
            if (not all(isinstance(v, int) and 0 <= v < len(points) for v in (a,b,c))
                    or len({a,b,c}) != 3):
                return None
            x,y,z = points[a],points[b],points[c]
            u = tuple(v-w for v,w in zip(y,x)); w = tuple(v-t for v,t in zip(z,x))
            cross = (u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0])
            twice_area = math.hypot(*cross)
            if twice_area <= 1e-16:
                return None
            areas.append(twice_area / 2)
            volumes.append(math.fsum((v-o)*c for v,o,c in zip(x,origin,cross))/6)
            edges.update(((a,b),(b,c),(c,a)))
        if any(n != 1 or edges[(b,a)] != 1 for (a,b),n in edges.items()):
            return None
        area = math.fsum(areas)
        volume = abs(math.fsum(volumes))
        return area if math.isfinite(area) and area > 0 and math.isfinite(volume) and volume > 1e-12 else None
    except (AttributeError, TypeError, ValueError, RuntimeError, OverflowError):
        return None


def reference_proxy_closed_surface_area(element):
    try:
        if element.is_a() != "IfcBuildingElementProxy" or element.HasOpenings:
            return None
        bodies = [r for r in element.Representation.Representations if r.RepresentationIdentifier == "Body"]
        if len(bodies) != 1 or not bodies[0].Items:
            return None
        shape = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), element)
        # Retain shape owner while reading its geometry view.
        return closed_triangle_surface_area(shape.geometry)
    except (AttributeError, TypeError, ValueError, RuntimeError, OverflowError):
        return None


def geometry_only_proxy_status(model, reference, key, row, reference_values, unresolved, no_reference_dimensional_qto):
    """None means standard reference Qto policy remains in force."""
    if (key != KEY or row.get("method") not in METHODS or row.get("ifc_class") != "IFCBUILDINGELEMENTPROXY"
            or row.get("unit") != "m2" or reference.is_a() != "IfcBuildingElementProxy"
            or key in reference_values or key in unresolved or not no_reference_dimensional_qto
            or model.schema != "IFC2X3" or model.header.file_name.originating_system != GEOMETRY_ONLY_EXPORTER):
        return None
    measurement = reference_proxy_closed_surface_area(reference)
    if measurement is None:
        return "geometry_unavailable"
    if not math.isclose(row["value"], measurement, rel_tol=1e-4, abs_tol=5.1e-7):
        return "geometry_mismatch"
    return "geometry_verified"


def audit(reference, takeoff):
    settings = ifcopenshell.geom.settings()
    results = []
    for row in takeoff.get("recovered_quantities", []):
        if row["method"] not in METHODS:
            continue
        elem = reference.by_guid(row["ifc_global_id"])
        if elem.is_a() != "IfcBuildingElementProxy":
            raise ValueError(f"Reference entity is not a proxy: {row['ifc_global_id']}")
        shape = ifcopenshell.geom.create_shape(settings, elem)
        expected = ifcopenshell.util.shape.get_area(shape.geometry)
        if not math.isfinite(expected) or expected <= 0:
            raise ValueError(f"Reference area unavailable: {row['ifc_global_id']}")
        rel = abs(row["value"] - expected) / expected
        results.append({"element_id": row["element_id"], "measured_m2": row["value"],
                        "reference_geometry_m2": expected, "relative_error": rel,
                        "verified": math.isclose(row["value"], expected, rel_tol=0.01,
                                                 abs_tol=5.1e-7)})
    return {"checked": len(results), "verified": sum(r["verified"] for r in results),
            "max_relative_error": max((r["relative_error"] for r in results), default=0.0),
            "results": results}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("reference")
    p.add_argument("report")
    args = p.parse_args()
    report = audit(ifcopenshell.open(args.reference), json.load(open(args.report, encoding="utf-8")))
    print(json.dumps(report, indent=2))
    if report["checked"] != report["verified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
