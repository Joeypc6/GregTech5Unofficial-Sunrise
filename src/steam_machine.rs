//! The steam machines (MTEBasicMachineBronze / MTEBasicMachineSteel and MTESteam*: macerator, extractor, compressor,
//! forge hammer, alloy smelter, furnace; GUI MTEBasicMachineBronzeGui).
//!
//! 1:1 with MTEBasicMachine.onPostTick for a steam machine, on the tile's own tick counter: while a recipe runs, each
//! tick takes `mEUt` steam units (2 L each) or stutters: the first tick it can't, the progress becomes -100 (the item's
//! progress is lost and it waits 100 ticks, inactive, using no steam: GT5u's `canHaveInsufficientEnergy`); at the end
//! the output goes to the output slot (lost if it doesn't fit, as `addStackToSlot`) and the machine must vent
//! (`endProcess`). It vents through its pipe face (GT5u's front facing, opposite the machine's face) when that cell
//! has no collision box: a fizz, clouds, and `6 x tier` heat damage to what stands there; a block there stalls it
//! ("Vent blocked"). A new recipe is looked for when one just finished, the slots changed, or every 600 ticks, with at
//! least 500 units (1,000 L) stored. Bronze: the recipe's EU/t and twice its time; steel (high pressure): twice the
//! EU/t, its time (SteamOverclockDescriber). Recipes above 32 EU/t (`voltage(LV)`) are not found.
//!
//! Cost (rule 3): ticks every tick while a recipe runs (or its stall penalty counts down), allocation-free; idle it
//! sleeps. Idle with inputs it can't start, it queues one block tick at its next 600-tick check (GT5u retries then);
//! a slot change or a neighbour change wakes it at once.

use crate::machine::{self, ACTIVE, FACING, MACHINE_PROPS};
use crate::recipes;
use crate::states::StateTable;
use crate::steam::{self, Node, Side};
use crate::util::*;
use mod_api::*;
use std::sync::OnceLock;

/// MTEBasicMachineBronze.maxSteamStore, steam units (2 L each).
pub const STEAM_CAPACITY: i32 = 16_000;
/// getMinimumStoredEU / 2: what a recipe check needs stored.
const MIN_TO_CHECK: i32 = 500;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Work {
    Macerator,
    Extractor,
    Compressor,
    Hammer,
    Alloy,
    Furnace,
}

pub struct Spec {
    pub id: &'static str,
    pub work: Work,
    pub steel: bool,
    pub inputs: usize,
}

const fn spec(id: &'static str, work: Work, steel: bool, inputs: usize) -> Spec {
    Spec { id, work, steel, inputs }
}

pub const SPECS: [Spec; 12] = [
    spec("gregtech:steam_macerator", Work::Macerator, false, 1),
    spec("gregtech:steam_extractor", Work::Extractor, false, 1),
    spec("gregtech:steam_compressor", Work::Compressor, false, 1),
    spec("gregtech:steam_forge_hammer", Work::Hammer, false, 1),
    spec("gregtech:steam_alloy_smelter", Work::Alloy, false, 2),
    spec("gregtech:steam_furnace", Work::Furnace, false, 1),
    spec("gregtech:hp_steam_macerator", Work::Macerator, true, 1),
    spec("gregtech:hp_steam_extractor", Work::Extractor, true, 1),
    spec("gregtech:hp_steam_compressor", Work::Compressor, true, 1),
    spec("gregtech:hp_steam_forge_hammer", Work::Hammer, true, 1),
    spec("gregtech:hp_steam_alloy_smelter", Work::Alloy, true, 2),
    spec("gregtech:hp_steam_furnace", Work::Furnace, true, 1),
];

