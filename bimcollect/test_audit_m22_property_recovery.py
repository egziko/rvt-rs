import unittest
import ifcopenshell
import ifcopenshell.guid
from audit_m22_property_recovery import audit

def fixture():
    model=ifcopenshell.file(schema="IFC4")
    leaf=model.create_entity("IfcPropertySingleValue",Name="BodySource",NominalValue=model.create_entity("IfcText","partition_beam_axis"))
    pset=model.create_entity("IfcPropertySet",GlobalId=ifcopenshell.guid.new(),Name="RvtElementRecordGeometry",HasProperties=[leaf])
    beam=model.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),Name="B")
    model.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[beam],RelatingPropertyDefinition=pset)
    return model,pset.GlobalId,beam.GlobalId

def add(model, psid, name="SavedMeshRefusal", value="beam_not_compared_with_its_mesh"):
    p=model.by_guid(psid)
    leaf=model.create_entity("IfcPropertySingleValue",Name=name,NominalValue=model.create_entity("IfcText",value))
    p.HasProperties+= (leaf,)
    return leaf

class TestPropertyAudit(unittest.TestCase):
    def setUp(self):
        self.b,self.psid,self.bguid=fixture()
        self.c=ifcopenshell.file.from_string(self.b.to_string())

    def test_positive(self):
        add(self.c,self.psid)
        self.assertEqual(audit(self.b,self.c,"beam",expected_count=1)["new_property_leaves"],1)

    def test_extra_refused(self):
        add(self.c,self.psid,"OtherProperty")
        with self.assertRaises(ValueError):
            audit(self.b,self.c,"beam")

    def test_wrong_source_refused(self):
        add(self.c,self.psid)
        p=self.c.by_guid(self.psid)
        p.HasProperties[0].NominalValue=self.c.create_entity("IfcText","partition_element_record_bbox")
        with self.assertRaises(ValueError):
            audit(self.b,self.c,"beam")

    def test_unrelated_graph_change_refused(self):
        add(self.c,self.psid)
        self.c.by_guid(self.bguid).Name="changed"
        with self.assertRaises(ValueError):
            audit(self.b,self.c,"beam")

    def test_shared_leaf_refused(self):
        leaf=add(self.c,self.psid)
        self.c.create_entity("IfcPropertySet",GlobalId=ifcopenshell.guid.new(),Name="Other",HasProperties=[leaf])
        with self.assertRaises(ValueError):
            audit(self.b,self.c,"beam")

    def test_wrong_reason_refused(self):
        add(self.c,self.psid,value="not_an_allowed_reason")
        with self.assertRaises(ValueError):
            audit(self.b,self.c,"beam")

class TestAreaAudit(unittest.TestCase):
    @staticmethod
    def fixture():
        b=ifcopenshell.file(schema="IFC4")
        missing=[]
        for i in range(116):
            leaf=b.create_entity("IfcPropertySingleValue",Name="Reference",NominalValue=b.create_entity("IfcText",str(i)))
            pset=b.create_entity("IfcPropertySet",GlobalId=ifcopenshell.guid.new(),Name="Pset_SpaceCommon",HasProperties=[leaf])
            space=b.create_entity("IfcSpace",GlobalId=ifcopenshell.guid.new(),Name=str(i))
            b.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[space],RelatingPropertyDefinition=pset)
            if i<91:
                pset.HasProperties+=(b.create_entity("IfcPropertySingleValue",Name="IsExternal",NominalValue=b.create_entity("IfcBoolean",False)),)
            else:
                missing.append(pset.GlobalId)
        c=ifcopenshell.file.from_string(b.to_string())
        for psid in missing:
            pset=c.by_guid(psid)
            pset.HasProperties+=(c.create_entity("IfcPropertySingleValue",Name="IsExternal",NominalValue=c.create_entity("IfcBoolean",False)),)
        return b,c,missing

    def test_area_exact_25_missing_only(self):
        b,c,_=self.fixture()
        self.assertEqual(audit(b,c,"area",expected_count=25)["new_property_leaves"],25)

    def test_area_non_internal_refused(self):
        b,c,missing=self.fixture()
        c.by_guid(missing[-1]).HasProperties[-1].NominalValue=c.create_entity("IfcBoolean",True)
        with self.assertRaises(ValueError):
            audit(b,c,"area",expected_count=25)

    def test_area_wrong_type_refused(self):
        b,c,missing=self.fixture()
        c.by_guid(missing[-1]).HasProperties[-1].NominalValue=c.create_entity("IfcText","false")
        with self.assertRaises(ValueError):
            audit(b,c,"area",expected_count=25)

if __name__=="__main__":
    unittest.main()
