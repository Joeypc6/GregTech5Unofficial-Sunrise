//! Fluid pipes (MTEFluidPipe), bronze, steel and cast iron, five sizes each (`steam_gen.rs`). F9 minimal: fluid only,
//! one fluid per pipe (`mPipeAmount` 1), no covers, no restrictors.
//!
//! Each pipe holds up to `mCapacity * 20` L. Every 5 ticks (GT5u's `aTick % 5`; one shared phase here) a pipe with
//! fluid that received nothing new since the last round (`mLastReceivedFrom == oLastReceivedFrom`) hands on at most
//! `mCapacity * 10` L (at least 1) to its connected neighbours that take it, except the sides it got fluid from,
//! sharing by each one's room (`floor(room * amount / total room)`, at least 1 L), starting at a random side.
//! Connections are the block's own (the chorus-plant template joins pipes, boilers, steam machines and coke oven
//! hatches: GT5u's non-GT6 auto-connection, `gt6Pipe = false`).
//!
//! Graph, cached: each pipe's six sides are resolved once after a neighbour change (one of ours in the steam table,
//! another mod's fluid handler, nothing), with its connections. The pipes to distribute are a set: a pipe joins it
//! when it takes fluid and leaves it when a round moves nothing out of it, so a full, blocked or empty network costs
//! nothing per tick (a steam machine starting work puts its neighbouring pipes back).

use crate::steam::{self, Key, Node, Side};
use crate::util::*;
use mod_api::*;
use std::collections::HashSet;
use std::sync::Mutex;

#[derive(Clone, Copy, Debug)]
pub struct Pipe {
    /// GT5u's mCapacity.
    pub cap: i32,
    pub fluid: Option<FluidKey>,
    pub amount: i32,
    pub last: u8,
    pub o_last: u8,
    /// The sides the block joins (state north/south/... = true), as GT side bits.
    pub conn: u8,
    pub sides: [Side; 6],
}

impl Pipe {
    pub fn new(cap: i32) -> Pipe {
        Pipe { cap, fluid: None, amount: 0, last: 0, o_last: 0, conn: 0, sides: [Side::Unknown; 6] }
    }

    /// getCapacity (mPipeAmount 1).
    pub fn capacity(&self) -> i32 {
        self.cap * 20
    }

    /// fill_default_intoIndex: an empty pipe takes up to its capacity of anything; a filled one only its fluid. The
    /// side it came in through is remembered (mLastReceivedFrom; 6 is GT5u's UNKNOWN).
    pub fn fill(&mut self, into: usize, fluid: FluidKey, amount: i32, apply: bool) -> i32 {
        if amount <= 0 {
            return 0;
        }
        let cap = self.capacity();
        let n = match self.fluid {
            Some(f) if self.amount > 0 && f != fluid => return 0,
            Some(_) if self.amount > 0 => amount.min(cap - self.amount).max(0),
            _ => amount.min(cap),
        };
        if apply && n > 0 {
            if self.amount <= 0 {
                self.amount = 0;
                self.fluid = Some(fluid);
            }
            self.amount += n;
            self.last |= 1u8.wrapping_shl(into as u32);
        }
        n
    }

    /// drainFromIndex: up to `max` of `fluid`.
    pub fn drain(&mut self, fluid: FluidKey, max: i32) -> i32 {
        if self.fluid != Some(fluid) || self.amount <= 0 {
            return 0;
        }
        let n = max.min(self.amount).max(0);
        self.amount -= n;
        if self.amount <= 0 {
            self.amount = 0;
            self.fluid = None;
        }
        n
    }
}

pub fn capacity_of(block_id: &str) -> Option<i32> {
    crate::steam_gen::PIPES.iter().find(|(id, _)| *id == block_id).map(|(_, c)| *c)
}

static ACTIVE: Mutex<Option<HashSet<Key>>> = Mutex::new(None);
static ROUND: Mutex<Vec<Key>> = Mutex::new(Vec::new());

