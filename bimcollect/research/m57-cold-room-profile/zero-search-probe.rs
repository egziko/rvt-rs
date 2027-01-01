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

fn zero_search(buf: &[u8]) -> Vec<(usize, DataObject)> {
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
    let zero_finder=memchr::memmem::Finder::new(&[0u8;4]);
    while p + DATA_OBJECT_HEADER <= buf.len() {
        if u32_at(p+4) != 0 {
            let Some(skip)=zero_finder.find(&buf[p+5..]) else {break};
            p += 1 + skip;
            if p + DATA_OBJECT_HEADER > buf.len() {break;}
        }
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

fn main()->anyhow::Result<()> {
 let mut f=RevitFile::open(std::env::args().nth(1).expect("public fixture"))?;
 let mut held=Vec::new();for stream in f.partition_stream_names(){held.push(f.inflated_partition(&stream)?);}
 let mut bytes=0usize;let mut count=0usize;
 for b in &held{let b=b.bytes();let a=data_objects(b);assert_eq!(a,baseline_copy(b));assert_eq!(a,zero_search(b));bytes+=b.len();count+=a.len();}
 let mut ab=Vec::new();
 for index in 0..6 {
   let mut t=[0.0;2];
   for k in if index%2==0 {[0,1]}else{[1,0]} {
      let start=Instant::now();
      for b in &held { black_box(if k==0{baseline_copy(black_box(b.bytes()))}else{zero_search(black_box(b.bytes()))});}
      t[k]=start.elapsed().as_secs_f64()*1000.;
   }
   ab.push(t);
 }
 println!("{:?} {}",ab,format!("partitions={} bytes={} objects={}",held.len(),bytes,count));
 Ok(())
}