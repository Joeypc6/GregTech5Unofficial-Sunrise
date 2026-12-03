//! The machine skeleton (F3): what every GT machine block entity of this port shares, so the steam machines and the
//! hatches reuse it.
//!
//! Cost model (the 0.1 ms per tick budget): no machine ticks per tick, idle or working.
//! - Block state: `facing`, `active` (GT's `isActive`, which picks the active front texture and the particles) and
//!   `awake`. Only `awake=true` states have a server ticker (`ticker_when`), and a ticker run always ends asleep, so
//!   `awake` means "do block-entity work on the next tick, once". Waking flips only `awake`, quietly (no client
//!   packet, no neighbour or shape updates, no on_place): `wake` / `wake_in`.
//! - A working machine sleeps. When a recipe starts, its saved data gets, once: the duration (`mMaxProgresstime`),
//!   the game time it started counting (`gtStart`) and, while paused, the progress so far (`mProgresstime`,
//!   `gtPaused`) ([`Timer`]). Progress is `now - gtStart`. One scheduled block tick is queued at the completion time;
//!   the controller's `tick_block` re-checks the structure and wakes it, and that one ticker run finishes the recipe
//!   (GT5u's order), tries the next and queues its completion, or stays idle.
//! - Pause: a structure check (on GT5u's own cadence, `structure.rs`) that breaks the structure wakes the machine on
//!   the check's tick, which banks its progress as of that tick and turns inactive; re-forming wakes it again:
//!   `gtStart = boundary - progress`, and a new completion tick. A pause only moves the end later, so a queued
//!   completion tick is never late: one that comes early (stale after a pause, or merged with another tick: vanilla
//!   keeps one per block and position) just re-queues the rest.
//! - Unloaded chunks don't progress (GT5u only counts while its tile ticks): the save hook writes the progress at
//!   save time and the game time (`gtSaved`) into the saved copy, and loading moves `gtStart` by the time the chunk
//!   was away. The vanilla tick queue saves the completion tick the same way (by its remaining delay).
//! - Slots: engine-managed (`Registrar::block_container`), saved by the game; the running recipe's outputs wait in
//!   hidden slots after the visible ones (no screen position, refused by the menu's slot rules, never dropped:
//!   GT5u's `mOutputItems` are lost with the machine).
//! - The coke oven's tank lives in a table by (dimension, position), loaded with the block entity and written by
//!   `block_entity_save_additional` (`fluid`), because pipes read it often.
//! - Client sync: the update tag carries the timer fields (Jade, the screen); menu data slots carry the tank and
//!   formed, written only when the machine's ticker runs.

use crate::states::StateTable;
use crate::structure;
use crate::util::*;
use mod_api::*;
use std::cell::Cell;
use std::collections::HashMap;
use std::sync::Mutex;
use std::sync::atomic::{AtomicI64, Ordering};

/// The properties of a machine controller's states, in this order.
pub const FACING: usize = 0;
pub const ACTIVE: usize = 1;
pub const AWAKE: usize = 2;
pub const MACHINE_PROPS: &[(&str, &[&str])] =
    &[("facing", &["north", "south", "west", "east"]), ("active", &["false", "true"]), ("awake", &["false", "true"])];

/// A state flip only the server needs (`awake`): no client packet, no neighbour or shape updates, no on_place.
/// (`KNOWN_SHAPE` 16 | `SKIP_ON_PLACE` 512; `bits()` isn't const.)
pub const QUIET: BlockUpdateFlags = BlockUpdateFlags::from_bits_retain(16 | 512);
/// A visible flip (`active`): sent to clients, still no neighbour or shape updates, no on_place.
/// (`CLIENTS` 2 | `KNOWN_SHAPE` 16 | `SKIP_ON_PLACE` 512.)
pub const SHOWN: BlockUpdateFlags = BlockUpdateFlags::from_bits_retain(2 | 16 | 512);

/// GT's FluidStack (`FluidName`, `Amount`).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Tank {
    pub fluid: String,
    pub amount: i32,
}

impl Tank {
    pub fn read(c: &Compound) -> Tank {
        let amount = get_i(c, "Amount");
        let fluid = get_s(c, "FluidName");
        if amount <= 0 || fluid.is_empty() { Tank::default() } else { Tank { fluid, amount } }
    }

    pub fn write(&self) -> Compound {
        let mut c = Compound::new();
        set_s(&mut c, "FluidName", &self.fluid);
        set_i(&mut c, "Amount", self.amount);
        c
    }

    pub fn is_empty(&self) -> bool {
        self.amount <= 0
    }
}