pub static STATES: [StateTable; 12] = [
    StateTable::new(SPECS[0].id, MACHINE_PROPS),
    StateTable::new(SPECS[1].id, MACHINE_PROPS),
    StateTable::new(SPECS[2].id, MACHINE_PROPS),
    StateTable::new(SPECS[3].id, MACHINE_PROPS),
    StateTable::new(SPECS[4].id, MACHINE_PROPS),
    StateTable::new(SPECS[5].id, MACHINE_PROPS),
    StateTable::new(SPECS[6].id, MACHINE_PROPS),
    StateTable::new(SPECS[7].id, MACHINE_PROPS),
    StateTable::new(SPECS[8].id, MACHINE_PROPS),
    StateTable::new(SPECS[9].id, MACHINE_PROPS),
    StateTable::new(SPECS[10].id, MACHINE_PROPS),
    StateTable::new(SPECS[11].id, MACHINE_PROPS),
];

impl Spec {
    /// Slots: inputs, the output, the hidden running output (mOutputItems[0]).
    pub fn slots(&self) -> usize {
        self.inputs + 2
    }
    pub fn output(&self) -> usize {
        self.inputs
    }
    pub fn pending(&self) -> usize {
        self.inputs + 1
    }
    fn map(&self) -> Option<&'static str> {
        Some(match self.work {
            Work::Macerator => recipes::MACERATOR,
            Work::Extractor => recipes::EXTRACTOR,
            Work::Compressor => recipes::COMPRESSOR,
            Work::Hammer => recipes::HAMMER,
            Work::Alloy => recipes::ALLOY_SMELTER,
            Work::Furnace => return None,
        })
    }
    /// getSteamDamage: 6 x mTier (bronze 1, steel 2).
    fn steam_damage(&self) -> f32 {
        if self.steel { 12.0 } else { 6.0 }
    }
}

pub const DATA_SLOTS: usize = 4;

#[derive(Clone, Copy, Debug)]
pub struct Machine {
    pub spec: usize,
    /// The machine's face (mMainFacing), a GT side index.
    pub main: usize,
    pub steam: i32,
    pub progress: i32,
    pub max: i32,
    pub eut: i32,
    pub stuttering: bool,
    pub venting: bool,
    pub modified: bool,
    pub loaded_at: i64,
    pub sides: [Side; 6],
}

impl Machine {
    /// MetaTileEntity.fill for a steam-powered machine: steam only, more than 1 L, not through its face; half the
    /// litres as units, as far as there is room. The litres it took.
    pub fn fill(&mut self, into: usize, fluid: FluidKey, amount: i32, apply: bool) -> i32 {
        let Some(k) = steam::KEYS.get() else { return 0 };
        if fluid != k.steam || amount <= 1 || into == self.main {
            return 0;
        }
        let t = (amount / 2).min(STEAM_CAPACITY - self.steam).max(0);
        if apply {
            self.steam += t;
        }
        t * 2
    }

    fn vent_side(&self) -> usize {
        steam::opposite_side(self.main)
    }
}

/// The GT side index of a direction (ForgeDirection order).
pub fn side_of(d: Direction) -> usize {
    match d {
        Direction::Down => 0,
        Direction::Up => 1,
        Direction::North => 2,
        Direction::South => 3,
        Direction::West => 4,
        Direction::East => 5,
    }
}

/// MTEBasicMachine.allowPutStack / allowPullStack: nothing goes in or out through the machine's face (`side !=
/// mMainFacing`), every other side reaches the input slots (in) and the output slot (out); the output (vent) side
/// takes input too (mAllowInputFromOutputSide defaults to true). True when `side` of machine `index` in `state` is its
/// face.
pub fn is_face(level: &dyn LevelHost, index: usize, state: BlockState, side: Direction) -> bool {
    let lookup = |n: &str| level.block_state_id(n);
    STATES[index].value(&lookup, state, FACING).is_some_and(|f| steam::side_index(f) == side_of(side))
}

/// The face's item handler: no slots (allowPutStack / allowPullStack refuse `side == mMainFacing`).
pub struct NoItems;

impl ResourceHandler<ItemResource> for NoItems {
    fn size(&self, _host: &mut dyn ServerHost) -> usize {
        0
    }

