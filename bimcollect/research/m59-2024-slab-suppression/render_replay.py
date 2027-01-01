#!/usr/bin/env python3
"""Render exact private source-proof functions into a local feature-library replay.
No graph or model source is included in the generated executable's code.
"""
from pathlib import Path
import argparse
a=argparse.ArgumentParser()
a.add_argument("--source",type=Path,required=True,help="path to exact source checkout")
a.add_argument("--output",type=Path,required=True,help="new local replay Rust source")
args=a.parse_args()
src=(args.source/"src/ifc/m34_modern_slab_recovery.rs").read_text()
common=src[src.index("const FT"):src.index("/// Correction provenance")]
new=src[src.index("/// Explicit review-only suppression"):src.index("#[cfg(test)]\nmod tests")]
local=(args.source/"src/ifc/saved_meshes.rs").read_text()
local=local[local.index("pub(super) fn local_mesh"):local.index("/// Preserve native carrier")]
text='''#![allow(dead_code)]
use rvt::{RevitFile,control::WalkerControl,ifc::{IfcModel,entities::{BrepTriangle,IfcEntity,PropertySet,PropertyValue,SolidShape,Extrusion},step_writer::{self,Placement}},research::{graph_value::{self,Fv},native_document::{self,Options,Summary},native_parameters::ObjectGraph,native_saved_mesh::{self,Primitive}}};
use std::collections::{BTreeMap,BTreeSet};
struct RecoveryEntry {element_id:String,qto_set:&'static str,field:&'static str}
'''
text+=common+local+new+Path(__file__).with_name("replay_tail.rs").read_text()
text=text.replace("pub(super) ","").replace("crate::graph_value::","graph_value::").replace("super::entities::Extrusion","Extrusion").replace("super::bimcollect_quantity_recovery::RecoveryEntry","RecoveryEntry").replace("super::saved_meshes::local_mesh","local_mesh").replace("super::saved_meshes::SAVED_MESH_BODY_SOURCE",'"saved_graphics_mesh"')
args.output.write_text(text)
