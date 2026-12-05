//! The steam age's shared runtime: one table of every loaded boiler, steam machine and fluid pipe by (dimension,
//! position), and fluid moving between them (GT5u's `IFluidHandler.fill` / `GTUtility.moveFluid`), pollution and the
//! machine explosion.
//!
//! Cost: the hot state (tanks, heat, progress) lives in this table, never in NBT per tick, so a working boiler or
//! machine tick is a lock, two map lookups and integer maths, with no allocation. Our own blocks move fluid into each
//! other directly through the table (no transaction); a neighbour of another mod gets a transactional insert through
//! its `FLUIDS` capability. Each node caches what each of its six sides touches (nothing, one of ours, a fluid handler
//! of another mod), resolved once after a neighbour change, so an empty side costs nothing per tick.
//!
//! Our `FLUIDS` handlers (offered to other mods) fill and drain as GT5u's IFluidHandler does (water/lava in and steam
//! out of a boiler, steam into a machine, a pipe's fluid both ways). Each change they make to the table is also written
//! to a journaled block-entity attachment (the node's ledger), so an aborted transfer is put back into the table
//! (`settle`, see "Other mods' transfers" below; MISSING-APIS-gt5u.md row 6).

use crate::util::*;
use mod_api::*;
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

/// GT5u's ForgeDirection order (down, up, north, south, west, east), as indices and bit flags (`1 << side`).
pub const SIDES: [&str; 6] = ["down", "up", "north", "south", "west", "east"];

pub fn side_index(face: &str) -> usize {
    SIDES.iter().position(|s| *s == face).unwrap_or(0)
}

pub fn opposite_side(i: usize) -> usize {
    i ^ 1
}

pub struct Keys {
    pub steam: FluidKey,
    pub water: FluidKey,
    pub lava: FluidKey,
}

pub static KEYS: OnceLock<Keys> = OnceLock::new();

pub fn register(r: &mut dyn Registrar) {
    let _ = KEYS.set(Keys { steam: r.declare_fluid("steam") /* a tank-only fluid: declared here, its look in data/gregtech/sunrise/fluid/steam.json */, water: r.fluid_key("minecraft:water"), lava: r.fluid_key("minecraft:lava") });
    if let Ok(k) = r.register_attachment_type(AttachmentDescriptor::new("gregtech:pollution", || 0i32).serialize(AttachmentCodec {
        encode: |n, _| Ok(Some([(JavaString::from("Pollution"), Tag::Int(*n))].into())),
        decode: |saved, _| match saved.get(&JavaString::from("Pollution")) {
            Some(Tag::Int(n)) => Ok(*n),
            _ => Err(AttachmentError::Decode),
        },
    })) {
        let _ = POLLUTION.set(k);
    }
    crate::ledger::register(r);
}

/// What a side of a node touches (cached until a neighbour changes).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Side {
    #[default]
    Unknown,
    Nothing,
    Ours,
    Foreign,
}

