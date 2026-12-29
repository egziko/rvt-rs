import copy
import unittest
from verify_m9_views import measure,verify,compare


def catalog():
    crop={'x_min':0.0,'x_max':4.0,'y_min':-1.0,'y_max':3.0,'z_min':-1.0,'z_max':1.0,'active':{k:True for k in ('x_min','x_max','y_min','y_max','z_min','z_max')}}
    return {'views':[{'id':1,'kind':'plan','name':'Main','viewer':{'crop':crop}},{'id':2,'kind':'sheet','name':'Sheet','sheet_number':'A1'}], 'sheets':[{'id':2,'name':'Sheet','number':'A1','viewport_ids':[3]}], 'viewports':[{'id':3,'sheet_id':2,'view_id':1,'center':[1.02,2.01],'crop':crop,'scale':0.01,'orientation':0,'offset':[1.0,2.0,0.0]}]}

def versioned_sample(raw):
    from verify_m9_views import projected_rectangle
    c=copy.deepcopy(raw);v={r['id']:r for r in raw['views']};s={r['id']:r for r in raw['sheets']};p={r['id']:r for r in raw['viewports']}
    for r in c['sheets']:r['viewport_ids']=sorted(i for i,x in p.items() if x['sheet_id']==r['id'])
    states={};rects={};withheld=0
    for r in c['viewports']:
        status,rect=projected_rectangle(r,v,s);states[str(r['id'])]=status
        old=r['center'];r['center']=rect['center'] if rect else None
        if rect:rects[str(r['id'])]={**rect,'units':'ft_on_sheet','not_printed_viewport_extent':True}
        withheld+=int(old is not None and rect is None)
    placed=[(i,r) for i,r in p.items() if r['sheet_id'] is not None]
    c.update(schema_version=1,source_release=2024,layout_release=2024,source_units={'model_length':'ft','sheet_length':'ft','drawing_scale':'reciprocal_denominator','direction_vectors':'dimensionless','element_id':'u64_json_integer'},
      limitations=['no_exact_printed_sheet_annotation_title_block_size_or_geometry','no_view_specific_visibility_graphics_filters_or_element_membership'],plan_generated_level_ids={},
      diagnostics={'view_count':len(v),'sheet_count':len(s),'viewport_count':len(p),'placed_viewport_count':len(placed),'legacy_centers_withheld':withheld,
          'placed_viewports_without_catalog_view':[i for i,r in placed if r['view_id'] not in v],'placed_viewports_without_catalog_sheet':[i for i,r in placed if r['sheet_id'] not in s],
          'selected_records_emitted':3,'complete_graph_records':3,'unsupported_graph_records':0,'current_records_outside_route':0,'refused_graph_ids':[],'unread_partitions':[],'routed_to_unread_partitions':[],'selected_ids_without_records':[]},
      sheet_layout={'placed_membership_source':'Viewport.m_ownerDBViewId','native_sheet_viewport_ids':{str(i):row['viewport_ids'] for i,row in s.items()},'layout_status_by_viewport':states,'crop_rectangles_by_viewport':rects,'legacy_centers_withheld':withheld,'annotation_crop_by_view':{str(i):{'active':None,'margins':None} for i,r in v.items() if r.get('viewer') is not None}})
    return c

class CatalogTests(unittest.TestCase):
    def test_measure_center(self):
        c=measure(catalog());self.assertEqual(c['counts']['unrotated_center_formula_verified'],1)
    def test_center_refused_wrong(self):
        c=catalog();c['viewports'][0]['center']=[1.02,2.02];self.assertRaises(AssertionError,measure,c)
    def test_duplicate_native_refused(self):
        c=catalog();c['views'][0]['id']=2;self.assertRaises(AssertionError,measure,c)
    def test_missing_owner_is_reported(self):
        c=catalog();c['viewports'][0]['sheet_id']=999;self.assertEqual(measure(c)['relationship_diagnostics']['viewport_sheet_missing'],1)
    def test_legacy_raw_field_change_refused(self):
        c=catalog();d=copy.deepcopy(c);d['views'][0]['name']='Different';self.assertRaises(AssertionError,compare,c,d)
    def test_membership_repair_requires_owner(self):
        c=catalog();d=copy.deepcopy(c);c['sheets'][0]['viewport_ids']=[];self.assertEqual(compare(c,d,allow_membership=True),{'sheet_membership_changes':1})
        d['sheets'][0]['viewport_ids']=[9];self.assertRaises(AssertionError,compare,c,d,allow_membership=True)
    def test_versioned_owner_and_rotation(self):
        raw=catalog();raw['sheets'][0]['viewport_ids']=[99];raw['viewports'][0]['orientation']=1;raw['viewports'][0]['center']=None
        report=versioned_sample(raw);self.assertEqual(report['viewports'][0]['center'],[1.01,1.98]);self.assertEqual(verify(raw,raw,report)['turned_crop_rectangles'],1)
    def test_versioned_wrong_rect_refused(self):
        raw=catalog();report=versioned_sample(raw);report['sheet_layout']['crop_rectangles_by_viewport']['3']['bounds_xyxy'][0]=-99
        self.assertRaises(AssertionError,verify,raw,raw,report)
    def test_versioned_wrong_diagnostics_refused(self):
        raw=catalog();report=versioned_sample(raw);report['diagnostics']['view_count']=5
        self.assertRaises(AssertionError,verify,raw,raw,report)
    def test_versioned_inactive_crop_refuses_center(self):
        raw=catalog();raw['viewports'][0]['crop']['active']['x_max']=False;raw['views'][0]['viewer']['crop']['active']['x_max']=False
        report=versioned_sample(raw);self.assertIsNone(report['viewports'][0]['center']);self.assertEqual(verify(raw,raw,report)['legacy_centers_withheld'],1)
if __name__=='__main__':unittest.main()
