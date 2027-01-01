use std::{time::Instant,hint::black_box};
use rvt::{RevitFile,research::partition_room_parameters::{data_objects,DataObject,DATA_OBJECT_HEADER}};
fn read32(b:&[u8],p:usize)->u32 {b.get(p..p+4).map(|s|u32::from_le_bytes(s.try_into().unwrap())).unwrap_or(0)}
fn baseline_copy(buf: &[u8]) -> Vec<(usize, DataObject)> {
    let u32_at = |p: usize| read32(buf,p);
    // A header that passes those checks and fails its Adler-32 is common: on
    // Core Interior's largest partition such headers cover the stream 32
    // times over, one of them 94 MB of its 99 MB, and a crafted stream can
    // overlap them without end (#1833). Read from sums kept along the
    // stream, each header's Adler-32 costs at most two blocks of it, whatever
    // its size, so the pass is linear and finds the objects a full Adler-32
    // of each payload finds.
    let sums = RangeAdler::new(buf);
    let mut out = Vec::new();
    let mut p = 0;
    while p + DATA_OBJECT_HEADER <= buf.len() {
        let size = u32_at(p + 12) as usize;
        // On a 32-bit target a size read from arbitrary bytes can carry the
        // end past `usize::MAX` (#836); such an object cannot be in `buf`.
        let end = (p + DATA_OBJECT_HEADER).checked_add(size);
        let object = end.filter(|&end| {
            u32_at(p + 4) == 0
                && size >= 4
                && end <= buf.len()
                && u32_at(end - 4) as usize == size
                // The sum covers the class word and the payload less its last
                // 4 bytes, which lie together.
                && sums.adler32(p + 16, end - 4) == u32_at(p + 8)
        });
        match object {
            Some(end) => {
                let object = DataObject {
                    element_id: u32_at(p),
                    class: u32_at(p + 16),
                    end,
                };
                out.push((p, object));
                p = end;
            }
            None => p += 1,
        }
    }
    out
}

/// Adler-32's modulus.
const ADLER_MOD: u64 = 65_521;
/// Bytes between the sums [`RangeAdler`] keeps.
const ADLER_BLOCK: usize = 256;

/// The Adler-32 of any range of a buffer, from the sum of its bytes and of
/// each byte times its offset, kept modulo [`ADLER_MOD`] at every
/// [`ADLER_BLOCK`] bytes (8 bytes kept for 256 read).
///
/// Adler-32 over `n` bytes `d` from `s` is `A = 1 + Σd` and `B = n + Σ(e -
/// i)·d[i]` with `e = s + n`, both modulo 65521, so both follow from those
/// two sums at `s` and at `e`.
struct RangeAdler<'a> {
    buf: &'a [u8],
    /// At each multiple of [`ADLER_BLOCK`], and at the end: (Σd, Σi·d) of
    /// the bytes before it, each under [`ADLER_MOD`].
    marks: Vec<(u32, u32)>,
}

impl<'a> RangeAdler<'a> {
    fn new(buf: &'a [u8]) -> Self {
        let mut marks = Vec::with_capacity(buf.len() / ADLER_BLOCK + 2);
        let (mut sum, mut weighted) = (0u64, 0u64);
        marks.push((0, 0));
        for (block, bytes) in buf.chunks(ADLER_BLOCK).enumerate() {
            let (block_sum, block_weighted) = block_sums(bytes);
            let base = (block * ADLER_BLOCK) as u64 % ADLER_MOD;
            sum = (sum + block_sum) % ADLER_MOD;
            weighted = (weighted + base * block_sum + block_weighted) % ADLER_MOD;
            marks.push((sum as u32, weighted as u32));
        }
        Self { buf, marks }
    }

    /// (Σd, Σi·d) of the bytes before offset `at`, modulo [`ADLER_MOD`].
    fn before(&self, at: usize) -> (u64, u64) {
        let block = at / ADLER_BLOCK;
        let start = block * ADLER_BLOCK;
        let (sum, weighted) = self.marks[block];
        let (tail_sum, tail_weighted) = block_sums(&self.buf[start..at]);
        let base = start as u64 % ADLER_MOD;
        (
            (u64::from(sum) + tail_sum) % ADLER_MOD,
            (u64::from(weighted) + base * tail_sum + tail_weighted) % ADLER_MOD,
        )
    }

