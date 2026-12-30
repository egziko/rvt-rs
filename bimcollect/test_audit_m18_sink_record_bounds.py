"""M18 exact raw selected-frame and draw-pose validation controls."""
import unittest
import numpy as np
import audit_m18_sink_record_bounds as a

def frame(offset=10):
    return dict(source_stream="Partitions/1",offset=offset,bbox_feet=[0.,1.,2.,3.,4.,5.],
                is_exported_instance=True,type_ref=4)
def prov(offset=10):
    return dict(carrier="partition_element_record_first_prologue",class_name="FamilyInstance",builtin_category=-2001160,
                stream="Partitions/1",offset=offset,record_offset=offset,
                value_sources=[dict(reader="selected_frame",rule="selected",stream="Partitions/1",offset=offset)])
def row(*frames):
    return dict(placed_raw_frames=len(frames),all_frames=len(frames),frames=frames)
class Tests(unittest.TestCase):
    def test_exact_raw_selected_frame_not_first(self):
        b,selected=a.checked_box(row(frame(20),frame(10)),prov())
        self.assertEqual(selected["offset"],10)
        self.assertEqual(len(b),6)
    def test_ambiguous_raw_byte_location(self):
        with self.assertRaises(ValueError):a.checked_box(row(frame(10),frame(10)),prov())
    def test_missing_selected_frame(self):
        with self.assertRaises(ValueError):a.checked_box(row(frame(20)),prov())
    def test_wrong_class_or_category(self):
        p=prov();p["builtin_category"]=-2000011
        with self.assertRaises(ValueError):a.checked_box(row(frame()),p)
    def test_mismatched_emit_frame(self):
        p=prov();p["record_offset"]=12
        with self.assertRaises(ValueError):a.checked_box(row(frame()),p)
    def test_nonpositive_bbox_rejected(self):
        b=frame();b["bbox_feet"][-1]=1.
        with self.assertRaises(ValueError):a.checked_box(row(b),prov())
    def test_valid_pose(self):
        r={"owner_sha256":"a"*64,"draw_poses":[{"basis":np.eye(3).tolist(),"origin_feet":[0.,0.,0.]}]}
        self.assertEqual(len(a.checked_poses(r)),1)
    def test_nonrigid_pose_rejected(self):
        r={"owner_sha256":"a"*64,"draw_poses":[{"basis":(np.eye(3)*2.).tolist(),"origin_feet":[0.,0.,0.]}]}
        with self.assertRaises(ValueError):a.checked_poses(r)
if __name__=="__main__":unittest.main()

