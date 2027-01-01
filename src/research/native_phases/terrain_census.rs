//! Diagnostics only: current, placed pre-toposolid SiteSurface owners, from
//! the same native ElementBase records the existing phase pass already reads.
//! It does not promise that a placed owner holds a readable geometry body.
use std::collections::{BTreeMap, BTreeSet};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Scope {
    /// Source-proven outside placed local-project scope (definition, dummy, etc).
    Excluded,
    Placed { created: i64, demolished: i64, design: i64 },
    /// The proof could not distinguish a placed owner from an excluded one.
    Uncertain,
}

/// Only the measured ElementBase fields, no topology decoding or new scan.
#[derive(Clone, Copy)]
pub(super) struct BaseScope {
    pub valid_identity: bool,
    pub document: u32,
    pub family: i64,
    pub unplaced_owner: i64,
    pub owner_view: i64,
    pub dummy: bool,
    pub moribund: bool,
    pub created: i64,
    pub demolished: i64,
    pub design: i64,
}

pub(super) fn source_scope(embedded: bool, base: Option<BaseScope>) -> Scope {
    if embedded { return Scope::Excluded; }
    let Some(b)=base else { return Scope::Uncertain; };
    if !b.valid_identity { return Scope::Uncertain; }
    if b.family > 0 || b.unplaced_owner > 0 || b.owner_view > 0 || b.dummy || b.moribund {
        return Scope::Excluded;
    }
    // -1 is measured as no owning family, unplaced owner or owning view.
    // Do not turn undocumented negative tokens or zero into proven absence.
    if [b.family, b.unplaced_owner, b.owner_view].iter().any(|id| *id != -1) {
        return Scope::Uncertain;
    }
    // The local document token is 1 in the measured current native prefix.
    // Do not count an unknown document reference as an omitted local owner.
    if b.document != 1 { return Scope::Uncertain; }
    Scope::Placed { created:b.created, demolished:b.demolished, design:b.design }
}

