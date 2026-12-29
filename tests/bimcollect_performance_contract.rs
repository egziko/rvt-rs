//! Exactness checks for the performance-only scan and writer changes.
use flate2::{Compression, read::DeflateDecoder, write::DeflateEncoder};
use rvt::compression::{
    GZIP_MAGIC, InflateLimits, find_gzip_offsets, inflate_member_at_with_limits,
};
use rvt::ifc::{
    IfcModel, Storey,
    step_writer::{StepOptions, write_step_to},
};
use std::io::{Read, Write};

#[test]
fn gzip_marker_scan_matches_scalar_search() {
    let mut state = 0x1357_9bdf_u32;
    let mut bytes = Vec::new();
    for i in 0..131_101 {
        state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        bytes.push((state >> 24) as u8);
        if i % 97 == 0 {
            bytes.extend_from_slice(&GZIP_MAGIC);
            bytes.extend_from_slice(&GZIP_MAGIC);
        }
    }
    bytes.extend_from_slice(&GZIP_MAGIC[..2]); // trailing truncated marker
    for input in [
        &[][..],
        &GZIP_MAGIC[..1],
        &GZIP_MAGIC[..2],
        &GZIP_MAGIC[..],
        &bytes[..],
        &bytes[1..],
    ] {
        let expected = input
            .windows(3)
            .enumerate()
            .filter_map(|(i, window)| (window == GZIP_MAGIC).then_some(i))
            .collect::<Vec<_>>();
        assert_eq!(find_gzip_offsets(input), expected);
    }
}

#[test]
fn zero_copy_inflate_preserves_consumed_bytes_and_limits() {
    // The raw member may be followed by other Revit bytes or lack its gzip
    // trailer. The old read adapter is the oracle for these accepted cases.
    let payload = (0..262_147).map(|i| (i % 251) as u8).collect::<Vec<_>>();
    let mut encoder = DeflateEncoder::new(Vec::new(), Compression::default());
    encoder.write_all(&payload).unwrap();
    let compressed = encoder.finish().unwrap();
    let header = [0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 0xff];
    for tail in [&[][..], &[0u8; 8][..], &[0x1f, 0x8b, 8, 0, 0, 0, 0, 0][..]] {
        let mut member = vec![0x42; 7];
        member.extend(header);
        member.extend_from_slice(&compressed);
        member.extend_from_slice(tail);
        let mut old = DeflateDecoder::new(&member[7 + header.len()..]);
        let mut expected = Vec::new();
        old.read_to_end(&mut expected).unwrap();
        let (actual, consumed) =
            inflate_member_at_with_limits(&member, 7, InflateLimits::default()).unwrap();
        assert_eq!(actual, expected);
        assert_eq!(actual, payload);
        assert_eq!(consumed, header.len() + old.total_in() as usize);
        let mut limit = InflateLimits::default();
        limit.max_output_bytes = payload.len();
        assert!(inflate_member_at_with_limits(&member, 7, limit).is_ok());
        limit.max_output_bytes -= 1;
        assert!(matches!(
            inflate_member_at_with_limits(&member, 7, limit),
            Err(rvt::Error::DecompressLimitExceeded(_))
        ));
    }
}

#[test]
fn step_guard_still_refuses_nonfinite_numbers_but_not_strings() {
    let mut model = IfcModel::default();
    model.project_name = Some("NaN infinity -inf 'literal'".into());
    model.building_storeys.push(Storey {
        name: "inf storey".into(),
        elevation_feet: 0.0,
    });
    let options = StepOptions {
        timestamp: Some(946684800),
    };
    let mut out = Vec::new();
    let bytes = write_step_to(&model, &options, &mut out).unwrap();
    assert_eq!(bytes, out.len() as u64);
    assert!(String::from_utf8(out).unwrap().contains("inf storey"));
    for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
        model.building_storeys[0].elevation_feet = value;
        assert!(write_step_to(&model, &options, Vec::new()).is_err());
    }
}

/// Exercise the actual export cancellation boundary after the storeys' pass
/// retained a registry. Run with mask 32 or 96 and the public room/door
/// fixture (or a model with a saved-graphics phase).
#[cfg(feature = "unstable-research")]
#[test]
fn retained_definitions_are_dropped_on_cancelled_export() {
    use rvt::control::{CancelToken, Stage, WalkerControl};
    use rvt::ifc::{
        ExportOptions, ExportQualityMode, SavedMeshChoice, run_export_with_limits_and_control,
    };
    use rvt::research::native_document::{record_passes, take_passes};
    use rvt::walker::WalkerLimits;

    let Ok(path) = std::env::var("RVT_PERF_CANCEL_FIXTURE") else {
        eprintln!("provide RVT_PERF_CANCEL_FIXTURE to run the real-file test");
        return;
    };
    let mut file = rvt::RevitFile::open(path).unwrap();
    let options = ExportOptions::default()
        .with_mode(ExportQualityMode::Geometry)
        .with_revit_property_sets(true)
        .with_saved_meshes(SavedMeshChoice::All);
    let token = CancelToken::new();
    let cancel = token.clone();
    let control = WalkerControl::new()
        .with_cancel(token)
        .with_progress(move |event| {
            if event.stage == Stage::SavedGraphics {
                cancel.cancel();
            }
        });
    record_passes();
    let result =
        run_export_with_limits_and_control(&mut file, &options, WalkerLimits::default(), &control);
    let ledger = take_passes();
    assert!(matches!(result, Err(rvt::Error::Cancelled)));
    let retained = ledger
        .iter()
        .position(|pass| pass.kind == "definitions retained for properties")
        .expect("fixture/mask must retain definitions before cancellation");
    assert!(
        ledger[retained + 1..].iter().any(|pass| {
            pass.kind == "definitions dropped"
                && pass.caller.file().ends_with("ifc/export_pipeline.rs")
        }),
        "cancelled export did not release the retained registry"
    );
}
