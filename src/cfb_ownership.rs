//! Refuse overlapping CFB allocations before the permissive reader consumes them.
//!
//! cfb's permissive reader deliberately permits streams to share an allocation
//! chain. That is unsafe for an RVT export: two record partitions can then
//! denote the same native records, with a different partition lost entirely.
//! Keep this check narrow: inspect ownership, not general CFB conformance.
//! There is no payload scan or decompression, and regular and mini sectors have
//! independent address spaces. The caller has applied the narrow DIFAT repair
//! and the configured input-size limit already.

use std::io::{self, ErrorKind};

const END: u32 = 0xffff_fffe;
const FREE: u32 = 0xffff_ffff;
const MAX_REGULAR: u32 = 0xffff_fffa;
const DIR_ENTRY_BYTES: usize = 128;
const MINI_BYTES: usize = 64;
const MINI_CUTOFF: u64 = 4096;

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(ErrorKind::InvalidData, message)
}

fn u16_at(bytes: &[u8], at: usize) -> Option<u16> {
    Some(u16::from_le_bytes(bytes.get(at..at.checked_add(2)?)?.try_into().ok()?))
}

fn u32_at(bytes: &[u8], at: usize) -> Option<u32> {
    Some(u32::from_le_bytes(bytes.get(at..at.checked_add(4)?)?.try_into().ok()?))
}

fn u64_at(bytes: &[u8], at: usize) -> Option<u64> {
    Some(u64::from_le_bytes(bytes.get(at..at.checked_add(8)?)?.try_into().ok()?))
}

// One bit per address, at most the file length / minimum allocation size.
// Returning false means the same address was claimed before.
struct Claims {
    bits: Vec<u8>,
    count: usize,
}

impl Claims {
    fn new(count: usize) -> io::Result<Self> {
        let mut bits = Vec::new();
        bits.try_reserve_exact(count.div_ceil(8))
            .map_err(|_| invalid("CFB ownership preflight allocation limit"))?;
        bits.resize(count.div_ceil(8), 0);
        Ok(Self { bits, count })
    }

    fn insert(&mut self, id: u32) -> bool {
        let id = id as usize;
        if id >= self.count {
            return false;
        }
        let bit = 1 << (id % 8);
        let old = self.bits[id / 8];
        self.bits[id / 8] |= bit;
        old & bit == 0
    }
}

struct FileLayout<'a> {
    bytes: &'a [u8],
    sector_bytes: usize,
    sectors: usize,
    v3: bool,
}

impl<'a> FileLayout<'a> {
    fn new(bytes: &'a [u8]) -> io::Result<Self> {
        let v3 = match (u16_at(bytes, 26), u16_at(bytes, 30)) {
            (Some(3), Some(9)) => true,
            (Some(4), Some(12)) => false,
            _ => return Err(invalid("CFB ownership preflight cannot read sector layout")),
        };
        let sector_bytes = if v3 { 512 } else { 4096 };
        if bytes.len() < sector_bytes {
            return Err(invalid("CFB ownership preflight cannot read header"));
        }
        // A partial last data sector has an address (as in cfb itself).
        // Control sectors still need to be readable whole.
        let sectors = bytes.len().div_ceil(sector_bytes) - 1;
        if sectors > MAX_REGULAR as usize {
            return Err(invalid("CFB ownership preflight sector count exceeds address space"));
        }
        Ok(Self { bytes, sector_bytes, sectors, v3 })
    }

    fn sector(&self, id: u32) -> Option<&'a [u8]> {
        if id as usize >= self.sectors {
            return None;
        }
        let start = (id as usize).checked_add(1)?.checked_mul(self.sector_bytes)?;
        self.bytes.get(start..start.checked_add(self.sector_bytes)?)
    }

    fn word(&self, sector: u32, word: usize) -> Option<u32> {
        u32_at(self.sector(sector)?, word.checked_mul(4)?)
    }

    fn dir_entry(&self, sectors: &[u32], id: u32) -> Option<&'a [u8]> {
        let per_sector = self.sector_bytes / DIR_ENTRY_BYTES;
        let sector = *sectors.get(id as usize / per_sector)?;
        let at = (id as usize % per_sector) * DIR_ENTRY_BYTES;
        self.sector(sector)?.get(at..at + DIR_ENTRY_BYTES)
    }

    fn stream_len(&self, entry: &[u8]) -> u64 {
        // Full 128-byte directory entry is established by dir_entry().
        let len = u64_at(entry, 120).unwrap_or(0);
        if self.v3 { len & 0xffff_ffff } else { len }
    }

    fn table_word(&self, sectors: &[u32], index: u32) -> Option<u32> {
        let words = self.sector_bytes / 4;
        self.word(*sectors.get(index as usize / words)?, index as usize % words)
    }
}

