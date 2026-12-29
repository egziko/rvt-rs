//! Read-only public-fixture witness for the native cut-floor recovery.
//! Link to a built default rvt library, then run with MODEL.rvt ELEMENT_ID.
//! The model mutation below is entirely in memory, on one throwaway element,
//! and produces no exported IFC or modified RVT. The diagnostic prints actual
//! geometry; never publish the log of a private/client model.
use rvt::{
    RevitFile,
    ifc::{
        ExportOptions, SavedMeshChoice,
        entities::{IfcEntity, PropertyValue, SolidShape},
        run_export, saved_meshes,
    },
};
fn main() {
    let p = std::env::args().nth(1).unwrap();
    let id = std::env::args().nth(2).unwrap();
    let mut rf = RevitFile::open(p).unwrap();
    let mut run = run_export(
        &mut rf,
        &ExportOptions::default().with_saved_meshes(SavedMeshChoice::Off),
    )
    .unwrap();
    let i = run
        .model
        .entities
        .iter()
        .position(|e| matches!(e,IfcEntity::BuildingElement{type_guid:Some(t),..} if *t==id))
        .unwrap();
    println!("OLD {i} {:?}", run.model.entities[i]);
    println!(
        "LAYERS {:?}",
        run.model.element_layers.get(&id.parse::<u32>().unwrap())
    );
    for e in &run.model.entities {
        if let IfcEntity::ElementPropertySet { element, set } = e
            && *element == i
        {
            println!("HELD {set:?}");
        }
        if let IfcEntity::VoidOpening { host, .. } = e
            && *host == i
        {
            println!("VOID {e:?}");
        }
    }
    let mut target = run.model.entities[i].clone();
    if let IfcEntity::BuildingElement {
        property_set: Some(set),
        ..
    } = &mut target
    {
        for p in &mut set.properties {
            if p.name == "BodySource" {
                p.value = PropertyValue::Text("partition_element_record_bbox".into());
            }
            if p.name == "ProfileResolved" {
                p.value = PropertyValue::Boolean(false);
            }
        }
    }
    run.model.entities = vec![target];
    run.model.body_pieces.clear();
    run.model.opening_cuts.clear();
    run.model.opening_solids.clear();
    let report = saved_meshes::attach(&mut rf, &mut run.model).unwrap();
    println!("ATTACH {report:?}");
    if let IfcEntity::BuildingElement {
        property_set: Some(set),
        solid_shape,
        ..
    } = &run.model.entities[0]
    {
        println!("NEW {set:?}");
        match solid_shape {
            Some(SolidShape::TriangulatedFaceSet {
                vertices_feet,
                triangles,
            })
            | Some(SolidShape::FacetedBrep {
                vertices_feet,
                triangles,
            }) => println!("MESH vertices {vertices_feet:?} triangles {triangles:?}"),
            x => println!("SHAPE {x:?}"),
        }
    }
    for e in &run.model.entities[1..] {
        println!("NEW_QTO {e:?}");
    }
}