pub fn activate(key: Key) {
    ACTIVE.lock().unwrap_or_else(|e| e.into_inner()).get_or_insert_with(HashSet::new).insert(key);
}

fn deactivate(key: Key) {
    if let Some(s) = ACTIVE.lock().unwrap_or_else(|e| e.into_inner()).as_mut() {
        s.remove(&key);
    }
}

pub fn clear() {
    *ACTIVE.lock().unwrap_or_else(|e| e.into_inner()) = None;
}

const K_FLUID: &str = "gtFluid";
const K_AMOUNT: &str = "gtAmount";
const K_LAST: &str = "mLastReceivedFrom";

pub fn on_load(sub: &mut BlockEntityScope<'_>) {
    let Some((level, pos, state, nbt)) = sub.with_view(|v| (v.level(), v.position(), v.state(), v.nbt().clone())) else { return };
    let host = sub.host();
    let Some(id) = state.block().id(&*host).map(str::to_owned) else { return };
    let Some(cap) = capacity_of(&id) else { return };
    let mut p = Pipe::new(cap);
    let amount = get_i(&nbt, K_AMOUNT);
    let name = get_s(&nbt, K_FLUID);
    if amount > 0
        && let Some(k) = host.fluid_key(&name)
    {
        steam::intern(&*host, k);
        p.fluid = Some(k);
        p.amount = amount.min(p.capacity());
    }
    p.last = get_i(&nbt, K_LAST) as u8;
    let key = (level.dimension_id(), pos);
    steam::with(|t| t.insert(key, Node::Pipe(p)));
    if p.amount > 0 {
        activate(key);
    }
}

pub fn save(dim: &'static str, pos: Pos, tag: &mut Compound) {
    let Some(p) = steam::with(|t| match t.get(&(dim, pos)) {
        Some(Node::Pipe(p)) => Some(*p),
        _ => None,
    }) else {
        return;
    };
    match p.fluid.and_then(steam::fluid_name).filter(|_| p.amount > 0) {
        Some(name) => {
            set_s(tag, K_FLUID, name);
            set_i(tag, K_AMOUNT, p.amount);
        }
        None => {
            tag.remove(&java(K_FLUID));
            tag.remove(&java(K_AMOUNT));
        }
    }
    set_i(tag, K_LAST, i32::from(p.last));
}

pub fn removed(dim: &'static str, pos: Pos) {
    steam::remove((dim, pos));
    deactivate((dim, pos));
}

/// One round of every active pipe in `level` (from `level_tick_post`, every 5 ticks).
pub fn run(host: &mut dyn ServerHost, level: LevelRef, now: i64) {
    if now % 5 != 0 {
        return;
    }
    crate::ledger::settle(host);
    let dim = level.dimension_id();
    let mut round = std::mem::take(&mut *ROUND.lock().unwrap_or_else(|e| e.into_inner()));
    round.clear();
    if let Some(s) = ACTIVE.lock().unwrap_or_else(|e| e.into_inner()).as_ref() {
        round.extend(s.iter().filter(|k| k.0 == dim).copied());
    }
    for key in &round {
        pipe_step(host, level, *key);
    }
    *ROUND.lock().unwrap_or_else(|e| e.into_inner()) = round;
}

/// The sides the pipe at `pos` joins, from its block state.
fn connections(host: &dyn Host, level: LevelRef, pos: Pos) -> u8 {
    let Some(state) = level.block_state(host, pos) else { return 0 };
    let states = host.block_states();
    let mut m = 0;
    for (i, s) in steam::SIDES.iter().enumerate() {
        if state.property(&states, s).ok().flatten() == Some("true") {
            m |= 1 << i;
        }
    }
    m
}