/// Claim the FAT/DIFAT control sectors, matching cfb's permissive treatment
/// of zero-padded trailing DIFAT entries. Limit even a corrupt DIFAT's list:
/// no real FAT can have more distinct sector IDs than the entire file.
fn fat_sectors(layout: &FileLayout<'_>, claims: &mut Claims) -> io::Result<Vec<u32>> {
    let mut list = vec![FREE; 109];
    for (i, entry) in list.iter_mut().enumerate() {
        let word = u32_at(layout.bytes, 76 + i * 4)
            .ok_or_else(|| invalid("CFB ownership preflight missing DIFAT header"))?;
        if word == FREE { break; }
        *entry = word;
    }
    let words = layout.sector_bytes / 4;
    let max_entries = layout.sectors.checked_add(109 + words)
        .ok_or_else(|| invalid("CFB ownership preflight DIFAT length overflow"))?;
    let mut id = u32_at(layout.bytes, 68)
        .ok_or_else(|| invalid("CFB ownership preflight missing DIFAT start"))?;
    while id != END && id != FREE {
        if layout.sector(id).is_none() {
            return Err(invalid("CFB ownership preflight truncated DIFAT"));
        }
        if !claims.insert(id) {
            return Err(invalid("ambiguous CFB regular-sector ownership (overlap or cycle)"));
        }
        if list.len().checked_add(words - 1).is_none_or(|n| n > max_entries) {
            return Err(invalid("CFB ownership preflight DIFAT work limit"));
        }
        for word in 0..words - 1 {
            list.push(layout.word(id, word).ok_or_else(|| invalid("CFB ownership preflight truncated DIFAT"))?);
        }
        id = layout.word(id, words - 1).ok_or_else(|| invalid("CFB ownership preflight truncated DIFAT"))?;
    }
    let declared_fat = u32_at(layout.bytes, 44)
        .ok_or_else(|| invalid("CFB ownership preflight missing FAT count"))? as usize;
    while list.len() > 109 && list.len() > declared_fat && list.last() == Some(&0) {
        list.pop();
    }
    while list.last() == Some(&FREE) { list.pop(); }

    let mut seen_zero = false;
    let mut fat = Vec::new();
    for id in list {
        // cfb accepts repeated FAT sector zero only for legacy zero padding.
        if id == 0 && seen_zero { continue; }
        if layout.sector(id).is_none() {
            return Err(invalid("CFB ownership preflight truncated FAT"));
        }
        if !claims.insert(id) {
            return Err(invalid("ambiguous CFB regular-sector ownership (overlapping control sectors)"));
        }
        if id == 0 { seen_zero = true; }
        fat.push(id);
    }
    Ok(fat)
}

/// Visit each claimed chain address at most once across all streams and
/// control chains. Stop at a bad tail for ordinary streams: the existing
/// reader retains its unread/truncated-stream reporting. A duplicate address
/// before that point is an exact ambiguity, regardless of how much of the
/// stream would have been read. Control chains need their full sector lists.
fn walk_chain(
    mut id: u32,
    claims: &mut Claims,
    next: impl Fn(u32) -> Option<u32>,
    mut on_sector: impl FnMut(u32) -> io::Result<()>,
    shared_message: &'static str,
    complete: bool,
) -> io::Result<()> {
    while id != END {
        if id > MAX_REGULAR || id as usize >= claims.count {
            if complete { return Err(invalid("CFB ownership preflight cannot read a control chain")); }
            return Ok(());
        }
        if !claims.insert(id) { return Err(invalid(shared_message)); }
        on_sector(id)?;
        match next(id) {
            Some(n) => id = n,
            None if complete => return Err(invalid("CFB ownership preflight cannot read a control chain")),
            None => return Ok(()),
        }
    }
    Ok(())
}

