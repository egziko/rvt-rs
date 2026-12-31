import copy, unittest
import ifcopenshell, ifcopenshell.guid
from audit_m22_upstream_combined import combined_graph, diag_expected

def fixture():
    b=ifcopenshell.file(schema="IFC4")
    def pset(o,name,prop,val):
        p=b.create_entity("IfcPropertySet",GlobalId=ifcopenshell.guid.new(),Name=name,
            HasProperties=[b.create_entity("IfcPropertySingleValue",Name=prop,NominalValue=b.create_entity("IfcText",val))])
        b.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[o],RelatingPropertyDefinition=p)
        return p.GlobalId
    a=b.create_entity("IfcSpace",GlobalId=ifcopenshell.guid.new(),Name="a")
    be=b.create_entity("IfcBeam",GlobalId=ifcopenshell.guid.new(),Name="b",Tag="21")
    ap=pset(a,"Pset_SpaceCommon","Reference","A")
    bp=pset(be,"RvtElementRecordGeometry","BodySource","partition_beam_axis")
    c=ifcopenshell.file.from_string(b.to_string())
    for pg,n,t,v in [(ap,"IsExternal","IfcBoolean",False),(bp,"SavedMeshRefusal","IfcText","open_mesh_does_not_cover_the_beam")]:
        p=c.by_guid(pg);p.HasProperties+=(c.create_entity("IfcPropertySingleValue",Name=n,NominalValue=c.create_entity(t,v)),)
    return b,c,ap,bp

class Tests(unittest.TestCase):
 def test_combined(self):
  b,c,ap,bp=fixture();r,d=combined_graph(b,c,1)
  self.assertEqual((r["added_area_isexternal"],r["new_beam_refusals"]),(1,1))
  self.assertEqual(d[(21,"IFCBEAM","open_mesh_does_not_cover_the_beam")],1)
 def test_extra(self):
  b,c,ap,bp=fixture();p=c.by_guid(bp)
  p.HasProperties+=(c.create_entity("IfcPropertySingleValue",Name="Unexpected",NominalValue=c.create_entity("IfcText","x")),)
  with self.assertRaises(ValueError):combined_graph(b,c,1)
 def test_wrong_area_type(self):
  b,c,ap,bp=fixture();c.by_guid(ap).HasProperties[-1].NominalValue=c.create_entity("IfcBoolean",True)
  with self.assertRaises(ValueError):combined_graph(b,c,1)
 def test_missing_beam_owner_tag(self):
  b,c,ap,bp=fixture();c.by_type("IfcBeam")[0].Tag=None
  with self.assertRaises(ValueError):combined_graph(b,c,1)
 def test_diag(self):
  b,c,ap,bp=fixture();r,d=combined_graph(b,c,1)
  old={"decoded":{"parameter_value_count":12},"exported":{"saved_mesh_refusals":{"old":3},"building_elements":4},
       "export_decisions":{"cap_per_reason":5,"dropped":0,"reasons":{},"entries":[]}}
  new=copy.deepcopy(old);new["decoded"]["parameter_value_count"]+=1
  new["exported"]["saved_mesh_refusals"]["open_mesh_does_not_cover_the_beam"]=1
  new["export_decisions"]["reasons"]["saved_mesh_not_used"]={"stage":"body_left_as_box","total":1,"recorded":1,"dropped":0}
  new["export_decisions"]["entries"].append({"stage":"body_left_as_box","reason":"saved_mesh_not_used","element_id":21,"class":"IFCBEAM","detail":"open_mesh_does_not_cover_the_beam"})
  self.assertTrue(diag_expected(old,new,r,d))
  new["exported"]["building_elements"]+=1
  with self.assertRaises(ValueError):diag_expected(old,new,r,d)
 def test_shared_pset(self):
  b,c,ap,bp=fixture();c.create_entity("IfcRelDefinesByProperties",GlobalId=ifcopenshell.guid.new(),RelatedObjects=[c.by_type("IfcBeam")[0]],RelatingPropertyDefinition=c.by_guid(bp))
  with self.assertRaises(ValueError):combined_graph(b,c,1)
if __name__=="__main__":unittest.main()
