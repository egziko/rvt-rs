import unittest
from audit_m23_mep_classes import own
class OwnEvidenceTests(unittest.TestCase):
    def test_source_owner_required(self):
        p={1:[dict(source_element_id=2,name="IfcExportAs",kind="shared",value="IfcPipeFittingType")]}
        self.assertIsNone(own(p,1,"IfcExportAs","shared"))
    def test_no_conflicting_shared_definition(self):
        records=[dict(source_element_id=1,name="IfcExportAs",kind="shared",value=x) for x in ["IfcPipeFittingType","IfcFilterType"]]
        self.assertIsNone(own({1:records},1,"IfcExportAs","shared"))
    def test_blank_differs_from_missing(self):
        p={1:[dict(source_element_id=1,name="IfcExportAs",kind="shared",value="")]}
        self.assertEqual(own(p,1,"IfcExportAs","shared"),"")
        self.assertIsNone(own(p,1,"IfcExportType","shared"))
    def test_kind_required(self):
        p={1:[dict(source_element_id=1,name="IfcExportAs",kind="family",value="IfcPipeFittingType")]}
        self.assertIsNone(own(p,1,"IfcExportAs","shared"))
if __name__=="__main__":unittest.main()