fn pipe_step(host: &mut dyn ServerHost, level: LevelRef, key: Key) {
    let Some(mut p) = steam::with(|t| match t.get(&key) {
        Some(Node::Pipe(p)) => Some(*p),
        _ => None,
    }) else {
        deactivate(key);
        return;
    };
    let pos = key.1;
    p.last &= 63;
    if p.last == 63 {
        p.last = 0;
    }
    let should = p.o_last == p.last;
    let mut moved = false;
    if p.amount <= 0 {
        p.amount = 0;
        p.fluid = None;
    } else if should {
        if p.sides.contains(&Side::Unknown) {
            p.conn = connections(&*host, level, pos);
            for s in 0..6 {
                p.sides[s] = if p.conn & (1 << s) == 0 { Side::Nothing } else { steam::resolve(host, level, pos, s) };
            }
        }
        moved = distribute(host, level, pos, &mut p);
        p.last = 0;
    }
    p.o_last = p.last;
    let empty = p.amount <= 0;
    steam::with(|t| {
        if let Some(Node::Pipe(slot)) = t.get_mut(&key) {
                        *slot = p;
        }
    });
    // Waiting for new input (should == false) keeps it active; a round that moved nothing, or an empty pipe, leaves.
    if empty || (should && !moved) {
        deactivate(key);
    }
}

/// distributeFluid. True when anything left the pipe.
fn distribute(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, p: &mut Pipe) -> bool {
    let Some(fluid) = p.fluid else { return false };
    let dim = level.dimension_id();
    let offset = steam::random_int(6) as usize;
    // (side, room) of each connected neighbour that takes some, not one it received from.
    let mut tanks: [(usize, i32); 6] = [(0, 0); 6];
    let mut n = 0;
    let mut total: f64 = 0.0;
    for i in 0..6 {
        let side = (i + offset) % 6;
        if p.sides[side] == Side::Nothing || p.sides[side] == Side::Unknown || p.last & (1 << side) != 0 {
            continue;
        }
        let at = add(pos, step(steam::SIDES[side]));
        let into = steam::opposite_side(side);
        let room = match p.sides[side] {
            Side::Ours => {
                let mut wake = false;
                steam::with(|t| t.get_mut(&(dim, at)).map_or(0, |node| steam::accept((dim, at), node, into, fluid, i32::MAX, false, &mut wake)))
            }
            _ => steam::foreign_insert(host, level, at, into, fluid, i32::MAX, false),
        };
        if room > 0 {
            tanks[n] = (side, room);
            n += 1;
            total += f64::from(room);
        }
    }
    // How much of this fluid is available for distribution.
    let amount = f64::from(1.max((p.cap * 10).min(p.amount)));
    let mut moved = false;
    for &(side, room) in &tanks[..n] {
        let mut give = room;
        if total > amount {
            give = (f64::from(room) * amount / total).floor() as i32;
        }
        if give == 0 {
            give = (1.0f64).min(amount) as i32;
        }
        if give <= 0 {
            continue;
        }
        let give = give.min(p.amount);
        let got = steam::push(host, level, pos, side, p.sides[side], fluid, give);
        if got > 0 {
            moved = true;
            p.drain(fluid, got);
            // A boiler or machine was asleep behind this pipe; a pipe that took some is active now.
            if p.sides[side] == Side::Ours {
                wake_behind(host, level, pos, side);
            }
        }
        if p.amount <= 0 {
            break;
        }
    }
    moved
}

/// A boiler that slept with steam (nowhere to put it) next to a pipe that just made room.
fn wake_behind(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, _side: usize) {
    let dim = level.dimension_id();
    for s in 0..6 {
        let at = add(pos, step(steam::SIDES[s]));
        if steam::with(|t| matches!(t.get(&(dim, at)), Some(Node::Boiler(b)) if b.slept_at.is_some() && b.steam > 0)) {
            steam::wake_node(host, level, at);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn capacities_follow_the_builder() {
        assert_eq!(capacity_of("gregtech:bronze_pipe_medium"), Some(120));
        assert_eq!(capacity_of("gregtech:bronze_pipe_tiny"), Some(20));
        assert_eq!(capacity_of("gregtech:steel_pipe_huge"), Some(960));
        assert_eq!(Pipe::new(120).capacity(), 2400);
    }
}
