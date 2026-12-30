//! Exact read-only source grid replay for selected native surface face objects.
//! Only explicit owner:face targets; all raw coordinates remain local.
//! cargo run --locked --profile ci -p rvt-probes --example probe_m16_native_grid -- MODEL.rvt OWNER:FACE ...
use anyhow::{Context, Result, ensure};
use rvt::RevitFile;
use rvt::research::native_document::{Options,extract_graphs};
use rvt::research::native_saved_mesh::{self,pointer,FaceMesh};
use rvt::research::native_parametric_mesh;
use rvt::research::native_parametric_surface::{Curve,ParametricSurface};
use serde_json::{json,Value};
use std::collections::{BTreeMap,BTreeSet};

fn bits(v:f64)->String { format!("{:016x}",v.to_bits()) }
fn pbits<const N:usize>(p:[f64;N])->Vec<String>{p.into_iter().map(bits).collect()}
fn pts<const N:usize>(rows:&[[f64;N]])->Vec<Vec<String>>{rows.iter().copied().map(pbits).collect()}
fn same_pts<const N:usize>(a:&[[f64;N]],b:&[[f64;N]])->bool{
    a.len()==b.len() && a.iter().zip(b).all(|(x,y)|x.iter().zip(y).all(|(u,v)|u.to_bits()==v.to_bits()))
}
fn axis(min:f64,max:f64,step:f64,trim:&[[f64;2]],k:usize)->Result<(Vec<f64>,Vec<f64>)>{
    ensure!(min.is_finite()&&max.is_finite()&&step.is_finite()&&step>0.&&max>min,"axis bounds");
    let count=((max-min)/step).ceil();
    ensure!(count.is_finite()&&(1. ..=2_000_000.).contains(&count),"axis budget");
    let n=count as usize;
    let regular=(0..=n).map(|i|min+(max-min)*i as f64/n as f64).collect::<Vec<_>>();
    let mut values=regular.clone();
    values.extend(trim.iter().map(|p|p[k]).filter(|v|v.is_finite()&&*v>min&&*v<max));
    values.sort_by(f64::total_cmp);
    values.dedup_by(|a,b|(*a-*b).abs()<=1e-12);
    ensure!(values.len()>=2,"degenerate axis");
    Ok((values,regular))
}
fn origins(values:&[f64],regular:&[f64],trim:&[[f64;2]],k:usize)->Vec<[bool;2]>{
    values.iter().map(|v|[
        regular.iter().any(|x|x.to_bits()==v.to_bits()),
        trim.iter().any(|p|p[k].to_bits()==v.to_bits())
    ]).collect()
}
fn cylinder_replay(mesh:&FaceMesh, single_loop:bool)->Result<Value>{
    let a=mesh.analytic_surface.as_ref().context("missing analytic cylinder")?;
    let mut lo=[f64::INFINITY;2];let mut hi=[f64::NEG_INFINITY;2];
    for uv in &mesh.trim_uv{for k in 0..2{lo[k]=lo[k].min(uv[k]);hi[k]=hi[k].max(uv[k]);}}
    // Exact generator classification: same rectangular loop test as pinned source.
    let tol=1e-7;
    let rectangular=mesh.trim_uv.len()>=4 && {
        let mut covered=[0.;4];let mut perimeter=0.;let mut on_sides=true;
        for (p,q) in mesh.trim_uv.iter().zip(mesh.trim_uv.iter().cycle().skip(1)).take(mesh.trim_uv.len()){
            let du=q[0]-p[0];let dv=q[1]-p[1];let length=du.hypot(dv);
            let side=if dv.abs()<tol&&(p[1]-lo[1]).abs()<tol{Some(0)}
                else if du.abs()<tol&&(p[0]-hi[0]).abs()<tol{Some(1)}
                else if dv.abs()<tol&&(p[1]-hi[1]).abs()<tol{Some(2)}
                else if du.abs()<tol&&(p[0]-lo[0]).abs()<tol{Some(3)}
                else{None};
            let Some(side)=side else{on_sides=false;break;};
            covered[side]+=length;perimeter+=length;
        }
        let expected=2.*((hi[0]-lo[0])+(hi[1]-lo[1]));
        on_sides&&(perimeter-expected).abs()<=tol*expected.max(1.)
            &&(covered[0]-(hi[0]-lo[0])).abs()<=tol
            &&(covered[1]-(hi[1]-lo[1])).abs()<=tol
            &&(covered[2]-(hi[0]-lo[0])).abs()<=tol
            &&(covered[3]-(hi[1]-lo[1])).abs()<=tol
    };
    if !single_loop || !rectangular {
        return Ok(json!({"single_loop":single_loop,"rectangular":rectangular,"exact_grid_replay":false,"reason":"not single rectangular loop"}));
    }
    let sagitta_ratio=(0.001/(2.*a.radius)).min(1.);
    let angular_step=(4.*sagitta_ratio.sqrt().asin()).min(std::f64::consts::FRAC_PI_2);
    let (u,ur)=axis(lo[0],hi[0],angular_step,&mesh.trim_uv,0)?;
    let (v,vr)=axis(lo[1],hi[1],1.,&mesh.trim_uv,1)?;
    ensure!(u.len().checked_mul(v.len())==Some(mesh.vertices.len()),"grid vertex cardinality mismatch");
    let x=a.x_vec;let y=a.y_vec;let z=a.z_vec;
    let cross=[x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0]];
    let handed=if cross.iter().zip(z).map(|(x,y)|x*y).sum::<f64>()>0.{1.}else{-1.};
    let orient=a.orient_flag;
    let sign=if orient{handed}else{-handed};
    let mut xyz=Vec::new();let mut normals=Vec::new();
    for &vv in &v{for &uu in &u{
        let (s,c)=uu.sin_cos();
        xyz.push(std::array::from_fn(|k|a.center[k]+a.radius*(c*x[k]+s*y[k])+vv*z[k]));
        normals.push(std::array::from_fn(|k|sign*(c*x[k]+s*y[k])));
    }}
    let mut triangles=Vec::new();
    for j in 0..v.len()-1{for i in 0..u.len()-1{
        let a=(j*u.len()+i) as u32;let b=a+1;let c=a+u.len() as u32;let d=c+1;
        if orient{triangles.extend([[a,b,d],[a,d,c]]);}else{triangles.extend([[a,d,b],[a,c,d]]);}
    }}
    let positions_match=same_pts(&xyz,&mesh.vertices);
    let normals_match=same_pts(&normals,&mesh.normals);
    let triangles_match=triangles==mesh.triangles;
    let exact=positions_match&&normals_match&&triangles_match;
    Ok(json!({"single_loop":single_loop,"rectangular":rectangular,"exact_grid_replay":exact,
        "positions_match":positions_match,"normals_match":normals_match,"triangles_match":triangles_match,
        "radius":bits(a.radius),"surface_center":pbits(a.center),"orient":orient,
        "u":u.iter().copied().map(bits).collect::<Vec<_>>(),"v":v.iter().copied().map(bits).collect::<Vec<_>>(),
        "u_origins_regular_trim":origins(&u,&ur,&mesh.trim_uv,0),"v_origins_regular_trim":origins(&v,&vr,&mesh.trim_uv,1),
        "trim":pts(&mesh.trim_uv),"angular_step":bits(angular_step)}))
}
fn profile_name(c:&Curve)->&'static str{match c{
    Curve::Point(_)=>"Point",Curve::Line{..}=>"Line",Curve::Arc{..}=>"Arc",
    Curve::Ellipse{..}=>"Ellipse",Curve::Hermite{..}=>"Hermite",Curve::Nurbs{..}=>"Nurbs",
}}
fn surf_rev_grid(g:&rvt::research::native_parameters::ObjectGraph,fi:usize,mesh:&FaceMesh)->Result<Value>{
    let grid=native_parametric_mesh::face_grid(g,fi)?;
    let ParametricSurface::SurfRev{profile,..}=&grid.surface else{anyhow::bail!("not SurfRev");};
    let exact=grid.rectangular&&grid.u.len().checked_mul(grid.v.len())==Some(mesh.vertices.len())
        &&same_pts(&grid.v.iter().flat_map(|v|grid.u.iter().map(|u|grid.surface.evaluate(*u,*v))).collect::<Result<Vec<_>>>()?,&mesh.vertices);
    Ok(json!({"rectangular":grid.rectangular,"exact_grid_position_order":exact,
       "profile":profile_name(profile),"u":grid.u.iter().copied().map(bits).collect::<Vec<_>>(),
       "v":grid.v.iter().copied().map(bits).collect::<Vec<_>>(),"trim":pts(&grid.trim),
       "loops":grid.loops.iter().map(|p|pts(p)).collect::<Vec<_>>(),
       "chord_count":grid.chords.len(),"chord_edge_count":grid.chord_edges.len()}))
}
fn main()->Result<()>{
    let args=std::env::args().skip(1).collect::<Vec<_>>();
    ensure!(args.len()>=2&&args.len()<=65,"MODEL.rvt OWNER:FACE ... (max 64)");
    let mut wanted=BTreeMap::<u64,BTreeSet<usize>>::new();
    for s in &args[1..]{
        let (o,f)=s.split_once(':').context("OWNER:FACE")?;
        let owner=o.parse::<u64>()?;let face=f.parse::<usize>()?;
        ensure!(owner>0&&wanted.entry(owner).or_default().insert(face),"duplicate/invalid target");
    }
    let mut rf=RevitFile::open(&args[0])?;
    let saved=rf.basic_file_info()?.version;let layout=rf.layout_release()?;
    println!("{}",json!({"kind":"release","saved":saved,"layout":layout}));
    let opts=Options{selected_ids:wanted.keys().copied().collect(),channels:BTreeSet::from([103]),record_extras:true,max_graph_values:8_000_000,max_graph_objects:8_000_000,..Options::default()};
    let mut seen=BTreeSet::new();
    extract_graphs(&mut rf,&opts,|r|{
        let owner=r.identity.element_id;
        ensure!(r.channel==103&&wanted.contains_key(&owner)&&seen.insert(owner),"ambiguous native owner");
        ensure!(r.status=="complete_bounded_graph"&&r.diagnostic.is_none()&&r.source.body_sha256.len()==64,"incomplete native graph");
        let g=r.graph.as_ref().context("missing graph")?;
        for &fi in &wanted[&owner]{
            let f=g.objects.get(fi).context("face object bounds")?;
            ensure!(f.class_name=="Face","not Face");
            let si=pointer(g,fi,&f.fields["m_pSurf"])?.context("surface pointer")?;
            let surface=&g.objects[si].class_name;
            let first=pointer(g,fi,&f.fields["m_pFirstLoop"])?.context("missing loop")?;
            let mut loops=BTreeSet::from([first]);
            let mut li=first;
            while let Some(n)=pointer(g,li,&g.objects[li].fields["m_nextLoop"])?{
                ensure!(loops.len()<128&&loops.insert(n),"loop cycle or budget");li=n;
            }
            let mesh=native_saved_mesh::face(g,fi)?.context("missing face mesh")?;
            let replay=match surface.as_str(){
                "CylSurf"=>cylinder_replay(&mesh,loops.len()==1)?,
                "SurfRev"=>surf_rev_grid(g,fi,&mesh)?,
                _=>anyhow::bail!("unsupported surface {surface}"),
            };
            println!("{}",json!({"kind":"face","source_owner_id":owner,"face_object":fi,"source_object":si,
                "surface_class":surface,"native_body_sha256":r.source.body_sha256,"face_tag":mesh.face_tag,
                "render_style_id":mesh.render_style_id,"loop_count":loops.len(),
                "region_count":f.fields["m_faceRegions"].as_array().context("region count")?.len(),
                "vertices":pts(&mesh.vertices),"normals":pts(&mesh.normals),"triangles":mesh.triangles,"replay":replay}));
        }
        Ok(())
    })?;
    ensure!(seen==wanted.keys().copied().collect(),"missing owner");
    ensure!(rf.unread_streams().is_empty(),"unread native streams");
    Ok(())
}
