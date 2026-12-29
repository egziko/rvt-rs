//! Actual public native graph fixture witness of the research classifier.
//! Link a previously built unstable-research rlib and run on pinned public controls.
mod graph_value {
    pub use rvt::research::graph_value::*;
}
mod native_parameters {
    pub use rvt::research::native_parameters::*;
}
mod native_saved_mesh {
    pub use rvt::research::native_saved_mesh::*;
}
#[path = "../src/research/native_quantity_auxiliary_faces.rs"]
mod classifier;
use classifier::{AuxiliaryFaceIndex, AuxiliaryFaceWitness, AuxiliaryKind};
use graph_value::Fv;
use native_parameters::ObjectGraph;
use rvt::{
    RevitFile,
    research::{
        native_document::{self, Options},
        native_graphics_traversal as traversal, native_saved_mesh as mesh,
        native_saved_scene as scene,
    },
};
use serde_json::json;
use std::collections::BTreeSet;
fn fields(_: &str) -> Option<&'static [&'static str]> {
    Some(scene::SAVED_GRAPHICS_FIELDS)
}
fn mutate(graph: &ObjectGraph, i: usize, edit: impl FnOnce(&mut serde_json::Value)) -> ObjectGraph {
    let mut g = graph.clone();
    let mut v = g.objects[i].fields.to_json();
    edit(&mut v);
    g.objects[i].fields = Fv::from_value(&v);
    g
}
fn negatives(g: &ObjectGraph, w: &AuxiliaryFaceWitness, release: u32) -> usize {
    use AuxiliaryKind::*;
    let reject = |g: &ObjectGraph| {
        assert!(
            AuxiliaryFaceIndex::new(g)
                .witness(w.geometry_index, w.face_index, release, w.kind)
                .is_none()
        )
    };
    let ix = AuxiliaryFaceIndex::new(g);
    assert!(
        ix.witness(w.geometry_index, w.face_index, 2018, w.kind)
            .is_none()
    );
    assert!(
        ix.witness(
            w.geometry_index,
            w.face_index,
            release,
            if w.kind == LegacyWallEnd {
                CompoundFloorSupport
            } else {
                LegacyWallEnd
            }
        )
        .is_none()
    );
    assert!(
        ix.witness(w.face_index, w.face_index, release, w.kind)
            .is_none()
    );
    let mut n = 3;
    for (field, value) in [
        ("m_faceFlags_v9", json!(8)),
        ("m_renderStyleId", json!({"m_id":{"m_id":0}})),
        (
            "m_pFirstLoop",
            json!({"pointer_token":1,"offset":0,"class_tag":null}),
        ),
        (
            "m_pGFilling",
            json!({"pointer_token":1,"offset":0,"class_tag":null}),
        ),
        (
            "m_oBackgroundFilling",
            json!({"pointer_token":1,"offset":0,"class_tag":null}),
        ),
        ("m_faceRegions", json!([0])),
    ] {
        reject(&mutate(g, w.face_index, |v| v[field] = value));
        n += 1;
    }
    reject(&mutate(g, w.face_index, |v| {
        v["m_GInfo"]["m_flags"] = json!(0)
    }));
    n += 1;
    reject(&mutate(g, w.face_index, |v| {
        v["m_GInfo"]["m_controlCommand"] = json!(1)
    }));
    n += 1;
    reject(&mutate(g, w.surface_index, |v| {
        v["m_orientFlag"] = json!(false)
    }));
    n += 1;
    reject(&mutate(g, w.surface_index, |v| {
        v["m_Envelope"]["m_corners"] = json!([[0., 0.], [0., 1.]])
    }));
    n += 1;
    reject(&mutate(g, w.surface_index, |v| {
        v["m_xVec"] = json!([1., 1., 0.])
    }));
    n += 1;
    if let Some(&edge) = w.retired_edges.first() {
        let target = w.retired_edges[1];
        let token = g.objects[target].token;
        // A live adjacency (or unresolved edge; either must refuse) cannot
        // be treated as an inactive retired edge by this criterion.
        reject(&mutate(g, edge, |v| {
            v["m_next"][0]["pointer_token"] = json!(token)
        }));
        n += 1;
    } else {
        if let Some((edge, _)) = g
            .objects
            .iter()
            .enumerate()
            .find(|(_, e)| e.class_name == "Edge")
        {
            let token = g.objects[w.face_index].token;
            reject(&mutate(g, edge, |v| {
                v["m_pFace"][0]["pointer_token"] = json!(token)
            }));
            n += 1;
        }
    }
    n
}
fn main() {
    let mut args = std::env::args().skip(1);
    let path = args.next().expect("public MODEL.rvt");
    let ids: BTreeSet<u64> = args.map(|v| v.parse().expect("native id")).collect();
    assert!(!ids.is_empty());
    let mut f = RevitFile::open(path).unwrap();
    let release = f.layout_release().unwrap();
    let kind = if release < 2023 {
        AuxiliaryKind::LegacyWallEnd
    } else {
        AuxiliaryKind::CompoundFloorSupport
    };
    let opts = Options {
        selected_ids: ids.clone(),
        channels: BTreeSet::from([103]),
        graph_fields: Some(fields),
        max_graph_values: 8_000_000,
        max_graph_objects: 1_000_000,
        releases: native_document::NATIVE_RELEASES,
        ..Default::default()
    };
    let mut total = 0;
    let mut negatives_total = 0;
    native_document::extract_graphs(&mut f, &opts, |r| {
        let id = r.identity.element_id;
        let g = r.graph.expect("complete current graph");
        let sel = if release < 2023 {
            traversal::select_graphics_pre2023_at_detail(&g, &|_| None, 3, false, false)
        } else {
            traversal::select_graphics_with_resolver_at_detail(&g, &|_| None, 3)
        };
        let ix = AuxiliaryFaceIndex::new(&g);
        let mut n = 0;
        let mut exact = 0;
        let mut rejected_bounded = 0;
        assert!(sel.diagnostics.is_empty());
        for s in sel.selected {
            assert!(s.source_owner_id.is_none());
            let oi = s.object_index;
            let o = &g.objects[oi];
            if o.class_name != "Geometry" {
                continue;
            }
            for ptr in o.fields["m_pFaces"].as_array().unwrap() {
                let fi = mesh::pointer(&g, oi, ptr)?.expect("face");
                if mesh::face_parts(&g, fi)?.is_none() {
                    n += 1;
                    match ix.witness(oi, fi, release, kind) {
                        Some(w) => {
                            exact += 1;
                            negatives_total += negatives(&g, &w, release);
                            println!("WITNESS {id} {w:?}")
                        }
                        None => println!("REFUSED {id} face={fi}"),
                    }
                } else {
                    assert!(ix.witness(oi, fi, release, kind).is_none());
                    rejected_bounded += 1;
                }
            }
        }
        println!("SUMMARY {id} no_mesh={n} exact={exact} bounded_refused={rejected_bounded}");
        total += exact;
        // This witness is intentionally restricted to the three exact-axis
        // public old wall controls and the single measured floor.
        assert!(n > 0 && n == exact, "unmeasured auxiliary record remains");
        Ok(())
    })
    .unwrap();
    println!("TOTAL positive={total} negative={negatives_total}");
}
