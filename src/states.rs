//! Block state tables: every state of one of our blocks, by its property values, looked up once with the host's
//! `block_state_id` and kept for the process. Reading a state's facing or `active` is then a small linear search over
//! at most a few dozen copyable states, with no string building per tick.

use mod_api::BlockState;
use std::sync::OnceLock;

/// One block's states. `props[i]` lists property i's values; a state's values are indices into those lists.
pub struct StateTable {
    pub block: &'static str,
    pub props: &'static [(&'static str, &'static [&'static str])],
    built: OnceLock<Vec<(BlockState, Vec<u8>)>>,
}

impl StateTable {
    pub const fn new(block: &'static str, props: &'static [(&'static str, &'static [&'static str])]) -> Self {
        Self { block, props, built: OnceLock::new() }
    }

    fn rows(&self, lookup: &dyn Fn(&str) -> Option<BlockState>) -> &[(BlockState, Vec<u8>)] {
        if let Some(rows) = self.built.get() {
            return rows;
        }
        let mut rows = Vec::new();
        let mut idx = vec![0u8; self.props.len()];
        loop {
            let name = format!(
                "{}[{}]",
                self.block,
                self.props.iter().zip(&idx).map(|((k, v), &i)| format!("{k}={}", v[i as usize])).collect::<Vec<_>>().join(",")
            );
            if let Some(state) = lookup(&name) {
                rows.push((state, idx.clone()));
            }
            // Next combination.
            let mut p = 0;
            loop {
                if p == idx.len() {
                    // Keep a table only once every state resolved (the registry may not be up yet).
                    let full: usize = self.props.iter().map(|(_, v)| v.len()).product();
                    if rows.len() == full {
                        let _ = self.built.set(rows);
                        return self.built.get().map_or(&[], |r| r.as_slice());
                    }
                    return &[];
                }
                idx[p] += 1;
                if (idx[p] as usize) < self.props[p].1.len() {
                    break;
                }
                idx[p] = 0;
                p += 1;
            }
        }
    }

    /// The property values of `state`, as indices, if it is one of this block's.
    pub fn values(&self, lookup: &dyn Fn(&str) -> Option<BlockState>, state: BlockState) -> Option<&[u8]> {
        self.rows(lookup).iter().find(|(s, _)| *s == state).map(|(_, v)| v.as_slice())
    }

    /// The value of property `prop` in `state`.
    pub fn value(&self, lookup: &dyn Fn(&str) -> Option<BlockState>, state: BlockState, prop: usize) -> Option<&'static str> {
        let v = self.values(lookup, state)?;
        Some(self.props[prop].1[v[prop] as usize])
    }

    /// The state with these value indices.
    pub fn state(&self, lookup: &dyn Fn(&str) -> Option<BlockState>, values: &[u8]) -> Option<BlockState> {
        self.rows(lookup).iter().find(|(_, v)| v.as_slice() == values).map(|(s, _)| *s)
    }

    /// The index of `value` in property `prop`.
    pub fn index(&self, prop: usize, value: &str) -> u8 {
        self.props[prop].1.iter().position(|v| *v == value).unwrap_or(0) as u8
    }
}