    /// The Adler-32 of `buf[start..end]`.
    fn adler32(&self, start: usize, end: usize) -> u32 {
        let (sum_start, weighted_start) = self.before(start);
        let (sum_end, weighted_end) = self.before(end);
        let sum = (sum_end + ADLER_MOD - sum_start) % ADLER_MOD;
        let weighted = (weighted_end + ADLER_MOD - weighted_start) % ADLER_MOD;
        let a = (1 + sum) % ADLER_MOD;
        let len = (end - start) as u64 % ADLER_MOD;
        let b = (len + (end as u64 % ADLER_MOD) * sum + ADLER_MOD - weighted) % ADLER_MOD;
        ((b << 16) | a) as u32
    }
}

/// Σd and Σk·d over at most [`ADLER_BLOCK`] bytes, `k` from 0: under 2^16
/// and 2^24, so neither needs a modulus.
fn block_sums(bytes: &[u8]) -> (u64, u64) {
    let (mut sum, mut weighted) = (0u32, 0u32);
    for (k, &byte) in bytes.iter().enumerate() {
        sum += u32::from(byte);
        weighted += k as u32 * u32::from(byte);
    }
    (u64::from(sum), u64::from(weighted))
}

struct FastRangeAdler<'a> {
    buf: &'a [u8],
    /// At each multiple of [`ADLER_BLOCK`], and at the end: (Σd, Σi·d) of
    /// the bytes before it, each under [`ADLER_MOD`].
    marks: Vec<(u32, u32)>,
}

impl<'a> FastRangeAdler<'a> {
    fn new(buf: &'a [u8]) -> Self {
        let mut marks=Vec::with_capacity(buf.len()/ADLER_BLOCK+2);
        let mut adler=simd_adler32::Adler32::new();
        marks.push((0,0));
        let mut end=0usize;
        for bytes in buf.chunks(ADLER_BLOCK) {
          adler.write(bytes);
          end+=bytes.len();
          let state=adler.finish();
          let a=u64::from(state&0xffff);
          let b=u64::from(state>>16);
          let sum=(a+ADLER_MOD-1)%ADLER_MOD;
          let weighted=((end as u64%ADLER_MOD)*a+ADLER_MOD-b)%ADLER_MOD;
          marks.push((sum as u32,weighted as u32));
        }
        Self {buf,marks}
    }

    /// (Σd, Σi·d) of the bytes before offset `at`, modulo [`ADLER_MOD`].
    fn before(&self, at: usize) -> (u64, u64) {
        let block = at / ADLER_BLOCK;
        let start = block * ADLER_BLOCK;
        let (sum, weighted) = self.marks[block];
        let (tail_sum, tail_weighted) = block_sums(&self.buf[start..at]);
        let base = start as u64 % ADLER_MOD;
        (
            (u64::from(sum) + tail_sum) % ADLER_MOD,
            (u64::from(weighted) + base * tail_sum + tail_weighted) % ADLER_MOD,
        )
    }

    /// The Adler-32 of `buf[start..end]`.
    fn adler32(&self, start: usize, end: usize) -> u32 {
        let (sum_start, weighted_start) = self.before(start);
        let (sum_end, weighted_end) = self.before(end);
        let sum = (sum_end + ADLER_MOD - sum_start) % ADLER_MOD;
        let weighted = (weighted_end + ADLER_MOD - weighted_start) % ADLER_MOD;
        let a = (1 + sum) % ADLER_MOD;
        let len = (end - start) as u64 % ADLER_MOD;
        let b = (len + (end as u64 % ADLER_MOD) * sum + ADLER_MOD - weighted) % ADLER_MOD;
        ((b << 16) | a) as u32
    }
}

