import copy
import unittest
import audit_m19_alternative_source as a

class CurrentTest(unittest.TestCase):
 def setUp(self):
  self.pin='a'*64;self.roots={1}
  self.rows=[{'kind':'header','model_sha256':self.pin,'roots':[1],'saved':2024,'layout':2024,'coordinate_frame':'world_feet','hermite_switch':True,'nurbs_switch':True,'details':[1,2,3]}]
  for ch in (102,103):
   self.rows.append({'kind':'owner','owner':1,'channel':ch,'status':'complete_bounded_graph','diagnostic':None,'owner_sha':'b'*64,
    'shape_objects':[{'index':10,'class':'Geometry'}] if ch==103 else []})
  for detail in (1,2,3):
   self.rows += [
    {'kind':'carrier','root':1,'detail':detail,'owner':1,'carrier':10,'class':'Geometry','owner_sha':'b'*64,'transform':[[1,0,0,0]],'hidden':False,'filtered':False,'face_count':1,'faces':[{'face_index':11,'tag':2}]},
    {'kind':'selection','root':1,'detail':detail,'root_sha':'b'*64,'selected_carriers':1,'complete_candidate':False,'diagnostics':['source trim refusal'],'traversal_diagnostics':[],'unbounded':0,'empty_trim':0,'primitives':[],
      'alternate_routes':[{'name':n,'selected':[]} for n in ('include_hidden','include_filtered','rendered_assets')]}
   ]
 def audit(self,r=None):return a.current(self.rows if r is None else r,self.pin,self.roots)
 def test_positive(self):
  x=self.audit();self.assertTrue(x['all_selected_details_identical_per_root']);self.assertEqual(x['complete_candidate_occurrences'],0)
 def test_missing_detail(self):
  with self.assertRaises(ValueError):self.audit(self.rows[:-1])
 def test_owner_digest(self):
  r=copy.deepcopy(self.rows);r[3]['owner_sha']='c'*64
  with self.assertRaises(ValueError):self.audit(r)
 def test_hidden_standard(self):
  r=copy.deepcopy(self.rows);r[3]['hidden']=True
  with self.assertRaises(ValueError):self.audit(r)
 def test_extra_route_wrong_classification(self):
  r=copy.deepcopy(self.rows);r[4]['alternate_routes'][0]['selected']=[{'owner':1,'carrier':10,'hidden':False,'filtered':False,'is_standard_carrier':False}]
  with self.assertRaises(ValueError):self.audit(r)
 def test_scope_pin(self):
  r=copy.deepcopy(self.rows);r[0]['model_sha256']='d'*64
  with self.assertRaises(ValueError):self.audit(r)
 def test_visible_detail_transform_changes_are_not_equivalent(self):
  r=copy.deepcopy(self.rows);r[5]['transform']=[[1,0,0,1]]
  self.assertFalse(self.audit(r)['all_selected_details_identical_per_root'])
 def test_unexplained_refusal(self):
  r=copy.deepcopy(self.rows);r[4]['diagnostics']=[]
  with self.assertRaises(ValueError):self.audit(r)
if __name__=='__main__':unittest.main()