pub type Key = (&'static str, Pos);

pub enum Node {
    Boiler(crate::boiler::Boiler),
    Machine(crate::steam_machine::Machine),
    Pipe(crate::pipe::Pipe),
}

static TABLE: Mutex<Option<HashMap<Key, Node>>> = Mutex::new(None);

pub fn with<R>(f: impl FnOnce(&mut HashMap<Key, Node>) -> R) -> R {
    let mut t = TABLE.lock().unwrap_or_else(|e| e.into_inner());
    f(t.get_or_insert_with(HashMap::new))
}

/// `with`, or `None` while the table is held (a handler called back from inside one of our own transfers): never
/// waits, so no transfer can deadlock on it.
pub fn try_with<R>(f: impl FnOnce(&mut HashMap<Key, Node>) -> R) -> Option<R> {
    let mut t = TABLE.try_lock().ok()?;
    Some(f(t.get_or_insert_with(HashMap::new)))
}

pub fn remove(key: Key) {
    with(|t| t.remove(&key));
}

pub fn clear() {
    *TABLE.lock().unwrap_or_else(|e| e.into_inner()) = None;
    crate::pipe::clear();
    crate::ledger::clear();
}

/// A neighbour changed: every side of the node there is resolved again before its next transfer.
pub fn forget_sides(key: Key) {
    with(|t| {
        if let Some(n) = t.get_mut(&key) {
            match n {
                Node::Boiler(b) => b.sides = [Side::Unknown; 6],
                Node::Machine(m) => m.sides = [Side::Unknown; 6],
                Node::Pipe(p) => p.sides = [Side::Unknown; 6],
            }
        }
    });
}

/// Resolve a side: one of ours (in the table), another mod's fluid handler, or nothing.
pub fn resolve(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, side: usize) -> Side {
    let dim = level.dimension_id();
    let at = add(pos, step(SIDES[side]));
    if with(|t| t.contains_key(&(dim, at))) {
        return Side::Ours;
    }
    let into = Some(direction(SIDES[opposite_side(side)]));
    if level.capability(host, &FLUIDS, at, into).is_some() { Side::Foreign } else { Side::Nothing }
}

/// What a node takes of `amount` of `fluid` coming in through its side `into` (GT5u's `fill`), filling it when
/// `apply`. A pipe that takes some joins the pipes to distribute; a boiler that takes water is to be woken (`*wake`).
pub fn accept(key: Key, node: &mut Node, into: usize, fluid: FluidKey, amount: i32, apply: bool, wake: &mut bool) -> i32 {
    match node {
        Node::Boiler(b) => {
            let n = b.fill(fluid, amount, apply);
            if apply && n > 0 {
                *wake = true;
            }
            n
        }
        Node::Machine(m) => m.fill(into, fluid, amount, apply),
        Node::Pipe(p) => {
            let n = p.fill(into, fluid, amount, apply);
            if apply && n > 0 {
                crate::pipe::activate(key);
            }
            n
        }
    }
}

/// Move up to `amount` of `fluid` out of `pos` through its side `side` into whatever is there (GTUtility.moveFluid:
/// as much as the target takes). The caller holds no table lock and takes the returned amount out of its own tank.
pub fn push(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, side: usize, cached: Side, fluid: FluidKey, amount: i32) -> i32 {
    if amount <= 0 {
        return 0;
    }
    let dim = level.dimension_id();
    let at = add(pos, step(SIDES[side]));
    let into = opposite_side(side);
    match cached {
        Side::Ours => {
            crate::ledger::settle(host);
            let mut wake = false;
            let n = with(|t| t.get_mut(&(dim, at)).map_or(0, |node| accept((dim, at), node, into, fluid, amount, true, &mut wake)));
            if wake {
                wake_node(host, level, at);
            }
            n
        }
        Side::Foreign => foreign_insert(host, level, at, into, fluid, amount, true),
        _ => 0,
    }
}

/// How much of `amount` the block at `at` takes through its side `into` (`apply` false: a probe, rolled back).
pub fn foreign_insert(host: &mut dyn ServerHost, level: LevelRef, at: Pos, into: usize, fluid: FluidKey, amount: i32, apply: bool) -> i32 {
    let Some(cap) = level.capability(host, &FLUIDS, at, Some(direction(SIDES[into]))) else { return 0 };
    let res = FluidResource::of(&FluidStack::new(fluid, 1));
    let want = amount.max(0) as u32;
    if apply {
        host.transaction(|h, tx| cap.insert(h, tx, &res, want)).map_or(0, |n| n.min(want) as i32)
    } else {
        match host.transaction(|h, tx| -> Result<(), u32> { Err(cap.insert(h, tx, &res, want).unwrap_or(0)) }) {
            Err(TransactionError::Aborted(n)) => n.min(want) as i32,
            _ => 0,
        }
    }
}

/// Wake the boiler, machine or pipe at `pos` (whatever its block, the awake property is its last).
pub fn wake_node(host: &mut dyn ServerHost, level: LevelRef, pos: Pos) {
    let Some(state) = level.block_state(&*host, pos) else { return };
    if let Some(table) = table_of(state.block()) {
        crate::machine::wake(host, table, level, pos);
    }
}

/// The state tables of our ticking steam-age blocks, by block (filled at registration).
pub static TABLES: OnceLock<Vec<(BlockKey, &'static crate::states::StateTable)>> = OnceLock::new();

pub fn table_of(block: BlockKey) -> Option<&'static crate::states::StateTable> {
    TABLES.get()?.iter().find(|(k, _)| *k == block).map(|(_, t)| *t)
}

// ---- Pollution (GT5u's Pollution.addPollution): a counter per chunk, saved with the chunk. Nothing reads it yet (F11).

static POLLUTION: OnceLock<AttachmentKey<i32>> = OnceLock::new();

pub fn pollute(host: &mut dyn ServerHost, pos: Pos, amount: i32) {
    if amount == 0 {
        return;
    }
    let Some(key) = POLLUTION.get() else { return };
    let holder = Holder::Chunk([pos[0] >> 4, pos[2] >> 4]);
    let h: &mut dyn Host = host;
    let now = key.get(h, holder, |v| *v).unwrap_or(0);
    let _ = key.set(h, holder, now.saturating_add(amount));
}

/// GT5u's `mPollutionOnExplosion`.
pub const POLLUTION_ON_EXPLOSION: i32 = 100_000;

/// BaseMetaTileEntity.doExplosion -> MetaTileEntity.doExplosion: pollution, the block gone, then an explosion of
/// `GTValues.getExplosionPowerForVoltage(amount)` that breaks blocks.
pub fn explode(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, amount: i64) {
    pollute(host, pos, POLLUTION_ON_EXPLOSION);
    if let Some(air) = host.block_state_id("minecraft:air") {
        let _ = level.set_block(host, pos, air, BlockUpdateFlags::from_bits_retain(3));
    }
    let center = [f64::from(pos[0]) + 0.5, f64::from(pos[1]) + 0.5, f64::from(pos[2]) + 0.5];
    let _ = level.explode(host, None, center, explosion_power(amount), false, ExplosionInteraction::Block, ExplosionSettings::default());
}

/// GTValues.getExplosionPowerForVoltage.
pub fn explosion_power(v: i64) -> f32 {
    const V: [i64; 16] = [8, 32, 128, 512, 2048, 8192, 32_768, 131_072, 524_288, 2_097_152, 8_388_608, 33_554_432, 134_217_728, 536_870_912, (i32::MAX - 7) as i64, 8_589_934_592];
    let lookup = [V[0], V[1], V[2], V[3], V[4], V[4] * 2, V[5], V[6], V[7], V[8], V[8] * 2, V[9], V[10], V[11], V[12], V[12] * 2, V[13], V[14], V[15]];
    for (i, l) in lookup.iter().enumerate() {
        if v < *l {
            return 1.0 + i as f32;
        }
    }
    20.0
}

/// A small server random (GT5u's XSTR_INSTANCE): ash rolls, the pipes' side offset, steam venting particles.
pub fn random_int(bound: u32) -> u32 {
    if bound <= 1 {
        return 0;
    }
    ((crate::client_random() * f64::from(bound)) as u32).min(bound - 1)
}

/// The fluid's id for saving (the keys we know without a host; others were interned when they came in).
pub fn fluid_name(k: FluidKey) -> Option<&'static str> {
    let keys = KEYS.get()?;
    if k == keys.steam {
        return Some("gregtech:steam");
    }
    if k == keys.water {
        return Some("minecraft:water");
    }
    if k == keys.lava {
        return Some("minecraft:lava");
    }
    NAMES.lock().unwrap_or_else(|e| e.into_inner()).as_ref()?.get(&k).copied()
}