// ---- The recipe timer, in the block entity's saved data.

/// mMaxProgresstime: the running recipe's duration, 0 while idle.
pub const K_MAX: &str = "mMaxProgresstime";
/// mProgresstime: the progress while paused (and, in a saved copy, at save time).
pub const K_PROGRESS: &str = "mProgresstime";
/// The game time the recipe counts from: progress = now - gtStart.
pub const K_START: &str = "gtStart";
/// 1 while paused (structure broken).
pub const K_PAUSED: &str = "gtPaused";
/// Only in a saved copy: the game time it was saved at.
pub const K_SAVED: &str = "gtSaved";

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Timer {
    pub max: i32,
    pub start: i64,
    pub paused: Option<i32>,
}

impl Timer {
    pub fn read(nbt: &Compound) -> Timer {
        let max = get_i(nbt, K_MAX).max(0);
        if max == 0 {
            return Timer::default();
        }
        let paused = (get_i(nbt, K_PAUSED) != 0).then(|| get_i(nbt, K_PROGRESS).clamp(0, max));
        Timer { max, start: get_l(nbt, K_START), paused }
    }

    pub fn new(max: i32, at: i64) -> Timer {
        Timer { max: max.max(1), start: at, paused: None }
    }

    pub fn running(&self) -> bool {
        self.max > 0
    }

    /// Running and not paused.
    pub fn counting(&self) -> bool {
        self.max > 0 && self.paused.is_none()
    }

    /// mProgresstime at `now`.
    pub fn progress(&self, now: i64) -> i32 {
        match (self.max, self.paused) {
            (m, _) if m <= 0 => 0,
            (_, Some(p)) => p,
            (m, None) => (now - self.start).clamp(0, i64::from(m)) as i32,
        }
    }

    /// The game time the recipe completes at, while counting.
    pub fn end(&self) -> i64 {
        self.start + i64::from(self.max)
    }

    pub fn pause(&mut self, now: i64) {
        if self.counting() {
            self.paused = Some(self.progress(now));
        }
    }

    pub fn resume(&mut self, now: i64) {
        if let Some(p) = self.paused.take() {
            self.start = now - i64::from(p);
        }
    }

