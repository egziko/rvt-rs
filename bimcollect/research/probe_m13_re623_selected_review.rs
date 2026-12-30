//! Pinned explicit selected-root review, no production or quantity changes.
//! Use ordinary M13 feature library to document native source gaps. A
//! separate RE623 research build may decode those same graphs for review.
use anyhow::{Context,Result,ensure};
use rvt::RevitFile;
use rvt::research::graph_value::Fv;
use rvt::research::native_document::{Options,Record,extract_graphs};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use rvt::research::native_saved_mesh::{face,ring_gaps,graphics_with_resolver_at_detail,pointer};
use rvt::research::native_parametric_mesh::{trim_breaks,polygon_breaks};
use std::collections::{BTreeMap,BTreeSet};
use std::io::Read;
use sha2::{Digest,Sha256};
use serde_json::json;
fn identifier(v:&Fv)->Option<u64>{
 if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&x|x>0);}
 ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(identifier))
}
fn sha(path:&str)->Result<String>{
 let mut f=std::fs::File::open(path)?;
 let mut h=Sha256::new();let mut b=[0;65536];
 loop {let n=f.read(&mut b)?;if n==0{break;}h.update(&b[..n]);}
 Ok(h.finalize().iter().map(|x|format!("{x:02x}")).collect())
}
fn exact(r:&Record,id:u64)->bool {
 r.identity.element_id==id&&r.channel==103&&r.status=="complete_bounded_graph"&&r.diagnostic.is_none()&&
 r.source.body_sha256.len()==64&&r.graph.as_ref().is_some_and(|g|g.objects.first().is_some_and(|o|o.class_name=="GElement"))
}
fn main()->Result<()>{
 let a:Vec<_>=std::env::args().skip(1).collect();
 ensure!(a.len()>=2,"usage: pinned.rvt ROOT...");
 let digest=sha(&a[0])?;
 let permitted:BTreeSet<u64>=match digest.as_str(){
   "23675d6cb61dc917798ad346841fe897f7c66a8154c0397625aef86e8d48fe05"|
   "d185f5bfa332ad07a1e13116b8bcc2a31d8fe134bee607ae2542d39e831bebb0"=>BTreeSet::from([1378985,1387854]),
   "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c"=>BTreeSet::from([1526131,1666619,2138273,2138730,2138733,2138746,2138747]),
   _=>anyhow::bail!("unmeasured input pin"),
 };
 let roots=a[1..].iter().map(|s|s.parse::<u64>()).collect::<std::result::Result<BTreeSet<_>,_>>()?;
 ensure!(roots.len()==a.len()-1 && roots.is_subset(&permitted),"unmeasured or duplicate explicit root");
 let mut rf=RevitFile::open(&a[0])?;
 ensure!(rf.basic_file_info()?.version==2024&&rf.layout_release()?==2024,"unmeasured release");
 let mut opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([103]),
  record_extras:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
 let mut records=BTreeMap::<u64,Record>::new();let mut attempted=BTreeSet::new();
 for depth in 0..=128{
  attempted.extend(opts.selected_ids.iter().copied());ensure!(attempted.len()<=4096,"owner budget");
  extract_graphs(&mut rf,&opts,|r|{
   ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate current owner");Ok(())
  })?;
  let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref()).flat_map(|g|g.objects.iter())
   .filter(|o|o.class_name=="InstanceInfo").filter_map(|o|identifier(&o.fields["m_symbolId"])).filter(|x|!attempted.contains(x)).collect();
  if wanted.is_empty(){break;}ensure!(depth<128,"owner nesting budget");opts.selected_ids=wanted;
 }
 ensure!(rf.unread_streams().is_empty(),"unread streams");
 let resolver=|id:u64|records.get(&id).filter(|r|exact(r,id)).and_then(|r|r.graph.as_ref());
 for root in roots {
  let g=resolver(root).context("qualified root absent")?;
  let rr=&records[&root];let selected=select_graphics_with_resolver_at_detail(g,&resolver,3);
  ensure!(selected.diagnostics.is_empty(),"source traversal incomplete: {:?}",selected.diagnostics);
  let ordinary=graphics_with_resolver_at_detail(g,&resolver,3);
  println!("{}",json!({"kind":"root","root":root,"input_sha":digest,"source":rr.source,"unique_id":rr.identity.unique_id,
    "selected":selected.selected.len(),"ordinary_primitives":ordinary.primitives.len(),"ordinary_diagnostics":ordinary.diagnostics,
    "unbounded":ordinary.unbounded_faces,"quantity_admission":false,"whole_body_admission":false}));
  let mut seen=BTreeSet::new();
  for s in selected.selected{
   let owner=s.source_owner_id.unwrap_or(root);let sg=resolver(owner).context("qualified referenced owner absent")?;
   let rec=&records[&owner];let oi=s.object_index;let carrier=&sg.objects[oi];
   ensure!(!s.hidden&&!s.filtered&&s.path.first()==Some(&0)&&s.world_transform.iter().flatten().all(|x|x.is_finite()),"unqualified source selection");
   if carrier.class_name!="Geometry"{continue;}
   let fp=carrier.fields["m_pFaces"].as_array().context("carrier face array")?;
   ensure!(seen.insert((owner,oi)) || s.source_owner_id.is_some(),"duplicate source carrier");
   for f in fp {
    let fi=pointer(sg,oi,f)?.context("null carrier face")?;
    let face_o=&sg.objects[fi];
    let edge:Vec<_>=sg.edges.iter().filter(|e|e.source_object_index==oi&&Some(e.pointer_offset as u64)==f["offset"].as_u64()).collect();
    ensure!(face_o.class_name=="Face"&&edge.len()==1&&edge[0].target_object_index==fi&&edge[0].target_class_tag==face_o.class_tag
      &&Some(u64::from(edge[0].pointer_token))==f["pointer_token"].as_u64(),"exact owning face edge unavailable");
    let Err(err)=face(sg,fi) else {continue;};
    let why=err.to_string();
    let surf=pointer(sg,fi,&face_o.fields["m_pSurf"])?.context("source surface pointer")?;
    let kind=sg.objects[surf].class_name.as_str();
    println!("{}",json!({"kind":"face_refusal","root":root,"owner":owner,"owner_source":rec.source,"carrier":oi,"face":fi,
      "tag":face_o.fields["m_GInfo"]["m_tag"],"class":kind,"why":why,"face_pointer":f,"face_edge":edge[0]}));
    if matches!(kind,"Plane"|"CylSurf") {
     match ring_gaps(sg,fi){
      Ok(loops)=>for r in loops {
       println!("{}",json!({"kind":"ring_gap","root":root,"owner":owner,"carrier":oi,"face":fi,"surface":kind,"loop":r.loop_index,
        "edges":r.edges,"shortest_edge_ft":r.shortest_edge,"stored_gap_ft":r.stored.feet,"stored_step_ft":r.stored.step,
        "stored_backward":r.stored.backward,"stored_open":r.stored.open,"refined":r.refined.map(|x|json!({"feet":x.feet,"step":x.step,"open":x.open,"backward":x.backward})).ok(),
        "disconnected_neighbours":r.disconnected_neighbours}));
      },
      Err(e)=>println!("{}",json!({"kind":"ring_gaps_refusal","root":root,"owner":owner,"face":fi,"reason":e.to_string()}))
     }
    } else {
      if let Ok((s,loops))=trim_breaks(sg,fi){for r in loops {
       println!("{}",json!({"kind":"trim_gap","root":root,"owner":owner,"carrier":oi,"face":fi,"surface":s,"loop":r.loop_index,
        "gap_ft":r.gap,"shortest_edge_ft":r.shortest_edge,"joins_within_ft":r.joins_within,"other_meets":r.other_meets,
        "pole_joins":r.pole_joins,"seam_joins":r.seam_joins,"edges":r.edges,"chained":r.chained}));
      }}
      if let Ok((s,loops))=polygon_breaks(sg,fi){for r in loops {
       println!("{}",json!({"kind":"polygon_gap","root":root,"owner":owner,"carrier":oi,"face":fi,"surface":s,"loop":r.loop_index,
        "edges":r.edges,"joined":r.joined,"bounded":r.bounded,"meets":r.meets,"param_gap":r.param_gap,"relative_gap":r.relative_gap,
        "halfway_same":r.halfway_same}));
      }}
    }
   }
  }
 }
 Ok(())
}
