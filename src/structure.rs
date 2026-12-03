//! Our multiblock checker (GT5u's structures without StructureLib): a shape table like GT5u's `String[][]` with a
//! char -> element map, turned by the controller's facing, plus the table of loaded controllers that decides when a
//! check runs.
//!
//! Shape layout: `layers[layer][depth][lateral]`, layers top to bottom, depth from the controller's face backwards,
//! lateral left to right as seen from the front (GT5u's `transpose(shape)` tables, read the same way; both steam-age
//! shapes are symmetric left to right). `offset` is the controller's (lateral, layer, depth) cell, GT5u's
//! `checkPiece(..., horizontalOffset, verticalOffset, depthOffset)`.
//!
//! When a check runs (GT5u's cadence, without its poll): GT5u's coke oven re-checks its structure in
//! `onPostTickServer` only when `tick % 20 == 0`, `tick` counted from its tile's load (BaseMetaTileEntity's
//! `mTickTimer`, 1 on the first update), and `mMachine` isn't saved, so it is unformed for the first 20 ticks after
//! every load. The bricked blast furnace re-checks 5 updates after GT's machine-block update reached it
//! (`onMachineBlockUpdate` sets `mUpdated`; `causeMachineUpdate` from a GT casing, hatch or controller being placed or
//! broken, flood-filled at the end of the server tick: so 7 ticks after a player's change), 2 ticks after it set or
//! took out its own lava (`mUpdate = 1`), and on its 6th update after load (`mUpdate = 5`); changes of other blocks
//! (the core, the top hole) aren't noticed. A check reads the world at that tick, so a change and back before it
//! means no pause.
//!
//! Ours: the casings, hatches and controllers listen to `neighbor_changed`, `on_place` and their removal and call
//! [`changed`] / [`machine_block_changed`]; that only notes the controller's due check time (`Controller::due`,
//! one per controller: a coke oven's next 20-tick boundary from its load, a furnace's 7 ticks unless one is due).
//! The due checks run from the `level_tick_post` hook ([`run_due`]: one compare per level tick while nothing is due),
//! the tick before they take effect, and wake the machines whose result changed; the machine sees the new state
//! from its ticker run on the boundary tick ([`formed_at`]: the coke oven still counts that tick with the old
//! state, as GT5u's progress runs before its check; the furnace's check runs first). Not a scheduled block tick:
//! vanilla keeps one per block and position and a working machine's completion tick holds it (there is no cancel),
//! and block hooks get no `ServerHost` for `schedule_task`. A check that meets an unloaded cell keeps the old result
//! and tries again 20 ticks later. Results are cached in the table: machines read `formed` and hatches read their
//! controllers from it.
use crate::states::StateTable;
use crate::util::*;
use mod_api::*;
use std::collections::HashMap;
use std::sync::atomic::{AtomicI64, Ordering};
use std::sync::{Mutex, OnceLock};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    CokeOven,
    BrickedBlastFurnace,
}

/// What a shape character asks of its cell.
#[derive(Clone, Copy, Debug)]
pub enum Element {
    /// The controller itself (`~`).
    Controller,
    /// No requirement (` `).
    Any,
    /// `isAir()` (`-`).
    Air,
    /// GT5u's BBF core: `ofChain(lava, flowing lava, isAir())`.
    LavaOrAir,
    /// One block.
    Block(BlockKey),
    /// The block, or a hatch of this kind (`buildHatchAdder(...).buildAndChain(ofBlock(...))`).
    BlockOrHatch(BlockKey, BlockKey),
}

pub struct Shape {
    pub layers: &'static [&'static [&'static str]],
    pub offset: [i32; 3],
}

/// MTECokeOven's shape: 3x3x3 coke oven bricks, hollow centre, the controller front centre; any brick may be a hatch.
pub const COKE_OVEN: Shape = Shape {
    layers: &[&["CCC", "CCC", "CCC"], &["C~C", "C-C", "CCC"], &["CCC", "CCC", "CCC"]],
    offset: [1, 1, 0],
};

/// MTEBrickedBlastFurnace's shape: 3 wide, 4 tall, 3 deep of firebricks, a lava-or-air core of two above the bottom
/// layer and an open top centre; the controller front centre of the second layer from the bottom.
pub const BRICKED_BLAST_FURNACE: Shape = Shape {
    layers: &[&["ccc", "c-c", "ccc"], &["ccc", "clc", "ccc"], &["c~c", "clc", "ccc"], &["ccc", "ccc", "ccc"]],
    offset: [1, 2, 0],
};

/// The blocks the checker compares against (keys from registration).
pub struct Keys {
    pub coke_oven: BlockKey,
    pub coke_oven_bricks: BlockKey,
    pub coke_oven_hatch: BlockKey,
    pub bbf: BlockKey,
    pub firebricks: BlockKey,
    pub lava: BlockKey,
}

pub static KEYS: OnceLock<Keys> = OnceLock::new();

impl Kind {
    pub fn shape(self) -> &'static Shape {
        match self {
            Kind::CokeOven => &COKE_OVEN,
            Kind::BrickedBlastFurnace => &BRICKED_BLAST_FURNACE,
        }
    }

