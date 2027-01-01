"""Measure non-overlapping recovery-section wall/process/thread CPU in an isolated M58 checkout."""
import re
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'source'
path=ROOT/'src/research/partition_schema_mvp.rs'
s=path.read_text()
assert s.count('    let mut out = PartitionSchemaMvp::default();')==1
s=s.replace('    let mut out = PartitionSchemaMvp::default();','    let mut m59_section = M59SectionTrace::new(revit_version);\n    let mut out = PartitionSchemaMvp::default();')
s,n=re.subn(r'^(    )rf.report_recovery_section\((\d+|RECOVERY_SECTIONS), RECOVERY_SECTIONS\);',r'\1m59_section.boundary(\2);\n\1rf.report_recovery_section(\2, RECOVERY_SECTIONS);',s,flags=re.M)
assert n==87,n
s+='''
// Narrow Linux-only aggregate instrumentation. Linux procfs reports
// process/thread user + system ticks with clock frequency from getconf;
// the runner converts ticks to milliseconds. Avoid new dependencies or unsafe.
#[cfg(target_os = "linux")]
fn m59_cpu(path: &str) -> u64 {
    let stat=std::fs::read_to_string(path).expect("self stat");
    let tail=stat.rsplit_once(')').expect("stat comm").1;
    // Tokens start with field 3 (state); fields 14 and 15 are utime/stime.
    let fields:Vec<_>=tail.split_whitespace().collect();
    fields[11].parse::<u64>().expect("utime") + fields[12].parse::<u64>().expect("stime")
}
struct M59SectionTrace {
    version: u32, prev: Option<(u64, std::time::Instant,u64,u64)>,
    segments: Vec<serde_json::Value>,
}
impl M59SectionTrace {
    fn new(version: u32) -> Self { Self { version, prev:None,segments:Vec::new() } }
    fn boundary(&mut self, done: u64) {
        #[cfg(target_os = "linux")]
        {
            let wall=std::time::Instant::now();
            let (proc,thread)=(m59_cpu("/proc/self/stat"),m59_cpu("/proc/thread-self/stat"));
            if let Some((prior, t, p, th)) = self.prev {
                self.segments.push(serde_json::json!({"after_boundary":prior,"before_boundary":done,
                  "wall_ms":wall.duration_since(t).as_secs_f64()*1000.0,
                  "process_cpu_ticks":proc-p,"thread_cpu_ticks":thread-th}));
            }
            self.prev=Some((done,std::time::Instant::now(),m59_cpu("/proc/self/stat"),m59_cpu("/proc/thread-self/stat")));
        }
    }
}
impl Drop for M59SectionTrace {
    fn drop(&mut self) {
        if !self.segments.is_empty() {
            eprintln!("m59-section-profile: {}",serde_json::json!({"version":self.version,"segments":self.segments}));
        }
    }
}
'''
path.write_text(s)
