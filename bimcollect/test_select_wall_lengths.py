import copy
import unittest
from select_wall_lengths import select


def sample():
    row = {'element_id': '42', 'ifc_global_id': '2' + 'A'*21,
           'ifc_global_id_source': 'revit_or_revit_derived_guid', 'ifc_class': 'IFCWALL',
           'missing_fields': ['Length'], 'quantities': {}, 'review_alternatives': [
               {'name': 'wall_location_curve_length', 'candidate_for': 'Length',
                'review_required': True, 'quantity': {'value': 5., 'unit': 'm', 'source': 'decoded_location_curve'}},
               {'name': 'wall_join_trimmed_length', 'candidate_for': 'Length',
                'review_required': True, 'quantity': {'value': 4.8, 'unit': 'm', 'source': 'decoded_join_trimmed_curve'}},
           ]}
    return {'schema_version': 3, 'elements': [row]}


class TestExplicitBasis(unittest.TestCase):
    def test_v4_preserves_wall_review_and_wrong_version_refused(self):
        old=sample();new=copy.deepcopy(old);new["schema_version"]=4
        self.assertEqual(select(old,"location"),select(new,"location"))
        for invalid in (True,4.0,5,None):
            new["schema_version"]=invalid
            with self.assertRaises(ValueError):
                select(new,"location")

    def test_different_bases_preserved_and_input_immutable(self):
        d = sample(); prior = copy.deepcopy(d)
        for basis, value in [('location', 5.), ('trimmed', 4.8)]:
            r = select(d, basis)['selected'][0]
            self.assertEqual(r['value_m'], value)
            self.assertTrue(r['review_required'])
            self.assertIsNone(r['standard_ifc_qto_length'])
        self.assertEqual(d, prior)

    def test_never_use_alternate_basis_or_guess_axis(self):
        d = sample(); d['elements'][0]['review_alternatives'].pop()
        r = select(d, 'trimmed')
        self.assertEqual(r['selected_count'], 0)
        self.assertEqual(r['refused_count'], 1)

    def test_held_qto_never_replaced(self):
        d = sample(); d['elements'][0]['quantities']['Length'] = {'value': 4.7}
        r = select(d, 'location')
        self.assertEqual(r['existing_ifc_lengths_untouched'], 1)
        self.assertEqual(r['selected_count'], 0)

    def test_duplicates_even_if_the_same(self):
        d = sample(); row = d['elements'][0]; row['review_alternatives'].append(copy.deepcopy(row['review_alternatives'][0]))
        self.assertEqual(select(d, 'location')['selected_count'], 0)
        d = sample(); d['elements'].append(copy.deepcopy(d['elements'][0]))
        self.assertEqual(select(d, 'trimmed')['selected_count'], 0)

    def test_bad_identity_and_quantity(self):
        for k, value in [('element_id','0'), ('ifc_global_id',None), ('ifc_global_id_source','generated_ifc_guid')]:
            d = sample(); d['elements'][0][k] = value
            self.assertEqual(select(d,'location')['selected_count'],0)
        for k,value in [('value',float('nan')), ('value',True), ('value',-1), ('unit','ft'), ('source','decoded_wall_axis')]:
            d = sample(); d['elements'][0]['review_alternatives'][0]['quantity'][k] = value
            self.assertEqual(select(d,'location')['selected_count'],0)

    def test_wrong_schema(self):
        with self.assertRaises(ValueError): select({'schema_version':2,'elements':[]}, 'location')


if __name__ == '__main__': unittest.main()
