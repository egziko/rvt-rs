"""Read *instance* dimensional IFC Qto values in SI, without name-based units.

IFC4 standard Qto sets and IFC2X3 BaseQuantities are handled. An ambiguous
or unsupported unit/value is unresolved, never an implicit scale of 1.
"""
import math
from collections import Counter

DIMENSIONS = {
    'IfcQuantityLength': ('LENGTHUNIT', 'm', 'LengthValue', 'METRE', 1),
    'IfcQuantityArea': ('AREAUNIT', 'm2', 'AreaValue', 'SQUARE_METRE', 2),
    'IfcQuantityVolume': ('VOLUMEUNIT', 'm3', 'VolumeValue', 'CUBIC_METRE', 3),
}
PROFILES = {
    'IFCWALL': ('Qto_WallBaseQuantities', ('Length', 'Width', 'Height', 'GrossSideArea', 'NetSideArea', 'GrossVolume', 'NetVolume', 'GrossFootprintArea')),
    'IFCDOOR': ('Qto_DoorBaseQuantities', ('Width', 'Height', 'Area')),
    'IFCWINDOW': ('Qto_WindowBaseQuantities', ('Width', 'Height', 'Area')),
    'IFCSLAB': ('Qto_SlabBaseQuantities', ('GrossArea', 'NetArea', 'GrossVolume', 'NetVolume')),
    'IFCROOF': ('Qto_RoofBaseQuantities', ('NetArea', 'ProjectedArea')),
    'IFCCOLUMN': ('Qto_ColumnBaseQuantities', ('Length', 'CrossSectionArea', 'GrossVolume', 'NetVolume')),
    'IFCBEAM': ('Qto_BeamBaseQuantities', ('Length', 'CrossSectionArea', 'GrossVolume', 'NetVolume')),
    'IFCMEMBER': ('Qto_MemberBaseQuantities', ('Length', 'CrossSectionArea', 'NetVolume', 'NetSurfaceArea')),
}
PROFILES['IFCWALLSTANDARDCASE'] = PROFILES['IFCWALL']

LEGACY_PROFILES = PROFILES.copy()
PROFILES.update({
    'IFCCOVERING': ('Qto_CoveringBaseQuantities', ('GrossArea',)),
    'IFCSPACE': ('Qto_SpaceBaseQuantities', ('Height', 'GrossArea', 'NetArea', 'GrossVolume', 'NetVolume')),
    'IFCSTAIRFLIGHT': ('Qto_StairFlightBaseQuantities', ('Length', 'NetVolume')),
    'IFCRAMPFLIGHT': ('Qto_RampFlightBaseQuantities', ('Width', 'NetVolume')),
    'IFCRAILING': ('Qto_RailingBaseQuantities', ('Length',)),
    'IFCCURTAINWALL': ('Qto_CurtainWallQuantities', ('Length',)),
    'IFCPLATE': ('Qto_PlateBaseQuantities', ('Width', 'NetVolume')),
    'IFCPIPESEGMENT': ('Qto_PipeSegmentBaseQuantities', ('Length', 'GrossCrossSectionArea', 'OuterSurfaceArea')),
    'IFCDUCTSEGMENT': ('Qto_DuctSegmentBaseQuantities', ('Length',)),
    'IFCBUILDINGELEMENTPROXY': ('Qto_BuildingElementProxyQuantities', ('NetVolume',)),
})
# Schema 3 used two nonstandard IfcSpace field names. Preserve the original
# profile for auditing historical reports; never alias quantities by name.
V3_PROFILES = PROFILES.copy()
PROFILES["IFCSPACE"] = ("Qto_SpaceBaseQuantities",
                        ("Height", "GrossFloorArea", "NetFloorArea", "GrossVolume", "NetVolume"))


def profiles_for_takeoff(version):
    if type(version) is not int or version not in (1, 2, 3, 4):
        raise ValueError("unsupported takeoff schema")
    return PROFILES if version == 4 else V3_PROFILES if version == 3 else LEGACY_PROFILES


