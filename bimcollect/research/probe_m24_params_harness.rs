pub use rvt::RevitFile;
pub use rvt::ifc;
pub use rvt::research;
#[path="patch/src/ifc/revit_mep_properties.rs"]
mod mep;
use std::collections::BTreeMap;
fn main()->anyhow::Result<()> {
    let a:Vec<_>=std::env::args().collect();
    let j:BTreeMap<u64,String>=serde_json::from_str(&std::fs::read_to_string(&a[2])?)?;
    let ids=j.into_iter().map(|(id,class)|(id,mep::Class::ifc(&class).unwrap())).collect();
    let mut rf=RevitFile::open(&a[1])?;
    println!("{}",serde_json::to_string(&mep::read(&mut rf,&ids)?)?);
    Ok(())
}
