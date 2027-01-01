#!/usr/bin/env python3
"""Render a local source-exact production-walk witness/mutation probe.
The generated probe emits per-owner values only for local audit. Do not
publish its output or the model. Compile with a pinned feature-enabled
rvt library and dependency paths, then run on the pinned 2025 fixture.
"""
import argparse
from pathlib import Path

PREFIX = 'use std::collections::BTreeMap;\nuse rvt::{research::partition_schema_mvp, walker, RevitFile};\n'
SUFFIX = 'fn main(){\n    use walker::InstanceField as F;\n    let mut f=RevitFile::open(std::env::args().nth(1).unwrap()).unwrap();\n    assert_eq!(f.basic_file_info().unwrap().version,2025);\n    assert_eq!(f.layout_release().unwrap(),2025);\n    let elements:Vec<_>=walker::iter_elements(&mut f).unwrap().collect();\n    assert!(f.unread_streams().is_empty());\n    let got=collect_native_2025_mitres(&elements);\n    assert_eq!(got.len(),2);\n    let mut refused=0;\n    for (id,row) in &got{\n        let owner=elements.iter().find(|e|e.id==Some(*id)).unwrap();\n        for mutate in [\n            |w:&mut walker::DecodedElement|{w.class="Floor".into();},\n            |w:&mut walker::DecodedElement|{w.provenance.source_offset=None;},\n            |w:&mut walker::DecodedElement|{w.fields.retain(|(n,_)|n!="m_wall_whole");},\n            |w:&mut walker::DecodedElement|{w.fields.push(("m_wall_whole".into(),F::Bool(true)));},\n            |w:&mut walker::DecodedElement|{w.fields.retain(|(n,_)|n!="m_wall_join_start_layer_edge_reaches");},\n            |w:&mut walker::DecodedElement|{w.fields.push(("m_wall_join_end_layer_edge_reaches".into(),F::Vector(vec![])));},\n            |w:&mut walker::DecodedElement|{w.fields.push(("m_wall_join_start_reach".into(),F::Float{value:0.,size:8}));},\n            |w:&mut walker::DecodedElement|{w.fields.push(("m_wall_cut_by".into(),F::Vector(vec![])));},\n            |w:&mut walker::DecodedElement|{w.fields.retain(|(n,_)|n!="m_wall_bounded");},\n            |w:&mut walker::DecodedElement|{w.fields.iter_mut().find(|(n,_)|n=="m_bboxDepth").unwrap().1=F::Float{value:100.,size:8};},\n            |w:&mut walker::DecodedElement|{w.fields.iter_mut().find(|(n,_)|n=="m_wall_curve_length").unwrap().1=F::Float{value:100.,size:8};},\n            |w:&mut walker::DecodedElement|{w.fields.iter_mut().find(|(n,_)|n=="m_wall_join_start_layer_edge_reaches").unwrap().1=F::Vector(vec![F::Float{value:0.,size:8},F::Float{value:1.,size:8}]);},\n            |w:&mut walker::DecodedElement|{w.fields.push(("m_profile_extent".into(),F::Vector(vec![])));},\n        ] {\n            let mut damaged=owner.clone();mutate(&mut damaged);\n            assert!(native_mitre_witness(&damaged).is_none());refused+=1;\n        }\n        let mut duplicate=elements.clone();duplicate.push(owner.clone());assert!(!collect_native_2025_mitres(&duplicate).contains_key(id));refused+=1;\n        println!("{id}\\t{}\\t{}\\t{}\\t{}",row[0],row[1],row[2],row[3]);\n    }\n    eprintln!("native_certificate_count={} adverse_controls_refused={}",got.len(),refused);\n}\n'
def render(repo,out):
    text=(repo/'src/ifc/bimcollect_quantity_recovery.rs').read_text()
    start=text.index('pub(crate) type Native2025Mitres')
    end=text.index('const MITRE_2025_METHOD:',start)
    witness=text[start:end]
    assert 'fn native_mitre_witness' in witness and 'fn collect_native_2025_mitres' in witness
    # The witness implementation is compiled unchanged, with crate-root public
    # research aliases resolving the same decoder types.
    with out.open('x') as dst:dst.write(PREFIX+witness+SUFFIX)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('repo',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();render(a.repo,a.out)
