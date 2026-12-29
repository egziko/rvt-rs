//! Research contract: ordered native callbacks never replay after a consumer error.
//! Run with RVT_PERF_NATIVE_WORKERS=4 (or 2/8) and a public RVT fixture.
#![cfg(feature = "unstable-research")]

use rvt::RevitFile;
use rvt::research::native_document::{Options, extract_graphs};
use std::collections::BTreeSet;

#[test]
fn consumer_error_does_not_replay_native_callbacks() {
    let Ok(path) = std::env::var("RVT_PERF_CANCEL_FIXTURE") else {
        eprintln!("provide RVT_PERF_CANCEL_FIXTURE to run the real-file test");
        return;
    };
    let mut file = RevitFile::open(path).unwrap();
    // Select all current records but decode only their cheap element prefixes.
    // The callback returns an error within its first batch.
    let options = Options {
        graph_classes: Some(BTreeSet::new()),
        ..Options::default()
    };
    let mut callbacks = 0;
    let result = extract_graphs(&mut file, &options, |_| {
        callbacks += 1;
        if callbacks == 3 {
            Err(std::io::Error::other("intentional native consumer abort").into())
        } else {
            Ok(())
        }
    });
    let error = result.expect_err("consumer's error must propagate");
    assert!(
        error
            .to_string()
            .contains("intentional native consumer abort")
    );
    assert_eq!(callbacks, 3, "consumer callback replayed after failure");
}

#[test]
fn parallel_native_record_order_is_stable_on_repeated_reads() {
    let Ok(path) = std::env::var("RVT_PERF_CANCEL_FIXTURE") else {
        eprintln!("provide RVT_PERF_CANCEL_FIXTURE to run the real-file test");
        return;
    };
    let mut file = RevitFile::open(path).unwrap();
    let options = Options {
        graph_classes: Some(BTreeSet::new()),
        ..Options::default()
    };
    let mut first = Vec::new();
    let a = extract_graphs(&mut file, &options, |record| {
        first.push((
            record.channel,
            record.identity.element_id,
            record.source.stream,
            record.source.group_record_offset,
            record.status,
        ));
        Ok(())
    })
    .unwrap();
    let mut second = Vec::new();
    let b = extract_graphs(&mut file, &options, |record| {
        second.push((
            record.channel,
            record.identity.element_id,
            record.source.stream,
            record.source.group_record_offset,
            record.status,
        ));
        Ok(())
    })
    .unwrap();
    assert!(!first.is_empty(), "fixture emitted no records");
    assert_eq!(a.emitted_records, b.emitted_records);
    assert_eq!(first, second);
}

/// Verify the whole ordered record and Summary contract, including metadata,
/// native record digest, and keep_body (omitted from serialized Record).
#[test]
fn full_native_contract_survives_abort_and_is_repeatable() {
    use sha2::{Digest, Sha256};
    let path = std::env::var("RVT_PERF_CANCEL_FIXTURE")
        .expect("provide a public RVT fixture for the real-file test");
    let options = Options {
        selected_classes: BTreeSet::from([
            "FamilyInstance".to_string(),
            "FamilySymbol".to_string(),
            "Wall".to_string(),
        ]),
        record_extras: true,
        keep_body: true,
        ..Options::default()
    };
    let contract = |file: &mut RevitFile| {
        let mut hash = Sha256::new();
        let mut callbacks = 0;
        let summary = extract_graphs(file, &options, |record| {
            callbacks += 1;
            let json = serde_json::to_vec(&record)?;
            hash.update((json.len() as u64).to_le_bytes());
            hash.update(json);
            let body = record.body.as_deref().expect("body requested");
            hash.update((body.len() as u64).to_le_bytes());
            hash.update(body);
            Ok(())
        })
        .unwrap();
        let records = hash
            .finalize()
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>();
        (callbacks, records, serde_json::to_value(summary).unwrap())
    };
    let mut file = RevitFile::open(&path).unwrap();
    let expected = contract(&mut file);
    assert!(expected.0 >= 3, "test needs records");
    // The first full scan can create the native record index. A subsequent
    // scan may omit partitions containing no selected records. This is a
    // traversal-statistic difference, not a change in decoded record evidence.
    let warm = contract(&mut file);
    assert_eq!((&warm.0, &warm.1), (&expected.0, &expected.1));
    let mut cold_summary = expected.2.clone();
    let mut warm_summary = warm.2.clone();
    let cold_parts = cold_summary
        .as_object_mut()
        .unwrap()
        .remove("partitions")
        .unwrap();
    let warm_parts = warm_summary
        .as_object_mut()
        .unwrap()
        .remove("partitions")
        .unwrap();
    assert_eq!(cold_summary, warm_summary, "non-traversal summary changed");
    for (part, stats) in warm_parts.as_object().unwrap() {
        assert_eq!(
            Some(stats),
            cold_parts.get(part),
            "cached partition statistics changed"
        );
    }
    for abort_at in [1, 3, 63, 64, 65] {
        if expected.0 < abort_at {
            continue;
        }
        let mut callbacks = 0;
        let result = extract_graphs(&mut file, &options, |_| {
            callbacks += 1;
            if callbacks == abort_at {
                Err(std::io::Error::other("intentional contract abort").into())
            } else {
                Ok(())
            }
        });
        assert!(
            result
                .expect_err("abort must propagate")
                .to_string()
                .contains("intentional contract abort")
        );
        assert_eq!(callbacks, abort_at);
        assert_eq!(contract(&mut file), warm, "reused warm handle after abort");
    }
    assert_eq!(contract(&mut RevitFile::open(&path).unwrap()), expected);
    // A cold abort builds the same complete index before decoding. Recovery
    // therefore must reproduce the warm result, with no duplicate record.
    let mut cold_abort = RevitFile::open(&path).unwrap();
    let failed = extract_graphs(&mut cold_abort, &options, |_| {
        Err(std::io::Error::other("cold contract abort").into())
    });
    assert!(
        failed
            .expect_err("cold abort must propagate")
            .to_string()
            .contains("cold contract abort")
    );
    assert_eq!(contract(&mut cold_abort), warm, "cold abort recovery");
    println!("native-full-contract: {} {}", expected.0, expected.1);
}