    pub fn element(self, keys: &Keys, c: char) -> Element {
        match (self, c) {
            (_, '~') => Element::Controller,
            (_, '-') => Element::Air,
            (Kind::CokeOven, 'C') => Element::BlockOrHatch(keys.coke_oven_bricks, keys.coke_oven_hatch),
            (Kind::BrickedBlastFurnace, 'c') => Element::Block(keys.firebricks),
            (Kind::BrickedBlastFurnace, 'l') => Element::LavaOrAir,
            _ => Element::Any,
        }
    }

    pub fn block(self, keys: &Keys) -> BlockKey {
        match self {
            Kind::CokeOven => keys.coke_oven,
            Kind::BrickedBlastFurnace => keys.bbf,
        }
    }

    /// The controller's block states.
    pub fn states(self) -> &'static StateTable {
        match self {
            Kind::CokeOven => &crate::coke_oven::STATES,
            Kind::BrickedBlastFurnace => &crate::bbf::STATES,
        }
    }
}

/// (lateral, up, back) unit vectors for a controller facing `facing` (horizontal).
fn axes(facing: &str) -> (Pos, Pos) {
    let front = step(facing);
    // Clockwise seen from above: north -> east -> south -> west.
    let lateral = [-front[2], 0, front[0]];
    (lateral, scale(front, -1))
}

/// Every cell of `shape` with its world position, for a controller at `ctrl` facing `facing`.
pub fn cells<'a>(shape: &'a Shape, ctrl: Pos, facing: &str) -> impl Iterator<Item = (char, Pos)> + use<'a> {
    let (lateral, back) = axes(facing);
    let [ol, oy, od] = shape.offset;
    shape.layers.iter().enumerate().flat_map(move |(y, layer)| {
        layer.iter().enumerate().flat_map(move |(d, row)| {
            row.chars().enumerate().map(move |(l, c)| {
                let p = add(add(add(ctrl, scale(lateral, l as i32 - ol)), [0, oy - y as i32, 0]), scale(back, d as i32 - od));
                (c, p)
            })
        })
    })
}

/// The structure's bounding box.
pub fn bounds(shape: &Shape, ctrl: Pos, facing: &str) -> (Pos, Pos) {
    let mut lo = ctrl;
    let mut hi = ctrl;
    for (_, p) in cells(shape, ctrl, facing) {
        for i in 0..3 {
            lo[i] = lo[i].min(p[i]);
            hi[i] = hi[i].max(p[i]);
        }
    }
    (lo, hi)
}

#[derive(Debug, PartialEq)]
pub enum Check {
    /// Formed, with the hatches it found.
    Formed(Vec<Pos>),
    Broken,
    /// A cell isn't loaded: try again later.
    Unloaded,
}

/// checkPiece through the server host (block entity callbacks).
pub fn check_host(host: &dyn Host, level: LevelRef, kind: Kind, ctrl: Pos, facing: &str) -> Check {
    let states = host.block_states();
    check_by(kind, ctrl, facing, |p| level.is_loaded(host, p), |p| level.block_state(host, p), |s| states.is_air(s).unwrap_or(false))
}