static NAMES: Mutex<Option<HashMap<FluidKey, &'static str>>> = Mutex::new(None);

/// Remember a fluid's id (once per fluid, leaked: a handful of fluids ever pass a pipe).
pub fn intern(host: &dyn Host, k: FluidKey) {
    if fluid_name(k).is_some() {
        return;
    }
    if let Some(id) = k.id(host) {
        let id: &'static str = Box::leak(id.to_owned().into_boxed_str());
        NAMES.lock().unwrap_or_else(|e| e.into_inner()).get_or_insert_with(HashMap::new).insert(k, id);
    }
}

/// Our fluid handler for other mods (the node at `pos`, through `side`): GT5u's IFluidHandler on a boiler (water in, and
/// lava for the lava boiler; steam out), a steam machine (steam in, not through its face; nothing out) and a fluid pipe
/// (its one fluid in and out), every change journaled as above.
pub struct NodeFluids {
    pub level: LevelRef,
    pub pos: Pos,
    pub side: Option<Direction>,
}

impl NodeFluids {
    fn into(&self) -> usize {
        match self.side {
            Some(Direction::Down) => 0,
            Some(Direction::Up) => 1,
            Some(Direction::North) => 2,
            Some(Direction::South) => 3,
            Some(Direction::West) => 4,
            Some(Direction::East) => 5,
            None => 6,
        }
    }

    fn key(&self) -> Key {
        (self.level.dimension_id(), self.pos)
    }

    /// The drainable tank (getDrainableStack): the boiler's steam, the pipe's fluid; none for a machine.
    fn drainable(&self) -> Option<(FluidKey, i32)> {
        try_with(|t| match t.get(&self.key()) {
            Some(Node::Boiler(b)) => KEYS.get().map(|k| (k.steam, b.steam)),
            Some(Node::Pipe(p)) => p.fluid.map(|f| (f, p.amount)),
            _ => None,
        })
        .flatten()
        .filter(|(_, n)| *n > 0)
    }
}

impl ResourceHandler<FluidResource> for NodeFluids {
    fn size(&self, _host: &mut dyn ServerHost) -> usize {
        1
    }

    fn resource(&self, host: &mut dyn ServerHost, index: usize) -> Option<FluidResource> {
        crate::ledger::settle_node(host, self.key());
        if index != 0 {
            return None;
        }
        self.drainable().map(|(f, _)| FluidResource::of(&FluidStack::new(f, 1)))
    }

    fn amount(&self, host: &mut dyn ServerHost, index: usize) -> u32 {
        crate::ledger::settle_node(host, self.key());
        if index != 0 {
            return 0;
        }
        self.drainable().map_or(0, |(_, n)| n.max(0) as u32)
    }

