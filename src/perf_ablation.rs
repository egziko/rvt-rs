//! Research-only switches for comparing exact-output algorithms in one binary.
//! No production or default-feature environment setting is consulted.
pub(crate) const SCAN: u8 = 1;
pub(crate) const SLICE: u8 = 2;
pub(crate) const TAGS: u8 = 4;
pub(crate) const POST: u8 = 8;
pub(crate) const INDEX: u8 = 16;
pub(crate) const DEFINITIONS: u8 = 32;
pub(crate) const SYMBOLS: u8 = 64;
pub(crate) const PARAMETER_CLONES: u8 = 128;
const DEFAULT_MASK: u8 = SCAN | SLICE | TAGS | POST;

#[inline]
pub(crate) fn enabled(bit: u8) -> bool {
    #[cfg(feature = "unstable-research")]
    {
        use std::sync::OnceLock;
        static MASK: OnceLock<u8> = OnceLock::new();
        *MASK.get_or_init(|| {
            std::env::var("RVT_PERF_ABLATION")
                .ok()
                .and_then(|value| value.parse::<u8>().ok())
                .unwrap_or(DEFAULT_MASK)
        }) & bit
            != 0
    }
    #[cfg(not(feature = "unstable-research"))]
    {
        DEFAULT_MASK & bit != 0
    }
}
