"""Synthetic source-role and protocol controls for the M14 research bridge."""
import copy
import collections
import math
import struct
import unittest
import numpy as np
from audit_m14_generator_conformance import (
    coherent_local, independent_strip, inputs, mesh, noncollapsed_analytic,
    protocol, strip_coverage, transform,
)

def report(side=1):
    p=[0.,0.,1.]
    arc={"center":[0.,0.,0.],"x":[1.,0.,0.],"y":[0.,1.,0.],
         "angle":[0.,math.pi/2],"radius":[1.]}
    u=[0.,0.5,1.];v=[0.,1.]
    nodes=[]
    for t in u:
        ap=[math.cos(t*math.pi/2),math.sin(t*math.pi/2),0.]
        for i,b in enumerate(v):
            nodes.append({"uv":[t,b],"xyz":([p,ap] if side==1 else [ap,p])[i]})
    return {"null_side":side,"pointer_hex":"00000000","point_hex":struct.pack("<ddd",*p).hex(),
            "point":p,"max_formula_disagreement_feet":0.,"partner_start":100,"partner_end":500,
            "arc_bytes":{k:{"values":v,"body_offsets":[120+i*32]} for i,(k,v) in enumerate(arc.items())},
            "u":u,"v":v,"independent_nodes":nodes}

def repmesh(nodes):
    return {"vertices":nodes.tolist(),"triangles":[[0,k,k+1] for k in range(1,len(nodes)-1)]}

def model_rows():
    r=report();nodes=independent_strip(r)
    common={"root":7,"source_owner":7,"carrier_index":1}
    source={"root":7,"source_owner":7,"object_index":1,"kind":"carrier","class":"Geometry",
            "owner_identity":{"element_id":7},"owner_status":"complete_bounded_graph",
            "hidden":False,"filtered":False,"transform_finite":True,"world_transform":np.eye(4).tolist()}
    rows=[source,{"kind":"selection","root":7,"identity":{"element_id":7},
                  "status":"complete_bounded_graph","diagnostic":None,"traversal_diagnostics":[]}]
    for tag,me in ((10,repmesh(nodes)),(11,{"vertices":[[0.,0.,0.],[1.,0.,0.],[0.,-1.,0.]],"triangles":[[0,1,2]]})):
        k={**common,"face_tag":tag,"face_index":100+tag}
        rows.extend([{**k,"kind":"ordinary_mesh",**me},{**k,"kind":"local_face","mesh":me},
            {**k,"kind":"analytic_face","surface_class":"RuledSurf","surface_fields":
             {"m_pProfileCurve1":{"pointer_token":1},"m_pProfileCurve2":{"pointer_token":2}}}])
    rows.append({**common,"kind":"collapsed_profile","face_tag":10,"face_index":110,
                 "report":r,"refusal":None})
    return rows

class BridgeTests(unittest.TestCase):
    def test_rectangular_native_source_both_pole_sides(self):
        for side in (1,2):
            nodes=independent_strip(report(side))
            actual=mesh(repmesh(nodes))
            self.assertTrue(strip_coverage(nodes,actual))
            actual[0,0,0]+=0.001
            self.assertFalse(strip_coverage(nodes,actual))

    def test_refuse_ambiguous_raw_arc_and_bad_bytes(self):
        r=report();r["arc_bytes"]["center"]["body_offsets"].append(125)
        with self.assertRaisesRegex(ValueError,"nonunique"):
            independent_strip(r)
        r=report();r["point_hex"]="00"*24
        with self.assertRaisesRegex(ValueError,"point mismatch"):
            independent_strip(r)

    def test_refuse_wrong_independent_nodes_and_multiple_generator_spans(self):
        r=report();r["independent_nodes"][2]["xyz"]=[1.,1.,1.]
        with self.assertRaisesRegex(ValueError,"node mismatch"):
            independent_strip(r)
        r=report();r["v"]=[0.,0.5,1.]
        with self.assertRaisesRegex(ValueError,"generator span"):
            independent_strip(r)

    def test_placed_triangle_permutation_allowed_not_coordinate_motion(self):
        n=mesh(repmesh(independent_strip(report())))
        tf=np.eye(4);tf[0,3]=5.;tf[1,3]=7.
        p=(n@tf[:3,:3].T+tf[:3,3])[:,::-1,:]
        self.assertTrue(coherent_local(n,p,tf))
        p[0,0,2]+=0.01
        self.assertFalse(coherent_local(n,p,tf))

    def test_exact_source_roles_and_roundtrip_protocol(self):
        stats=collections.Counter()
        parts=list(inputs(model_rows(),7,stats))
        self.assertEqual(stats["observed_collapsed_source_faces"],1)
        self.assertEqual(stats["verified_collapsed_source_faces"],1)
        self.assertEqual(stats["verified_neighbor_source_faces"],1)
        self.assertEqual(stats["carriers_with_both_roles"],1)
        self.assertEqual(len(parts),1)
        self.assertEqual([row[0] for row in parts[0]],["c","n"])
        txt=protocol(parts[0])
        self.assertTrue(txt.startswith("m14-generator-conformance-v1 units=ft\n"))
        self.assertEqual(len(txt.splitlines()),4)

    def test_ineligible_owner_and_ambiguous_occurrence_do_not_get_roles(self):
        rows=model_rows()
        rows[0]["hidden"]=True
        self.assertEqual(list(inputs(rows,7)),[])
        rows=model_rows();rows.append(copy.deepcopy(rows[0]))
        self.assertEqual(list(inputs(rows,7)),[])

    def test_wrong_neighbor_type_and_unverified_placed_mesh_refused(self):
        rows=model_rows()
        a=next(x for x in rows if x["kind"]=="analytic_face" and x["face_tag"]==11)
        a["surface_fields"]["m_pProfileCurve1"]["pointer_token"]=0
        self.assertFalse(noncollapsed_analytic(a))
        self.assertEqual(list(inputs(rows,7)),[])
        rows=model_rows()
        c=next(x for x in rows if x["kind"]=="ordinary_mesh" and x["face_tag"]==10)
        c["vertices"][0][0]+=0.01
        # Deep separate copy: source mesh must not be changed by editor sharing.
        l=next(x for x in rows if x["kind"]=="local_face" and x["face_tag"]==10)
        l["mesh"]=repmesh(independent_strip(report()))
        self.assertEqual(list(inputs(rows,7)),[])

    def test_bad_mesh_indexes_and_transform_refused(self):
        with self.assertRaises(ValueError):
            mesh({"vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,2.0]]})
        a=model_rows()[0];a["world_transform"][0][0]=2
        with self.assertRaisesRegex(ValueError,"nonrigid"):
            transform(a)

if __name__=="__main__":
    unittest.main()