PREFIXES = dict(zip(('EXA','PETA','TERA','GIGA','MEGA','KILO','HECTO','DECA',None,'DECI','CENTI','MILLI','MICRO','NANO','PICO','FEMTO','ATTO'),
                    (1e18,1e15,1e12,1e9,1e6,1e3,1e2,1e1,1,1e-1,1e-2,1e-3,1e-6,1e-9,1e-12,1e-15,1e-18)))


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def scale(unit, dimension, seen=frozenset()):
    """Resolve SI and conversion-based unit chains with matching dimension."""
    if unit is None or getattr(unit, 'UnitType', None) != dimension[0]:
        return None
    uid = unit.id()
    if uid in seen:
        return None
    if unit.is_a('IfcSIUnit'):
        prefix = PREFIXES.get(getattr(unit, 'Prefix', None))
        if getattr(unit, 'Name', None) == dimension[3] and prefix is not None:
            return prefix ** dimension[4]
    elif unit.is_a() == 'IfcConversionBasedUnit':
        factor = unit.ConversionFactor
        component = getattr(getattr(factor, 'ValueComponent', None), 'wrappedValue', None)
        base = scale(getattr(factor, 'UnitComponent', None), dimension, seen | {uid})
        if finite_number(component) and component > 0 and base is not None:
            result = component * base
            if math.isfinite(result) and result > 0:
                return result
    return None


def project_units(model):
    projects = model.by_type('IfcProject')
    if len(projects) != 1:
        return {}
    assignment = getattr(projects[0], 'UnitsInContext', None)
    units = getattr(assignment, 'Units', ()) or ()
    out = {}
    for dim in DIMENSIONS.values():
        matching = [unit for unit in units if getattr(unit, 'UnitType', None) == dim[0]]
        if len(matching) == 1:
            out[dim[0]] = matching[0]
    return out


def dimensional_qtos(element, default_units, reference=False):
    """Return (values, units, unresolved), keyed by exact Qto set + field.

    Type quantities are not instance measurements and are not inherited here.
    A repeated key is unavailable even if its two numbers happen to agree.
    IFC2X3 generic BaseQuantities maps to a standard profile only by exact
    element class; unknown sets are retained, never guessed.
    """
    values, units, unresolved = {}, {}, {}
    held = set()
    for rel in (getattr(element, 'IsDefinedBy', ()) or ()):
        if not rel.is_a('IfcRelDefinesByProperties'):
            continue
        definitions = rel.RelatingPropertyDefinition
        if not isinstance(definitions, (list, tuple)):
            definitions = [definitions]
        for qset in definitions:
            if qset is None or not qset.is_a('IfcElementQuantity'):
                continue
            name = qset.Name
            if reference and name == 'BaseQuantities':
                profile = PROFILES.get(element.is_a().upper())
                if profile:
                    name = profile[0]
            for q in qset.Quantities or ():
                dimension = DIMENSIONS.get(q.is_a())
                if dimension is None:
                    # Explicitly track composite quantities and unsupported
                    # physical measures, but they are outside this SI profile.
                    continue
                key = (name, q.Name)
                if key in held:
                    values.pop(key, None); units.pop(key, None)
                    unresolved[key] = 'duplicate_qto_key'
                    continue
                held.add(key)
                explicit_unit = getattr(q, 'Unit', None)
                unit = explicit_unit if explicit_unit is not None else default_units.get(dimension[0])
                factor = scale(unit, dimension)
                raw = getattr(q, dimension[2], None)
                if factor is None:
                    unresolved[key] = 'unsupported_or_missing_unit'
                elif not finite_number(raw) or raw < 0 or not math.isfinite(raw * factor):
                    unresolved[key] = 'invalid_quantity'
                else:
                    values[key] = raw * factor
                    units[key] = dimension[1]
    return values, units, unresolved


def quantity_relation(candidate, reference, tolerance):
    """Classify *both* sides, including omitted values and unresolved units."""
    cand, cu, cbad = candidate
    ref, ru, rbad = reference
    counts = Counter()
    for key in cand.keys() | ref.keys() | cbad.keys() | rbad.keys():
        if key in cbad:
            counts['candidate_unresolved'] += 1
        if key in rbad:
            counts['reference_unresolved'] += 1
        if key in cbad or key in rbad:
            continue
        if key not in cand:
            counts['missing_candidate'] += 1
        elif key not in ref:
            counts['missing_reference'] += 1
        elif cu[key] != ru[key]:
            counts['unit_mismatch'] += 1
        elif tolerance(cand[key], ref[key]):
            counts['within_1pct'] += 1
        else:
            counts['outside_1pct'] += 1
    counts['candidate_values'] += len(cand)
    counts['reference_values'] += len(ref)
    counts['comparable_values'] += counts['within_1pct'] + counts['outside_1pct']
    return counts