/// checkPiece: every cell matches its element.
fn check_by(
    kind: Kind,
    ctrl: Pos,
    facing: &str,
    loaded: impl Fn(Pos) -> bool,
    block_state: impl Fn(Pos) -> Option<BlockState>,
    is_air: impl Fn(BlockState) -> bool,
) -> Check {
    let Some(keys) = KEYS.get() else { return Check::Unloaded };
    let mut hatches = Vec::new();
    for (c, p) in cells(kind.shape(), ctrl, facing) {
        let element = kind.element(keys, c);
        if matches!(element, Element::Any) {
            continue;
        }
        if !loaded(p) {
            return Check::Unloaded;
        }
        let Some(state) = block_state(p) else { return Check::Unloaded };
        let block = state.block();
        let ok = match element {
            Element::Any => true,
            Element::Controller => block == kind.block(keys),
            Element::Air => is_air(state),
            Element::LavaOrAir => block == keys.lava || is_air(state),
            Element::Block(b) => block == b,
            Element::BlockOrHatch(b, h) => {
                if block == h {
                    hatches.push(p);
                    true
                } else {
                    block == b
                }
            }
        };
        if !ok {
            return Check::Broken;
        }
    }
    Check::Formed(hatches)
}

// ---- The table of loaded controllers.

#[derive(Clone, Debug)]
pub struct Controller {
    pub kind: Kind,
    pub pos: Pos,
    pub facing: &'static str,
    pub formed: bool,
    pub hatches: Vec<Pos>,
    lo: Pos,
    hi: Pos,
    /// The game time it was loaded (GT5u's tick 1 is the next tick).
    pub loaded_at: i64,
    /// The game time its next structure check takes effect at.
    pub due: Option<i64>,
    /// The game time a one-off wake is due at (the first tick after load, when GT5u turns it inactive).
    pub wake: Option<i64>,
    /// `formed` before its last change, and the game time that change took effect.
    pub was: bool,
    pub since: i64,
}

/// GT5u's coke oven polls every 20 ticks from its load.
pub const COKE_OVEN_PERIOD: i64 = 20;
/// MTEBrickedBlastFurnace: the first check on the 6th update after load (`mUpdate = 5`).
pub const BBF_FIRST: i64 = 6;
/// A machine-block update (flood-filled at the end of the tick) is seen on the furnace's next update and checked 5
/// updates later.
pub const BBF_UPDATE: i64 = 7;
/// After the furnace set or took out its lava (`mUpdate = 1`).
pub const BBF_LAVA: i64 = 2;

/// The earliest `due` or `wake` of any controller (i64::MAX: none), read by `run_due` every level tick.
static NEXT_DUE: AtomicI64 = AtomicI64::new(i64::MAX);

/// The first 20-tick boundary from `loaded_at` after `now` (GT5u's `tick % 20 == 0`, tick = time - loaded_at).
pub fn next_boundary(loaded_at: i64, now: i64) -> i64 {
    let k = (now - loaded_at).div_euclid(COKE_OVEN_PERIOD) + 1;
    loaded_at + k.max(1) * COKE_OVEN_PERIOD
}

