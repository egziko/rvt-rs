from pathlib import Path
p=Path(__file__).resolve().parent
source=(p/"candidate/src/reader.rs").read_text()
start=source.index("    /// An identity witness for the exact currently held")
end=source.index("    /// Drop every inflated partition",start)
methods=source[start:end]
# Compile exact methods against a model of the fields they inspect. This test
# is not the entire reader; actual CLI artifact parity is a separate gate.
test='''use std::{collections::BTreeMap,sync::Arc};
mod compression { #[derive(Debug)] pub struct InflatedStream(pub Vec<u8>); }
struct RevitFile {
  names:Vec<String>,
  inflated:BTreeMap<String,Arc<compression::InflatedStream>>,
  unread_streams:Vec<()>,
}
impl RevitFile {
 fn partition_stream_names(&self)->Vec<String> { self.names.clone() }
 __METHODS__
}
fn fixture()->RevitFile {
 let names=vec!["Partitions/1".to_string(),"Partitions/2".to_string()];
 let inflated=names.iter().map(|n|(n.clone(),Arc::new(compression::InflatedStream(vec![1,2,3])))).collect();
 RevitFile{names,inflated,unread_streams:vec![]}
}
#[test] fn exact_alias_and_no_strong_retention(){
 let f=fixture(); let w=f.complete_partition_copies().unwrap();
 assert!(f.holds_partition_copies(&w));
 for held in f.inflated.values(){assert_eq!(Arc::strong_count(held),1);}
}
#[test] fn missing_and_replaced_same_bytes_refused(){
 let mut f=fixture(); let w=f.complete_partition_copies().unwrap();
 f.inflated.remove("Partitions/1");
 assert!(!f.holds_partition_copies(&w));
 assert!(f.complete_partition_copies().is_none());
 f.inflated.insert("Partitions/1".into(),Arc::new(compression::InflatedStream(vec![1,2,3])));
 assert!(!f.holds_partition_copies(&w));
 assert_eq!(f.inflated["Partitions/1"].0,vec![1,2,3]);
}
#[test] fn same_count_changed_inventory_and_order_refused(){
 let mut f=fixture(); let w=f.complete_partition_copies().unwrap();
 f.names[1]="Partitions/3".into();assert!(!f.holds_partition_copies(&w));
 f.names=vec!["Partitions/2".into(),"Partitions/1".into()];assert!(!f.holds_partition_copies(&w));
 f.names.pop();assert!(!f.holds_partition_copies(&w));
}
#[test] fn unread_before_or_after_refused(){
 let mut f=fixture();let w=f.complete_partition_copies().unwrap();
 f.unread_streams.push(());
 assert!(!f.holds_partition_copies(&w));
 assert!(f.complete_partition_copies().is_none());
}
#[test] fn raw_nonempty_membership_preserved_not_refined(){
 let mut raw=BTreeMap::<u32,Vec<String>>::new();
 for i in 1..=1000 {raw.insert(i,if i%3==0 {vec![]}else{vec!["synthetic".into()]});}
 let named:std::collections::BTreeSet<_>=raw.iter().filter_map(|(&owner,names)|(!names.is_empty()).then_some(owner)).collect();
 // Test the original predicate versus its preserved map, including absent owners.
 for owner in 0..=1001 {
   assert_eq!(raw.get(&owner).is_some_and(|names|!names.is_empty()),named.contains(&owner));
 }
 raw.clear();
 assert!(named.contains(&1));assert!(!named.contains(&3));
}
'''
(p/"candidate-tests.rs").write_text(test.replace("__METHODS__",methods))
