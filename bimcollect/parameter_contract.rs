//! External real-file contract: run separate processes under masks 0 and 128,
//! then compare stdout byte-for-byte. Each line is a serialized native record
//! metadata projection (including diagnostic), public full Summary, or the
//! final named element parameter output.
use rvt::RevitFile;
use rvt::research::{native_document, native_element_parameters};
use std::{
    collections::BTreeSet,
    io::{BufWriter, Write},
};
fn main() {
    let path = std::env::args_os().nth(1).expect("RVT path");
    let mut file = RevitFile::open(&path).expect("open fixture");
    let opts = native_document::Options {
        selected_classes: BTreeSet::from([
            "FamilyInstance".to_string(),
            "FamilySymbol".to_string(),
        ]),
        ..Default::default()
    };
    let stdout = std::io::stdout();
    let mut out = BufWriter::new(stdout.lock());
    let mut ids = BTreeSet::new();
    let mut with_definitions = 0usize;
    let mut with_declarations = 0usize;
    let summary = native_document::extract(&mut file, &opts, |record| {
        ids.insert(record.identity.element_id);
        if let Some(metadata) = &record.saved_metadata {
            with_definitions += usize::from(!metadata.parameter_definitions.is_empty());
            with_declarations += usize::from(!metadata.declared_custom_parameters.is_empty());
            assert!(
                metadata
                    .parameter_definitions
                    .windows(2)
                    .all(|pair| { pair[0].parameter_id < pair[1].parameter_id })
            );
        }
        serde_json::to_writer(
            &mut out,
            &(
                record.identity.element_id,
                record.class_name,
                record.status,
                record.saved_metadata,
                record.metadata_diagnostic,
            ),
        )?;
        writeln!(out)?;
        Ok(())
    })
    .expect("public full summary");
    assert!(!ids.is_empty(), "fixture needs family records");
    assert!(
        with_definitions > 0,
        "fixture needs real family definition metadata"
    );
    assert!(
        with_declarations > 0,
        "fixture needs real declared custom parameters"
    );
    assert!(
        !summary.parameter_definitions.is_empty(),
        "public summary must carry definitions"
    );
    assert!(
        summary.parameter_binding_context.is_object(),
        "public summary must carry binding context"
    );
    serde_json::to_writer(&mut out, &summary).unwrap();
    writeln!(out).unwrap();
    let mut file = RevitFile::open(path).expect("fresh handle");
    let saved = native_element_parameters::read(&mut file, &ids).expect("named parameter read");
    assert!(!saved.elements.is_empty(), "fixture needs named elements");
    serde_json::to_writer(
        &mut out,
        &(
            saved.elements,
            saved.unresolved_family_slots,
            saved.instance_parameters_without_value,
        ),
    )
    .unwrap();
    writeln!(out).unwrap();
    out.flush().unwrap();
}