    fn resource(&self, _host: &mut dyn ServerHost, _index: usize) -> Option<ItemResource> {
        None
    }

    fn amount(&self, _host: &mut dyn ServerHost, _index: usize) -> u32 {
        0
    }

    fn capacity(&self, _host: &mut dyn ServerHost, _index: usize, _resource: Option<&ItemResource>) -> u32 {
        0
    }

    fn is_valid(&self, _host: &mut dyn ServerHost, _index: usize, _resource: &ItemResource) -> bool {
        false
    }

    fn insert_at(&self, _host: &mut dyn ServerHost, _tx: &TransactionContext, _index: usize, _resource: &ItemResource, _amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        Ok(0)
    }

    fn extract_at(&self, _host: &mut dyn ServerHost, _tx: &TransactionContext, _index: usize, _resource: &ItemResource, _amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        Ok(0)
    }
}

const K: [&str; 6] = ["gtSteam", "mProgresstime", "mMaxProgresstime", "mEUt", "mStuttering", "mNeedsSteamVenting"];

pub fn on_load(sub: &mut BlockEntityScope<'_>, index: usize) {
    let Some((level, pos, state, nbt)) = sub.with_view(|v| (v.level(), v.position(), v.state(), v.nbt().clone())) else { return };
    let host = sub.host();
    let now = machine::now(&*host, level);
    let main = {
        let lookup = |n: &str| host.block_state_id(n);
        steam::side_index(STATES[index].value(&lookup, state, FACING).unwrap_or("north"))
    };
    let m = Machine {
        spec: index,
        main,
        steam: get_i(&nbt, K[0]),
        progress: get_i(&nbt, K[1]),
        max: get_i(&nbt, K[2]),
        eut: get_i(&nbt, K[3]),
        stuttering: get_i(&nbt, K[4]) != 0,
        venting: get_i(&nbt, K[5]) != 0,
        modified: true,
        loaded_at: now,
        sides: [Side::Unknown; 6],
    };
    steam::with(|t| t.insert((level.dimension_id(), pos), Node::Machine(m)));
    machine::wake(host, &STATES[index], level, pos);
}

pub fn save(dim: &'static str, pos: Pos, tag: &mut Compound) {
    let Some(m) = steam::with(|t| match t.get(&(dim, pos)) {
        Some(Node::Machine(m)) => Some(*m),
        _ => None,
    }) else {
        return;
    };
    for (k, v) in K.iter().zip([m.steam, m.progress, m.max, m.eut, i32::from(m.stuttering), i32::from(m.venting)]) {
        set_i(tag, k, v);
    }
}

/// A slot or neighbour change: look for work (hasInventoryBeenModified) and wake.
pub fn touched(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, index: usize) {
    steam::with(|t| {
        if let Some(Node::Machine(m)) = t.get_mut(&(level.dimension_id(), pos)) {
            m.modified = true;
        }
    });
    machine::wake(host, &STATES[index], level, pos);
}