pub(crate) fn verify(bytes: &[u8]) -> io::Result<()> {
    let layout = FileLayout::new(bytes)?;
    let mut regular = Claims::new(layout.sectors)?;
    let fat = fat_sectors(&layout, &mut regular)?;
    let next_regular = |id| layout.table_word(&fat, id);
    let regular_shared = "ambiguous CFB regular-sector ownership (overlap or cycle)";
    let mut directory = Vec::new();
    let first_dir = u32_at(bytes, 48).ok_or_else(|| invalid("CFB ownership preflight missing directory start"))?;
    walk_chain(first_dir, &mut regular, next_regular, |id| {
        if layout.sector(id).is_none() { return Err(invalid("CFB ownership preflight truncated directory")); }
        directory.push(id);
        Ok(())
    }, regular_shared, true)?;
    let root = layout.dir_entry(&directory, 0)
        .ok_or_else(|| invalid("CFB ownership preflight missing root directory entry"))?;
    let root_len = layout.stream_len(root);

    let mut minifat = Vec::new();
    let first_mini_fat = u32_at(bytes, 60).ok_or_else(|| invalid("CFB ownership preflight missing MiniFAT start"))?;
    walk_chain(first_mini_fat, &mut regular, next_regular, |id| {
        if layout.sector(id).is_none() { return Err(invalid("CFB ownership preflight truncated MiniFAT")); }
        minifat.push(id);
        Ok(())
    }, regular_shared, true)?;

    // The root stream owns *regular* sectors independently of the logical
    // mini-sector streams whose bytes live in it.
    if root_len != 0 {
        walk_chain(u32_at(root, 116).unwrap_or(END), &mut regular, next_regular,
            |_| Ok(()), regular_shared, false)?;
    }
    let mini_count = usize::try_from(root_len / MINI_BYTES as u64).unwrap_or(usize::MAX)
        .min(minifat.len().saturating_mul(layout.sector_bytes / 4))
        .min(bytes.len() / MINI_BYTES);
    let mut mini = Claims::new(mini_count)?;
    let next_mini = |id| layout.table_word(&minifat, id);

    let entry_count = directory.len().checked_mul(layout.sector_bytes / DIR_ENTRY_BYTES)
        .ok_or_else(|| invalid("CFB ownership preflight directory count overflow"))?;
    let mut visited = Claims::new(entry_count)?;
    let mut pending = vec![0u32];

    // Work is bounded by the number of reachable entries and allocated sectors,
    // not by any declared stream size. cfb independently checks the directory
    // tree's types, names and sibling ordering. Like the permissive reader,
    // ignore nonsensical reserved links and the child field on a data stream.
    while let Some(id) = pending.pop() {
        if !visited.insert(id) {
            return Err(invalid("ambiguous CFB directory ownership (duplicate or cyclic entry reference)"));
        }
        let entry = layout.dir_entry(&directory, id)
            .ok_or_else(|| invalid("CFB ownership preflight missing reachable entry"))?;
        let typ = entry[66];
        for at in [68, 72, 76] {
            if at == 76 && typ == 2 { continue; }
            let link = u32_at(entry, at).unwrap_or(FREE);
            if link <= MAX_REGULAR {
                pending.push(link);
            }
        }
        if typ != 2 { continue; }
        let len = layout.stream_len(entry);
        if len == 0 { continue; }
        let start = u32_at(entry, 116).unwrap_or(END);
        if len < MINI_CUTOFF {
            walk_chain(start, &mut mini, next_mini, |_| Ok(()),
                "ambiguous CFB mini-sector ownership (overlap or cycle)", false)?;
        } else {
            walk_chain(start, &mut regular, next_regular, |_| Ok(()),
                regular_shared, false)?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn set32(bytes: &mut [u8], at: usize, word: u32) {
        bytes[at..at + 4].copy_from_slice(&word.to_le_bytes());
    }

    fn set64(bytes: &mut [u8], at: usize, word: u64) {
        bytes[at..at + 8].copy_from_slice(&word.to_le_bytes());
    }

    struct Fixture {
        bytes: Vec<u8>,
        size: usize,
        dir: Vec<u32>,
        mini_fat: u32,
        root: u32,
        regular_a: u32,
        regular_b: u32,
    }

    impl Fixture {
        fn offset(&self, id: usize) -> usize {
            let per = self.size / 128;
            (self.dir[id / per] as usize + 1) * self.size + (id % per) * 128
        }

        fn copy_start(&mut self, from: usize, to: usize) {
            let from = self.offset(from);
            let to = self.offset(to);
            let start = u32_at(&self.bytes, from + 116).unwrap();
            set32(&mut self.bytes, to + 116, start);
        }

        fn start(&mut self, entry: usize, start: u32) {
            let off = self.offset(entry);
            set32(&mut self.bytes, off + 116, start);
        }

        fn fat(&mut self, sector: u32, next: u32) {
            set32(&mut self.bytes, self.size + sector as usize * 4, next);
        }

        fn minifat(&mut self, sector: u32, next: u32) {
            set32(&mut self.bytes, (self.mini_fat as usize + 1) * self.size + sector as usize * 4, next);
        }
    }

    fn fixture(size: usize) -> Fixture {
        let dirs = 5usize.div_ceil(size / 128) as u32;
        let mini_fat = dirs + 1;
        let root = mini_fat + 1;
        let regular_a = root + 1;
        let regular_chain = 8192 / size as u32;
        let regular_b = regular_a + regular_chain;
        let sectors = regular_b + regular_chain;
        assert!((sectors as usize) < size / 4);
        let mut bytes = vec![0; (sectors as usize + 1) * size];
        bytes[..8].copy_from_slice(&[0xd0,0xcf,0x11,0xe0,0xa1,0xb1,0x1a,0xe1]);
        bytes[26..28].copy_from_slice(&(if size == 512 {3u16} else {4u16}).to_le_bytes());
        bytes[30..32].copy_from_slice(&(if size == 512 {9u16} else {12u16}).to_le_bytes());
        set32(&mut bytes, 44, 1);
        set32(&mut bytes, 48, 1);
        set32(&mut bytes, 56, 4096);
        set32(&mut bytes, 60, mini_fat);
        set32(&mut bytes, 64, 1);
        set32(&mut bytes, 68, END);
        bytes[76..512].fill(0xff);
        set32(&mut bytes, 76, 0);
        bytes[size..2*size].fill(0xff);
        let offset = (mini_fat as usize + 1) * size;
        bytes[offset..offset+size].fill(0xff);
        let mut f = Fixture { bytes, size, dir: (1..=dirs).collect(), mini_fat, root, regular_a, regular_b };
        f.fat(0, 0xffff_fffd);
        for id in 1..=dirs { f.fat(id, if id == dirs {END} else {id+1}); }
        f.fat(mini_fat, END);
        f.fat(root, END);
        for start in [regular_a, regular_b] {
            for i in 0..regular_chain {
                f.fat(start+i, if i+1 == regular_chain {END} else {start+i+1});
            }
        }
        f.minifat(0,1);f.minifat(1,END);f.minifat(2,3);f.minifat(3,END);
        for (id, start, len) in [(0,root,256),(1,regular_a,8192),(2,regular_b,8192),(3,0,128),(4,2,128)] {
            let at = f.offset(id);
            f.bytes[at+66] = if id == 0 {5} else {2};
            set32(&mut f.bytes, at+68, FREE);
            set32(&mut f.bytes, at+72, if id>0 && id<4 {id as u32+1}else{FREE});
            set32(&mut f.bytes, at+76, if id==0 {1}else{FREE});
            set32(&mut f.bytes, at+116, start);
            set64(&mut f.bytes, at+120, len);
        }
        f
    }

    fn rejected(f: &Fixture, fragment: &str) {
        assert!(verify(&f.bytes).unwrap_err().to_string().contains(fragment));
    }

    #[test]
    fn distinct_regular_and_mini_chains_both_sector_sizes() {
        for size in [512,4096] {
            let f=fixture(size);
            verify(&f.bytes).unwrap();
        }
    }

    #[test]
    fn same_and_interior_regular_or_mini_chain_starts_refused() {
        for size in [512,4096] {
            let mut f=fixture(size);f.copy_start(1,2);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.copy_start(2,1);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.start(2,f.regular_a+1);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.copy_start(3,4);rejected(&f,"mini-sector ownership");
            let mut f=fixture(size);f.copy_start(4,3);rejected(&f,"mini-sector ownership");
            let mut f=fixture(size);f.start(4,1);rejected(&f,"mini-sector ownership");
        }
    }

    #[test]
    fn control_overlap_and_data_chain_cycles_refused() {
        for size in [512,4096] {
            let mut f=fixture(size);f.start(1,f.root);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.start(1,f.mini_fat);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.start(1,1);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.fat(f.regular_a+1,f.regular_a);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.fat(f.regular_b,f.regular_a+1);rejected(&f,"regular-sector ownership");
            let mut f=fixture(size);f.minifat(1,0);rejected(&f,"mini-sector ownership");
            let mut f=fixture(size);f.minifat(2,1);rejected(&f,"mini-sector ownership");
        }
    }

    #[test]
    fn duplicate_directory_reference_and_control_chain_cycle_refused() {
        for size in [512,4096] {
            let mut f=fixture(size);
            let at=f.offset(4);set32(&mut f.bytes,at+72,1);rejected(&f,"directory ownership");
            let mut f=fixture(size);
            f.fat(1,1);rejected(&f,"regular-sector ownership");
        }
    }

    #[test]
    fn truncated_data_tail_left_to_existing_reader_and_zero_length_entry_owns_nothing() {
        for size in [512,4096] {
            let mut f=fixture(size);
            f.fat(f.regular_a,0x123456);
            verify(&f.bytes).unwrap();
            let mut f=fixture(size);
            f.copy_start(1,2);
            let at=f.offset(2);set64(&mut f.bytes,at+120,0);
            verify(&f.bytes).unwrap();
        }
    }

    #[test]
    fn malformed_control_tables_refused_without_panicking() {
        for size in [512,4096] {
            let f=fixture(size);
            for len in [0,30,511,size+1,2*size+1] {
                assert!(verify(&f.bytes[..len]).is_err());
            }
            let mut f=fixture(size);set32(&mut f.bytes,76,9999);assert!(verify(&f.bytes).is_err());
        }
    }
}
