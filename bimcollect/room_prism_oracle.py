"""Independent IFC room area oracle: single, horizontal, unvoided prism.

No native RVT data, quantities, generated IFC, bounding-box size, or
volume/height ratios enter this oracle. A reference room's actual profile
supplies equal gross floor, net floor and gross ceiling areas only when
all its geometry/placement transformations preserve the horizontal plane.
"""
import math

from quantity_oracle import DIMENSIONS, finite_number, scale
from member_section_oracle import _direction, _polygon_area, _rigid_axes

ROOM_AREA_METHOD = "revit_2025_unvoided_native_room_prism_outline_area"
ROOM_AREA_KEYS = {
    ("Qto_SpaceBaseQuantities", name)
    for name in ("GrossFloorArea", "NetFloorArea", "GrossCeilingArea")
}


def _vertical(direction):
    axis = _direction(direction)
    return axis is None or abs(axis[0]) <= 1e-8 and abs(axis[1]) <= 1e-8


def _horizontal(direction):
    axis = _direction(direction)
    return axis is None or abs(axis[2]) <= 1e-8


def _point3(point):
    coordinates = point.Coordinates
    return len(coordinates) == 3 and all(finite_number(x) for x in coordinates)


def _horizontal_placement(placement):
    return (
        placement is not None
        and placement.is_a() == "IfcAxis2Placement3D"
        and _point3(placement.Location)
        and _vertical(placement.Axis)
        and _horizontal(placement.RefDirection)
        and _rigid_axes(placement.Axis, placement.RefDirection)
    )


def _horizontal_product(element):
    current = element.ObjectPlacement
    if current is None:
        return False
    seen = set()
    while current is not None:
        if (
            current.id() in seen
            or len(seen) >= 32
            or current.is_a() != "IfcLocalPlacement"
            or not _horizontal_placement(current.RelativePlacement)
        ):
            return False
        seen.add(current.id())
        current = current.PlacementRelTo
    return True


def _horizontal_context(representation):
    context = representation.ContextOfItems
    seen = set()
    while context is not None and context.is_a() == "IfcGeometricRepresentationSubContext":
        if context.id() in seen or len(seen) >= 16:
            return False
        seen.add(context.id())
        context = context.ParentContext
    return (
        context is not None
        and context.is_a() == "IfcGeometricRepresentationContext"
        and context.CoordinateSpaceDimension == 3
        and _horizontal_placement(context.WorldCoordinateSystem)
    )


def _room_body(element):
    if not _horizontal_product(element) or getattr(element, "HasOpenings", ()):
        return None
    reps = getattr(getattr(element, "Representation", None), "Representations", ()) or ()
    body = [rep for rep in reps if rep.RepresentationIdentifier == "Body"]
    if len(body) != 1 or len(body[0].Items) != 1 or not _horizontal_context(body[0]):
        return None
    item = body[0].Items[0]
    if item.is_a() == "IfcMappedItem":
        target = item.MappingTarget
        source = item.MappingSource
        # Only a single resolved, unit-scale map. Unknown/tilted/scaled maps
        # are denied even if composed placements might cancel their effects.
        if (
            target.is_a() != "IfcCartesianTransformationOperator3D"
            or target.Scale not in (None, 1.0)
            or not _point3(target.LocalOrigin)
            or not _horizontal(target.Axis1)
            or not _horizontal(target.Axis2)
            or not _vertical(target.Axis3)
            or not _rigid_axes(target.Axis1, target.Axis2, target.Axis3)
            or not _horizontal_placement(source.MappingOrigin)
            or not _horizontal_context(source.MappedRepresentation)
            or len(source.MappedRepresentation.Items) != 1
        ):
            return None
        item = source.MappedRepresentation.Items[0]
    if (
        item.is_a() != "IfcExtrudedAreaSolid"
        or not _horizontal_placement(item.Position)
        or not finite_number(item.Depth)
        or item.Depth <= 0
        or item.ExtrudedDirection is None
        or not _vertical(item.ExtrudedDirection)
    ):
        return None
    return item


def reference_room_prism_area(element, default_units):
    """Return actual unvoided horizontal prism profile area in m², or None."""
    if element.is_a() != "IfcSpace":
        return None
    try:
        factor = scale(default_units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        if factor is None:
            return None
        body = _room_body(element)
        if body is None:
            return None
        profile = body.SweptArea
        if profile.ProfileType != "AREA":
            return None
        if profile.is_a() == "IfcArbitraryClosedProfileDef":
            area = _polygon_area(profile.OuterCurve)
        elif profile.is_a() == "IfcRectangleProfileDef":
            if not all(finite_number(x) and x > 0 for x in (profile.XDim, profile.YDim)):
                return None
            area = profile.XDim * profile.YDim
        elif profile.is_a() == "IfcCircleProfileDef":
            if not finite_number(profile.Radius) or profile.Radius <= 0:
                return None
            area = math.pi * profile.Radius**2
        else:
            # No voided profiles, booleans, arbitrary curves or multiple bodies.
            return None
        if area is None:
            return None
        result = area * factor**2
        return result if math.isfinite(result) and result > 0 else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        return None


def reference_room_prism_depth(element, default_units):
    """Depth of the actual single horizontal reference body in metres.

    This is not in general the native room Height: the M6 legacy method
    independently requires that the native RoomElem height matches its
    exact prism depth before offering a Height quantity.
    """
    if element.is_a() != "IfcSpace":
        return None
    try:
        factor = scale(default_units.get("LENGTHUNIT"), DIMENSIONS["IfcQuantityLength"])
        body = _room_body(element)
        if factor is None or body is None:
            return None
        # Require the same strict unvoided profile proof as the area oracle.
        if reference_room_prism_area(element, default_units) is None:
            return None
        result = body.Depth * factor
        return result if math.isfinite(result) and result > 0 else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        return None


def reference_room_prism_volume(element, default_units):
    """Actual reference body volume in m³, without consulting GrossVolume."""
    area = reference_room_prism_area(element, default_units)
    depth = reference_room_prism_depth(element, default_units)
    if area is None or depth is None:
        return None
    value = area * depth
    return value if math.isfinite(value) and value > 0 else None
