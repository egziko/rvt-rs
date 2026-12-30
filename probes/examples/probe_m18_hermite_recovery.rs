//! M18 pinned public sink source recovery probe. Source-derived evidence only;
//! no modification to the converter and no promotion of geometry or quantities.
//! Run in separate processes with RVT_2085_HERMITE_RECOVERY unset / set=1.
//! Never retain private model identifiers or unfiltered source coordinates.
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options, Record, extract_graphs};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{graphics_with_resolver_at_detail, pointer};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet};

fn identifier(v: &Fv) -> Option<u64> {
    if let Some(n) = v.as_i64() {
        return u64::try_from(n).ok().filter(|&n| n > 0);
    }
    ["m_id", "m_id64"].iter().find_map(|k| v.get(k).and_then(identifier))
}
fn main() -> Result<()> {
    rvt::research::native_parametric_surface::m18_with_nurbs_source_probe(run)
}
fn run() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    ensure!(args.len() >= 2, "usage: MODEL.rvt ID...");
    let roots = args[1..].iter().map(|s| s.parse::<u64>())
        .collect::<std::result::Result<BTreeSet<_>, _>>()?;
    ensure!(!roots.contains(&0) && roots.len() == args.len() - 1 && roots.len() <= 64, "invalid or duplicate root");
    let mut rf = RevitFile::open(&args[0])?;
    let saved = rf.basic_file_info()?.version;
    let layout = rf.layout_release()?;
    println!("{}", json!({"kind":"release","saved":saved,"layout":layout,
       "hermite_recovery_switch":std::env::var_os("RVT_2085_HERMITE_RECOVERY").is_some()}));
    let mut opts = Options {
        selected_ids: roots.clone(), channels: BTreeSet::from([103]), record_extras:true,
        max_graph_values:8_000_000, max_graph_objects:8_000_000,
        ..Options::default()
    };
    let mut records=BTreeMap::<u64,Record>::new();
    let mut attempted=BTreeSet::new();
    for depth in 0..=128 {
        ensure!(!opts.selected_ids.is_empty(), "empty scan refused");
        attempted.extend(opts.selected_ids.iter().copied());
        ensure!(attempted.len() <= 4096, "symbol owner budget");
        extract_graphs(&mut rf,&opts,|r| {
            ensure!(r.channel == 103, "unexpected record channel");
            ensure!(records.insert(r.identity.element_id,r).is_none(), "duplicate current graphics owner");
            Ok(())
        })?;
        let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref())
            .flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo")
            .filter_map(|o|identifier(&o.fields["m_symbolId"]))
            .filter(|n|!attempted.contains(n)).collect();
        if wanted.is_empty() { break; }
        ensure!(depth < 128, "symbol nesting budget");
        opts.selected_ids=wanted;
    }
    ensure!(rf.unread_streams().is_empty(), "unread streams");
    let resolver=|id:u64| records.get(&id)
        .filter(|r| r.channel==103 && r.status=="complete_bounded_graph"
            && r.diagnostic.is_none() && r.source.body_sha256.len()==64)
        .and_then(|r|r.graph.as_ref()).filter(|g|
            g.objects.first().is_some_and(|o|o.class_name=="GElement"));
    let mut witnessed_nurbs_profiles=BTreeSet::new();
    for root in roots {
        let rr = records.get(&root).context("missing root graphics record")?;
        let graph=resolver(root).context("missing complete current root graph")?;
        let selected=select_graphics_with_resolver_at_detail(graph,&resolver,3);
        let decoded = graphics_with_resolver_at_detail(graph, &resolver, 3);
        let mut referenced = BTreeMap::new();
        let mut primitive_rows = Vec::new();
        for p in &decoded.primitives {
            let owner=p.source_owner_id.unwrap_or(root);
            referenced.insert(owner,records[&owner].source.body_sha256.clone());
            primitive_rows.push(json!({"owner":owner,"carrier_index":p.object_index,
               "face_tag":p.face_tag,"vertices":p.vertices.len(),"triangles":p.triangles.len(),
               "normals":p.normals.len(),"regions":p.regions.len(),"hidden":p.hidden,
               "filtered":p.filtered,"render_style":p.render_style_id,
               "material":p.material_id,"finite_positions":p.vertices.iter().flatten().all(|x|x.is_finite()),
               "finite_normals":p.normals.iter().flatten().all(|x|x.is_finite()),
               "valid_indices":p.triangles.iter().flatten().all(|&i|(i as usize)<p.vertices.len())}));
        }
        println!("{}", json!({"kind":"selection","root":root,"root_sha":rr.source.body_sha256,
            "resolved_owners":referenced,"selected":selected.selected.len(),
            "traversal_diagnostics":selected.diagnostics,"rejected_filters":selected.rejected_filters,
            "excluded_visibility":selected.excluded_visibility_branches,
            "excluded_non_surface":selected.excluded_non_surface_branches,
            "profile_observations":selected.profile_observations,
            "primitives":primitive_rows,"unbounded":decoded.unbounded_faces,
            "collapsed_ruled_profile":decoded.has_collapsed_ruled_profile,
            "diagnostics":decoded.diagnostics}));
        let mut seen_carriers=BTreeSet::new();
        for s in &selected.selected {
            let owner=s.source_owner_id.unwrap_or(root);
            let r=records.get(&owner).context("missing selected owner")?;
            let g=resolver(owner).context("missing complete selected owner")?;
            let o=g.objects.get(s.object_index).context("missing selected carrier")?;
            println!("{}",json!({"kind":"carrier","root":root,"owner":owner,
                "sha":r.source.body_sha256,"index":s.object_index,"class":o.class_name,
                "hidden":s.hidden,"filtered":s.filtered,
                "finite_transform":s.world_transform.iter().flatten().all(|x|x.is_finite()),
                "unique_within_root":seen_carriers.insert((owner,s.object_index))}));
            if o.class_name != "Geometry" { continue; }
            let faces=o.fields["m_pFaces"].as_array().context("geometry faces")?;
            ensure!(faces.len() <= 4096,"face budget");
            let mut seen=BTreeSet::new();
            for ptr in faces {
                let fi=pointer(g,s.object_index,ptr)?.context("null geometry face")?;
                ensure!(seen.insert(fi),"duplicate face pointer");
                let face=g.objects.get(fi).context("missing face")?;
                ensure!(face.class_name=="Face","wrong face pointer class");
                let tag=face.fields["m_GInfo"]["m_tag"].as_i64().context("face tag")?;
                let si=pointer(g,fi,&face.fields["m_pSurf"])?.context("missing face surface")?;
                let surface=g.objects.get(si).context("missing surface")?;
                // The first Hermite failure can hide a later unsupported spline profile.
                // Census the exact selected surface's own profile references in the source
                // graph, never look up unrelated curve classes elsewhere in the owner.
                let mut profiles=Vec::new();
                let fields:&[&str]=match surface.class_name.as_str() {
                    "SurfRev"=>&["m_pProfileCurve"],
                    "RuledSurf"=>&["m_pProfileCurve1","m_pProfileCurve2"],
                    _=>&[],
                };
                for &field in fields {
                    let p=match pointer(g,si,&surface.fields[field]) {
                        Ok(Some(ci)) => {
                            let curve=g.objects.get(ci).context("missing profile object")?;
                            if curve.class_name=="GNurbSpline" {
                                if std::env::var("RVT_M18_DIRECT_NURBS_PROBE").as_deref()==Ok("1")
                                    && witnessed_nurbs_profiles.insert((owner,ci)) {
                                    let w=rvt::research::native_parametric_surface::m18_nurbs_profile_witness(g,ci);
                                    // Raw source controls and numerical samples stay local.
                                    // The aggregate scorer publishes counts and errors only.
                                    println!("{}",json!({"kind":"nurbs_witness","owner":owner,
                                       "owner_sha":r.source.body_sha256,"curve_index":ci,
                                       "witness":w.as_ref().ok(),
                                       "error":w.as_ref().err().map(|e|format!("{e:#}"))}));
                                }
                                let degree=curve.fields["m_Degree"].as_u64().and_then(|v|usize::try_from(v).ok());
                                let closed=curve.fields["m_Closed"].as_bool();
                                let knots=curve.fields["m_Knots"].as_array()
                                  .and_then(|a|a.iter().map(|v|v.as_f64().filter(|v|v.is_finite())).collect::<Option<Vec<_>>>());
                                let points=curve.fields["m_ctrlPoints"].as_array();
                                let n=points.map(|a|a.len());
                                let valid_controls=points.is_some_and(|a|a.iter().all(|v|
                                    v["m_w"].as_f64().is_some_and(|w|w.is_finite()&&w>0.)
                                    &&v["m_Point"].as_array().is_some_and(|p|p.len()==3&&p.iter().all(|x|x.as_f64().is_some_and(f64::is_finite)))));
                                let range=curve.fields["m_endParams"].as_array().and_then(|a| {
                                    if a.len()!=2{return None;}
                                    Some([a[0].as_f64()?,a[1].as_f64()?])
                                });
                                let ordered=knots.as_ref().is_some_and(|k|k.windows(2).all(|w|w[0]<=w[1]));
                                let count_ok=match (degree,n,knots.as_ref()) {
                                    (Some(d),Some(n),Some(k))=>n>d&&n.checked_add(d).and_then(|v|v.checked_add(1))==Some(k.len()),
                                    _=>false,
                                };
                                let range_ok=match (degree,n,knots.as_ref(),range) {
                                    (Some(d),Some(n),Some(k),Some(r)) if count_ok =>
                                        r.iter().all(|x|x.is_finite())&&r[1]>r[0]&&r[0]>=k[d]-1e-9&&r[1]<=k[n]+1e-9,
                                    _=>false,
                                };
                                let m12_shape_admission=degree.is_some_and(|d|(1..=5).contains(&d))
                                    &&closed==Some(false)&&valid_controls&&ordered&&count_ok&&range_ok;
                                json!({"field":field,"index":ci,"class":curve.class_name,"degree":degree,
                                    "closed":closed,"knot_count":knots.as_ref().map(|k|k.len()),"control_count":n,
                                    "ordered_finite_knots":ordered,"finite_positive_controls":valid_controls,
                                    "knot_count_valid":count_ok,"parameter_range_valid":range_ok,
                                    "m12_nurbs_lab_shape_admission":m12_shape_admission})
                            } else {
                                json!({"field":field,"index":ci,"class":curve.class_name})
                            }
                        },
                        Ok(None)=> json!({"field":field,"class":null,"null_pointer":true}),
                        Err(e)=>json!({"field":field,"error":format!("{e:#}")}),
                    };
                    profiles.push(p);
                }
                let result = if surface.class_name == "HermiteSurf" {
                    rvt::research::native_parametric_mesh::face(g,fi).map(|m|Some(vec![m]))
                } else {
                    rvt::research::native_saved_mesh::face_parts(g,fi)
                };
                let (parts, refusal) = match result {
                    Ok(Some(meshes)) => (meshes.iter().map(|m|[m.vertices.len(),m.triangles.len()]).collect::<Vec<_>>(),None),
                    Ok(None) =>(vec![],Some("auxiliary without trim".to_string())),
                    Err(e)=>(vec![],Some(format!("{e:#}"))),
                };
                let poly = if surface.class_name=="HermiteSurf" && refusal.is_some() {
                    Some(match rvt::research::native_parametric_mesh::polygon_breaks(g,fi) {
                        Ok((class,rows)) => json!({"class":class,"rows":rows.iter().map(|r|json!({
                            "loop":r.loop_index,"edges":r.edges,"joined":r.joined,"bounded":r.bounded,
                            "meets":r.meets,"param_gap":r.param_gap,"relative_gap":r.relative_gap,
                            "halfway_same":r.halfway_same})).collect::<Vec<_>>()}),
                        Err(e) => json!({"error":format!("{e:#}")}),
                    })
                } else {None};
                let trim = if surface.class_name=="HermiteSurf" && refusal.is_some() {
                    Some(match rvt::research::native_parametric_mesh::trim_breaks(g,fi) {
                        Ok((class,rows)) => json!({"class":class,"rows":rows.iter().map(|r|json!({
                            "loop":r.loop_index,"edges":r.edges,"chained":r.chained,"gap_ft":r.gap,
                            "other_meets":r.other_meets,"param_gap":r.param_gap,
                            "joins_within_ft":r.joins_within,"shortest_edge_ft":r.shortest_edge,
                            "small_gap":r.small_gap,"pole_joins":r.pole_joins,"seam_joins":r.seam_joins
                        })).collect::<Vec<_>>()}),
                        Err(e) => json!({"error":format!("{e:#}")}),
                    })
                } else {None};
                println!("{}",json!({"kind":"face","root":root,"owner":owner,
                    "carrier":s.object_index,"face_index":fi,"tag":tag,
                    "surface":surface.class_name,"surface_index":si,"parts":parts,"profiles":profiles,
                    "refusal":refusal,"polygon_breaks":poly,"trim_breaks":trim}));
            }
        }
    }
    Ok(())
}

