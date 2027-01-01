// Independent native-source census. Keep emitted per-owner rows local;
// only the downstream aggregate report is suitable for publication.
use rvt::{RevitFile,research::partition_schema_mvp as mvp,walker::WalkerLimits};
fn certify(w: &rvt::walker::DecodedElement) -> Option<[f64;4]> {
    let axis=mvp::wall_axis_from_fields(&w.fields)?;
    let ends=mvp::wall_layer_ends_from_fields(&w.fields)?;
    let box6=mvp::element_record_bbox(w)?;
    if ends.widths.len()!=1 || !mvp::wall_cut_by_from_fields(&w.fields).is_empty()
        || !mvp::wall_top_cutters_from_fields(&w.fields).is_empty()
        || !mvp::wall_base_cutters_from_fields(&w.fields).is_empty()
        || axis.join_reach_feet.iter().any(Option::is_some) {return None;}
    let width=ends.widths[0];
    if !(width.is_finite() && width>0.0) {return None;}
    let equal=|x:f64,y:f64| x.is_finite()&&y.is_finite()&&(x-y).abs()<=1e-8*width.max(1.0);
    if !equal(width,axis.thickness_feet) {return None;}
    let d=[axis.end[0]-axis.start[0],axis.end[1]-axis.start[1]];
    let length=d[0].hypot(d[1]);
    if !length.is_finite() || length<=0.0 {return None;}
    let along=[d[0]/length,d[1]/length];
    if !(equal(ends.exterior[0].hypot(ends.exterior[1]),1.0)
        && equal(along[0]*ends.exterior[0]+along[1]*ends.exterior[1],0.0)
        && (equal(along[0].abs(),1.0)||equal(along[1].abs(),1.0))) {return None;}
    let (start,end)=match (&ends.reach_feet[0],&ends.reach_feet[1]) {
        (Some(s),None) if s.len()==1 => (s[0],[0.0;2]),
        (None,Some(e)) if e.len()==1 => ([0.0;2],e[0]),
        _=>return None,
    };
    let m=if start==[0.0;2]{end}else{start};
    if !(equal(m[0]+m[1],0.0)&&equal((m[0]-m[1]).abs(),width)) {return None;}
    let l=[length+start[0]+end[0],length+start[1]+end[1]];
    if l.iter().any(|x| !x.is_finite()||*x<=0.0) {return None;}
    // Rebuild native plan extrema from the original owned axis and layer-end
    // reach, not from the IFC. Record bbox independently corroborates them.
    let mut low=[f64::INFINITY;2];let mut high=[f64::NEG_INFINITY;2];
    for j in 0..2 {
        let sign=if j==0{1.0}else{-1.0};
        for t in [-start[j],length+end[j]] {
            for k in 0..2 {
                let p=axis.start[k]+along[k]*t+sign*ends.exterior[k]*width/2.0;
                low[k]=low[k].min(p);high[k]=high[k].max(p);
            }
        }
    }
    if !(equal(low[0],box6[0])&&equal(low[1],box6[1])&&equal(high[0],box6[3])&&equal(high[1],box6[4])) {return None;}
    let height=box6[5]-box6[2];
    if !height.is_finite()||height<=0.0{return None;}
    Some([width*(l[0]+l[1])/2.0,l[0].max(l[1]),width,height])
}
fn main() {
    let mut rf=RevitFile::open(std::env::args().nth(1).expect("RVT")).expect("native open");
    assert_eq!(rf.basic_file_info().unwrap().version, 2025);
    assert_eq!(rf.layout_release().unwrap(),2025);
    let out=mvp::recover_partition_schema_mvp(&mut rf,2025,WalkerLimits::default()).unwrap();
    let mut seen=std::collections::BTreeSet::new();
    for w in out.walls {
        let id=w.id.expect("native wall id");
        assert!(seen.insert(id),"ambiguous native owner");
        if let Some([a,l,w,h])=certify(&w) { println!("{id}\t{a}\t{l}\t{w}\t{h}"); }
    }
    eprintln!("unique_native_walls={}",seen.len());
}
