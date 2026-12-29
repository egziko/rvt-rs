"""Recognize the observed 2020 IFC4 room GrossVolume factor-of-1000 defect.

This is deliberately a reference comparator filter, never a quantity
recoverer. It applies only when the exact exporter, explicit instance field,
declared SI units and independently measured room prism geometry all agree.
"""
import math

from quantity_oracle import DIMENSIONS, dimensional_qtos, finite_number, scale
from room_prism_oracle import reference_room_prism_area, _room_body

GROSS_VOLUME_KEY = ("Qto_SpaceBaseQuantities", "GrossVolume")
NET_VOLUME_KEY = ("Qto_SpaceBaseQuantities", "NetVolume")
DEFECTIVE_ROOM_EXPORTER = "20190327_2315(x64) - Exporter 20.0.0.377 - Default UI"


def is_documented_defective_room_gross_volume(model, element, key, default_units):
    """True iff this reference GrossVolume is proved to be 1000× real volume."""
    length = default_units.get("LENGTHUNIT")
    volume = default_units.get("VOLUMEUNIT")
    if (
        key != GROSS_VOLUME_KEY
        or model.schema != "IFC4"
        or model.header.file_name.originating_system != DEFECTIVE_ROOM_EXPORTER
        or element.is_a() != "IfcSpace"
        or length is None
        or length.is_a() != "IfcSIUnit"
        or length.Name != "METRE"
        or length.Prefix != "MILLI"
        or volume is None
        or volume.is_a() != "IfcSIUnit"
        or volume.Name != "CUBIC_METRE"
        or volume.Prefix is not None
    ):
        return False
    # Unique explicit instance dimensional value, typed unit or the same
    # project unit; never use a similarly named property or type quantity.
    gross = []
    net = []
    for rel in getattr(element, "IsDefinedBy", ()) or ():
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        defs = rel.RelatingPropertyDefinition
        if not isinstance(defs, (list, tuple)):
            defs = [defs]
        for qs in defs:
            if qs is None or not qs.is_a("IfcElementQuantity") or qs.Name != key[0]:
                continue
            for q in qs.Quantities:
                if q.Name == key[1]:
                    gross.append(q)
                elif q.Name == NET_VOLUME_KEY[1]:
                    net.append(q)
    if len(gross) != 1 or net or gross[0].is_a() != "IfcQuantityVolume" or gross[0].Unit not in (None, volume):
        return False
    values, units, bad = dimensional_qtos(element, default_units, reference=True)
    raw = values.get(key)
    if units.get(key) != "m3" or not finite_number(raw) or raw <= 0 or NET_VOLUME_KEY in values or NET_VOLUME_KEY in bad:
        return False
    # The independent prism oracle proves single, horizontal, unvoided
    # geometry with rigid unit-scale placements. Neither quantity is used
    # to select the geometry, infer a depth, or compute the physical volume.
    try:
        area = reference_room_prism_area(element, default_units)
        solid = _room_body(element)
        factor = scale(length, DIMENSIONS["IfcQuantityLength"])
        if area is None or solid is None or factor is None:
            return False
        physical = area * solid.Depth * factor
        return finite_number(physical) and physical > 0 and math.isclose(
            raw, physical * 1000.0, rel_tol=1e-8, abs_tol=1e-6
        )
    except (AttributeError, TypeError, ValueError, RuntimeError, OverflowError):
        return False