    fn capacity(&self, _host: &mut dyn ServerHost, index: usize, _resource: Option<&FluidResource>) -> u32 {
        if index != 0 {
            return 0;
        }
        try_with(|t| match t.get(&self.key()) {
            Some(Node::Boiler(b)) => b.capacity() as u32,
            Some(Node::Machine(_)) => crate::steam_machine::STEAM_CAPACITY as u32 * 2,
            Some(Node::Pipe(p)) => p.capacity() as u32,
            None => 0,
        })
        .unwrap_or(0)
    }

    /// fill: as much as the tank takes (MTEBasicTank.fill), journaled.
    fn insert_at(&self, host: &mut dyn ServerHost, tx: &TransactionContext, index: usize, resource: &FluidResource, amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        if !host.transaction_matches(Some(tx)) {
            return Err(TransactionError::InvalidContext);
        }
        if index != 0 || amount == 0 {
            return Ok(0);
        }
        let Some(fluid) = resource.fluid().key() else { return Ok(0) };
        intern(&*host, fluid);
        let key = self.key();
        crate::ledger::settle_node(host, key);
        let into = self.into();
        let amount = amount.min(i32::MAX as u32) as i32;
        let mut wake = false;
        // (taken in mB, the table's change, its role)
        let done = try_with(|t| {
            let node = t.get_mut(&key)?;
            let before = match node {
                Node::Boiler(b) => (b.water, b.lava),
                Node::Machine(m) => (m.steam, 0),
                Node::Pipe(p) => (p.amount, 0),
            };
            let n = accept(key, node, into, fluid, amount, true, &mut wake);
            Some(match node {
                Node::Boiler(b) if b.lava != before.1 => (n, i64::from(b.lava - before.1), crate::ledger::LAVA),
                Node::Boiler(b) => (n, i64::from(b.water.max(0) - before.0.max(0)), crate::ledger::FILL),
                Node::Machine(m) => (n, i64::from(m.steam - before.0), crate::ledger::FILL),
                Node::Pipe(p) => (n, i64::from(p.amount - before.0), crate::ledger::FILL),
            })
        })
        .flatten();
        let Some((n, delta, role)) = done else { return Ok(0) };
        if delta != 0 {
            crate::ledger::record(host, key, role, delta, Some(fluid));
        }
        if wake {
            wake_node(host, self.level, self.pos);
        }
        Ok((n.max(0) as u32).min(amount as u32))
    }

    /// drain: the boiler's steam (MTEBoiler.getDrainableStack) or the pipe's fluid (MTEFluidPipe.drainFromIndex),
    /// journaled.
    fn extract_at(&self, host: &mut dyn ServerHost, tx: &TransactionContext, index: usize, resource: &FluidResource, amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        if !host.transaction_matches(Some(tx)) {
            return Err(TransactionError::InvalidContext);
        }
        if index != 0 || amount == 0 {
            return Ok(0);
        }
        let Some(fluid) = resource.fluid().key() else { return Ok(0) };
        let key = self.key();
        crate::ledger::settle_node(host, key);
        let want = amount.min(i32::MAX as u32) as i32;
        let done = try_with(|t| match t.get_mut(&key)? {
            Node::Boiler(b) if KEYS.get().is_some_and(|k| k.steam == fluid) => {
                let n = want.min(b.steam).max(0);
                b.steam -= n;
                Some((n, crate::ledger::STEAM))
            }
            Node::Pipe(p) => Some((p.drain(fluid, want), crate::ledger::FILL)),
            _ => None,
        })
        .flatten();
        let Some((n, role)) = done else { return Ok(0) };
        if n > 0 {
            crate::ledger::record(host, key, role, -i64::from(n), Some(fluid));
            if role == crate::ledger::FILL {
                // A drained pipe moves again (it may have been resting).
                crate::pipe::activate(key);
            }
        }
        Ok(n.max(0) as u32)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn explosion_power_follows_gt() {
        assert_eq!(explosion_power(2048), 6.0);
        assert_eq!(explosion_power(7), 1.0);
        assert_eq!(explosion_power(8), 2.0);
    }

    #[test]
    fn sides_are_forge_order() {
        assert_eq!(opposite_side(side_index("north")), side_index("south"));
        assert_eq!(opposite_side(side_index("down")), side_index("up"));
        assert_eq!(opposite_side(side_index("west")), side_index("east"));
    }
}

/// The placement state of a steam-age block: facing the placer, everything else at its first value.
pub fn placement(level: &dyn LevelHost, table: &crate::states::StateTable, yaw: f32) -> Option<BlockState> {
    let lookup = |n: &str| level.block_state_id(n);
    let mut v = vec![0u8; table.props.len()];
    v[crate::machine::FACING] = table.index(crate::machine::FACING, facing_from_yaw(yaw));
    table.state(&lookup, &v)
}