pub fn server_tick(sub: &mut BlockEntityScope<'_>, index: usize) {
    let spec = &SPECS[index];
    let table = &STATES[index];
    let Some((level, pos, state, handle)) = sub.with_view(|v| (v.level(), v.position(), v.state(), v.handle())) else { return };
    let key = (level.dimension_id(), pos);
    let now = machine::now(&*sub.host(), level);
    crate::ledger::settle(sub.host());
    let Some(mut m) = steam::with(|t| match t.get(&key) {
        Some(Node::Machine(m)) => Some(*m),
        _ => None,
    }) else {
        machine::sleep(sub.host(), table, level, pos, state);
        return;
    };
    let was_active = {
        let host = sub.host();
        let lookup = |n: &str| host.block_state_id(n);
        table.values(&lookup, state).is_some_and(|v| v[ACTIVE] == 1)
    };
    let mut active = was_active;
    let a_tick = now - m.loaded_at + 1;
    let mut succeeded = false;
    let mut slots_changed = false;
    if m.max > 0 {
        if m.progress < 0 || (m.steam - m.eut >= 0 && {
            m.steam -= m.eut;
            true
        }) {
            active = m.progress >= 0;
            m.progress += 1;
            if m.progress >= m.max {
                // The output into the output slot (lost when it doesn't fit), then endProcess: vent.
                sub.with_view(|mut v| {
                    if let Some(out) = v.item_slot(spec.pending() as u32).and_then(|s| s.to_owned()) {
                        let mut slot = v.item_slot(spec.output() as u32).and_then(|s| s.to_owned());
                        let ok = match slot.as_mut() {
                            None => {
                                slot = Some(out.clone());
                                true
                            }
                            Some(s) if same_kind(s, &out) && s.count() + out.count() <= 64 => {
                                let _ = s.set_count(s.count() + out.count());
                                true
                            }
                            _ => false,
                        };
                        if ok {
                            let _ = v.set_item_slot(spec.output() as u32, slot);
                        }
                        let _ = v.set_item_slot(spec.pending() as u32, None);
                    }
                });
                slots_changed = true;
                m.eut = 0;
                m.progress = 0;
                m.max = 0;
                m.stuttering = false;
                succeeded = true;
                m.venting = true;
            }
            if m.progress > 5 {
                m.stuttering = false;
            }
        } else if !m.stuttering {
            m.progress = -100;
            m.stuttering = true;
        }
    } else {
        active = false;
    }

    // allowToCheckRecipe: vent first.
    let host = sub.host();
    let mut allowed = !m.venting;
    if m.venting && !vent_blocked(&*host, level, pos, m.vent_side()) {
        vent(host, level, pos, spec, m.vent_side());
        m.venting = false;
        allowed = true;
    }
    let mut started = false;
    let mut has_input = false;
    if allowed {
        if m.max <= 0 && (succeeded || m.modified || a_tick % 600 == 0) && m.steam >= MIN_TO_CHECK {
            if let Some((eut, max, changed)) = check_recipe(sub, spec, level) {
                m.eut = eut;
                m.max = max.max(1);
                m.progress = 0;
                started = true;
                slots_changed |= changed;
            }
        }
        if m.max <= 0 {
            has_input = sub.with_view(|v| (0..spec.inputs).any(|i| v.item_slot(i as u32).is_some())).unwrap_or(false);
        }
    } else if !m.stuttering {
        m.stuttering = true;
        active = false;
    }
    m.modified = false;

    let working = m.max > 0;
    let d = [
        if m.max > 0 { machine::permille(m.progress.max(0), m.max) } else { 0 },
        (m.steam * 2).clamp(0, i32::from(i16::MAX)),
        i32::from(m.stuttering && m.max > 0) | (i32::from(m.venting) << 1),
        i32::from(working),
    ];
    steam::with(|t| {
        if let Some(Node::Machine(slot)) = t.get_mut(&key) {
            let modified = slot.modified;
                        *slot = m;
            // A slot change during this tick (a hopper) is kept for the next.
            slot.modified |= modified;
        }
    });
    sub.with_view(|mut v| {
        v.set_data_slots(&d);
    });
    let host = sub.host();
    if slots_changed || started || !working {
        machine::ticking(|| {
            let _ = handle.set_changed(host);
        });
    }
    if started {
        wake_sources(host, level, pos);
    }
    if !working && has_input && !m.venting {
        // GT5u retries every 600 ticks of the tile's own counter.
        let into = 600 - a_tick.rem_euclid(600);
        machine::schedule(host, level, pos, state, if into == 0 { 600 } else { into });
    }
    let lookup = |n: &str| host.block_state_id(n);
    if let Some(v) = table.values(&lookup, state) {
        let want = [v[FACING], u8::from(active), u8::from(working)];
        if want != [v[0], v[1], v[2]]
            && let Some(next) = table.state(&lookup, &want)
        {
            let _ = level.set_block(host, pos, next, if want[1] != v[1] { machine::SHOWN } else { machine::QUIET });
        }
    }
}

