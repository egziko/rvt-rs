#!/usr/bin/env python3
"""Compare a takeoff sidecar against a native Revit IFC and unchanged baseline.

Run with IfcOpenShell 0.9.0.post1. An alternative matching the reference is
reported as a candidate hit, not promoted to an authoritative quantity.
"""
import argparse
import collections
import json
import math
from quantity_oracle import profiles_for_takeoff, dimensional_qtos, finite_number, project_units, quantity_relation


def elements(model):
    # Roof/slab decomposition may differ even with the same Revit Tag.
    rows = [x for x in model.by_type('IfcElement') if not x.is_a('IfcOpeningElement')]
    rows.extend(model.by_type('IfcSpace'))
    result = {x.GlobalId: x for x in rows}
    assert len(result) == len(rows), 'Duplicate IFC GlobalId'
    return result


def close(a, b):
    return math.isclose(a, b, rel_tol=0.01, abs_tol=1e-5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline')
    parser.add_argument('candidate')
    parser.add_argument('reference')
    parser.add_argument('sidecar')
    parser.add_argument('--allow-recovered', action='store_true', help='Audit missing-only opt-in recovery and require explicit provenance.')
    args = parser.parse_args()
    import ifcopenshell
    models = [ifcopenshell.open(x) for x in (args.baseline,args.candidate,args.reference)]
    base, cand, ref = [elements(x) for x in models]
    units = [project_units(f) for f in models]
    assert set(base) == set(cand), 'Element identity regression'
    base_q, cand_q, ref_q = [
        {guid: dimensional_qtos(entity, units[i], reference=(i == 2)) for guid, entity in elements_.items()}
        for i, elements_ in enumerate((base, cand, ref))
    ]
    report = json.load(open(args.sidecar, encoding='utf8'))
    report_by_guid = {x['ifc_global_id']: x for x in report['elements'] if x['ifc_global_id'] is not None}
    recovered = report.get('recovered_quantities', [])
    supplemental = report.get('supplemental_review_quantities', [])
    if not args.allow_recovered:
        assert not recovered and not supplemental, 'Recovery evidence requires explicit audit mode'
    recovered_keys = {}
    from member_section_oracle import is_documented_defective_mullion_qto, reference_member_profile_area, SECTION_KEY
    from tessellated_member_oracle import reference_member_polygon_area
    from slab_perimeter_oracle import PERIMETER_KEY, reference_slab_outer_perimeter, is_documented_defective_slab_perimeter
    from room_prism_oracle import ROOM_AREA_METHOD, ROOM_AREA_KEYS, reference_room_prism_area, reference_room_prism_depth, reference_room_prism_volume
    from curved_slab_perimeter_oracle import reference_slab_analytic_outer_perimeter, is_additional_floor_perimeter_unit_defect, reference_cut_floor_outer_perimeter
    from room_volume_defect_oracle import is_documented_defective_room_gross_volume
    from proxy_surface_oracle import geometry_only_proxy_status, KEY as PROXY_SURFACE_KEY, METHODS as PROXY_SURFACE_METHODS
    no_reference_dimensional_qto = not any(values or unresolved for values, _, unresolved in ref_q.values())
    for row in recovered:
        key = row['ifc_global_id'], (row['qto_set'], row['field'])
        assert key not in recovered_keys and row['method'] and row['value'] > 0 and finite_number(row['value'])
        recovered_keys[key] = row
    new_keys = set()
    for guid in base:
        assert base[guid].is_a() == cand[guid].is_a(), f'Class change {guid}'
        left, lu, lbad = base_q[guid]
        right, ru, rbad = cand_q[guid]
        assert left.keys() <= right.keys() and all(lu[k] == ru[k] for k in left) and lbad == rbad, f'Unexpected IFC quantity coverage/unit change {guid}'
        assert all(math.isclose(left[k], right[k], rel_tol=1e-7, abs_tol=1e-7) for k in left), f'Unexpected IFC Qto value change {guid}'
        for k in right.keys() - left.keys():
            new_keys.add((guid, k))
            assert (guid,k) in recovered_keys and k not in lbad, f'Undeclared recovery {guid}:{k}'
            row = recovered_keys[guid,k]
            assert row['ifc_class'] == cand[guid].is_a().upper() and row['unit'] == ru[k], f'Recovery provenance mismatch {guid}:{k}'
            expected_id = getattr(cand[guid], 'Tag', None) or report_by_guid[guid]['element_id']
            assert row['element_id'] == str(expected_id), f'Recovery identity mismatch {guid}:{k}'
            assert math.isclose(row['value'],right[k],rel_tol=1e-12,abs_tol=5.1e-7), f'Recovery value mismatch {guid}:{k}'
    assert new_keys == recovered_keys.keys(), 'Undeclared or missing recovery entries'
    supplements = collections.Counter()
    supplemental_keys = set()
    for row in supplemental:
        guid = row['ifc_global_id']; k = (row['qto_set'],row['field'])
        assert (guid,k) not in supplemental_keys and guid in cand and k not in cand_q[guid][0] and k not in cand_q[guid][2]
        supplemental_keys.add((guid,k))
        assert row['ifc_class'] == cand[guid].is_a().upper()
        expected_tag = getattr(cand[guid], 'Tag', None) or report_by_guid[guid]['element_id']
        assert row['element_id'] == str(expected_tag)
        assert row['method'].endswith('_review') and row['value'] > 0 and finite_number(row['value'])
        method = row['method']; supplements[method,'count'] += 1
        if guid in ref and is_documented_defective_room_gross_volume(models[2],ref[guid],k,units[2]):
            supplements[method,'documented_reference_defect'] += 1
        elif guid in ref and cand[guid].is_a() == ref[guid].is_a() and k in ref_q[guid][0] and ref_q[guid][1][k] == row['unit']:
            supplements[method,'comparable'] += 1
            supplements[method,'within_1pct' if close(row['value'],ref_q[guid][0][k]) else 'outside_1pct'] += 1
        else: supplements[method,'reference_unavailable'] += 1
    recovered_checks = collections.defaultdict(collections.Counter)
    recovered_failures = []
    known_defects = collections.Counter()
    for guid, entity in ref.items():
        for k in ref_q[guid][0]:
            if is_documented_defective_mullion_qto(models[2],entity,k):
                known_defects['reference_values'] += 1
                if guid in cand and k in cand_q[guid][0]: known_defects['corrected_values_present'] += 1
            elif is_documented_defective_slab_perimeter(models[2],entity,k,units[2]):
                known_defects['slab_perimeter_reference_values'] += 1
                if guid in cand and k in cand_q[guid][0]: known_defects['slab_perimeter_corrected_values_present'] += 1
            elif is_documented_defective_room_gross_volume(models[2],entity,k,units[2]):
                known_defects['room_gross_volume_reference_values'] += 1
                if guid in cand and k in cand_q[guid][0]: known_defects['room_gross_volume_corrected_values_present'] += 1
            elif is_additional_floor_perimeter_unit_defect(models[2],entity,k,units[2]):
                known_defects['slab_perimeter_reference_values'] += 1
                known_defects['slab_perimeter_additional_reference_values'] += 1
                if guid in cand and k in cand_q[guid][0]: known_defects['slab_perimeter_corrected_values_present'] += 1
    for (guid,k), row in recovered_keys.items():
        metrics = recovered_checks[row['method']]
        metrics['added'] += 1
        reference = ref.get(guid)
        if reference is None or reference.is_a() != cand[guid].is_a():
            status = 'unmatched_reference'
        elif k == SECTION_KEY and cand[guid].is_a() == 'IfcMember' and row['method'] in ('native_saved_mesh_projected_end_planes', 'native_stair_support_host_run_projected_end_planes'):
            oracle = reference_member_profile_area(reference,units[2])
            oracle_kind = 'profile'
            if oracle is None:
                oracle = reference_member_polygon_area(reference,units[2])
                oracle_kind = 'polygon'
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if math.isclose(row['value'],oracle,rel_tol=0.01,abs_tol=5.1e-7) else 'geometry_mismatch'
            if status == 'geometry_verified': metrics[f'geometry_{oracle_kind}_verified'] += 1
        elif k == PERIMETER_KEY and row['method'] == 'native_level_uncut_floor_outer_perimeter':
            oracle = reference_slab_outer_perimeter(reference,units[2])
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if close(row['value'],oracle) else 'geometry_mismatch'
        elif k == PERIMETER_KEY and row['method'] == 'native_level_sketch_exact_line_arc_outer_perimeter':
            oracle = reference_slab_analytic_outer_perimeter(reference,units[2])
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if close(row['value'],oracle) else 'geometry_mismatch'
        elif k == PERIMETER_KEY and row['method'] == 'native_level_sketch_inner_voids_outer_perimeter':
            oracle = reference_cut_floor_outer_perimeter(reference,units[2])
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if close(row['value'],oracle) else 'geometry_mismatch'
        elif row['method'] == ROOM_AREA_METHOD and k in ROOM_AREA_KEYS and k not in ref_q[guid][0] and row['unit'] == 'm2':
            oracle = reference_room_prism_area(reference,units[2])
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if close(row['value'],oracle) else 'geometry_mismatch'
            if status == 'geometry_verified': metrics['geometry_room_prism_verified'] += 1
        elif k == ('Qto_SpaceBaseQuantities','NetVolume') and row['method'] == 'legacy_native_room_stored_prism_volume' and k not in ref_q[guid][0] and row['unit'] == 'm3':
            oracle = reference_room_prism_volume(reference, units[2])
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if close(row['value'],oracle) else 'geometry_mismatch'
        elif k == ('Qto_SpaceBaseQuantities','Height') and row['method'] == 'legacy_native_room_height_prism_confirmed' and k not in ref_q[guid][0] and row['unit'] == 'm':
            oracle = reference_room_prism_depth(reference, units[2])
            status = 'geometry_unavailable' if oracle is None else 'geometry_verified' if close(row['value'],oracle) else 'geometry_mismatch'
        elif (k == PROXY_SURFACE_KEY and row['method'] in PROXY_SURFACE_METHODS
              and k not in ref_q[guid][0] and k not in ref_q[guid][2]):
            status = geometry_only_proxy_status(models[2], reference, k, row, ref_q[guid][0],
                                                ref_q[guid][2], no_reference_dimensional_qto)
            if status is None:
                status = 'reference_unavailable'
            elif status == 'geometry_verified':
                metrics['geometry_proxy_surface_verified'] += 1
        elif k not in ref_q[guid][0]:
            status = 'reference_unavailable'
        elif row['unit'] != ref_q[guid][1][k]:
            status = 'unit_mismatch'
        else:
            status = 'reference_verified' if close(row['value'],ref_q[guid][0][k]) else 'reference_mismatch'
        metrics[status] += 1
        if status not in ('geometry_verified','reference_verified'):
            recovered_failures.append({'guid':guid,'field':k[1],'method':row['method'],'status':status})
    # Audit all explicit instance dimensional Qto, not just report-profile
    # classes or fields appearing in the sidecar. Denominators include
    # omitted native quantities; unsupported units are not successes.
    authority = collections.defaultdict(collections.Counter)
    field_authority = collections.defaultdict(collections.Counter)
    identities = collections.Counter()
    for guid, entity in ref.items():
        klass = entity.is_a().upper()
        if guid not in cand:
            identities['reference_only_elements'] += 1
            authority[klass]['unmatched_reference_values'] += len(ref_q[guid][0])
            authority[klass]['unmatched_reference_unresolved'] += len(ref_q[guid][2])
        elif cand[guid].is_a().upper() != klass:
            identities['class_mismatches'] += 1
            authority[klass]['class_mismatched_reference_values'] += len(ref_q[guid][0])
            authority[cand[guid].is_a().upper()]['class_mismatched_candidate_values'] += len(cand_q[guid][0])
        else:
            identities['matched_elements'] += 1
            candidate, reference = cand_q[guid], ref_q[guid]
            if args.allow_recovered:
                defective = {k for k in reference[0] if is_documented_defective_mullion_qto(models[2],entity,k) or is_documented_defective_slab_perimeter(models[2],entity,k,units[2]) or is_additional_floor_perimeter_unit_defect(models[2],entity,k,units[2]) or is_documented_defective_room_gross_volume(models[2],entity,k,units[2])}
                # This exporter's length-dependent mullion value is not a true section-area oracle.
                candidate = tuple({k:v for k,v in mapping.items() if k not in defective} for mapping in candidate)
                reference = tuple({k:v for k,v in mapping.items() if k not in defective} for mapping in reference)
            authority[klass].update(quantity_relation(candidate, reference, close))
            keys = set().union(*(mapping.keys() for mapping in (*candidate, *reference)))
            for key in keys:
                left = tuple({key: mapping[key]} if key in mapping else {} for mapping in candidate)
                right = tuple({key: mapping[key]} if key in mapping else {} for mapping in reference)
                field_authority[klass, *key].update(quantity_relation(left, right, close))
    for guid, entity in cand.items():
        if guid not in ref:
            identities['candidate_only_elements'] += 1
            authority[entity.is_a().upper()]['unmatched_candidate_values'] += len(cand_q[guid][0])
            authority[entity.is_a().upper()]['unmatched_candidate_unresolved'] += len(cand_q[guid][2])
    assert type(report['schema_version']) is int and report['schema_version'] in (1, 2, 3, 4)
    if report['schema_version'] >= 3:
        assert report['native_dimension_parameter_read'] in ('read_attempted','read_failed','not_applicable')
    profiles = profiles_for_takeoff(report['schema_version'])
    native_dimensions = collections.defaultdict(collections.Counter)
    summaries = collections.defaultdict(collections.Counter)
    union = collections.defaultdict(collections.Counter)
    observed_coverage = collections.defaultdict(collections.Counter)
    seen = set()
    warnings = collections.Counter()
    expected_units = {'Length':'m','Width':'m','Height':'m','Depth':'m',
                      'Thickness':'m','Perimeter':'m'}
    def unit_for(name):
        if 'Area' in name: return 'm2'
        if 'Volume' in name: return 'm3'
        return expected_units.get(name)

    for row in report['elements']:
        guid = row['ifc_global_id']
        klass = row['ifc_class']
        missing = set(row['missing_fields'])
        alternatives = row['review_alternatives']
        targets = {a['candidate_for'] for a in alternatives}
        counts = observed_coverage[klass]
        assert klass in profiles, f'Unknown report quantity profile {klass}'
        qto, expected = profiles[klass]
        assert len(missing) == len(row['missing_fields'])
        assert missing == set(expected) - row['quantities'].keys(), f'Invalid missing profile {guid}'
        counts['elements'] += 1
        counts['expected_fields'] += len(expected)
        counts['reported_fields'] += len(expected) - len(missing)
        counts['missing_fields'] += len(missing)
        counts['missing_fields_with_review_alternative'] += len(missing & targets)
        for d in row.get('diagnostics', {}).values():
            assert d['value'] > 0 and math.isfinite(d['value'])
        warnings['diagnostic_observations'] += len(row.get('diagnostics', {}))
        if report['schema_version'] >= 2:
            assert not any(a['name'] in row['diagnostics'] for a in alternatives)
            conflicts = set()
            for field in targets:
                v = [a['quantity']['value'] for a in alternatives if a['candidate_for'] == field]
                if max(v)-min(v) > max(0.01*max(v),1e-5): conflicts.add(field)
            assert conflicts == set(row['conflicting_fields'])
            warnings['conflicting_fields'] += len(conflicts)
        if report['schema_version'] >= 3:
            assert guid is not None and row['ifc_global_id_source'] in ('revit_or_revit_derived_guid','generated_ifc_guid')
        if guid is None:
            warnings['missing_report_guid'] += 1
            continue
        assert guid not in seen, f'Duplicate report GUID {guid}'
        seen.add(guid)
        assert guid in cand, f'Report includes non-exported GUID {guid}'
        cq, cu, cbad = cand_q[guid]
        candidate_values = {field: value for (group, field), value in cq.items() if group == qto}
        assert not any(group == qto for group, _ in cbad), f'Unresolved candidate Qto unit/value {guid}'
        assert row['quantities'].keys() == candidate_values.keys(), f'Report missing or invented Qto {guid}'
        for name, data in row['quantities'].items():
            assert finite_number(data['value']) and data['value'] >= 0
            assert data['unit'] == cu[qto, name], f'Report unit mismatch {guid}:{name}'
            assert data['source'] == 'exported_ifc_qto'
            # The STEP writer formats dimensional SI values to six decimals.
            assert math.isclose(data['value'], candidate_values[name], rel_tol=1e-12, abs_tol=5.1e-7), f'Report quantity mismatch {guid}:{name}'
        assert cand[guid].is_a().upper() == klass, f'Report IFC class mismatch {guid}'
        hits = collections.defaultdict(list)
        reference_values, ru = {}, {}
        if guid in ref and ref[guid].is_a().upper() == klass:
            rq, ru, rbad = ref_q[guid]
            reference_values = {field: value for (group, field), value in rq.items() if group == qto}
        elif guid in ref:
            warnings['reference_class_mismatch'] += 1
        parameters = row.get('native_dimension_parameters', [])
        fields = set()
        for parameter in parameters:
            field = parameter['field']
            assert klass in ('IFCDOOR','IFCWINDOW') and field in ('Width','Height') and field not in fields
            fields.add(field)
            assert parameter['parameter_id'] == {'Width':-1001301,'Height':-1001300}[field]
            assert parameter['review_required'] and parameter['quantity']['unit'] == 'm'
            assert parameter['quantity']['source'] == 'decoded_native_builtin_parameter'
            assert finite_number(parameter['raw_value_feet']) and parameter['raw_value_feet'] > 0
            assert finite_number(parameter['quantity']['value']) and parameter['quantity']['value'] > 0
            assert math.isclose(parameter['raw_value_feet']*0.3048, parameter['quantity']['value'], rel_tol=1e-12, abs_tol=1e-12)
            if parameter['level'] == 'instance':
                assert parameter['source_class'] == 'FamilyInstance' and parameter['identity_basis'] == 'native_instance_id'
                assert str(parameter['source_element_id']) == row['element_id']
            else:
                assert parameter['level'] == 'type' and parameter['source_class'] == 'FamilySymbol'
                assert parameter['identity_basis'] in ('native_and_model_type_id','native_master_symbol_only')
                assert parameter['source_element_id'] > 0 and str(parameter['source_element_id']) != row['element_id']
            native_stats = native_dimensions[klass,field,parameter['level']]
            native_stats['read'] += 1
            native_stats['previously_missing'] += field in missing
            if field in reference_values and ru.get((qto,field)) == 'm':
                native_stats['comparable'] += 1
                native_stats['within_1pct'] += close(parameter['quantity']['value'],reference_values[field])
                native_stats['missing_qto_within_1pct'] += field in missing and close(parameter['quantity']['value'],reference_values[field])
            else:
                native_stats['reference_unavailable'] += 1
        for alt in alternatives:
            assert alt['review_required'], 'Unreviewed alternative'
            assert alt['candidate_for'] in row['missing_fields'], 'Alternative overrides existing quantity'
            assert alt['quantity']['value'] > 0 and math.isfinite(alt['quantity']['value'])
            assert alt['quantity']['unit'] == unit_for(alt['candidate_for'])
            target = alt['candidate_for']
            if target not in reference_values or ru.get((qto,target)) != alt['quantity']['unit']:
                continue
            group = summaries[(row['ifc_class'],alt['name'])]
            group['comparable'] += 1
            hit = close(alt['quantity']['value'],reference_values[target])
            group['within_1pct'] += hit
            hits[target].append(hit)
        for field, matches in hits.items():
            stats = union[klass, field]
            stats['comparable_elements'] += 1
            stats['at_least_one_within_1pct'] += any(matches)
            stats['all_within_1pct'] += all(matches)
    assert observed_coverage.keys() == report['coverage_by_class'].keys(), 'Coverage class mismatch'
    for klass, counts in observed_coverage.items():
        for field in ('elements','expected_fields','reported_fields','missing_fields','missing_fields_with_review_alternative'):
            assert counts[field] == report['coverage_by_class'][klass][field], f'Coverage mismatch {klass}:{field}'
    # Generated/unknown IDs in v1-v3 are counted rather than assumed matched.
    expected_report_guids = {guid for guid, entity in cand.items() if entity.is_a().upper() in profiles}
    warnings['candidate_profile_without_report_guid'] = len(expected_report_guids - seen)
    warnings['report_guid_not_in_profile'] = len(seen - expected_report_guids)
    assert not warnings['report_guid_not_in_profile']
    if report['schema_version'] >= 3:
        assert expected_report_guids == seen, 'Incomplete candidate profile report identities'
    print(json.dumps({'elements_unchanged':len(base),'coverage_by_class':report['coverage_by_class'],
        'authoritative_qto_vs_reference_by_class':{k:dict(v) for k,v in sorted(authority.items())},
        'reference_element_identity':dict(identities),
        'reference_dimensional_qto_oracle':{
            'schema':models[2].schema,
            'available_values':sum(len(v[0]) for v in ref_q.values()),
            'unresolved_values':sum(len(v[2]) for v in ref_q.values()),
            'status':'available' if any(v[0] for v in ref_q.values()) else 'no_verifiable_dimensional_qto',
        },
        'authoritative_qto_vs_reference_by_field':[{'class':k[0],'qto_set':k[1],'field':k[2],**v} for k,v in sorted(field_authority.items())],
        'candidate_elements_outside_profile':dict(collections.Counter(e.is_a().upper() for e in cand.values() if e.is_a().upper() not in profiles)),
        'native_dimension_parameters_vs_reference':[{'class':k[0],'field':k[1],'level':k[2],**v} for k,v in sorted(native_dimensions.items())],
        'review_alternatives_vs_reference':[{'class':k[0],'alternative':k[1],**v} for k,v in sorted(summaries.items())],
        'review_coverage_vs_reference':[{'class':k[0],'field':k[1],**v} for k,v in sorted(union.items())],
        'report_checks':dict(warnings),
        'documented_defective_reference_quantities':dict(known_defects),
        'recovery_methods':{k:dict(v) for k,v in sorted(recovered_checks.items())},
        'recovery_nonverified':recovered_failures,
        'supplemental_review_methods':[{'method':k,'status':s,'count':v} for (k,s),v in sorted(supplements.items())]},indent=2))

if __name__ == '__main__':
    main()
