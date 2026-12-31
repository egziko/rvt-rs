//! A compound file whose writer left its DIFAT chain without an end mark.

use std::collections::BTreeSet;

const END_OF_CHAIN: u32 = 0xFFFF_FFFE;
// Conservative repair: reserved FAT/DIFAT/control markers cannot be mistaken
// for an ordinary beyond-file sector number.
const FIRST_RESERVED_SECTOR: u32 = 0xFFFF_FFFA;
const FREE: u32 = 0xFFFF_FFFF;
const FAT_SECTOR: u32 = 0xFFFF_FFFD;
const DIFAT_SECTOR: u32 = 0xFFFF_FFFC;
/// How many FAT sectors the header itself lists ([MS-CFB] 2.2).
const HEADER_ENTRIES: usize = 109;

fn read(bytes: &[u8], at: usize) -> Option<u32> {
    let word = bytes.get(at..at.checked_add(4)?)?;
    Some(u32::from_le_bytes(word.try_into().ok()?))
}

/// Ends the DIFAT chain of a file whose last DIFAT sector names a next one past
/// the end of the file. The header says how many DIFAT and FAT sectors there
/// are: only a chain that has all of them, with a FAT as long as the file, is
/// ended there, and what its last sector lists after the last FAT sector is
/// marked free. Every other file is left as it is, for `cfb` to open or refuse.
pub(crate) fn end_chain(bytes: &mut [u8]) {
    let _ = end_open_chain(bytes);
}