#[derive(Default)]
struct Table {
    /// By dimension id: the controllers loaded there.
    controllers: HashMap<&'static str, Vec<Controller>>,
    /// (dimension, hatch) -> the formed controllers it is part of, in the order they formed (GT5u's `controllers`).
    hatches: HashMap<(&'static str, Pos), Vec<Pos>>,
}

static TABLE: Mutex<Option<Table>> = Mutex::new(None);

fn with<R>(f: impl FnOnce(&mut Table) -> R) -> R {
    let mut t = TABLE.lock().unwrap_or_else(|e| e.into_inner());
    f(t.get_or_insert_with(Table::default))
}

/// A controller was loaded or placed at game time `now`: (re)enter it, unformed (GT5u doesn't save `mMachine`)
/// until its first check (coke oven: tick 20, furnace: its 6th update); `wake_next` asks for a wake on the next
/// tick (a machine loaded active turns inactive then, as GT5u's first `setActive`).
pub fn enter(dim: &'static str, kind: Kind, pos: Pos, facing: &'static str, now: i64, wake_next: bool) {
    let (lo, hi) = bounds(kind.shape(), pos, facing);
    let first = match kind {
        Kind::CokeOven => now + COKE_OVEN_PERIOD,
        Kind::BrickedBlastFurnace => now + BBF_FIRST,
    };
    with(|t| {
        unlink(t, dim, pos);
        let list = t.controllers.entry(dim).or_default();
        list.retain(|c| c.pos != pos);
        list.push(Controller {
            kind,
            pos,
            facing,
            formed: false,
            hatches: Vec::new(),
            lo,
            hi,
            loaded_at: now,
            due: Some(first),
            wake: wake_next.then_some(now + 1),
            was: false,
            since: now,
        });
    });
    lower_next(if wake_next { now + 1 } else { first });
}

fn lower_next(at: i64) {
    NEXT_DUE.fetch_min(at, Ordering::Relaxed);
}

fn recompute_next(t: &Table) {
    let next = t.controllers.values().flatten().flat_map(|c| [c.due, c.wake]).flatten().min().unwrap_or(i64::MAX);
    NEXT_DUE.store(next, Ordering::Relaxed);
}

/// A controller was removed: forget it and its hatches.
pub fn leave(dim: &'static str, pos: Pos) {
    with(|t| {
        unlink(t, dim, pos);
        if let Some(list) = t.controllers.get_mut(dim) {
            list.retain(|c| c.pos != pos);
        }
    });
}

fn unlink(t: &mut Table, dim: &'static str, pos: Pos) {
    let Some(c) = t.controllers.get(dim).and_then(|l| l.iter().find(|c| c.pos == pos)) else { return };
    for h in c.hatches.clone() {
        if let Some(list) = t.hatches.get_mut(&(dim, h)) {
            list.retain(|p| *p != pos);
            if list.is_empty() {
                t.hatches.remove(&(dim, h));
            }
        }
    }
}

/// Store a check's result, taking effect at game time `at`. True when `formed` or the hatch list changed.
pub fn store(dim: &'static str, pos: Pos, result: &Check, at: i64) -> bool {
    with(|t| {
        unlink(t, dim, pos);
        let Some(c) = t.controllers.get_mut(dim).and_then(|l| l.iter_mut().find(|c| c.pos == pos)) else { return false };
        let before = c.formed;
        let was = (c.formed, std::mem::take(&mut c.hatches));
        match result {
            Check::Formed(hatches) => {
                c.formed = true;
                c.hatches = hatches.clone();
            }
            _ => {
                c.formed = false;
                c.hatches.clear();
            }
        }
        let now = (c.formed, c.hatches.clone());
        if c.formed != before {
            c.was = before;
            c.since = at;
        }
        for &h in &now.1 {
            let list = t.hatches.entry((dim, h)).or_default();
            if !list.contains(&pos) {
                list.push(pos);
            }
        }
        was != now
    })
}

/// The hatches of a formed controller.
pub fn hatches(dim: &'static str, ctrl: Pos) -> Vec<Pos> {
    with(|t| t.controllers.get(dim).and_then(|l| l.iter().find(|c| c.pos == ctrl)).map(|c| c.hatches.clone()).unwrap_or_default())
}

/// Whether the controller at `pos` is formed (mMachine).
pub fn formed(dim: &'static str, pos: Pos) -> bool {
    with(|t| t.controllers.get(dim).and_then(|l| l.iter().find(|c| c.pos == pos)).is_some_and(|c| c.formed))
}

/// (formed for the progress of game tick `now`, formed after it): they differ only on the tick a change took
/// effect, where GT5u's coke oven still counts its progress with the old state (its check runs after it).
pub fn formed_at(dim: &'static str, pos: Pos, now: i64) -> (bool, bool) {
    with(|t| match t.controllers.get(dim).and_then(|l| l.iter().find(|c| c.pos == pos)) {
        Some(c) if c.since == now => (c.was, c.formed),
        Some(c) => (c.formed, c.formed),
        None => (false, false),
    })
}

/// Whether the last change of `formed` took effect at game time `now`.
pub fn changed_at(dim: &'static str, pos: Pos, now: i64) -> bool {
    with(|t| t.controllers.get(dim).and_then(|l| l.iter().find(|c| c.pos == pos)).is_some_and(|c| c.since == now))
}

/// The formed controllers a hatch belongs to.
pub fn controllers_of(dim: &'static str, hatch: Pos) -> Vec<Pos> {
    with(|t| t.hatches.get(&(dim, hatch)).cloned().unwrap_or_default())
}

/// The controllers whose structure box, grown by one, holds `pos` (whose structure a change at `pos` may touch).
pub fn near(dim: &'static str, pos: Pos) -> Vec<(Kind, Pos, &'static str)> {
    with(|t| {
        t.controllers
            .get(dim)
            .map(|l| {
                l.iter()
                    .filter(|c| (0..3).all(|i| pos[i] >= c.lo[i] - 1 && pos[i] <= c.hi[i] + 1))
                    .map(|c| (c.kind, c.pos, c.facing))
                    .collect()
            })
            .unwrap_or_default()
    })
}

/// Ask for `ctrl`'s check at `at`: `keep` keeps an earlier one already due (a coke oven's boundary, the furnace's
/// `mUpdate < 0` test), else `at` replaces it (the furnace's `mUpdate = 1`).
fn ask(dim: &'static str, ctrl: Pos, keep: bool, at: impl FnOnce(&Controller) -> i64) {
    with(|t| {
        let Some(c) = t.controllers.get_mut(dim).and_then(|l| l.iter_mut().find(|c| c.pos == ctrl)) else { return };
        let at = at(c);
        c.due = match c.due {
            Some(d) if keep => Some(d.min(at)),
            _ => Some(at),
        };
        lower_next(at);
    });
}

/// A block changed next to `pos` (a casing's, hatch's or controller's `neighbor_changed`): every coke oven whose box
/// (grown by one) holds it re-checks at its next 20-tick boundary (GT5u polls; the furnace doesn't see it). The game
/// time is the last one noted (`machine::noted_time`): block hooks have none.
pub fn changed(dim: &'static str, pos: Pos) {
    let now = crate::machine::noted_time();
    for (kind, ctrl, _) in near(dim, pos) {
        if kind == Kind::CokeOven {
            ask(dim, ctrl, true, |c| next_boundary(c.loaded_at, now));
        }
    }
}

/// A GT machine block (casing, hatch, controller) was placed or removed at `pos` (GT5u's `causeMachineUpdate`):
/// what `changed` does, and every furnace whose box (grown by one) holds it re-checks 7 ticks later unless a
/// check is already due.
pub fn machine_block_changed(dim: &'static str, pos: Pos) {
    let now = crate::machine::noted_time();
    for (kind, ctrl, _) in near(dim, pos) {
        match kind {
            Kind::CokeOven => ask(dim, ctrl, true, |c| next_boundary(c.loaded_at, now)),
            Kind::BrickedBlastFurnace => ask(dim, ctrl, true, |_| now + BBF_UPDATE),
        }
    }
}

/// The furnace set or took out its core's lava at `now` (`mUpdate = 1`): its check 2 ticks later.
pub fn lava_changed(dim: &'static str, ctrl: Pos, now: i64) {
    ask(dim, ctrl, false, |_| now + BBF_LAVA);
}

/// `level_tick_post` at game time `now`: run the checks (and wakes) of `level` due on the next tick, so the
/// machines see them from their ticker run on that tick. Nothing but one compare while none is due.
pub fn run_due(host: &mut dyn ServerHost, level: LevelRef, now: i64) {
    let at = now + 1;
    if NEXT_DUE.load(Ordering::Relaxed) > at {
        return;
    }
    let dim = level.dimension_id();
    // Take this level's due work out of the table first: the checks and wakes call back into the game.
    let work: Vec<(Kind, Pos, &'static str, bool, bool, i64)> = with(|t| {
        let mut work = Vec::new();
        if let Some(list) = t.controllers.get_mut(dim) {
            for c in list.iter_mut() {
                let check = c.due.is_some_and(|d| d <= at);
                let wake = c.wake.is_some_and(|d| d <= at);
                if check {
                    c.due = None;
                }
                if wake {
                    c.wake = None;
                }
                if check || wake {
                    work.push((c.kind, c.pos, c.facing, check, wake, c.loaded_at));
                }
            }
        }
        recompute_next(t);
        work
    });
    for (kind, ctrl, facing, check, wake, loaded_at) in work {
        let mut woken = wake;
        if check {
            match check_host(&*host, level, kind, ctrl, facing) {
                Check::Unloaded => {
                    let retry = match kind {
                        Kind::CokeOven => next_boundary(loaded_at, at),
                        Kind::BrickedBlastFurnace => at + COKE_OVEN_PERIOD,
                    };
                    ask(dim, ctrl, true, |_| retry);
                }
                result => woken |= store(dim, ctrl, &result, at),
            }
        }
        if woken {
            crate::machine::wake(host, kind.states(), level, ctrl);
        }
    }
}

