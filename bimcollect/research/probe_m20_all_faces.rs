//! Feature-only exact selected-source direct face diagnostics. The optional
//! local-mesh output contains public fixture source coordinates, not a
//! publication artifact. No IFC writer or reference geometry is accessed.
//! Each face is called under exact current owner scope; refusal outside it
//! is independently asserted. Do not use on private models.
use anyhow::{Context,Result,ensure};
use rvt::RevitFile;
use rvt::research::native_document::{Options,Record,extract_graphs};
use rvt::research::native_graphics_traversal::select_graphics_with_resolver_at_detail;
use sha2::{Digest,Sha256};
use serde_json::json;
use std::collections::{BTreeSet,BTreeMap};
use rvt::research::{graph_value::Fv,native_parameters::ObjectGraph,native_saved_mesh,
    native_parametric_surface::m20_with_review_surface_scope,
    native_parametric_mesh::m20_probe_face};
fn identifier(v:&Fv)->Option<u64>{
 if let Some(n)=v.as_i64(){return u64::try_from(n).ok().filter(|&i|i>0);}
 ["m_id","m_id64"].iter().find_map(|k|v.get(k).and_then(identifier))
}
fn checked_owner(r:&Record)->Result<&ObjectGraph>{
 ensure!(r.channel==103&&r.status=="complete_bounded_graph"&&r.diagnostic.is_none(),"owner not exact");
 let body=r.body.as_ref().context("missing current raw bytes")?;
 let g=r.graph.as_ref().context("missing graph")?;
 ensure!(g.consumed_bytes==body.len()&&body.len()==r.source.body_bytes,"bounded graph consumption");
 let hash:String=Sha256::digest(body).iter().map(|b|format!("{b:02x}")).collect();ensure!(hash==r.source.body_sha256,"owner hash");Ok(g)
}
fn main()->Result<()> {
 let args:Vec<_>=std::env::args().skip(1).collect();
 let emit_mesh=args.get(1).is_some_and(|s|s=="--local-mesh");
 ensure!(args.len()==1||(args.len()==2&&emit_mesh),"usage: PINNED_PUBLIC_RVT [--local-mesh]");
 let sha:String=Sha256::digest(std::fs::read(&args[0])?).iter().map(|b|format!("{b:02x}")).collect();
 let roots=match sha.as_str(){
  "747120005b4b35c7cb66ec61158aab50ded95e052e172cb387b86cd15b31d906"=>[1448650,1764626,1764999,2318627,2607190,2634594,2634765,3117816].to_vec(),
  "b0664857d29f1f1dd854b3170937f0f90b68d97c6c18b18d0ddcdc087d46421c"=>[1496176,1550897,1566651,1715502,1961431,1974894,1975382].to_vec(),
  _=>anyhow::bail!("unqualified fixture"),
 }.into_iter().collect::<BTreeSet<u64>>();
 let mut f=RevitFile::open(&args[0])?;
 let mut opts=Options{selected_ids:roots.clone(),channels:BTreeSet::from([103]),record_extras:true,keep_body:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
 let mut records=BTreeMap::<u64,Record>::new();let mut attempted=BTreeSet::new();
 for depth in 0..=128 {
  ensure!(!opts.selected_ids.is_empty(),"empty scan");attempted.extend(opts.selected_ids.iter().copied());ensure!(attempted.len()<=4096,"owner budget");
  extract_graphs(&mut f,&opts,|r| {ensure!(records.insert(r.identity.element_id,r).is_none(),"duplicate graph");Ok(())})?;
  let wanted:BTreeSet<_>=records.values().filter_map(|r|r.graph.as_ref()).flat_map(|g|g.objects.iter()).filter(|o|o.class_name=="InstanceInfo").filter_map(|o|identifier(&o.fields["m_symbolId"])).filter(|n|!attempted.contains(n)).collect();
  if wanted.is_empty(){break}
  ensure!(depth<128,"depth");opts.selected_ids=wanted;
 }
 ensure!(f.unread_streams().is_empty(),"unread streams");
 let resolver=|i|records.get(&i).and_then(|r|r.graph.as_ref());
 let mut seen=BTreeSet::new();let mut accepted=0;let mut failed=0;let mut triangles=0;
 for root in roots {
  let g=checked_owner(&records[&root])?;let selection=select_graphics_with_resolver_at_detail(g,&resolver,3);
  ensure!(selection.diagnostics.is_empty(),"selection diagnostics");
  for s in selection.selected {
   let oi=s.object_index;let owner=s.source_owner_id.unwrap_or(root);
   if !matches!(oi,384|417)||!seen.insert((owner,oi)){continue}
   let r=&records[&owner];let g=checked_owner(r)?;
   let fs=g.objects[oi].fields["m_pFaces"].as_array().context("face list")?;
   let faces=fs.iter().map(|p|native_saved_mesh::pointer(g,oi,p)?.context("null face")).collect::<Result<Vec<_>>>()?;
   ensure!(m20_probe_face(g,oi,faces[0]).is_err(),"out-of-scope face accepted");
   ensure!(m20_with_review_surface_scope(g,"unqualified",oi,||Ok(())).is_err(),"wrong owner accepted");
   m20_with_review_surface_scope(g,&r.source.body_sha256,oi,||{
    for fi in faces {
     let tag=g.objects[fi].fields["m_GInfo"]["m_tag"].as_i64();
     match m20_probe_face(g,oi,fi){
      Ok(m)=>{
       accepted+=1;triangles+=m.triangles.len();
       let mut row=json!({"kind":"pass","owner":owner,"carrier":oi,"face":fi,"tag":tag,
           "vertex_count":m.vertices.len(),"triangle_count":m.triangles.len()});
       if emit_mesh{row["vertices"]=json!(m.vertices);row["triangles"]=json!(m.triangles);}
       println!("{row}");
      }
      Err(e)=>{failed+=1;println!("{}",json!({"kind":"refusal","owner":owner,"carrier":oi,"face":fi,"tag":tag,"error":format!("{e:#}")}));}
     }
    }Ok(())
   })?;
  }
 }
 println!("{}",json!({"kind":"summary","accepted":accepted,"failed":failed,"triangles":triangles}));Ok(())
}
