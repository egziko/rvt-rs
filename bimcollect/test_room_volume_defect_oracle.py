import unittest
import ifcopenshell

from test_room_prism_oracle import model_and_room
from room_volume_defect_oracle import (
    DEFECTIVE_ROOM_EXPORTER, GROSS_VOLUME_KEY, NET_VOLUME_KEY,
    is_documented_defective_room_gross_volume,
)


def control(*, gross=7000.0, exporter=DEFECTIVE_ROOM_EXPORTER,
            explicit=False, volume_prefix=None, with_net=False, duplicate=False, **kwargs):
    f,e,u=model_and_room(**kwargs)
    f.header.file_name.originating_system=exporter
    vunit=f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE", Prefix=volume_prefix)
    u["VOLUMEUNIT"]=vunit
    q=f.create_entity("IfcQuantityVolume", Name="GrossVolume", VolumeValue=gross,
                      Unit=vunit if explicit else None)
    added=[q]
    if duplicate:
        added.append(f.create_entity("IfcQuantityVolume", Name="GrossVolume", VolumeValue=gross))
    if with_net:
        added.append(f.create_entity("IfcQuantityVolume", Name="NetVolume", VolumeValue=7.0))
    prop=f.create_entity("IfcElementQuantity", GlobalId=ifcopenshell.guid.new(),
                         Name=GROSS_VOLUME_KEY[0], Quantities=added)
    f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(),
                    RelatedObjects=[e], RelatingPropertyDefinition=prop)
    return f,e,u


class LegacyGrossVolumeDefectTest(unittest.TestCase):
    def checked(self, **kwargs):
        f,e,u=control(**kwargs)
        return is_documented_defective_room_gross_volume(f,e,GROSS_VOLUME_KEY,u)

    def test_exact_ratio_with_project_or_explicit_unit(self):
        self.assertTrue(self.checked())
        self.assertTrue(self.checked(explicit=True))

    def test_correct_normal_value_never_excluded(self):
        self.assertFalse(self.checked(gross=7.0))
        self.assertFalse(self.checked(gross=6999.0))

    def test_wrong_exporter_or_units(self):
        self.assertFalse(self.checked(exporter="other"))
        self.assertFalse(self.checked(volume_prefix="MILLI"))

    def test_ambiguous_or_net_present(self):
        self.assertFalse(self.checked(duplicate=True))
        self.assertFalse(self.checked(with_net=True))

    def test_other_field_never_excluded(self):
        f,e,u=control()
        self.assertFalse(is_documented_defective_room_gross_volume(f,e,NET_VOLUME_KEY,u))

    def test_unknown_or_nonprismatic_geometry(self):
        for kw in ({"mapped": True, "mapped_scale": 2.0}, {"multiple": True},
                   {"direction": (.1,0.,1.)},
                   {"polygon": [(0,0),(2000,0),(2000,3000),(0,3000)]}):
            with self.subTest(**kw):
                self.assertFalse(self.checked(**kw))


if __name__=="__main__":
    unittest.main()