/// `None` where nothing is changed.
fn end_open_chain(bytes: &mut [u8]) -> Option<()> {
    let size = match bytes.get(30..32)? {
        [9, 0] => 512,
        [12, 0] => 4096,
        _ => return None,
    };
    // This narrow repair only concerns complete, sector-aligned CFB files.
    // The public reader has already checked the CFB signature; keep the
    // repair independently fail-closed if invoked from another entry point.
    if bytes.get(..8)? != [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]
        || bytes.len() < size
        || bytes.len() % size != 0
    {
        return None;
    }
    let fat = read(bytes, 44)? as usize;
    let mut sector = read(bytes, 68)?;
    let count = read(bytes, 72)? as usize;
    if count == 0 || count >= bytes.len() / size || fat >= bytes.len() / size {
        return None;
    }
    let len = bytes.len();
    // Where a sector starts, for one the file holds whole.
    let start = |sector: u32| {
        let at = (sector as usize).checked_add(1)?.checked_mul(size)?;
        (at.checked_add(size)? <= len).then_some(at)
    };
    // Require every used FAT reference (including header slots) and every
    // DIFAT chain sector to be in-range, unique and mutually disjoint.
    // Without this, a corrupt pointer could designate an ordinary data
    // sector and the proposed repair would overwrite its last words.
    let entries = size / 4 - 1;
    let used = fat.checked_sub(HEADER_ENTRIES + (count - 1) * entries)?;
    if used == 0 || used > entries {
        return None;
    }
    let mut claimed = BTreeSet::new();
    let mut claim = |id| -> Option<()> {
        start(id)?;
        claimed.insert(id).then_some(())
    };
    let mut fat_sectors = Vec::new();
    let mut difat_sectors = Vec::new();
    for entry in 0..HEADER_ENTRIES {
        let id = read(bytes, 76 + entry * 4)?;
        claim(id)?;
        fat_sectors.push(id);
    }
    let mut last = 0;
    for index in 0..count {
        claim(sector)?;
        difat_sectors.push(sector);
        last = start(sector)?;
        let count_here = if index + 1 == count { used } else { entries };
        for entry in 0..count_here {
            let id = read(bytes, last + entry * 4)?;
            claim(id)?;
            fat_sectors.push(id);
        }
        if index + 1 < count {
            sector = read(bytes, last + size - 4)?;
        }
    }
    // The ordinary CFB reader is deliberately permissive: it normalizes
    // wrong FAT/DIFAT self-markers. A repair must establish these ownership
    // markers itself before overwriting the claimed DIFAT tail.
    let per_fat = size / 4;
    let marker = |id: u32| -> Option<u32> {
        let id = id as usize;
        let fat_sector = *fat_sectors.get(id / per_fat)?;
        let word = start(fat_sector)?.checked_add((id % per_fat) * 4)?;
        read(bytes, word)
    };
    if fat_sectors.len() != fat
        || difat_sectors.len() != count
        || fat_sectors.iter().any(|&id| marker(id) != Some(FAT_SECTOR))
        || difat_sectors.iter().any(|&id| marker(id) != Some(DIFAT_SECTOR))
    {
        return None;
    }
    let next = read(bytes, last + size - 4)?;
    // Only repair a final pointer to a nonexistent ordinary sector.
    if next >= FIRST_RESERVED_SECTOR || start(next).is_some() {
        return None;
    }
    // Too small a count of FAT sectors would free some that are in use. The FAT
    // has an entry for every sector after the header, so it's as long as they are.
    if fat.checked_mul(size / 4)? < (len - size).div_ceil(size) {
        return None;
    }
    // The measured corruption leaves only free or ordinary beyond-EOF
    // values in the declared unused slots. An in-file sector or reserved
    // marker could be an uncounted allocation: leave that file untouched.
    for entry in used..entries {
        let id = read(bytes, last + entry * 4)?;
        if id != FREE && (id >= FIRST_RESERVED_SECTOR || start(id).is_some()) {
            return None;
        }
    }
    for entry in used..entries {
        bytes[last + entry * 4..][..4].copy_from_slice(&FREE.to_le_bytes());
    }
    bytes[last + size - 4..][..4].copy_from_slice(&END_OF_CHAIN.to_le_bytes());
    Some(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn set(bytes: &mut [u8], at: usize, word: u32) {
        bytes[at..at + 4].copy_from_slice(&word.to_le_bytes());
    }

    // Raw synthetic sector-count witness only; the separate integration test
    // creates and opens a real CFB, with every stream compared byte for byte.
    fn fixture(size: usize) -> Vec<u8> {
        let mut bytes = vec![0; size * 121];
        bytes[..8].copy_from_slice(&[0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]);
        bytes[30] = if size == 512 { 9 } else { 12 };
        set(&mut bytes, 44, 110);
        set(&mut bytes, 68, 110);
        set(&mut bytes, 72, 1);
        for id in 0..109 {
            set(&mut bytes, 76 + id * 4, id as u32);
        }
        let last = 111 * size;
        set(&mut bytes, last, 109);
        // FAT sector 0 holds allocation entries for all claimed control
        // sectors (0..110); the marker at 110 proves the DIFAT tail owner.
        for id in 0..110 {
            set(&mut bytes, size + id * 4, FAT_SECTOR);
        }
        set(&mut bytes, size + 110 * 4, DIFAT_SECTOR);
        for at in (last + 4..last + size).step_by(4) {
            set(&mut bytes, at, 400);
        }
        bytes
    }

    #[test]
    fn exact_last_sector_only_repair_both_sector_sizes() {
        for size in [512, 4096] {
            let mut bytes = fixture(size);
            let before = bytes.clone();
            let last = 111 * size;
            assert_eq!(end_open_chain(&mut bytes), Some(()));
            assert_eq!(&bytes[..last + 4], &before[..last + 4]);
            assert_eq!(&bytes[last + size..], &before[last + size..]);
            for at in (last + 4..last + size - 4).step_by(4) {
                assert_eq!(read(&bytes, at), Some(FREE));
            }
            assert_eq!(read(&bytes, last + size - 4), Some(END_OF_CHAIN));
            let fixed = bytes.clone();
            assert_eq!(end_open_chain(&mut bytes), None);
            assert_eq!(bytes, fixed);
        }
    }

    #[test]
    fn malformed_counts_ids_and_live_terminal_never_change_bytes() {
        let size = 512;
        let last = 111 * size;
        for (at, word) in [
            (44, 109), (44, 130), (72, 2), (72, 0),
            (68, 2), (76, 110), (80, 0), (76, 400),
            (last, 108), (last, 400), (last + size - 4, 119),
            (last + size - 4, END_OF_CHAIN),
            (last + size - 4, 0xFFFF_FFFD),
            (last + size - 4, 0xFFFF_FFFC),
            (size + 110 * 4, END_OF_CHAIN), // wrong DIFAT ownership
            (size + 109 * 4, END_OF_CHAIN), // wrong FAT ownership
            (last + 4, 119), // unused slot names existing data sector
            (last + 4, FAT_SECTOR), // unused slot claims reserved control marker
        ] {
            let mut bytes = fixture(size);
            set(&mut bytes, at, word);
            let before = bytes.clone();
            assert_eq!(end_open_chain(&mut bytes), None, "at {at}, word {word}");
            assert_eq!(bytes, before);
        }
    }

    #[test]
    fn non_cfb_and_truncated_input_never_change_bytes() {
        let mut bytes = fixture(512);
        bytes[0] ^= 1;
        let before = bytes.clone();
        assert_eq!(end_open_chain(&mut bytes), None);
        assert_eq!(bytes, before);
        let mut bytes = fixture(512);
        bytes.pop();
        let before = bytes.clone();
        assert_eq!(end_open_chain(&mut bytes), None);
        assert_eq!(bytes, before);
    }
}
