use std::collections::BTreeSet;
use rvt::research::native_document::Options;
pub use rvt::research::native_element_parameters;
pub(crate) type DefinitionKey = (
    usize,
    usize,
    usize,
    Option<BTreeSet<String>>,
    std::ops::RangeInclusive<u32>,
    bool,
);

/// The [`DefinitionKey`] of `options`.
fn definition_key(options: &Options) -> DefinitionKey {
    // Every field is named, so a new one has to be put in the key or left out
    // of it on purpose: the selections and channel are the pass's own, and
    // the filter applies after it.
    let Options {
        selected_ids: _,
        selected_classes: _,
        channels: _,
        max_group_bytes,
        max_graph_values,
        max_graph_objects,
        graph_classes,
        releases,
        definition_filter: _,
        filtered_parameters_only: _,
        record_extras: _,
        keep_body: _,
        value_source: _,
        deferred_history_episodes,
        graph_fields: _,
        uncached_partitions: _,
        index_records: _,
    } = options;
    (
        *max_group_bytes,
        *max_graph_values,
        *max_graph_objects,
        graph_classes.clone(),
        releases.clone(),
        *deferred_history_episodes,
    )
}

struct CappedDefinitionCounter {
    remaining: usize,
}

impl std::io::Write for CappedDefinitionCounter {
    fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
        self.remaining = self.remaining.checked_sub(bytes.len()).ok_or_else(|| {
            std::io::Error::new(std::io::ErrorKind::Other, "definition retention cap")
        })?;
        Ok(bytes.len())
    }
    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}

#[cfg(test)]
mod definition_retention_budget_tests {
    use super::*;
    use std::io::Write;
    #[test]
    fn count_stops_at_cap_without_allocating() {
        let mut counter = CappedDefinitionCounter { remaining: 4 };
        assert_eq!(counter.write(b"abcd").unwrap(), 4);
        assert!(counter.write(b"x").is_err());
    }
    #[test]
    fn release_key_is_not_normalized() {
        let broad = Options { releases: crate::native_element_parameters::PARAMETER_RELEASES,
            ..Default::default() };
        let narrow = Options { releases: 2027..=2027, ..Default::default() };
        assert_ne!(definition_key(&broad), definition_key(&narrow));
    }
}

