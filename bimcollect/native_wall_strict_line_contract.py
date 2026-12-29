#!/usr/bin/env python3
"""Compile exact strict framed-wall scanner/curve code against mocked partition I/O."""
import argparse
import os
import pathlib
import subprocess
import tempfile

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo",type=pathlib.Path)
    p.add_argument("--rustc",default="rustc")
    args=p.parse_args()
    s=(args.repo/"src/research/partition_beam_axes.rs").read_text()

    def chunk(start,end):
        i=s.index(start)
        return s[i:s.index(end,i)]

    takeoff=(args.repo/"src/ifc/bimcollect_takeoff.rs").read_text()
    endpoint_start=takeoff.index("fn confirmed_2023_location_length(")
    endpoint_end=takeoff.index("/// Additional opt-in estimating review",endpoint_start)
    parts=[
'''#![allow(dead_code)]
use std::collections::{BTreeMap,BTreeSet};
use std::sync::Arc;
type Result<T> = std::result::Result<T,()>;
const BOUNDED_LINE_TAG:[u8;4]=[4,0,8,1];const BEAM_DATA_WINDOW:usize=0x10000;const HORIZONTAL_EPS:f64=1e-9;
mod le_bytes {
 pub fn f64_at(b:&[u8],p:usize)->Option<f64>{Some(f64::from_le_bytes(b.get(p..p+8)?.try_into().ok()?))}
 pub fn u64_at(b:&[u8],p:usize)->Option<u64>{Some(u64::from_le_bytes(b.get(p..p+8)?.try_into().ok()?))}
}
mod memchr { pub mod memmem {
   pub fn find(data:&[u8],pattern:&[u8])->Option<usize>{data.windows(pattern.len()).position(|w|w==pattern)}
}}
mod partition_names {
 pub const HEADER:[u8;10]=[0xff,0xff,0xff,0xff,0xc0,0x02,1,0,0,0];
 pub struct Layout {pub header:[u8;10]}
 pub fn element_data_layout(release:u32)->Option<Layout>{(release==2023).then_some(Layout{header:HEADER})}
 impl Layout{pub fn id_at(&self,b:&[u8],p:usize)->Option<u32>{Some(u32::from_le_bytes(b.get(p..p+4)?.try_into().ok()?))}}
}
struct Inflated(Vec<u8>); impl Inflated {fn bytes(&self)->&[u8]{&self.0}}
struct RevitFile {parts:BTreeMap<String,Arc<Inflated>>,bad_partition:Option<String>,bad_header:Option<String>}
impl RevitFile{
 fn partition_stream_names(&self)->Vec<String>{self.parts.keys().cloned().collect()}
 fn inflated_partition(&mut self,n:&str)->Result<Arc<Inflated>>{if self.bad_partition.as_deref()==Some(n){return Err(());} self.parts.get(n).cloned().ok_or(())}
 fn header_hits(&mut self,n:&str,h:&[u8])->Result<Arc<Vec<usize>>>{if self.bad_header.as_deref()==Some(n){return Err(());} let p=self.inflated_partition(n)?;Ok(Arc::new(p.bytes().windows(h.len()).enumerate().filter_map(|(i,w)|(w==h).then_some(i)).collect()))}
}
''',
        chunk("#[derive(Debug, Clone, Copy, PartialEq)]\npub struct BoundedLine","/// The first bounded line in"),
        chunk("#[derive(Debug, Clone, Copy, PartialEq)]\npub struct BoundedArc","/// The arc a wall's data stores"),
        chunk("pub(crate) fn scan_strict_wall_lines(","/// A beam's location line (RE-428)"),
        takeoff[endpoint_start:endpoint_end],
'''
fn line(kind:u64,a:[f64;8])->Vec<u8>{let mut v=kind.to_le_bytes().to_vec();v.extend(BOUNDED_LINE_TAG);for x in a{v.extend(x.to_le_bytes());}v}
fn good(l:f64)->Vec<u8>{line(0,[0.,l,2.,3.,0.,1.,0.,0.])}
fn bad()->Vec<u8>{line(0,[1.,0.,2.,3.,0.,1.,0.,0.])}
fn sloped()->Vec<u8>{line(0,[0.,10.,2.,3.,0.,0.6,0.,0.8])}
fn arc()->Vec<u8>{let mut v=1u64.to_le_bytes().to_vec();v.extend(BOUNDED_LINE_TAG);for x in [0.0f64,1.0,1.,0.,0.,0.,1.,0.,3.,2.,3.,0.]{v.extend(x.to_le_bytes());}v}
fn frame(id:u32,body:Vec<u8>)->Vec<u8>{let mut v=partition_names::HEADER.to_vec();v.extend(id.to_le_bytes());v.extend([0u8;4]);v.extend(body);v}
fn file(parts:Vec<Vec<u8>>)->RevitFile{RevitFile{parts:parts.into_iter().enumerate().map(|(n,p)|(format!("Partitions/{n}"),Arc::new(Inflated(p)))).collect(),bad_partition:None,bad_header:None}}
fn found(f:&mut RevitFile)->BTreeMap<u32,BoundedLine>{scan_strict_wall_lines(f,2023,&BTreeSet::from([42])).unwrap()}
#[test] fn valid(){assert_eq!(found(&mut file(vec![frame(42,good(10.))]))[&42].end_parameter,10.);}
#[test] fn agreeing_duplicate(){let a=frame(42,good(10.));assert_eq!(found(&mut file(vec![a.clone(),a]))[&42].end_parameter,10.);}
#[test] fn conflicting_duplicate(){assert!(found(&mut file(vec![frame(42,good(10.)),frame(42,good(11.))])).is_empty());}
#[test] fn conflicting_same_partition(){assert!(found(&mut file(vec![[frame(42,good(10.)),frame(42,good(11.))].concat()])).is_empty());}
#[test] fn malformed_first_tag_before_valid(){assert!(found(&mut file(vec![frame(42,[bad(),good(10.)].concat())])).is_empty());}
#[test] fn invalid_sibling_then_valid(){assert!(found(&mut file(vec![frame(42,bad()),frame(42,good(10.))])).is_empty());}
#[test] fn missing_line_sibling(){assert!(found(&mut file(vec![frame(42,vec![]),frame(42,good(10.))])).is_empty());}
#[test] fn arc_refused(){assert!(found(&mut file(vec![frame(42,arc())])).is_empty());}
#[test] fn sloped_refused(){assert!(found(&mut file(vec![frame(42,sloped())])).is_empty());}
#[test] fn unrelated_bad_preserves(){assert_eq!(found(&mut file(vec![[frame(43,bad()),frame(42,good(10.))].concat()]))[&42].end_parameter,10.);}
#[test] fn unread_partition_refuses_all(){let mut f=file(vec![frame(42,good(10.)),frame(43,good(11.))]);f.bad_partition=Some("Partitions/1".into());assert!(found(&mut f).is_empty());}
#[test] fn unread_header_refuses_all(){let mut f=file(vec![frame(42,good(10.)),frame(43,good(11.))]);f.bad_header=Some("Partitions/1".into());assert!(found(&mut f).is_empty());}
#[test] fn release_guard(){let mut f=file(vec![frame(42,good(10.))]);assert!(scan_strict_wall_lines(&mut f,2024,&BTreeSet::from([42])).unwrap().is_empty());}
''',

        '''
#[test] fn endpoint_equal(){let l=([2.,3.],[2.,13.]);assert_eq!(confirmed_2023_location_length(l,l),Some(10.));}
#[test] fn endpoint_reverse(){let l=([2.,3.],[2.,13.]);assert_eq!(confirmed_2023_location_length(l,(l.1,l.0)),Some(10.));}
#[test] fn endpoint_reject_parallel_equal_length(){let l=([2.,3.],[2.,13.]);assert_eq!(confirmed_2023_location_length(l,([3.,3.],[3.,13.])),None);}
#[test] fn endpoint_reject_shift_equal_length(){let l=([2.,3.],[2.,13.]);assert_eq!(confirmed_2023_location_length(l,([2.,4.],[2.,14.])),None);}
#[test] fn endpoint_reject_different_length(){let l=([2.,3.],[2.,13.]);assert_eq!(confirmed_2023_location_length(l,([2.,3.],[2.,13.01])),None);}
#[test] fn endpoint_reject_nonfinite(){let l=([2.,3.],[2.,13.]);assert_eq!(confirmed_2023_location_length(l,([f64::NAN,3.],l.1)),None);}
#[test] fn endpoint_reject_degenerate(){let p=[2.,3.];assert_eq!(confirmed_2023_location_length((p,p),(p,p)),None);}
'''
    ]
    with tempfile.TemporaryDirectory(prefix="m10-wall-strict-") as d:
        source=pathlib.Path(d)/"probe.rs"
        binary=pathlib.Path(d)/("probe.exe" if os.name=="nt" else "probe")
        source.write_text("\n".join(parts))
        subprocess.run([args.rustc,"--edition=2024","--test",str(source),"-o",str(binary)],check=True)
        subprocess.run([str(binary)],check=True)

if __name__=="__main__":
    main()