/// Forget every controller (the world closed).
pub fn clear() {
    *TABLE.lock().unwrap_or_else(|e| e.into_inner()) = None;
    NEXT_DUE.store(i64::MAX, Ordering::Relaxed);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_coke_oven_turns_with_its_facing() {
        // Facing north at the origin: the hollow centre is one block south (behind), the box 3x3x3 behind the face.
        let centre: Vec<_> = cells(&COKE_OVEN, [0, 0, 0], "north").filter(|(c, _)| *c == '-').map(|(_, p)| p).collect();
        assert_eq!(centre, vec![[0, 0, 1]]);
        assert_eq!(bounds(&COKE_OVEN, [0, 0, 0], "north"), ([-1, -1, 0], [1, 1, 2]));
        assert_eq!(bounds(&COKE_OVEN, [0, 0, 0], "east"), ([-2, -1, -1], [0, 1, 1]));
        let ctrl: Vec<_> = cells(&COKE_OVEN, [5, 5, 5], "west").filter(|(c, _)| *c == '~').map(|(_, p)| p).collect();
        assert_eq!(ctrl, vec![[5, 5, 5]]);
        assert_eq!(cells(&COKE_OVEN, [0, 0, 0], "south").count(), 27);
    }

    #[test]
    fn the_bbf_has_its_core_behind_the_controller() {
        let core: Vec<_> = cells(&BRICKED_BLAST_FURNACE, [0, 0, 0], "south").filter(|(c, _)| *c == 'l').map(|(_, p)| p).collect();
        // Facing south, behind is north (-z); the core is the controller's level and the one above.
        assert_eq!(core, vec![[0, 1, -1], [0, 0, -1]]);
        let top: Vec<_> = cells(&BRICKED_BLAST_FURNACE, [0, 0, 0], "south").filter(|(c, _)| *c == '-').map(|(_, p)| p).collect();
        assert_eq!(top, vec![[0, 2, -1]]);
        assert_eq!(bounds(&BRICKED_BLAST_FURNACE, [0, 0, 0], "south"), ([-1, -1, -2], [1, 2, 0]));
    }

    #[test]
    fn the_table_links_hatches_to_formed_controllers() {
        let dim = "gregtech:test_table";
        enter(dim, Kind::CokeOven, [0, 0, 0], "north", 100, false);
        assert!(!formed(dim, [0, 0, 0]));
        assert!(store(dim, [0, 0, 0], &Check::Formed(vec![[1, 0, 0]]), 120));
        assert!(formed(dim, [0, 0, 0]));
        assert_eq!(controllers_of(dim, [1, 0, 0]), vec![[0, 0, 0]]);
        assert_eq!(near(dim, [0, 0, 3]), vec![(Kind::CokeOven, [0, 0, 0], "north")]);
        assert_eq!(hatches(dim, [0, 0, 0]), vec![[1, 0, 0]]);
        assert!(!store(dim, [0, 0, 0], &Check::Formed(vec![[1, 0, 0]]), 120));
        assert!(store(dim, [0, 0, 0], &Check::Formed(vec![[1, 0, 0], [-1, 0, 0]]), 120));
        assert!(store(dim, [0, 0, 0], &Check::Formed(vec![[1, 0, 0]]), 120));
        assert!(near(dim, [0, 0, 4]).is_empty());
        assert!(store(dim, [0, 0, 0], &Check::Broken, 120));
        assert!(controllers_of(dim, [1, 0, 0]).is_empty());
        leave(dim, [0, 0, 0]);
        assert!(near(dim, [0, 0, 0]).is_empty());
    }

    #[test]
    fn coke_oven_boundaries_count_from_the_load() {
        // Loaded at 100: GT5u's tick 20 is game time 120, then 140...
        assert_eq!(next_boundary(100, 100), 120);
        assert_eq!(next_boundary(100, 119), 120);
        assert_eq!(next_boundary(100, 120), 140);
        assert_eq!(next_boundary(100, 133), 140);
        assert_eq!(next_boundary(7, 1000), 1007);
    }

    #[test]
    fn a_change_takes_effect_on_its_tick_only() {
        let dim = "gregtech:test_since";
        enter(dim, Kind::CokeOven, [0, 0, 0], "north", 100, false);
        assert!(store(dim, [0, 0, 0], &Check::Formed(Vec::new()), 120));
        // On tick 120 the coke oven still counts unformed, from 121 formed.
        assert_eq!(formed_at(dim, [0, 0, 0], 120), (false, true));
        assert_eq!(formed_at(dim, [0, 0, 0], 121), (true, true));
        assert!(changed_at(dim, [0, 0, 0], 120));
        // The same result again changes nothing (a change and back before the boundary).
        assert!(!store(dim, [0, 0, 0], &Check::Formed(Vec::new()), 140));
        assert_eq!(formed_at(dim, [0, 0, 0], 140), (true, true));
        leave(dim, [0, 0, 0]);
    }
}
