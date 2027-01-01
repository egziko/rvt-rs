#!/usr/bin/env python3
"""Render standalone tests against exact candidate source and licensed RVT only.
No hard-coded native identification. All stdout is aggregate. Existing source
module and consumer functions are assembled verbatim (no production edits).
These use the pinned unstable-research library for graph access.
"""
import pathlib,sys
repo,out=map(pathlib.Path,sys.argv[1:]);out.mkdir(parents=True,exist_ok=True)
here=pathlib.Path(__file__).resolve().parent
src=(repo/'src/ifc/m57_roof_source.rs').read_text();(out/'roof_source.rs').write_text(src);(out/'m59_roof_area.rs').write_text((repo/'src/ifc/m59_roof_area.rs').read_text())
(out/'roof_source_mutations.rs').write_text(src+'\n'+(here/'source_mutation_tail.rs').read_text())
imports='use rvt::{RevitFile,research::{graph_value,native_document,native_parameters,native_saved_mesh,native_parametric_surface}};\n'
(out/'test_source.rs').write_text(imports+'mod roof_source_mutations;\nfn main()->anyhow::Result<()> {let mut a=std::env::args().skip(1);let mut rf=RevitFile::open(a.next().unwrap())?;roof_source_mutations::replay(&mut rf,a.next().unwrap().parse()?) }\n')
s=(repo/'src/ifc/m57_roof_projected.rs').read_text()
s=s[s.find('use super::'):s.find('pub(super) fn propose(')]
s=s.replace('use super::{IfcModel,bimcollect_quantity_recovery::Proposal,entities::{IfcEntity,PropertySet,PropertyValue,SolidShape,BrepTriangle},step_writer::{self,Placement}};','use rvt::ifc::{IfcModel,entities::{IfcEntity,PropertySet,PropertyValue,SolidShape,BrepTriangle},step_writer::{self,Placement}};')
s=s.replace('use crate::RevitFile;','use rvt::RevitFile;').replace('#[path="m57_roof_source.rs"]','#[path="roof_source.rs"]').replace('super::saved_meshes::opened_hosts','opened_hosts').replace('super::export_content::ROOF_EXTRUSION_BODY_SOURCE','"partition_roof_extrusion"').replace('pub(super) const METHOD','const METHOD').replace('pub(super) const NET_METHOD','const NET_METHOD')
t=(repo/'src/ifc/saved_meshes.rs').read_text();f=t[t.index('pub(super) fn opened_hosts'):t.index('/// The walls that embed a curtain wall')].replace('pub(super) fn','fn')
assert 'use super::' not in s and 'super::' not in s and 'fn geometry_matches' in s
(out/'test_consumer.rs').write_text('use rvt::research::{graph_value,native_document,native_parameters,native_saved_mesh,native_parametric_surface};\n'+s+'\n'+f+'\n'+(here/'consumer_replay_tail.rs').read_text())
