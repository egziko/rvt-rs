"""Construct isolated upstream validator research candidate; never writes installed wheel."""
from pathlib import Path
import hashlib, sys, difflib
import ifcopenshell
import ifcopenshell.validate as v
if ifcopenshell.version!="0.9.0.post1":
    raise SystemExit("Pinned IfcOpenShell version mismatch")
base=Path(v.__file__).read_bytes()
if hashlib.sha256(base).hexdigest()!="9b05409415c849308d0c244a1fa5b36791f67ec7eb72e1a3dd10089e6755a19d":
    raise SystemExit("Pinned upstream validate.py digest mismatch")
s=base.decode()
def replace(a,b):
    global s
    if s.count(a)!=1:
        raise SystemExit("Pinned source edit anchor missing or ambiguous")
    s=s.replace(a,b)
insert='''def _compile_positive_check(ty: attribute_types):
    """Compile only schema-constant checks whose success implies assert_valid success.

    Unhandled checks (notably SELECT and logical literal), malformed values,
    and all failures use the unchanged validator.
    """
    while isinstance(ty, (named_type, type_declaration)):
        ty = ty.declared_type()

    if isinstance(ty, simple_type):
        primitive = simple_type_python_mapping[ty.declared_type()]
        if type(primitive) == set:
            return None
        if type(primitive) == tuple:
            return lambda val: type(val) in primitive
        return lambda val: type(val) is primitive
    if isinstance(ty, entity_type):
        name = ty.name()
        # Do not compile after unwrapping type declarations to entity
        # types: schema-defined declarations cannot alias entities.
        return lambda val: isinstance(val, ifcopenshell.entity_instance) and bool(val.is_a(name))
    if isinstance(ty, enumeration_type):
        items = ty.enumeration_items()
        return lambda val: type(val) is str and val in items
    if isinstance(ty, aggregation_type):
        b1, b2 = ty.bound1(), ty.bound2()
        check = _compile_positive_check(ty.type_of_element())
        if check is not None:
            return lambda val: (
                type(val) is tuple and len(val) >= b1 and
                (b2 == -1 or len(val) <= b2) and all(check(x) for x in val)
            )
    return None


'''
# Strictly refuse type declarations that can flatten to entity types. Also refuse wrapped entity as aggregation.
insert=insert.replace('    while isinstance(ty, (named_type, type_declaration)):\n        ty = ty.declared_type()', '''    unwrapped_declaration = False
    while isinstance(ty, (named_type, type_declaration)):
        unwrapped_declaration |= isinstance(ty, type_declaration)
        ty = ty.declared_type()''').replace('    if isinstance(ty, entity_type):\n        name', '    if isinstance(ty, entity_type) and not unwrapped_declaration:\n        name')
replace('def validate(f: ifcopenshell.file',insert+'def validate(f: ifcopenshell.file')
replace('    used_guids: dict[str, ifcopenshell.entity_instance] = dict()\n','''    used_guids: dict[str, ifcopenshell.entity_instance] = dict()
    # Metadata is fixed for this schema and this one validation call.
    local_entity_metadata = {}
''')
replace('        entity, attrs = get_entity_attributes(schema, inst.is_a())\n\n        if entity.is_abstract():','''        inst_name = inst.is_a()
        metadata = local_entity_metadata.get(inst_name)
        if metadata is None:
            entity, attrs = get_entity_attributes(schema, inst_name)
            attr_meta = tuple(
                (attr.optional(), attr.type_of_attribute()) for attr in attrs
            )
            metadata = (
                entity, attrs, entity.derived(), entity.is_abstract(),
                tuple((a, a.name(), a.bound1(), a.bound2()) for a in entity.all_inverse_attributes()),
                tuple((optional, ty, _compile_positive_check(ty)) for optional, ty in attr_meta),
            )
            local_entity_metadata[inst_name] = metadata
        entity, attrs, derived, abstract, inverses, attr_meta = metadata

        if abstract:''')
replace('enumerate(zip(attrs, values, entity.derived()))','enumerate(zip(attrs, values, derived))')
replace('if val is None and not attr.optional() and not is_derived:', 'if val is None and not attr_meta[i][0] and not is_derived:')
replace('                    attr_type = attr.type_of_attribute()\n                    try:\n                        assert_valid(attr_type, val, schema, attr=attr)', '''                    _, attr_type, positive = attr_meta[i]
                    try:
                        if positive is None or not positive(val):
                            assert_valid(attr_type, val, schema, attr=attr)''')
replace('        for attr in entity.all_inverse_attributes():\n            try:\n                val = getattr(inst, attr.name())','''        for attr, inverse_name, b1, b2 in inverses:
            try:
                val = getattr(inst, inverse_name)''')
replace('                assert_valid_inverse(attr, val, schema)\n            except ValidationError as e:', '''                invalid = (len(val) != 1 if (b1, b2) == (-1, -1)
                           else len(val) < b1 or (b2 != -1 and len(val) > b2))
                if invalid:
                    assert_valid_inverse(attr, val, schema)
            except ValidationError as e:''')
out=Path(sys.argv[1]).resolve()
if out.name!="validate_candidate.py" or out.is_relative_to(Path(v.__file__).resolve().parent):
    raise SystemExit("Use an isolated candidate file outside the installed package")
patch=out.with_suffix('.patch')
diff=''.join(difflib.unified_diff(base.decode().splitlines(keepends=True),s.splitlines(keepends=True),fromfile='ifcopenshell/validate.py',tofile='ifcopenshell/validate.py'))
if hashlib.sha256(s.encode()).hexdigest()!="02fa90d919da7ebd2b39cddb9b86f9aa971a50be1292b3f1f060a3635cfac139":
    raise SystemExit("Candidate source mismatch")
if hashlib.sha256(diff.encode()).hexdigest()!="0c6d19feb8336e61114ee66d68e1043ddf258e6ca3200a6744cbba28ad84115f":
    raise SystemExit("Candidate diff mismatch")
if out.exists() or patch.exists():
    raise SystemExit("Fresh destination required")
with out.open('x') as f:f.write(s)
with patch.open('x') as f:f.write(diff)