    fn fields(&self) -> [(&'static str, Tag); 4] {
        [
            (K_MAX, Tag::Int(self.max)),
            (K_START, Tag::Long(self.start)),
            (K_PROGRESS, Tag::Int(self.paused.unwrap_or(0))),
            (K_PAUSED, Tag::Byte(i8::from(self.paused.is_some()))),
        ]
    }

    /// Into the block entity's saved data (once per start, pause, resume or finish).
    pub fn write(&self, view: &mut BlockEntityView<'_>) {
        for (k, t) in self.fields() {
            let _ = view.set_nbt(java(k), Some(t));
        }
        let _ = view.set_nbt(java(K_SAVED), None);
    }
}

/// The last server game time seen (`level_tick_pre`): the save hook has no game time of its own. Vanilla levels
/// share one game time.
static GAME_TIME: AtomicI64 = AtomicI64::new(i64::MIN);

pub fn note_time(t: i64) {
    GAME_TIME.store(t, Ordering::Relaxed);
}

/// The last game time noted, for hooks that have none (block hooks): exact between ticks (players' actions), the
/// tick before while the first level ticks.
pub fn noted_time() -> i64 {
    GAME_TIME.load(Ordering::Relaxed).max(0)
}

/// The level's game time (and note it).
pub fn now(host: &dyn Host, level: LevelRef) -> i64 {
    match level.game_time(host) {
        Some(t) => {
            note_time(t);
            t
        }
        None => GAME_TIME.load(Ordering::Relaxed).max(0),
    }
}

/// The timer as loaded: a saved copy's `gtSaved` moves `gtStart` by the time the chunk was unloaded, so the recipe
/// resumes where it was saved. True when it changed (write it back).
pub fn loaded_timer(nbt: &Compound, now: i64) -> (Timer, bool) {
    let mut t = Timer::read(nbt);
    if !has(nbt, K_SAVED) {
        return (t, false);
    }
    if t.counting() {
        t.start = now - i64::from(get_i(nbt, K_PROGRESS).clamp(0, t.max));
    }
    (t, true)
}

/// The timer fields for the client (the update tag: Jade, the screen).
pub fn update_tag(nbt: &Compound) -> Compound {
    let mut c = Compound::new();
    for (k, t) in Timer::read(nbt).fields() {
        c.insert(java(k), t);
    }
    c
}

// ---- The tank table.

/// A machine's live state that pipes read often: the coke oven's creosote tank (`fluid`).
#[derive(Clone, Debug, Default)]
pub struct Runtime {
    pub tank: Tank,
}

type Key = (&'static str, Pos);
static RUNTIME: Mutex<Option<HashMap<Key, Runtime>>> = Mutex::new(None);

/// Run `f` on the machine's runtime (made empty if it has none).
pub fn with_rt<R>(dim: &'static str, pos: Pos, f: impl FnOnce(&mut Runtime) -> R) -> R {
    let mut t = RUNTIME.lock().unwrap_or_else(|e| e.into_inner());
    f(t.get_or_insert_with(HashMap::new).entry((dim, pos)).or_default())
}

pub fn drop_rt(dim: &'static str, pos: Pos) {
    if let Some(t) = RUNTIME.lock().unwrap_or_else(|e| e.into_inner()).as_mut() {
        t.remove(&(dim, pos));
    }
}

pub fn clear() {
    *RUNTIME.lock().unwrap_or_else(|e| e.into_inner()) = None;
}

/// loadNBTData's tank.
pub fn load(dim: &'static str, pos: Pos, nbt: &Compound) {
    let tank = get_c(nbt, "fluid").map(|c| Tank::read(&c)).unwrap_or_default();
    with_rt(dim, pos, |r| *r = Runtime { tank });
}

/// saveNBTData, into a copy of the saved data: the tank, and the progress at save time (`gtSaved`).
pub fn save(dim: &'static str, pos: Pos, tag: &mut Compound) {
    let tank = RUNTIME.lock().unwrap_or_else(|e| e.into_inner()).as_ref().and_then(|t| t.get(&(dim, pos)).map(|r| r.tank.clone()));
    if let Some(tank) = tank {
        if tank.is_empty() {
            tag.remove(&java("fluid"));
        } else {
            tag.insert(java("fluid"), Tag::Compound(tank.write()));
        }
    }
    let t = Timer::read(tag);
    let now = GAME_TIME.load(Ordering::Relaxed);
    if t.counting() && now != i64::MIN {
        set_i(tag, K_PROGRESS, t.progress(now));
        tag.insert(java(K_SAVED), Tag::Long(now));
    }
}

// ---- States.

thread_local! {
    /// Set while a machine's own tick writes its slots, so its `set_changed` doesn't wake it again.
    static IN_TICK: Cell<bool> = const { Cell::new(false) };
}

pub fn in_tick() -> bool {
    IN_TICK.with(Cell::get)
}

pub fn ticking<R>(f: impl FnOnce() -> R) -> R {
    IN_TICK.with(|c| c.set(true));
    let r = f();
    IN_TICK.with(|c| c.set(false));
    r
}

/// Set the machine's `active` and `awake` (keeping its facing), if they differ: shown to clients only when `active`
/// changes.
pub fn show(host: &mut dyn ServerHost, table: &StateTable, level: LevelRef, pos: Pos, state: BlockState, active: bool, awake: bool) {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = table.values(&lookup, state) else { return };
    let was_active = v[ACTIVE] == 1;
    if was_active == active && (v[AWAKE] == 1) == awake {
        return;
    }
    let want = [v[FACING], u8::from(active), u8::from(awake)];
    if let Some(next) = table.state(&lookup, &want) {
        let _ = level.set_block(host, pos, next, if was_active == active { QUIET } else { SHOWN });
    }
}

/// The awake state of `state`, if it is one of `table`'s and asleep. `awake` is the last property.
fn awoken(table: &StateTable, lookup: &dyn Fn(&str) -> Option<BlockState>, state: BlockState) -> Option<BlockState> {
    let v = table.values(lookup, state)?;
    let last = v.len() - 1;
    if v[last] == 1 {
        return None;
    }
    let mut want = v.to_vec();
    want[last] = 1;
    table.state(lookup, &want)
}

/// Wake a sleeping machine (its ticker runs once, from the next tick on). Nothing when it is awake or not a block
/// of `table`.
pub fn wake(host: &mut dyn ServerHost, table: &StateTable, level: LevelRef, pos: Pos) {
    if in_tick() {
        return;
    }
    let Some(state) = level.block_state(&*host, pos) else { return };
    let lookup = |n: &str| host.block_state_id(n);
    if let Some(next) = awoken(table, &lookup, state) {
        let _ = level.set_block(host, pos, next, QUIET);
    }
}

/// `wake` from inside a level write (a block tick, a neighbour change): the same through `LevelWriteHost`.
pub fn wake_in(level: &mut dyn LevelWriteHost, table: &StateTable, pos: Pos) {
    let Some(state) = level.block_state(pos) else { return };
    let lookup = |n: &str| level.block_state_id(n);
    if let Some(next) = awoken(table, &lookup, state) {
        let _ = level.set_block(pos, next, QUIET);
    }
}

/// The placement state: facing the placer, idle.
pub fn placement(level: &dyn LevelHost, table: &StateTable, yaw: f32) -> Option<BlockState> {
    let lookup = |n: &str| level.block_state_id(n);
    table.state(&lookup, &[table.index(FACING, facing_from_yaw(yaw)), 0, 0])
}

/// Queue the controller's next scheduled tick in `delay` ticks (at least 1). Vanilla keeps the earlier of two.
pub fn schedule(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, state: BlockState, delay: i64) {
    let delay = delay.clamp(1, i64::from(i32::MAX)) as i32;
    let _ = level.schedule_block_tick(host, pos, state.block(), delay, TickPriority::Normal);
}

/// A controller's block entity loaded (or placed): its tank, its entry in the structure table (unformed until its
/// first check, GT5u's tick 20 for the coke oven and 6th update for the furnace, as `mMachine` isn't saved), its
/// timer moved over the time its chunk was away and paused until that check, its menu data
/// (`data(dim, pos, permille, formed)`), and, when it was saved active, a wake on the next tick that turns it
/// inactive (GT5u's first `setActive(mMaxProgresstime > 0 && mMachine)`). The completion tick, if any, came back
/// with the chunk's tick queue and is early now (it re-queues the rest).
pub fn on_load<const N: usize>(
    sub: &mut BlockEntityScope<'_>,
    kind: structure::Kind,
    data: impl Fn(&'static str, Pos, i32, bool) -> [i32; N],
) {
    let Some((level, pos, state, nbt)) = sub.with_view(|v| (v.level(), v.position(), v.state(), v.nbt().clone())) else { return };
    let dim = level.dimension_id();
    let table = kind.states();
    let host = sub.host();
    let now = now(&*host, level);
    load(dim, pos, &nbt);
    let (facing, active) = {
        let lookup = |n: &str| host.block_state_id(n);
        (table.value(&lookup, state, FACING).unwrap_or("north"), table.value(&lookup, state, ACTIVE) == Some("true"))
    };
    structure::enter(dim, kind, pos, facing, now, active);
    let (mut t, mut changed) = loaded_timer(&nbt, now);
    let before = t;
    t.pause(now);
    changed |= t != before;
    let d = data(dim, pos, permille(t.progress(now), t.max), false);
    let handle = sub.with_view(|mut v| {
        if changed {
            t.write(&mut v);
        }
        v.set_data_slots(&d);
        v.handle()
    });
    let host = sub.host();
    if let (true, Some(h)) = (changed, handle) {
        let _ = h.set_changed(host);
    }
}

/// A controller's scheduled tick (its completion; vanilla keeps one per block and position, so it may come early):
/// wake it for one ticker run that sorts out the rest (finish, start, or queue the remaining time). The structure
/// is not checked here: that runs on GT5u's cadence (`structure::run_due`).
pub fn on_scheduled(level: &mut dyn LevelWriteHost, kind: structure::Kind, pos: Pos) {
    wake_in(level, kind.states(), pos);
}

/// Put a block of `table` to sleep (its `awake`, the last property, false), quietly.
pub fn sleep(host: &mut dyn ServerHost, table: &StateTable, level: LevelRef, pos: Pos, state: BlockState) {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = table.values(&lookup, state) else { return };
    let last = v.len() - 1;
    if v[last] == 0 {
        return;
    }
    let mut want = v.to_vec();
    want[last] = 0;
    if let Some(next) = table.state(&lookup, &want) {
        let _ = level.set_block(host, pos, next, QUIET);
    }
}

/// The next start time after a recipe finished at `end`, GT5u starting it `after` ticks later (0: the same tick, the
/// coke oven; 1: the next tick, the BBF): backdated to that tick when the ticker ran at most a tick late, else now,
/// so a machine that was away never catches up several recipes at once.
pub fn chain_start(end: i64, after: i64, now: i64) -> i64 {
    let at = end + after;
    if now - at <= 1 { at } else { now }
}

// ---- Slots.

/// The visible slots' contents, dropped when the block goes (the hidden pending outputs are lost, as GT5u's
/// `mOutputItems`).
pub fn drop_visible(event: &mut PreRemoveSideEffectsEvent<'_>, visible: usize) {
    event.effects.set_keep_contents(true);
    for i in 0..visible {
        let _ = event.effects.drop_slot(event.entity.copy_item_slot(i as u32));
    }
}

/// GT's output rule (`addOutput`): into an empty slot as a copy, onto the same stack up to its max, else lost (the
/// recipe only started when it fit).
pub fn add_output(host: &dyn Host, slot: &mut Option<ItemStack>, out: &ItemStack) {
    match slot {
        None => *slot = Some(out.clone()),
        Some(s) if same_kind(s, out) => {
            let max = host.max_stack_size(s.item()).unwrap_or(64);
            let _ = s.set_count((s.count() + out.count()).min(max));
        }
        _ => {}
    }
}

/// GT's room check: an empty slot, or the same stack with room for the whole output.
pub fn room_for(host: &dyn Host, slot: Option<&ItemStack>, out: Option<&ItemStack>) -> bool {
    match (slot, out) {
        (None, _) | (_, None) => true,
        (Some(s), Some(o)) => same_kind(s, o) && s.count() + o.count() <= host.max_stack_size(s.item()).unwrap_or(64),
    }
}

/// A progress fraction for a menu data slot (signed 16-bit on the wire): 0..=1000.
pub fn permille(progress: i32, max: i32) -> i32 {
    if max <= 0 { 0 } else { ((i64::from(progress) * 1000) / i64::from(max)).clamp(0, 1000) as i32 }
}

// ---- Client.

/// The screen's progress (permille) from the client's copy of the block entity (its update tag) and the client's
/// game time, read at most once per game tick (`cache`: the time read at, the value). `None` without a copy.
pub fn client_permille(host: &dyn ClientHost, pos: Option<Pos>, cache: &mut (i64, i32)) -> Option<i32> {
    let pos = pos?;
    let h: &dyn Host = host;
    let level = host.local_player()?.level(h)?;
    let now = level.game_time(h)?;
    if cache.0 != now {
        let data = host.block_entity(level, pos)?.data(h)?;
        let t = Timer::read(&data);
        *cache = (now, permille(t.progress(now), t.max));
    }
    Some(cache.1)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_flags_are_the_named_ones() {
        assert_eq!(QUIET.bits(), BlockUpdateFlags::KNOWN_SHAPE.bits() | BlockUpdateFlags::SKIP_ON_PLACE.bits());
        assert_eq!(SHOWN.bits(), BlockUpdateFlags::CLIENTS.bits() | QUIET.bits());
    }

    #[test]
    fn tank_round_trip_and_permille() {
        let t = Tank { fluid: "gregtech:creosote".into(), amount: 64_000 };
        assert_eq!(Tank::read(&t.write()), t);
        assert_eq!(Tank::read(&Compound::new()), Tank::default());
        assert_eq!(permille(45, 90), 500);
        assert_eq!(permille(5, 0), 0);
        assert_eq!(permille(648_000, 648_000), 1000);
    }

    #[test]
    fn the_timer_counts_pauses_and_resumes() {
        let mut t = Timer::new(1800, 100);
        assert_eq!(t.progress(100), 0);
        assert_eq!(t.progress(740), 640);
        assert_eq!(t.end(), 1900);
        t.pause(740);
        assert_eq!(t.progress(5000), 640);
        t.resume(5000);
        assert_eq!(t.progress(5000), 640);
        assert_eq!(t.end(), 5000 + 1800 - 640);
        assert_eq!(t.progress(99_999), 1800);
        let mut nbt = Compound::new();
        for (k, v) in t.fields() {
            nbt.insert(java(k), v);
        }
        assert_eq!(Timer::read(&nbt), t);
        assert_eq!(Timer::read(&Compound::new()), Timer::default());
    }

    #[test]
    fn a_saved_copy_resumes_where_it_was_saved() {
        let mut nbt = Compound::new();
        for (k, v) in Timer::new(1800, 100).fields() {
            nbt.insert(java(k), v);
        }
        set_i(&mut nbt, K_PROGRESS, 640);
        nbt.insert(java(K_SAVED), Tag::Long(740));
        // Loaded 10,000 ticks later: still 640 in.
        let (t, changed) = loaded_timer(&nbt, 10_740);
        assert!(changed);
        assert_eq!(t.progress(10_740), 640);
    }

    #[test]
    fn chained_recipes_never_catch_up() {
        // On time: the coke oven starts the next at the end, the BBF a tick later.
        assert_eq!(chain_start(1000, 0, 1000), 1000);
        assert_eq!(chain_start(1000, 1, 1000), 1001);
        assert_eq!(chain_start(1000, 1, 1002), 1001);
        assert_eq!(chain_start(1000, 0, 1001), 1000);
        // Long late: from now.
        assert_eq!(chain_start(1000, 0, 5000), 5000);
    }
}
