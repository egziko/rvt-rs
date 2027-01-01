use rvt::{RevitFile,research::partition_schema_mvp as mvp,walker::WalkerLimits};
fn main() {
    let mut rf=RevitFile::open(std::env::args().nth(1).expect("RVT")).expect("native open");
    assert_eq!(rf.basic_file_info().unwrap().version,2025);
    let out=mvp::recover_partition_schema_mvp(&mut rf,2025,WalkerLimits::default()).unwrap();
    for r in out.products {
        if r.class!="Roof" {continue;}
        let Some(p)=mvp::roof_extrusion_from_fields(&r.fields) else {continue;};
        let b=mvp::element_record_bbox(&r).unwrap();
        let run=b[p.axis+3]-b[p.axis];
        let len=p.top.windows(2).map(|w|(w[1].0-w[0].0).hypot(w[1].1-w[0].1)).sum::<f64>();
        let span=p.top.last().unwrap().0-p.top.first().unwrap().0;
        let monotone=p.top.windows(2).all(|w|w[1].0>w[0].0);
        println!("top_station_count={} monotone={} source_profile_chord_area_m2={} source_profile_projected_span_area_m2={}",p.top.len(),monotone,len*run*0.3048_f64.powi(2),span*run*0.3048_f64.powi(2));
    }
}