/// A machine starting work wakes the boilers and pipes around it that hold steam (they slept with nowhere to put it).
pub fn wake_sources(host: &mut dyn ServerHost, level: LevelRef, pos: Pos) {
    let dim = level.dimension_id();
    for side in 0..6 {
        let at = add(pos, step(steam::SIDES[side]));
        let what = steam::with(|t| match t.get(&(dim, at)) {
            Some(Node::Boiler(b)) => (b.slept_at.is_some() && b.steam > 0, false),
            Some(Node::Pipe(p)) => (false, p.amount > 0),
            _ => (false, false),
        });
        if what.0 {
            steam::wake_node(host, level, at);
        }
        if what.1 {
            crate::pipe::activate((dim, at));
        }
    }
}

/// GTUtility.hasBlockHitBox on the vent cell.
fn vent_blocked(host: &dyn Host, level: LevelRef, pos: Pos, side: usize) -> bool {
    let c = add(pos, step(steam::SIDES[side]));
    let e = 0.001;
    let aabb = [f64::from(c[0]) + e, f64::from(c[1]) + e, f64::from(c[2]) + e, f64::from(c[0]) + 1.0 - e, f64::from(c[1]) + 1.0 - e, f64::from(c[2]) + 1.0 - e];
    level.has_collisions(host, aabb).unwrap_or(true)
}

/// The vent (sound event 9): a fizz, eight clouds moving out of the vent, heat damage to the living in front of it.
fn vent(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, spec: &Spec, side: usize) {
    let c = [f64::from(pos[0]) + 0.5, f64::from(pos[1]) + 0.5, f64::from(pos[2]) + 0.5];
    let _ = level.play_sound(host, "minecraft:block.fire.extinguish", c, SoundSource::Blocks, 1.0, 1.0, None);
    let d = step(steam::SIDES[side]);
    if let Some(keys) = crate::keys() {
        for _ in 0..8 {
            let p = [c[0] - 0.5 + crate::client_random(), c[1] - 0.5 + crate::client_random(), c[2] - 0.5 + crate::client_random()];
            let motion = [f64::from(d[0]) / 5.0, f64::from(d[1]) / 5.0, f64::from(d[2]) / 5.0];
            let _ = level.send_particles(host, &ParticleOptions::simple(keys.cloud), None, p, motion, 1.0, 0);
        }
    }
    let cell = add(pos, d);
    let min = [f64::from(cell[0]), f64::from(cell[1]), f64::from(cell[2])];
    let max = [min[0] + 1.0, min[1] + 1.0, min[2] + 1.0];
    let mut hit = Vec::new();
    let _ = level.visit_entities_in(&*host, min, max, &mut |e| {
        hit.push(e);
        core::ops::ControlFlow::Continue(())
    });
    for e in hit {
        if host.living(e).is_some() {
            let _ = e.hurt(host, "gregtech:heat", spec.steam_damage(), None, None);
        }
    }
}

static SMELTING: OnceLock<Option<Identifier>> = OnceLock::new();

