// Research-only actual public full native extract parity, not a new runtime API.
use anyhow::Result;
use rvt::{RevitFile,research::native_document::{extract,Options,NATIVE_RELEASES}};
use std::{collections::BTreeSet,io::{self,BufWriter,Write}};
fn no_definition(_: &str)->bool {false}
fn main()->Result<()> {
    let args:Vec<_>=std::env::args().collect();
    anyhow::ensure!(args.len()==3,"usage: probe RVT full|extras|empty-filter|bounded");
    let mode=args[2].as_str();
    anyhow::ensure!(matches!(mode,"full"|"extras"|"empty-filter"|"bounded"),"bad mode");
    let mut rf=RevitFile::open(&args[1])?;
    let options=Options{
        selected_classes:BTreeSet::from_iter(["FamilyInstance","FamilySymbol","SWall","Floor","Roof","Level","ProjectPhase","MaterialElem"].into_iter().map(str::to_owned)),
        releases:NATIVE_RELEASES,
        record_extras:mode=="extras",
        definition_filter:(mode=="empty-filter").then_some(no_definition as fn(&str)->bool),
        filtered_parameters_only:mode=="empty-filter",
        max_graph_values:if mode=="bounded"{1}else{rvt::research::native_document::DEFAULT_GRAPH_VALUES},
        max_graph_objects:if mode=="bounded"{1}else{rvt::research::native_document::DEFAULT_GRAPH_VALUES},
        ..Options::default()
    };
    let mut stdout=BufWriter::new(io::stdout().lock());
    let result=extract(&mut rf,&options,|record| {
        serde_json::to_writer(&mut stdout,&record)?;
        stdout.write_all(b"\n")?;
        Ok(())
    });
    match result {
        Ok(summary)=>{serde_json::to_writer(&mut stdout,&summary)?;stdout.write_all(b"\n")?;},
        Err(error)=>{serde_json::to_writer(&mut stdout,&serde_json::json!({"error":error.to_string()}))?;stdout.write_all(b"\n")?;stdout.flush()?;return Err(error)},
    }
    stdout.flush()?;
    Ok(())
}