/// A failed/incomplete current-prefix pass on measured modern layouts is one
/// unproven census, not a positive number of omitted owners. Ancient scope
/// is not changed by this check.
pub(super) fn pass_unproven(layout: Option<u32>, phase_read_error: bool, incomplete_pass: bool) -> bool {
    layout.is_some_and(|release| (2023..=2027).contains(&release))
        && (phase_read_error || incomplete_pass)
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(super) struct At {
    pub stream: String,
    pub offset: Option<usize>,
}

/// Count an ElementId once. Disagreement about its scope never becomes a
/// positive omission claim. The first agreeing source location is retained.
#[derive(Debug, Clone, Default)]
pub(crate) struct Census(BTreeMap<u64, (Scope, At)>);

impl Census {
    pub(super) fn note(&mut self, id: u64, scope: Scope, at: At) {
        self.0.entry(id).and_modify(|(held, _)| {
            if *held != scope { *held = Scope::Uncertain; }
        }).or_insert((scope, at));
    }

    /// Apply actual phase and resolved design option, without assuming an
    /// unresolved option/phase has exported visibility. Main-model sentinels
    /// -1 and -4 are independently witnessed by both licensed ground pairs.
    pub(super) fn selected(&self, order: &[i64], export: Option<i64>,
        options: &BTreeMap<u32, bool>) -> (Vec<(u64, At)>, Vec<(u64, At)>) {
        let mut known = Vec::new();
        let mut uncertain = Vec::new();
        let order_valid = !order.is_empty()
            && order.iter().all(|id| *id > 0)
            && order.iter().copied().collect::<BTreeSet<_>>().len() == order.len();
        let phase = |id| order_valid.then(|| order.iter().position(|p| *p == id)).flatten();
        for (&id, (scope, at)) in &self.0 {
            let Scope::Placed { created, demolished, design } = *scope else {
                if *scope == Scope::Uncertain { uncertain.push((id, at.clone())); }
                continue;
            };
            // A positively resolved exclusion wins over independent ambiguity.
            let option = if matches!(design, -1 | -4) { Some(true) }
                else { u32::try_from(design).ok().and_then(|v| options.get(&v).copied()) };
            if option == Some(false) { continue; }
            let in_phase = export.and_then(phase).and_then(|e| {
                let c = phase(created)?;
                if c > e { return Some(false); }
                if demolished == -1 { Some(true) } else { Some(phase(demolished)? > e) }
            });
            if in_phase == Some(false) { continue; }
            if in_phase == Some(true) && option == Some(true) && u32::try_from(id).is_ok() {
                known.push((id, at.clone()));
            } else {
                uncertain.push((id, at.clone()));
            }
        }
        (known, uncertain)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn at(n: usize) -> At { At { stream: "Partitions/0".into(), offset: Some(n) } }
    fn placed(created: i64, demolished: i64, design: i64) -> Scope {
        Scope::Placed { created, demolished, design }
    }
    #[test]
    fn failed_modern_phase_census_is_not_exhaustive_zero() {
        assert!(pass_unproven(Some(2024), true, false));
        assert!(pass_unproven(Some(2026), false, true));
        assert!(!pass_unproven(Some(2024), false, false));
        assert!(!pass_unproven(Some(2020), true, true));
        assert!(!pass_unproven(None, true, true));
    }
    #[test]
    fn source_scope_excludes_nonlocal_unplaced_and_deleted() {
        let b=BaseScope {valid_identity:true,document:1,family:-1,unplaced_owner:-1,owner_view:-1,
            dummy:false,moribund:false,created:4,demolished:-1,design:-1};
        assert_eq!(source_scope(false,Some(b)),placed(4,-1,-1));
        assert_eq!(source_scope(true,Some(b)),Scope::Excluded);
        assert_eq!(source_scope(false,Some(BaseScope{family:9,..b})),Scope::Excluded);
        assert_eq!(source_scope(false,Some(BaseScope{unplaced_owner:9,..b})),Scope::Excluded);
        assert_eq!(source_scope(false,Some(BaseScope{owner_view:9,..b})),Scope::Excluded);
        assert_eq!(source_scope(false,Some(BaseScope{dummy:true,..b})),Scope::Excluded);
        assert_eq!(source_scope(false,Some(BaseScope{moribund:true,..b})),Scope::Excluded);
        assert_eq!(source_scope(false,Some(BaseScope{document:9,..b})),Scope::Uncertain);
        assert_eq!(source_scope(false,Some(BaseScope{unplaced_owner:0,..b})),Scope::Uncertain);
        assert_eq!(source_scope(false,Some(BaseScope{owner_view:-4,..b})),Scope::Uncertain);
        assert_eq!(source_scope(false,Some(BaseScope{valid_identity:false,..b})),Scope::Uncertain);
        assert_eq!(source_scope(false,None),Scope::Uncertain);
    }
    #[test]
    fn four_distinct_placed_and_flat_owners_are_not_filtered_by_volume() {
        let mut c=Census::default();
        for id in 1..=4 { c.note(id,placed(4,-1,if id>2 {-4}else{-1}),at(id as usize)); }
        assert_eq!(c.selected(&[1,4],Some(4),&BTreeMap::new()).0.len(),4);
    }
    #[test]
    fn duplicates_agree_once_disagreement_never_positive() {
        let mut c=Census::default();c.note(1,placed(4,-1,-1),at(1));c.note(1,placed(4,-1,-1),at(2));
        assert_eq!(c.selected(&[1,4],Some(4),&BTreeMap::new()).0.len(),1);
        c.note(1,Scope::Excluded,at(3));c.note(1,placed(4,-1,-1),at(4));
        let (k,u)=c.selected(&[1,4],Some(4),&BTreeMap::new()); assert!(k.is_empty()); assert_eq!(u.len(),1);
    }
    #[test]
    fn future_demolished_group_and_nonprimary_are_not_omissions() {
        let mut c=Census::default();c.note(1,placed(4,-1,-1),at(1));
        c.note(2,placed(1,1,-1),at(2));c.note(3,Scope::Excluded,at(3));c.note(4,placed(1,-1,7),at(4));
        let (k,u)=c.selected(&[1,4],Some(1),&BTreeMap::from([(7,false)]));assert!(k.is_empty()&&u.is_empty());
    }
    #[test]
    fn unknown_phase_option_or_id_is_not_a_positive_claim() {
        let mut c=Census::default();c.note(1,placed(7,-1,-1),at(1));c.note(2,placed(1,7,-1),at(2));
        c.note(3,placed(1,-1,99),at(3));c.note(u64::MAX,placed(1,-1,-1),at(4));c.note(4,Scope::Uncertain,at(5));
        let (k,u)=c.selected(&[1,4],Some(4),&BTreeMap::new());assert!(k.is_empty());assert_eq!(u.len(),5);
        let mut d=Census::default();d.note(1,placed(4,-1,-1),at(1));
        for order in [&[][..],&[1,4,4][..],&[-1,4][..]] {
            let (k,u)=d.selected(order,Some(4),&BTreeMap::new());assert!(k.is_empty());assert_eq!(u.len(),1);
        }
    }
}
