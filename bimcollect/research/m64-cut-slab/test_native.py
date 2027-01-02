"""Actual graph mutations must refuse the selected source-only proof."""
from pathlib import Path
import argparse,json
from audit_native import audit

def row(rows,c,ch=102):
 v=[r for r in rows if r['class']==c and r['channel']==ch and (c!='Floor' or any(o['class']=='CutoutSketchGStep' for o in r['objects']))];assert len(v)==1;return v[0]
def floor_graphics(rows):
 i=row(rows,'Floor')['id'];return next(r for r in rows if r['id']==i and r['channel']==103)
def cut_sketch(rows):
 o=row(rows,'Opening')['objects'][0]['fields'];i=o['m_sketchId']['m_id']['m_id64'];return next(r for r in rows if r['id']==i and r['channel']==102)
def ob(r,c):return next(o for o in r['objects'] if o['class']==c)['fields']
def ghost(r):return next(o['fields'] for o in r['objects'] if o['class']=='Face' and o['fields']['m_pFirstLoop']['pointer_token']==0)
def change(f,k,v):f[k]=v

def test(args):
 controls={
 'wrong_root_owner':lambda r:change(ob(row(r,'Floor'),'Floor')['m_id']['m_id'],'m_id64',999),
 'wrong_floor_type':lambda r:change(ob(row(r,'Floor'),'Floor')['m_floorAttributesId']['m_id'],'m_id64',999),
 'owner_demolished':lambda r:change(ob(row(r,'Floor'),'Floor')['m_demolishedPhaseId']['m_id'],'m_id64',200),
 'owner_phase_conflict':lambda r:change(ob(row(r,'Floor'),'Floor')['m_createdPhaseId']['m_id'],'m_id64',1),
 'owner_design_conflict':lambda r:change(ob(row(r,'Floor'),'Floor')['m_designOptionId']['m_id'],'m_id64',1),
 'owner_view_conflict':lambda r:change(ob(row(r,'Floor'),'Floor')['m_ownerDBViewId']['m_id'],'m_id64',1),
 'owner_depth_changed':lambda r:change(ob(row(r,'Floor'),'Floor'),'m_top',10.),
 'unknown_adjustment':lambda r:ob(row(r,'Floor'),'GeomStepList')['m_bRepAdjustGList'].append(ob(row(r,'Floor'),'GeomStepList')['m_bRepAdjustGList'][0]),
 'cut_not_boolean':lambda r:change(ob(row(r,'Floor'),'CutoutSketchGStep'),'m_isTrueBoolean',False),
 'cut_not_project':lambda r:change(ob(row(r,'Floor'),'CutoutSketchGStep'),'m_isProjectOpening',False),
 'cut_opening_mismatch':lambda r:change(ob(row(r,'Floor'),'CutoutSketchGStep')['m_userId']['m_id'],'m_id64',999),
 'cut_profile_mismatch':lambda r:change(ob(row(r,'Floor'),'CutoutSketchGStep')['m_sketchId']['m_id'],'m_id64',999),
 'non_dormant_shape_edit':lambda r:change(ob(row(r,'Floor'),'SlabShapeEditGStep'),'m_dormant',False),
 'bad_snapshot':lambda r:change(ob(row(r,'Floor'),'SnapshotData'),'m_valid',False),
 'bad_snapshot_complete':lambda r:change(ob(row(r,'Floor'),'GeometryTopology'),'m_complete',False),
 'bad_snapshot_edge_history':lambda r:ob(row(r,'Floor'),'GeometryTopology')['m_faces'][0]['m_edges'].__setitem__(1,999),
 'form_history_changed':lambda r:ob(row(r,'Floor'),'ExtrusionGStep')['m_faceHistTable'][0]['m_faceHist']['m_keys'].__setitem__(0,999),
 'cut_history_changed':lambda r:ob(row(r,'Floor'),'CutoutSketchGStep')['m_faceHistTable'][6]['m_faceHist']['m_keys'].__setitem__(0,999),
 'history_edge_duplicate':lambda r:ob(row(r,'Floor'),'CutoutSketchGStep')['m_edgeHistTable'].append(ob(row(r,'Floor'),'CutoutSketchGStep')['m_edgeHistTable'][0]),
 'wrong_reciprocal_host':lambda r:change(ob(row(r,'Opening'),'Opening')['m_hostId']['m_id'],'m_id64',999),
 'wrong_reciprocal_sketch':lambda r:change(ob(row(r,'Opening'),'Opening')['m_sketchId']['m_id'],'m_id64',999),
 'wrong_reciprocal_sketch_owner':lambda r:change(ob(cut_sketch(r),'VarSketch')['m_userId']['m_id'],'m_id64',999),
 'opening_duplicate_profile_pointer':lambda r:ob(cut_sketch(r),'VarSketch')['m_absorbedCurves'].__setitem__(0,ob(cut_sketch(r),'VarSketch')['m_absorbedCurves'][1]),
 'opening_profile_partial_depth':lambda r:ob(cut_sketch(r),'GLine')['m_origin'].__setitem__(2,8.5),
 'opening_changed_boundary':lambda r:ob(cut_sketch(r),'GLine')['m_origin'].__setitem__(0,3.5),
 'opening_profile_map_mismatch':lambda r:change(ob(cut_sketch(r),'VarSketch')['m_curveObjIdxMap'][0],'second',1),
 'opening_curve_user_data':lambda r:change(ob(cut_sketch(r),'CurveElemData')['m_oUserData'],'pointer_token',999),
 'opening_wire_not_full_depth':lambda r:ob(row(r,'Opening'),'Opening')['m_oRectOpeningData'].__setitem__('pointer_token',999),
 'layer_width_changed':lambda r:change(ob(row(r,'FloorAttributes'),'CompoundStructure')['m_layers'][0],'m_layerWidth',2.),
 'layer_variable':lambda r:change(ob(row(r,'FloorAttributes'),'CompoundStructure'),'m_variableLayerIdx',0),
 'wrong_graphic_owner':lambda r:change(ob(floor_graphics(r),'GElement'),'m_elementId',999),
 'graphics_extra_carrier':lambda r:ob(floor_graphics(r),'GElement')['m_subNodes'].append(ob(floor_graphics(r),'GElement')['m_subNodes'][0]),
 'graphics_bad_pointer':lambda r:change(ob(floor_graphics(r),'Geometry')['m_pEdges'][0],'offset',999),
 'graphics_extra_face':lambda r:ob(floor_graphics(r),'Geometry')['m_pFaces'].append(ob(floor_graphics(r),'Geometry')['m_pFaces'][0]),
 'graphics_open_loop':lambda r:change(ob(floor_graphics(r),'EdgeLoop'),'m_open',True),
 'graphics_broken_adjacency':lambda r:change(ob(floor_graphics(r),'Edge')['m_prev'][0],'pointer_token',999),
 'graphics_plane_shift':lambda r:ob(floor_graphics(r),'Plane')['m_origin'].__setitem__(0,0.01),
 'graphics_edge_uv_shift':lambda r:ob(floor_graphics(r),'Edge')['m_firstAndLastEdgePnts'][0]['uv'][0].__setitem__(0,0.01),
 'graphics_interior_edge_station':lambda r:ob(floor_graphics(r),'Edge')['m_interiorEdgePnts'].append({'uv':[[0,0],[0,0]]}),
 'graphics_hidden_ghost':lambda r:change(ghost(floor_graphics(r))['m_GInfo'],'m_flags',0),
 'graphics_changed_guid':lambda r:change(floor_graphics(r),'default_guid','not current'),
 }
 assert audit(args)['source_complete_records']==14
 refused=[]
 for label,mutate in controls.items():
  try:audit(args,mutate)
  except (AssertionError,KeyError,RuntimeError,IndexError,ValueError) as e:refused.append(label)
  else:raise AssertionError('mutation accepted: '+label)
 return {'positive_actual_graph_proof':1,'source_mutations_refused':len(refused),'labels':refused}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--ifc',required=True,type=Path);p.add_argument('--graphs',required=True,type=Path);print(json.dumps(test(p.parse_args()),indent=2))
