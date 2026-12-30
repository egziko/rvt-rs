import unittest
from fractions import Fraction
from collections import defaultdict
from audit_m16_sliver_area import (
    FT, dyadic_grid, cross, norm_scaled, mesh_stats, owner_group, Accumulator,
    body_routes, histogram, point_micrometers_from_feet, owners, audit, merge_summaries,
)


def step(points):
    return [point_micrometers_from_feet(p) for p in points]


class SliverAreaTests(unittest.TestCase):
    def test_exact_dyadic_cross(self):
        points=[(1.,2.,3.),(1.5,2.,3.),(1.,2.25,3.)]
        g,d=dyadic_grid(points)
        c=cross(*g)
        self.assertEqual([Fraction(v,d*d) for v in c],[0,0,Fraction(1,8)])
        self.assertEqual(norm_scaled(c,d*d,0.5),1/16)

    def test_rounding_collapse_and_supported_edges(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,1e-7,0.),(0.,1.,0.)]
        counts,measures,bounds=mesh_stats(p,step(p),[(1,2,3),(2,1,4)])
        self.assertEqual(counts["serialization_collapse"],1)
        self.assertEqual(counts["step_coordinate_collapse"],1)
        self.assertEqual(counts["metric_normal_acute"],1)
        for prefix in ("index","dyadic_position","step_position"):
            self.assertEqual(counts[prefix+"_faces_any_surviving_support"],1)
            self.assertEqual(counts[prefix+"_faces_any_opposite_winding_support"],1)
        exact=Fraction.from_float(1e-7)*FT**2/2
        self.assertEqual(bounds["lost_source_facet_area_l1_upper_m2"],exact)
        self.assertAlmostEqual(measures["source_nonzero_step_zero_area_m2"]["sum"],float(exact))

    def test_source_zero_not_lost(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,0.,0.),(0.,1.,0.)]
        counts,measures,bounds=mesh_stats(p,step(p),[(1,2,3),(2,1,4)])
        self.assertEqual(counts["prewriter_exact_zero"],1)
        self.assertEqual(counts["serialization_collapse"],0)
        self.assertEqual(measures["source_nonzero_step_zero_area_m2"]["count"],0)
        self.assertEqual(bounds["lost_source_facet_area_l1_upper_m2"],0)

    def test_alias_support_no_original_edge(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,1e-7,0.),(0.,2e-7,0.),(1.,0.,0.),(0.,1.,0.)]
        c,_,_=mesh_stats(p,step(p),[(1,2,3),(5,4,6)])
        self.assertEqual(c["index_faces_any_surviving_support"],0)
        self.assertEqual(c["dyadic_position_faces_any_surviving_support"],0)
        self.assertEqual(c["step_position_faces_any_surviving_support"],1)

    def test_exact_three_position_collinear(self):
        p=[(0.,0.,0.),(1.,1e-7,0.),(2.,0.,0.)]
        c,m,b=mesh_stats(p,step(p),[(1,2,3)])
        self.assertEqual(c["step_distinct_collinear"],1)
        self.assertGreater(m["source_nonzero_step_zero_area_m2"]["max"],0)

    def test_local_tetra_term_and_area_bound(self):
        p=[(0.,0.,0.),(0.,0.,1.),(1.,0.,1.),(0.,1e-7,1.)]
        c,m,b=mesh_stats(p,step(p),[(2,3,4)])
        exact=Fraction.from_float(1e-7)*FT**3/6
        self.assertEqual(b["sum_abs_lost_source_local_tetra_terms_m3"],exact)
        self.assertGreaterEqual(float(b["lost_source_facet_area_l1_upper_m2"]),
                                m["source_nonzero_step_zero_area_m2"]["sum"]*(1-1e-12))

    def test_missing_or_mismatch_rejected(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,1e-7,0.)]
        with self.assertRaises(ValueError):
            mesh_stats(p,[(0,0,0),(0,0,0),(0,0,0)],[(1,2,3)])
        with self.assertRaises(ValueError):
            mesh_stats(p,step(p),[(1,2,4)])
        q=[(0.,0.,0.),(1.,0.,0.),(0.,1.,0.)]
        with self.assertRaises(ValueError):
            mesh_stats(q,step(q),[(1,2,3)])

    def test_accumulator_exact_rational(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,1e-7,0.)]
        c,m,b=mesh_stats(p,step(p),[(1,2,3)])
        agg=Accumulator()
        agg.add(c,m,b);agg.add(c,m,b)
        r=agg.summary()
        self.assertEqual(r["counts"]["exact_step_zero"],2)
        self.assertEqual(r["counts"]["witnessed_face_sets"],2)
        self.assertEqual(Fraction(r["bounds"]["lost_source_facet_area_l1_upper_m2"]["exact_fraction"]),
                         2*b["lost_source_facet_area_l1_upper_m2"])
        self.assertEqual(r["measures"]["lost_area_fraction_of_witness_source_facet_sum"],1)
        self.assertEqual(sum(r["measures"]["source_nonzero_step_zero_area_m2"]["histogram"].values()),2)

    def test_merge_reports_preserves_totals_and_histogram(self):
        p=[(0.,0.,0.),(1.,0.,0.),(0.,1e-7,0.)]
        c,m,b=mesh_stats(p,step(p),[(1,2,3)])
        acc=Accumulator(); acc.add(c,m,b)
        r=merge_summaries([acc.summary(),acc.summary(),Accumulator().summary()])
        self.assertEqual(r["counts"]["exact_step_zero"],2)
        self.assertEqual(r["counts"]["witnessed_face_sets"],2)
        self.assertEqual(Fraction(r["bounds"]["lost_source_facet_area_l1_upper_m2"]["exact_fraction"]),
                         2*b["lost_source_facet_area_l1_upper_m2"])
        self.assertEqual(r["measures"]["source_nonzero_step_zero_area_m2"]["count"],2)
        self.assertEqual(sum(r["measures"]["source_nonzero_step_zero_area_m2"]["histogram"].values()),2)

    def test_shared_owner_group_count_once(self):
        routes={1:{10:{"direct"}},2:{10:{"mapped"}},3:{10:{"mapped"},20:{"mapped"}},4:{10:{"mapped","direct"}}}
        labels={10:("IfcPipeFitting","saved_graphics_mesh"),20:("IfcPipeFitting","saved_graphics_mesh")}
        self.assertEqual(owner_group(1,routes,labels),("IfcPipeFitting","direct","saved_graphics_mesh"))
        self.assertEqual(owner_group(2,routes,labels),("IfcPipeFitting","mapped","saved_graphics_mesh"))
        self.assertEqual(owner_group(3,routes,labels),("multiple_product_owners","mapped","multiple_product_owners"))
        self.assertEqual(owner_group(4,routes,labels),("IfcPipeFitting","direct+mapped","saved_graphics_mesh"))
        self.assertEqual(owner_group(5,routes,labels),("no_direct_or_mapped_body_owner","none","unknown"))


    def test_real_ifc_direct_and_mapped_owner(self):
        import ifcopenshell
        m=ifcopenshell.file(schema="IFC4")
        points=m.create_entity("IfcCartesianPointList3D",CoordList=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.)))
        mesh=m.create_entity("IfcTriangulatedFaceSet",Coordinates=points,Closed=None,CoordIndex=((1,2,3),))
        rep=m.create_entity("IfcShapeRepresentation",RepresentationIdentifier="Body",RepresentationType="Tessellation",Items=(mesh,))
        pdef=m.create_entity("IfcProductDefinitionShape",Representations=(rep,))
        direct=m.create_entity("IfcPipeFitting",GlobalId=ifcopenshell.guid.new(),Representation=pdef)
        own,labels=owners(m)
        self.assertEqual(owner_group(mesh.id(),own,labels),("IfcPipeFitting","direct","unknown"))
        origin=m.create_entity("IfcCartesianPoint",Coordinates=(0.,0.,0.))
        loc=m.create_entity("IfcAxis2Placement3D",Location=origin)
        xform=m.create_entity("IfcCartesianTransformationOperator3D",LocalOrigin=origin)
        mapping=m.create_entity("IfcRepresentationMap",MappingOrigin=loc,MappedRepresentation=rep)
        item=m.create_entity("IfcMappedItem",MappingSource=mapping,MappingTarget=xform)
        mrep=m.create_entity("IfcShapeRepresentation",RepresentationIdentifier="Body",RepresentationType="MappedRepresentation",Items=(item,))
        mdef=m.create_entity("IfcProductDefinitionShape",Representations=(mrep,))
        mapped=m.create_entity("IfcPipeFitting",GlobalId=ifcopenshell.guid.new(),Representation=mdef)
        own,labels=owners(m)
        self.assertEqual(owner_group(mesh.id(),own,labels),("multiple_product_owners","direct+mapped","multiple_product_owners"))
        self.assertEqual(own[mesh.id()][direct.id()],{"direct"})
        self.assertEqual(own[mesh.id()][mapped.id()],{"mapped"})

    def test_cli_artifact_and_complete_witness_gate(self):
        import tempfile, pathlib, struct
        body = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('test','',(''),(''),'','','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCCARTESIANPOINTLIST3D(((0.000000,0.000000,0.000000),(0.304800,0.000000,0.000000),(0.000000,0.000000,0.000000)));
#2=IFCTRIANGULATEDFACESET(#1,$,$,((1,2,3)),$);
ENDSEC;
END-ISO-10303-21;
"""
        source=[(0.,0.,0.),(1.,0.,0.),(0.,1e-7,0.)]
        points=",".join("("+",".join(struct.pack(">d",x).hex() for x in p)+")" for p in source)
        row=f"M15W\t2\t1\t{points}\t(1,2,3)\n"
        with tempfile.TemporaryDirectory() as t:
            root=pathlib.Path(t)
            a,b=root/"base",root/"witness"
            a.mkdir();b.mkdir()
            for d in (a,b):
                (d/"model.ifc").write_text(body)
                for n in ("diagnostics.json","takeoff.json","colors.json"):
                    (d/n).write_text("{}")
            (b/"witness.log").write_text(row)
            r=audit(a,b)
            self.assertEqual(r["totals"]["counts"]["serialization_collapse"],1)
            self.assertEqual(r["all_face_sets"],1)
            (b/"witness.log").write_text("")
            with self.assertRaisesRegex(ValueError,"missing witness"):
                audit(a,b)
            (b/"witness.log").write_text(row+row)
            with self.assertRaisesRegex(ValueError,"unmatched or duplicate"):
                audit(a,b)
            (b/"witness.log").write_text(row)
            (b/"takeoff.json").write_text("[]")
            with self.assertRaisesRegex(ValueError,"artifacts differ"):
                audit(a,b)


if __name__=="__main__":
    unittest.main()