/// checkRecipe: (mEUt, mMaxProgresstime, slots changed) of the recipe it started, which consumed its inputs and put
/// its first output (rolled) in the hidden slot.
fn check_recipe(sub: &mut BlockEntityScope<'_>, spec: &Spec, level: LevelRef) -> Option<(i32, i32, bool)> {
    let n = spec.slots();
    let mut slots: Vec<Option<ItemStack>> = sub.with_view(|v| (0..n).map(|i| v.item_slot(i as u32).and_then(|s| s.to_owned())).collect())?;
    let host = sub.host();
    let (eut, max) = match spec.map() {
        None => {
            // MTESteamFurnace: GTModHandler.getSmeltingOutput(input, true, output); 4 EU/t 256 ticks, steel 8 / 128.
            let input = slots[0].clone()?;
            let id = SMELTING.get_or_init(|| Identifier::parse("minecraft:smelting").ok()).as_ref()?;
            let mut one = input.clone();
            let _ = one.set_count(1);
            let out = level.recipe_for(&*host, id, &RecipeInput::Single(one)).ok().flatten()?.output;
            if !machine::room_for(&*host, slots[spec.output()].as_ref(), Some(&out)) {
                return None;
            }
            slots[0] = if input.count() <= 1 {
                None
            } else {
                let mut s = input;
                let _ = s.set_count(s.count() - 1);
                Some(s)
            };
            slots[spec.pending()] = Some(out);
            if spec.steel { (8, 128) } else { (4, 256) }
        }
        Some(name) => {
            let map = recipes::map(&*host, name)?;
            let mut inputs: Vec<Option<ItemStack>> = slots[..spec.inputs].to_vec();
            // findRecipeQuery().voltage(TierEU.LV): nothing above 32 EU/t.
            let r = map.find_max_eut(&inputs, 32)?;
            let recipe = &map.recipes[r];
            let first = recipe.outputs.first().cloned().flatten();
            if !machine::room_for(&*host, slots[spec.output()].as_ref(), first.as_ref()) {
                return None;
            }
            map.consume(r, &mut inputs);
            slots[..spec.inputs].clone_from_slice(&inputs);
            // rollOutput(0).
            let chance = recipe.chances.first().copied().unwrap_or(10_000);
            slots[spec.pending()] = first.filter(|_| chance >= 10_000 || steam::random_int(10_000) < chance);
            // SteamOverclockDescriber: bronze (EU/t x1, time x2), steel (EU/t x2, time x1).
            if spec.steel { (recipe.eut * 2, recipe.duration) } else { (recipe.eut, recipe.duration * 2) }
        }
    };
    sub.with_view(|mut v| {
        for (i, s) in slots.iter().enumerate() {
            let _ = v.set_item_slot(i as u32, s.clone());
        }
    });
    Some((eut, max, true))
}

/// The macerator's smoke from its top while active (onPreTick, client) and the forge hammer's sparks at its face
/// (onRandomDisplayTick, 1 in 3); here both from the random display tick.
pub fn animate(host: &mut dyn ClientHost, index: usize, pos: Pos, state: BlockState, random: &mut dyn RandomSource) {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = STATES[index].values(&lookup, state) else { return };
    if v[ACTIVE] != 1 {
        return;
    }
    let Some(keys) = crate::keys() else { return };
    let (x, y, z) = (f64::from(pos[0]), f64::from(pos[1]), f64::from(pos[2]));
    match SPECS[index].work {
        Work::Macerator => {
            let p = [x + 0.8 - random.next_double() * 0.6, y + 0.9 + random.next_double() * 0.2, z + 0.8 - random.next_double() * 0.6];
            let _ = host.add_particle(&ParticleOptions::simple(keys.smoke), p, [0.0; 3]);
        }
        Work::Hammer => {
            if random.next_double() >= 1.0 / 3.0 {
                return;
            }
            let facing = STATES[index].props[FACING].1[v[FACING] as usize];
            let offset = 0.02;
            let h = 0.5 + random.next_double() * 8.0 / 16.0 - 4.0 / 16.0;
            let py = y + random.next_double() * 10.0 / 16.0 + 5.0 / 16.0;
            let (p, m) = match facing {
                "west" => ([x - offset, py, z + h], [-0.05, 0.0, 0.0]),
                "east" => ([x + 1.0 + offset, py, z + h], [0.05, 0.0, 0.0]),
                "north" => ([x + h, py, z - offset], [0.0, 0.0, -0.05]),
                _ => ([x + h, py, z + 1.0 + offset], [0.0, 0.0, 0.05]),
            };
            let _ = host.add_particle(&ParticleOptions::simple(keys.lava), p, m);
        }
        _ => {}
    }
}

// ---- The screen (MTEBasicMachineBronzeGui).

