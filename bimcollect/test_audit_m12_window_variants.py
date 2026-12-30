"""Synthetic refusal tests; real source/reference gate is a separate local run."""
import unittest

from audit_m12_window_variants import exact_owner_witness, verify_diagnostics, verify_quantity_graph, QTO


def ambiguous(id):
    return {"parameter_id":id,"typed_occurrences":0,"family_slot_occurrences":1,
            "projected_occurrences":0,"resolved_slot_occurrences":1,"raw_occurrences":1,
            "resolved_occurrences":1,"status":"ambiguous_slot_scope","raw_value_feet":None}


def record(id,cls,values,**kw):
    return dict(record_id=id,**{"class":cls},status="complete_owner_census",
                dimensions={"Width":ambiguous(-1001301),"Height":ambiguous(-1001300)},
                exact_2026_variant_owner_values_feet=values,**kw)


def witness():
    return {"schema_version":1,"read_complete":True,"saved_release":2026,"layout_release":2026,
            "exact_2026_variant_scope":True,"records":{
                "1":record(1,"FamilyInstance",[4.,5.],native_master_symbol_id=2,native_drawn_symbol_id=3),
                "2":record(2,"FamilySymbol",[6.,5.],native_symbol_family_id=9),
                "3":record(3,"FamilySymbol",[4.,5.],native_symbol_family_id=9,native_symbol_master_id=2),}}


class Tests(unittest.TestCase):
    def test_exact_owner_witness(self):
        values,raw,family,master=exact_owner_witness(witness(),1,2)
        self.assertEqual((raw,family,master),([4.,5.],9,2))
        self.assertAlmostEqual(values["Area"],4*5*.3048**2)

    def test_wrong_identity_and_source(self):
        for record_id,field,value in [("1","status","partial"),("1","native_drawn_symbol_id",2),
                ("3","native_symbol_master_id",4),("3","native_symbol_family_id",10),
                ("3","exact_2026_variant_owner_values_feet",[4.,4.9]),
                ("2","exact_2026_variant_owner_values_feet",[4.,5.]),
                ("1","exact_2026_variant_owner_values_feet",None)]:
            bad=witness();bad["records"][record_id][field]=value
            self.assertIsNone(exact_owner_witness(bad,1,2))
        self.assertIsNone(exact_owner_witness(witness(),1,3))

    def test_original_census_scope_not_widened(self):
        for field,value in [("saved_release",2025),("layout_release",2025),("read_complete",False),
                            ("exact_2026_variant_scope",False)]:
            bad=witness();bad[field]=value
            self.assertIsNone(exact_owner_witness(bad,1,2))
        for field,value in [("raw_occurrences",2),("resolved_occurrences",0),("status","unique_owner_family_double"),("raw_value_feet",3.0)]:
            bad=witness();bad["records"]["1"]["dimensions"]["Width"][field]=value
            self.assertIsNone(exact_owner_witness(bad,1,2))

    def test_diagnostic_delta_only(self):
        import copy
        old={"exported":{"total_entities":1021,"geometry_count":128},"other":{"count":0}}
        new=copy.deepcopy(old);new["exported"]["total_entities"]=1035
        verify_diagnostics(old,new,14)
        for count in (0,13,15):
            with self.assertRaises(ValueError):verify_diagnostics(old,new,count)
        bad=copy.deepcopy(new);bad["exported"]["total_entities"]=1036
        with self.assertRaises(ValueError):verify_diagnostics(old,bad,14)
        bad=copy.deepcopy(new);bad["other"]["count"]=1
        with self.assertRaises(ValueError):verify_diagnostics(old,bad,14)

    def test_complete_qto_graph_delta_and_refusals(self):
        import ifcopenshell
        a=ifcopenshell.file(schema="IFC4")
        def guid():return ifcopenshell.guid.new()
        def add(model,obj):
            quantities=[model.create_entity("IfcQuantityLength",Name=f,LengthValue=1.) for f in ("Width","Height")]
            quantities.append(model.create_entity("IfcQuantityArea",Name="Area",AreaValue=1.))
            q=model.create_entity("IfcElementQuantity",GlobalId=guid(),Name=QTO,Quantities=quantities)
            r=model.create_entity("IfcRelDefinesByProperties",GlobalId=guid(),RelatedObjects=[obj],RelatingPropertyDefinition=q)
            return q,r
        objects=[a.create_entity("IfcWindow",GlobalId=guid()) for _ in range(15)]
        existing,_=add(a,objects[0])
        b=ifcopenshell.file.from_string(a.to_string())
        target={o.GlobalId for o in objects[1:]}
        q,r=None,None
        for id in sorted(target):q,r=add(b,b.by_guid(id))
        self.assertEqual(14,verify_quantity_graph(a,b,target))
        # Prior graph changes cannot hide behind a still-exact field delta.
        b.by_guid(existing.GlobalId).Description="changed"
        with self.assertRaises(ValueError):verify_quantity_graph(a,b,target)
        b.by_guid(existing.GlobalId).Description=None
        r.RelatedObjects=[b.by_guid(objects[0].GlobalId)]
        with self.assertRaises(ValueError):verify_quantity_graph(a,b,target)
        r.RelatedObjects=[b.by_guid(sorted(target)[-1])]
        q.Quantities[0].Name="Unexpected"
        with self.assertRaises(ValueError):verify_quantity_graph(a,b,target)


if __name__=="__main__":unittest.main()
