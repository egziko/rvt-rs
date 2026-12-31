//! Make a synthetic RVT-like CFB with a full FAT and two DIFAT sectors;
//! the source is a generated tier1 sample, not a private model.
use std::{io::{Cursor, Read, Write},fs,path::Path};
fn get(b:&[u8],i:usize)->usize {u32::from_le_bytes(b[i..i+4].try_into().unwrap()) as usize}
fn set(b:&mut[u8],i:usize,v:usize){b[i..i+4].copy_from_slice(&(v as u32).to_le_bytes());}
fn main(){
    let args:Vec<_>=std::env::args().collect(); assert_eq!(args.len(),3);
    let mut source=cfb::CompoundFile::open(Cursor::new(fs::read(&args[1]).unwrap())).unwrap();
    let paths:Vec<_>=source.walk().filter(|e|e.is_stream()).map(|e|e.path().to_path_buf()).collect();
    let mut out=cfb::CompoundFile::create_with_version(cfb::Version::V3,Cursor::new(Vec::new())).unwrap();
    for path in paths {
        out.create_storage_all(path.parent().unwrap()).unwrap();
        let mut bytes=Vec::new(); source.open_stream(&path).unwrap().read_to_end(&mut bytes).unwrap();
        out.create_stream(&path).unwrap().write_all(&bytes).unwrap();
    }
    out.create_stream("/Padding").unwrap().write_all(&vec![0x5a;16<<20]).unwrap();
    out.flush().unwrap();
    let clean=out.into_inner().into_inner();
    assert_eq!(get(&clean,72),2);
    let start=|sector:usize|(sector+1)*512;
    let first=start(get(&clean,68));
    let last=start(get(&clean,first+127*4));
    let fat=get(&clean,44);
    let used=fat-109-127;
    assert!(used<127);
    let beyond=clean.len()/512;
    let mut bad=clean.clone();
    for i in used..=127{set(&mut bad,last+i*4,beyond+i);}
    assert!(cfb::CompoundFile::open(Cursor::new(bad.clone())).is_err());
    // Enumerate FAT sectors in header and linked DIFAT sectors to locate
    // control marker entries for real FAT/DIFAT sectors.
    let mut fsids:Vec<usize>=(0..109).map(|i|get(&clean,76+i*4)).collect();
    fsids.extend((0..127).map(|i|get(&clean,first+i*4)));
    fsids.extend((0..used).map(|i|get(&clean,last+i*4)));
    assert_eq!(fsids.len(),fat);
    let fat_word=|id:usize|start(fsids[id/128])+(id%128)*4;
    let fat_self=fat_word(fsids[0]);let difat_self=fat_word(get(&clean,68));
    assert_eq!(get(&clean,fat_self),0xfffffffdu32 as usize);
    assert_eq!(get(&clean,difat_self),0xfffffffcu32 as usize);
    let root=Path::new(&args[2]);
    let put=|label:&str,data:&[u8]|{let p=root.join(label);fs::create_dir_all(&p).unwrap();fs::write(p.join("synthetic.rvt"),data).unwrap();};
    put("clean",&clean);put("repairable",&bad);
    for (label,at,n) in [
        ("wrong-difat-count",72,3),
        ("wrong-fat-count",44,fat-1),
        ("overlapping-claimed-fat",76,get(&bad,68)),
        ("duplicate-fat-sector",80,get(&bad,76)),
        ("live-terminal",last+127*4,get(&bad,68)),
        ("reserved-terminal",last+127*4,0xfffffffdu32 as usize),
        ("out-of-range-fat",76,beyond+100),
        ("wrong-fat-self-marker",fat_self,0xfffffffeu32 as usize),
        ("wrong-difat-self-marker",difat_self,0xfffffffeu32 as usize),
        ("unused-slot-existing-sector",last+used*4,1),
        ("unused-slot-reserved-marker",last+used*4,0xfffffffdu32 as usize),
    ] {
        let mut x=bad.clone();set(&mut x,at,n);
        assert!(cfb::CompoundFile::open(Cursor::new(x.clone())).is_err(),"{label} cfb accepted");put(label,&x);
    }
    let mut truncated=bad.clone();truncated.pop();put("truncated",&truncated);
    // Independent repaired-byte prediction verified: the only mutated bytes are
    // the final unused DIFAT slots; resetting them exactly restores source.
    assert!(clean[..last+used*4]==bad[..last+used*4]&&clean[last+512..]==bad[last+512..]);
    println!("{{\"clean_bytes\":{},\"native_streams\":{},\"difat_sectors\":2,\"mutated_tail_words\":{},\"negative_cases\":12}}",clean.len(),source.walk().filter(|e|e.is_stream()).count()+1,128-used);
}