const OUTPUT_AT: [f32; 2] = [106.0, 24.0];
const ARROW_AT: [f32; 2] = [78.0, 24.0];
const GAUGE_AT: [f32; 2] = [127.0, 8.0];
const ERROR_AT: [f32; 2] = [79.0, 62.0];

fn input_at(spec: &Spec, i: usize) -> [f32; 2] {
    [52.0 - 18.0 * (spec.inputs - 1 - i) as f32, 24.0]
}

fn textures(spec: &Spec) -> (&'static str, Option<&'static str>, Option<&'static str>) {
    // (progress bar stem, input overlay stem, output overlay stem): RecipeMaps' slotOverlaysSteamMUI2.
    match spec.work {
        Work::Macerator => ("macerate", Some("crushed_ore"), Some("dust")),
        Work::Extractor => ("extract", Some("centrifuge"), None),
        Work::Compressor => ("compress", Some("compressor"), None),
        Work::Hammer => ("hammer", Some("hammer"), None),
        Work::Alloy => ("arrow", Some("furnace"), Some("furnace")),
        Work::Furnace => ("arrow", Some("furnace"), None),
    }
}

pub fn screen(host: &dyn ClientHost, open: MenuScreenOpen<'_>) -> Option<MenuScreen> {
    let index = SPECS.iter().position(|s| s.id == open.menu)?;
    let spec = &SPECS[index];
    let t = if spec.steel { crate::boiler::STEEL } else { crate::boiler::BRONZE };
    let v = if spec.steel { "steel" } else { "bronze" };
    let title = open.title.map(|x| host.text_string(x)).unwrap_or_default();
    let item = |at: [f32; 2]| Some(ScreenSlot { position: [at[0] + 1.0, at[1] + 1.0], no_item_icon: None, ..Default::default() });
    let mut slots: Vec<Option<ScreenSlot>> = (0..spec.inputs).map(|i| item(input_at(spec, i))).collect();
    slots.push(item(OUTPUT_AT));
    slots.push(None);
    let layout = MenuScreenLayout {
        width: 176.0,
        height: 166.0,
        slots,
        inventory_x: 8.0,
        inventory_y: 84.0,
        title_label: None,
        inventory_label: None,
        own_labels: true,
        own_background: true,
        ..MenuScreenLayout::default()
    };
    let (bar, inp, outp) = textures(spec);
    let bar = format!("gregtech:gui/progressbar/{bar}_{v}");
    let inp = inp.map(|s| format!("gregtech:gui/overlay_slot/{s}_{v}"));
    let outp = outp.map(|s| format!("gregtech:gui/overlay_slot/{s}_{v}"));
    let dial = if spec.steel { "gregtech:gui/background/steam_dial_steel" } else { "gregtech:gui/background/steam_dial" };
    let base = format!("gregtech:gui/progressbar/hammer_base_{v}");
    let hammer = spec.work == Work::Hammer;
    let needle = if spec.steel { 0xFF3D_3847 } else { 0xFF79_5548 };
    let inputs = spec.inputs;
    let positions: Vec<[f32; 2]> = (0..inputs).map(|i| input_at(spec, i)).collect();
    let stalled = host.text_string(&Text::translate("gregtech.gui.stalled_steam", Vec::new()));
    let vent = host.text_string(&Text::translate("gregtech.gui.stalled_vent", Vec::new()));
    Some(
        MenuScreen::new(layout)
            .with_draw(move |_host, frame, draw| {
                let o = frame.origin;
                let d = |i: usize| frame.data.get(i).copied().unwrap_or(0);
                draw.sprite(crate::boiler::theme_bg(t), [0.0, 0.0, 176.0, 166.0], [o[0], o[1], 176.0, 166.0], None);
                crate::boiler::draw_inventory(draw, t, o);
                for at in &positions {
                    crate::boiler::slot(draw, t, o, *at, inp.as_deref());
                }
                crate::boiler::slot(draw, t, o, OUTPUT_AT, outp.as_deref());
                // The progress bar: the empty half, then the full half revealed (left to right; the hammer downwards).
                let [ax, ay] = ARROW_AT;
                draw.sprite(&bar, [0.0, 0.0, 20.0, 18.0], [o[0] + ax, o[1] + ay, 20.0, 18.0], None);
                let p = d(0).clamp(0, 1000) as f32 / 1000.0;
                if hammer {
                    let h = (18.0 * p).floor();
                    if h > 0.0 {
                        draw.sprite(&bar, [0.0, 18.0, 20.0, h], [o[0] + ax, o[1] + ay, 20.0, h], None);
                    }
                    draw.sprite(&base, [0.0, 0.0, 20.0, 6.0], [o[0] + 78.0, o[1] + 42.0, 20.0, 6.0], None);
                } else {
                    let w = (20.0 * p).floor();
                    if w > 0.0 {
                        draw.sprite(&bar, [0.0, 18.0, w, 18.0], [o[0] + ax, o[1] + ay, w, 18.0], None);
                    }
                }
                // The steam gauge (SteamGaugeWidget, CircularGaugeDrawable): a needle from -230° to 47°.
                let [gx, gy] = GAUGE_AT;
                draw.sprite(dial, [0.0, 0.0, 48.0, 42.0], [o[0] + gx, o[1] + gy, 48.0, 42.0], None);
                let frac = (d(1) as f32 / (STEAM_CAPACITY * 2) as f32).clamp(0.0, 1.0);
                let angle = (-230.0f32).to_radians() + frac * (47.0f32 + 230.0).to_radians();
                let (s, c) = ((-angle).sin(), (-angle).cos());
                let (cx, cy, w, h) = (o[0] + gx + 21.0, o[1] + gy + 21.0, 18.0, 2.0);
                draw.quad([[cx + w * c, cy - w * s], [cx - h * s, cy - h * c], [cx - h * c, cy + h * s], [cx + h * s, cy + h * c]], needle);
                if d(2) != 0 {
                    draw.sprite("gregtech:gui/picture/stalled_steam", [0.0, 0.0, 18.0, 18.0], [o[0] + ERROR_AT[0], o[1] + ERROR_AT[1], 18.0, 18.0], None);
                }
                draw.sprite(crate::boiler::theme_logo(t), [0.0, 0.0, 17.0, 17.0], [o[0] + 152.0, o[1] + 63.0, 17.0, 17.0], None);
                draw.text(&title, [o[0] + 7.0, o[1] + 6.0], crate::boiler::theme_text(t), false);
            })
            .with_tooltip(move |_host, frame, _slot, lines| {
                let at = frame.at;
                let d = |i: usize| frame.data.get(i).copied().unwrap_or(0);
                let inside = |p: [f32; 2], w: f32, h: f32| at[0] >= p[0] && at[0] < p[0] + w && at[1] >= p[1] && at[1] < p[1] + h;
                if inside(GAUGE_AT, 48.0, 42.0) {
                    let g = crate::coke_oven::group;
                    lines.push((
                        Text::translate("gregtech.gui.steam.amount", vec![Text::literal(g(d(1))), Text::literal(g(STEAM_CAPACITY * 2))]),
                        u32::MAX,
                    ));
                } else if d(2) != 0 && inside(ERROR_AT, 18.0, 18.0) {
                    lines.push((Text::literal(if d(2) & 2 != 0 { vent.clone() } else { stalled.clone() }), u32::MAX));
                }
            }),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_vent_is_opposite_the_face() {
        let m = Machine { spec: 0, main: 2, steam: 0, progress: 0, max: 0, eut: 0, stuttering: false, venting: false, modified: false, loaded_at: 0, sides: [Side::Unknown; 6] };
        assert_eq!(m.vent_side(), 3);
    }

    #[test]
    fn slots_per_machine() {
        assert_eq!(SPECS[4].slots(), 4);
        assert_eq!(SPECS[0].pending(), 2);
    }
}