fn adler_fast(buf: &[u8]) -> Vec<(usize, DataObject)> {
    let u32_at = |p: usize| read32(buf,p);
    // A header that passes those checks and fails its Adler-32 is common: on
    // Core Interior's largest partition such headers cover the stream 32
    // times over, one of them 94 MB of its 99 MB, and a crafted stream can
    // overlap them without end (#1833). Read from sums kept along the
    // stream, each header's Adler-32 costs at most two blocks of it, whatever
    // its size, so the pass is linear and finds the objects a full Adler-32
    // of each payload finds.
    let sums = FastRangeAdler::new(buf);
    let mut out = Vec::new();
    let mut p = 0;
    while p + DATA_OBJECT_HEADER <= buf.len() {
        let size = u32_at(p + 12) as usize;
        // On a 32-bit target a size read from arbitrary bytes can carry the
        // end past `usize::MAX` (#836); such an object cannot be in `buf`.
        let end = (p + DATA_OBJECT_HEADER).checked_add(size);
        let object = end.filter(|&end| {
            u32_at(p + 4) == 0
                && size >= 4
                && end <= buf.len()
                && u32_at(end - 4) as usize == size
                // The sum covers the class word and the payload less its last
                // 4 bytes, which lie together.
                && sums.adler32(p + 16, end - 4) == u32_at(p + 8)
        });
        match object {
            Some(end) => {
                let object = DataObject {
                    element_id: u32_at(p),
                    class: u32_at(p + 16),
                    end,
                };
                out.push((p, object));
                p = end;
            }
            None => p += 1,
        }
    }
    out
}


// Independent mathematical and data-object equivalence controls, not a runtime implementation.
fn self_test() {
 let mut state=0x9e3779b97f4a7c15u64;
 let mut next=|| {state=state.wrapping_mul(6364136223846793005).wrapping_add(1); (state>>32) as usize};
 let mut checks=0u64;
 for len in [0,1,2,3,31,32,127,255,256,257,511,512,513,1023,1024,4096] {
  for kind in 0..4 {
   let bytes=(0..len).map(|i| match kind {0=>0,1=>255,2=>i as u8,_=>next()as u8}).collect::<Vec<_>>();
   let old=RangeAdler::new(&bytes);let new=FastRangeAdler::new(&bytes);
   assert_eq!(old.marks,new.marks);
   for at in 0..=len {assert_eq!(old.before(at),new.before(at));checks+=1;}
   for _ in 0..100 {
    let x=next()%(len+1);let y=next()%(len+1);let (a,b)=(x.min(y),x.max(y));
    let mut independent=simd_adler32::Adler32::new();independent.write(&bytes[a..b]);
    assert_eq!(old.adler32(a,b),independent.finish());
    assert_eq!(new.adler32(a,b),independent.finish());checks+=1;
   }
   assert_eq!(data_objects(&bytes),baseline_copy(&bytes));assert_eq!(data_objects(&bytes),adler_fast(&bytes));
  }
 }
 println!(r#"{{"synthetic_prefix_and_interval_checks":{checks},"buffers":64}}"#);
}
fn main()->anyhow::Result<()> {
 let input=std::env::args().nth(1).expect("public fixture or --self-test");
 if input=="--self-test" {self_test();return Ok(());}
 let mut f=RevitFile::open(input)?;
 let mut held=Vec::new();for stream in f.partition_stream_names(){held.push(f.inflated_partition(&stream)?);}
 let mut bytes=0usize;let mut count=0usize;
 for b in &held{let b=b.bytes();let a=data_objects(b);assert_eq!(a,baseline_copy(b));assert_eq!(a,adler_fast(b));bytes+=b.len();count+=a.len();}
 let mut ab=Vec::new();
 for index in 0..6 {
   let mut t=[0.0;2];
   for k in if index%2==0 {[0,1]}else{[1,0]} {
      let start=Instant::now();
      for b in &held { black_box(if k==0{baseline_copy(black_box(b.bytes()))}else{adler_fast(black_box(b.bytes()))});}
      t[k]=start.elapsed().as_secs_f64()*1000.;
   }
   ab.push(t);
 }
 println!("{:?} {}",ab,format!("partitions={} bytes={} objects={}",held.len(),bytes,count));
 Ok(())
}
