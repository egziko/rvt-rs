use anyhow::Result;
use rvt::{RevitFile, elem_table};
use rvt::research::partition_element_records as per;
use serde_json::json;

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let mut file = RevitFile::open(&args[1])?;
    let records = elem_table::parse_records(&mut file)?;
    let declared = elem_table::declared_ids(&records);
    let widths = records.iter().map(|r| r.raw.len()).collect::<std::collections::BTreeSet<_>>();
    let shafts = per::scan_category_records(&mut file, 2027, per::OST_SHAFT_OPENING, &declared)?;
    let floors = per::scan_category_records(&mut file, 2027, per::OST_FLOORS, &declared)?;
    let distinct_shafts = shafts.iter().map(|r|r.element_id).collect::<std::collections::BTreeSet<_>>().len();
    let distinct_floors = floors.iter().map(|r|r.element_id).collect::<std::collections::BTreeSet<_>>().len();
    let bytes_raw = records.iter().map(|r|r.raw.len()).sum::<usize>();
    let bytes_records = records.len().saturating_mul(std::mem::size_of::<elem_table::ElemRecord>());
    println!("{}",json!({
        "record_count":records.len(),
        "declared_id_count":declared.len(),
        "record_widths":widths,
        "native_shaft_ids":distinct_shafts,
        "native_floor_ids":distinct_floors,
        "record_clone_raw_payload_bytes":bytes_raw,
        "record_clone_struct_payload_bytes":bytes_records,
        "declared_set_key_payload_bytes":declared.len().saturating_mul(std::mem::size_of::<u32>()),
        "byte_count_is_payload_lower_bound_not_rss":true,
        "unread_streams":file.unread_streams().len()
    }));
    Ok(())
}
