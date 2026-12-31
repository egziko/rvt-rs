//! Read raw current 2022 rectangular cut perimeter evidence only; no IFC mutation.
use anyhow::{Result,ensure};
use rvt::RevitFile;
use rvt::research::{native_document,native_opening_dimension_witness};
use rvt::research::graph_value::Fv;
use rvt::research::native_parameters::ObjectGraph;
use serde_json::json;
use std::collections::{BTreeMap,BTreeSet};
/// Native perimeter is only eligible on a current drawn symbol whose own
/// exact channel-102 root edge resolves one closed four-line CurveLoop.
/// No token-only fallback, bounding rectangle, diagonal, repeated corner,
/// partial line, or arbitrary projected shape qualifies. This helper is
/// invoked only by the 2022 opt-in legacy owner census, not default export.
fn cut_loop_target(g: &ObjectGraph, source: usize, p: &Fv, class: &str) -> Option<usize> {
    let offset = usize::try_from(p["offset"].as_u64()?).ok()?;
    let token = u32::try_from(p["pointer_token"].as_u64()?).ok()?;
    let tag = u16::try_from(p["class_tag"].as_u64()?).ok()?;
    if token == 0 {
        return None;
    }
    let mut matching = g.edges.iter()
        .filter(|e| e.source_object_index == source && e.pointer_offset == offset);
    let e = matching.next()?;
    if matching.next().is_some() || e.pointer_token != token || e.target_class_tag != tag {
        return None;
    }
    let obj = g.objects.get(e.target_object_index)?;
    (obj.class_name == class && obj.class_tag == tag && obj.token == token
        && e.target_object_index != source).then_some(e.target_object_index)
}
fn cut_loop_tuple<const N: usize>(v: &Fv) -> Option<[f64; N]> {
    let a = v.as_array()?;
    if a.len() != N {
        return None;
    }
    let mut out = [0.; N];
    for (i, x) in a.iter().enumerate() {
        out[i] = x.as_f64()?;
        if !out[i].is_finite() {
            return None;
        }
    }
    Some(out)
}
fn source_rectangular_cut(g: &ObjectGraph) -> Option<([f64; 2], f64)> {
    let root = g.objects.first()?;
    let [p] = root.fields.get("m_pCutLoops")?.as_array()? else { return None };
    let idx = cut_loop_target(g, 0, p, "CurveLoop")?;
    let lp = &g.objects[idx];
    if lp.fields.get("m_open")?.as_bool() != Some(false) {
        return None;
    }
    let [a, b, c, d] = lp.fields.get("m_curves")?.as_array()? else { return None };
    let mut ends = [[[0.; 3]; 2]; 4];
    let mut seen = BTreeSet::new();
    for (i, p) in [a, b, c, d].into_iter().enumerate() {
        let k = cut_loop_target(g, idx, p, "GLine")?;
        if !seen.insert(k) {
            return None;
        }
        let line = &g.objects[k];
        let origin = cut_loop_tuple::<3>(line.fields.get("m_origin")?)?;
        let dir = cut_loop_tuple::<3>(line.fields.get("m_dirVec")?)?;
        let params = cut_loop_tuple::<2>(line.fields.get("m_endParams")?)?;
        for j in 0..2 {
            for k in 0..3 {
                ends[i][j][k] = origin[k] + dir[k] * params[j];
                if !ends[i][j][k].is_finite() {
                    return None;
                }
            }
        }
    }
    rectangular_cut_ends(ends)
}
fn rectangular_cut_ends(ends: [[[f64; 3]; 2]; 4]) -> Option<([f64; 2], f64)> {
    const TOL: f64 = 1e-9;
    let near = |a: f64, b: f64| (a - b).abs() <= TOL;
    let mut lo = [f64::INFINITY; 3];
    let mut hi = [f64::NEG_INFINITY; 3];
    for (i, e) in ends.iter().enumerate() {
        for k in 0..3 {
            if !near(e[1][k], ends[(i + 1) % 4][0][k]) {
                return None;
            }
        }
        for p in e {
            for k in 0..3 {
                lo[k] = lo[k].min(p[k]);
                hi[k] = hi[k].max(p[k]);
            }
        }
    }
    let w = hi[0] - lo[0];
    let h = hi[2] - lo[2];
    if !near(lo[1], hi[1]) || w <= 2. * TOL || h <= 2. * TOL
        || !w.is_finite() || !h.is_finite()
    {
        return None;
    }
    let mut corners = BTreeSet::new();
    let mut prev = None;
    let mut perimeter = 0.;
    for e in ends {
        let mut xy = [0; 2];
        for (i, p) in e.iter().enumerate() {
            let bit = |k: usize| {
                if near(p[k], lo[k]) { Some(0) }
                else if near(p[k], hi[k]) { Some(1) }
                else { None }
            };
            xy[i] = bit(0)? + 2 * bit(2)?;
            if !near(p[1], lo[1]) {
                return None;
            }
        }
        let edge = xy[0] ^ xy[1];
        if !matches!(edge, 1 | 2) || prev == Some(edge) || !corners.insert(xy[0]) {
            return None;
        }
        prev = Some(edge);
        perimeter += (0..3).map(|k| (e[1][k] - e[0][k]).powi(2)).sum::<f64>().sqrt();
    }
    if corners.len() != 4 || !perimeter.is_finite() || (perimeter - 2. * (w + h)).abs() > 4. * TOL {
        return None;
    }
    Some(([w, h], perimeter))
}

fn main()->Result<()>{
 let a:Vec<_>=std::env::args().collect();ensure!(a.len()==3,"model ids");
 let requested: Vec<u64> = serde_json::from_reader(std::fs::File::open(&a[2])?)?;
 let ids:BTreeSet<u64> = requested.iter().copied().collect();
 ensure!(!ids.is_empty() && ids.len()==requested.len() && !ids.contains(&0),"unique positive IDs");
 let mut rf=RevitFile::open_with_limits(&a[1],rvt::cli::open_limits(None,None,true))?;
 let census=native_opening_dimension_witness::read_legacy_openings(&mut rf,&ids)?;
 ensure!(census["saved_release"]==2022 && census["layout_release"]==2022 && census["read_complete"]==true,
 "expected complete 2022 current owner graph");
 let drawn:BTreeSet<u64>=ids.iter().filter_map(|id|census["records"][id.to_string()]["native_drawn_symbol_id"].as_u64()).collect();
 let opts=native_document::Options{selected_ids:drawn.clone(),releases:2022..=2022,..Default::default()};
 let mut rects=BTreeMap::new();
 let summary=native_document::extract(&mut rf,&opts,|record|{
  let id=record.identity.element_id;
  if drawn.contains(&id)&&record.channel==102 {
   let vals=if record.status=="complete_bounded_graph" {record.graph.as_ref().and_then(source_rectangular_cut)}else{None};
   if rects.insert(id,vals).is_some(){rects.insert(id,None);}
  }
  Ok(())
 })?;
 ensure!(rf.unread_streams().is_empty() && summary.unread_partitions.is_empty(),"incomplete cut graph");
 let results:Vec<_>=ids.iter().map(|id|{
  let r=&census["records"][id.to_string()];let dr=r["native_drawn_symbol_id"].as_u64();json!([id,dr,dr.and_then(|id|rects.get(&id)).copied().flatten()])
 }).collect();
 println!("{}",json!({"records":results,"symbols":rects,"census":serde_json::from_str::<serde_json::Value>(&census.to_string())?}));Ok(())
}
