//! The steam-age boilers (MTEBoiler, MTEBoilerBronze, MTEBoilerSteel, MTEBoilerSolar, MTEBoilerSolarSteel,
//! MTEBoilerLava; GUI MTEBoilerGui).
//!
//! 1:1 with GT5u's onPreTick/onPostTick, on the tile's own tick counter (`aTick`, 1 on the first tick after load):
//! nothing for the first 20 ticks; every tick the cooldown (1°C after `cooldown + 1` ticks above 20°C) and the steam
//! push (half the tank, at least 1 L, to each push side in turn); every 10 ticks above 100°C, with water, steam:
//! `production / 2` L for 1 L of water per 160 L (`STEAM_PER_WATER`, the remainder kept in `mExcessWater`), and an
//! explosion (power 6, as `doExplosion(2048)`) when water comes back to a boiler that was hot and dry at a check;
//! a tank over capacity vents to three quarters; with no energy left it takes the next fuel; every `12` ticks under
//! its top heat it spends fuel energy for heat. Pollution per second while it has energy (the bronze/steel boilers
//! count it twice a second: MTEBoiler.onPostTick and MTEBoilerBronze.onPostTick both add it, as GT5u does).
//!
//! Cost (rule 3): a working boiler ticks every tick, allocation-free (its state is a `Copy` row in `steam.rs`'s
//! table). It sleeps when nothing would change but its temperature: no fuel energy, nothing to burn, no water to
//! boil or not hot enough, no steam it could hand on. Asleep, it cools lazily: the ticks it slept are applied at
//! once when it wakes (slot or tank change, a neighbour change, a click, or a machine next to it starting work).
//! A solar boiler under open sky keeps working (it gains heat every 240 ticks), as in GT5u.

use crate::machine::{self, ACTIVE};
use crate::states::StateTable;
use crate::steam::{self, Node, Side};
use crate::util::*;
use mod_api::*;
use std::collections::HashMap;
use std::sync::Mutex;

pub const IDS: [&str; 5] = [
    "gregtech:small_coal_boiler",
    "gregtech:large_coal_boiler",
    "gregtech:simple_solar_boiler",
    "gregtech:advanced_solar_boiler",
    "gregtech:lava_boiler",
];
const PLAIN: &[(&str, &[&str])] = machine::MACHINE_PROPS;
/// Solar boilers: `calcified` picks the top texture (MTEBoilerSolar.getTexture); `awake` stays last.
const SOLAR: &[(&str, &[&str])] =
    &[("facing", &["north", "south", "west", "east"]), ("active", &["false", "true"]), ("calcified", &["false", "true"]), ("awake", &["false", "true"])];
pub static STATES: [StateTable; 5] = [
    StateTable::new(IDS[0], PLAIN),
    StateTable::new(IDS[1], PLAIN),
    StateTable::new(IDS[2], SOLAR),
    StateTable::new(IDS[3], SOLAR),
    StateTable::new(IDS[4], PLAIN),
];
pub const MENUS: [&str; 5] = IDS;
pub const SLOTS: usize = 4;
pub const DATA_SLOTS: usize = 8;
/// GTValues.STEAM_PER_WATER.
const STEAM_PER_WATER: i32 = 160;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Bronze,
    Steel,
    Solar,
    SolarSteel,
    Lava,
}

impl Kind {
    pub fn of(i: usize) -> Kind {
        [Kind::Bronze, Kind::Steel, Kind::Solar, Kind::SolarSteel, Kind::Lava][i.min(4)]
    }
    /// getCapacity (water, and the steam tank's getSteamCapacity).
    pub fn capacity(self) -> i32 {
        match self {
            Kind::Bronze | Kind::Solar => 16_000,
            _ => 32_000,
        }
    }
    fn max_temp(self) -> i32 {
        match self {
            Kind::Steel | Kind::Lava => 1000,
            _ => 500,
        }
    }
    /// maxProgresstime: the heat bar's scale.
    pub fn max_progress(self) -> i32 {
        match self {
            Kind::Steel | Kind::Lava => 1000,
            _ => 500,
        }
    }
    fn consumption(self) -> i32 {
        match self {
            Kind::Bronze => 1,
            Kind::Steel => 2,
            Kind::Solar | Kind::SolarSteel => 5,
            Kind::Lava => 3,
        }
    }
    /// getCooldownInterval (solar: cooldownTicks / basicTemperatureMod, MachineStats defaults 45 and 75).
    fn cooldown(self) -> i32 {
        match self {
            Kind::Bronze => 45,
            Kind::Steel => 40,
            Kind::Solar => 45 / 5,
            Kind::SolarSteel => 75 / 5,
            Kind::Lava => 20,
        }
    }
    fn heat_up_amount(self) -> i32 {
        if self.solar() { 5 } else { 1 }
    }
    /// GTProxy pollution per second (PollutionConfig defaults).
    fn pollution(self) -> i32 {
        match self {
            Kind::Bronze | Kind::Lava => 20,
            Kind::Steel => 30,
            _ => 0,
        }
    }
    pub fn solar(self) -> bool {
        matches!(self, Kind::Solar | Kind::SolarSteel)
    }
    pub fn steel_theme(self) -> bool {
        matches!(self, Kind::Steel | Kind::SolarSteel | Kind::Lava)
    }
    fn coal(self) -> bool {
        matches!(self, Kind::Bronze | Kind::Steel)
    }
    /// MachineStats (bronze/steel solar boiler): calcificationTicks, max and min output per second.
    fn solar_stats(self) -> (i32, i32, i32) {
        if self == Kind::SolarSteel { (1_080_000, 360, 120) } else { (1_080_000, 120, 40) }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Boiler {
    pub kind: Kind,
    pub water: i32,
    pub steam: i32,
    pub lava: i32,
    pub temp: i32,
    pub energy: i32,
    pub fuel_max: i32,
    pub loss: i32,
    pub excess: i32,
    pub had_no_water: bool,
    pub run_time: i32,
    pub cooled_lava: i32,
    pub loaded_at: i64,
    pub slept_at: Option<i64>,
    pub sides: [Side; 6],
}

impl Boiler {
    pub fn new(kind: Kind, loaded_at: i64) -> Boiler {
        Boiler {
            kind,
            water: 0,
            steam: 0,
            lava: 0,
            temp: 20,
            energy: 0,
            fuel_max: 0,
            loss: 0,
            excess: 0,
            had_no_water: false,
            run_time: 0,
            cooled_lava: 0,
            loaded_at,
            slept_at: None,
            sides: [Side::Unknown; 6],
        }
    }

    pub fn capacity(&self) -> i32 {
        self.kind.capacity()
    }

    /// MTEBasicTank.fill (water) and, for the lava boiler, its LavaTank.fill.
    pub fn fill(&mut self, fluid: FluidKey, amount: i32, apply: bool) -> i32 {
        let Some(k) = steam::KEYS.get() else { return 0 };
        let cap = self.capacity();
        if amount <= 0 {
            return 0;
        }
        if fluid == k.water {
            let n = if self.water <= 0 { amount.min(cap) } else { amount.min(cap - self.water).max(0) };
            if apply {
                self.water = self.water.max(0) + n;
            }
            n
        } else if fluid == k.lava && self.kind == Kind::Lava {
            let n = amount.min(cap - self.lava).max(0);
            if apply {
                self.lava += n;
            }
            n
        } else {
            0
        }
    }

    /// calculateCooldown, `n` times (the ticks it slept).
    fn cool(&mut self, n: i64) {
        if n <= 0 || self.temp <= 20 {
            if self.temp <= 20 {
                self.temp = 20;
                self.loss = 0;
            }
            return;
        }
        let period = i64::from(self.kind.cooldown()) + 1;
        let total = i64::from(self.loss) + n;
        let drop = total / period;
        self.loss = (total % period) as i32;
        self.temp = (i64::from(self.temp) - drop).max(20) as i32;
        if self.temp <= 20 {
            self.loss = 0;
        }
        if self.temp <= 100 {
            // A 10-tick check at or under 100°C resets mHadNoWater.
            self.had_no_water = false;
        }
    }

    fn calculate_cooldown(&mut self) {
        if self.temp <= 20 {
            self.temp = 20;
            self.loss = 0;
        } else {
            self.loss += 1;
            if self.loss > self.kind.cooldown() {
                self.temp -= 1;
                self.loss = 0;
            }
        }
    }

    /// getProductionPerSecond.
    pub fn production(&self) -> i32 {
        match self.kind {
            Kind::Bronze => 120,
            Kind::Steel => 300,
            Kind::Lava => 600,
            k => {
                if self.temp < 100 {
                    return 0;
                }
                let (calc, max, min) = k.solar_stats();
                let max_runtime = (max - min) * calc / max + calc;
                if self.run_time > max_runtime {
                    min
                } else if self.run_time > calc {
                    max - (i64::from(max) * i64::from(self.run_time - calc) / i64::from(calc)) as i32
                } else {
                    max
                }
            }
        }
    }

    pub fn calcified(&self) -> bool {
        self.kind.solar() && self.run_time > self.kind.solar_stats().0
    }

    /// produceSteam (and MTEBoilerSolar's run time).
    fn produce(&mut self, amount: i32) {
        self.excess -= amount;
        if self.excess < 0 {
            let w = -self.excess / STEAM_PER_WATER;
            self.water -= w;
            self.excess += STEAM_PER_WATER * w;
        }
        self.steam += amount;
        if self.kind.solar() {
            self.run_time = if self.run_time >= 0 && self.run_time < i32::MAX - 10 { self.run_time + 10 } else { i32::MAX };
        }
    }

    fn add_energy(&mut self, n: i32) {
        self.energy += n;
        self.fuel_max = self.fuel_max.max(self.energy);
    }

    /// The fuel bar (MTEBoilerGui): at least 2/14 while there is energy.
    pub fn fuel_permille(&self) -> i32 {
        if self.energy <= 0 || self.fuel_max <= 0 {
            return 0;
        }
        (i64::from(self.energy) * 1000 / i64::from(self.fuel_max)).clamp(143, 1000) as i32
    }

    /// The sides GT5u pushes steam to: coal boilers every side but the front and the bottom; solar the front; lava
    /// the back.
    fn push_sides(&self, front: usize) -> [bool; 6] {
        let mut s = [false; 6];
        match self.kind {
            Kind::Bronze | Kind::Steel => {
                for (i, v) in s.iter_mut().enumerate() {
                    *v = i != front && i != 0;
                }
            }
            Kind::Solar | Kind::SolarSteel => s[front] = true,
            Kind::Lava => s[steam::opposite_side(front)] = true,
        }
        s
    }
}

// ---- Load and save.

const K: [&str; 11] = ["mFluid", "mSteam", "mLava", "mTemperature", "mProcessingEnergy", "fuelMaxEnergy", "mLossTimer", "mExcessWater", "mHadNoWater", "mRunTime", "mCooledLava"];

pub fn on_load(sub: &mut BlockEntityScope<'_>, index: usize) {
    let kind = Kind::of(index);
    let Some((level, pos, nbt)) = sub.with_view(|v| (v.level(), v.position(), v.nbt().clone())) else { return };
    let now = machine::now(&*sub.host(), level);
    let mut b = Boiler::new(kind, now);
    b.water = get_i(&nbt, K[0]);
    b.steam = get_i(&nbt, K[1]);
    b.lava = get_i(&nbt, K[2]);
    b.temp = if has(&nbt, K[3]) { get_i(&nbt, K[3]) } else { 20 };
    b.energy = get_i(&nbt, K[4]);
    b.fuel_max = if get_i(&nbt, K[5]) > 0 { get_i(&nbt, K[5]) } else { b.energy };
    b.loss = get_i(&nbt, K[6]);
    b.excess = get_i(&nbt, K[7]);
    b.had_no_water = get_i(&nbt, K[8]) != 0;
    b.run_time = get_i(&nbt, K[9]);
    b.cooled_lava = get_i(&nbt, K[10]);
    let dim = level.dimension_id();
    steam::with(|t| t.insert((dim, pos), Node::Boiler(b)));
    // GT5u's tile ticks from load; ours runs its first 20 quiet ticks and then decides whether to sleep.
    machine::wake(sub.host(), &STATES[index], level, pos);
}

pub fn save(dim: &'static str, pos: Pos, tag: &mut Compound) {
    let Some(b) = steam::with(|t| match t.get(&(dim, pos)) {
        Some(Node::Boiler(b)) => Some(*b),
        _ => None,
    }) else {
        return;
    };
    let vals = [b.water, b.steam, b.lava, b.temp, b.energy, b.fuel_max, b.loss, b.excess, i32::from(b.had_no_water), b.run_time, b.cooled_lava];
    for (k, v) in K.iter().zip(vals) {
        set_i(tag, k, v);
    }
}

// ---- Fuel (MTEBoilerBronze.getCombustionPotential / combustFuel).

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Ash {
    Dark,
    Normal,
}

#[derive(Clone, Copy, Debug)]
struct Fuel {
    burn: i32,
    ash: Ash,
    block: bool,
}

static FUELS: Mutex<Option<HashMap<ItemKey, Option<Fuel>>>> = Mutex::new(None);

/// The item as GT5u's coal boilers see it, worked out once per item.
fn fuel(host: &dyn Host, item: ItemKey) -> Option<Fuel> {
    if let Some(f) = FUELS.lock().unwrap_or_else(|e| e.into_inner()).as_ref().and_then(|m| m.get(&item)) {
        return *f;
    }
    let f = (|| {
        let burn = host.item_burn_time(item)?;
        let id = item.id(host)?;
        // burnTime / 10 <= 0, or a filled fluid container (a lava bucket).
        if burn / 10 <= 0 || id.ends_with("_bucket") {
            return None;
        }
        let dark = matches!(id, "minecraft:coal" | "minecraft:coal_block")
            || (id.starts_with("gregtech:coal_") && !id.starts_with("gregtech:coal_coke"))
            || id.starts_with("gregtech:lignite_");
        let normal = matches!(id, "minecraft:charcoal" | "minecraft:diamond" | "minecraft:diamond_block" | "gregtech:coal_coke" | "gregtech:coke_block")
            || id.starts_with("gregtech:charcoal_")
            || id.starts_with("gregtech:diamond_")
            || burn >= 2000;
        let ash = if dark { Ash::Dark } else if normal { Ash::Normal } else { return None };
        Some(Fuel { burn, ash, block: id.ends_with("_block") })
    })();
    FUELS.lock().unwrap_or_else(|e| e.into_inner()).get_or_insert_with(HashMap::new).insert(item, f);
    f
}

/// getAshChanceBound: 1 in 7 at no burn time down to 1 in 2 at 2,000.
fn ash_bound(burn: i32) -> u32 {
    (5 - burn.min(2000) / 400 + 2) as u32
}

fn ash_item(host: &dyn Host, f: &Fuel) -> Option<ItemKey> {
    let mat = if f.ash == Ash::Dark { "dark_ash" } else { "ash" };
    let grade = if f.block || f.burn > 100_000 {
        ""
    } else if steam::random_int(ash_bound(f.burn)) != 0 {
        return None;
    } else if f.burn > 10_000 {
        "_small"
    } else {
        "_tiny"
    };
    item_key(host, &format!("gregtech:{mat}_dust{grade}"))
}

struct Items {
    water_bucket: ItemKey,
    lava_bucket: ItemKey,
    bucket: ItemKey,
    obsidian: ItemKey,
}

fn items(host: &dyn Host) -> Option<Items> {
    Some(Items {
        water_bucket: item_key(host, "minecraft:water_bucket")?,
        lava_bucket: item_key(host, "minecraft:lava_bucket")?,
        bucket: item_key(host, "minecraft:bucket")?,
        obsidian: item_key(host, "minecraft:obsidian")?,
    })
}

// ---- The tick.

fn front_side(table: &StateTable, host: &dyn Host, state: BlockState) -> usize {
    let lookup = |n: &str| host.block_state_id(n);
    steam::side_index(table.value(&lookup, state, machine::FACING).unwrap_or("north"))
}

pub fn server_tick(sub: &mut BlockEntityScope<'_>, index: usize) {
    let table = &STATES[index];
    let kind = Kind::of(index);
    let Some((level, pos, state, handle)) = sub.with_view(|v| (v.level(), v.position(), v.state(), v.handle())) else { return };
    let dim = level.dimension_id();
    let key = (dim, pos);
    let now = machine::now(&*sub.host(), level);
    crate::ledger::settle(sub.host());
    let Some(mut b) = steam::with(|t| match t.get(&key) {
        Some(Node::Boiler(b)) => Some(*b),
        _ => None,
    }) else {
        let host = sub.host();
        machine::sleep(host, table, level, pos, state);
        return;
    };
    if let Some(at) = b.slept_at.take() {
        b.cool(now - at - 1);
    }
    let a_tick = now - b.loaded_at + 1;
    let front = front_side(table, &*sub.host(), state);

    // onPreTick (MTEBasicTank, MTEBoilerLava): a filled container in the input slot empties into the tank.
    if b.water <= 0 {
        b.water = 0;
    }
    let slot0 = sub.with_view(|v| v.item_slot(0).and_then(|s| s.item())).flatten();
    if let Some(item) = slot0 {
        let host = sub.host();
        if let Some(it) = items(&*host) {
            let lava = item == it.lava_bucket && kind == Kind::Lava;
            if item == it.water_bucket || lava {
                let fits = if lava { b.lava + 1000 <= b.capacity() } else { b.water + 1000 <= b.capacity() };
                if fits {
                    sub.with_view(|mut v| {
                        let mut out = v.item_slot(1).and_then(|s| s.to_owned());
                        let room = match &out {
                            None => true,
                            Some(s) => s.item() == it.bucket && s.count() < 16,
                        };
                        if room {
                            match out.as_mut() {
                                None => out = ItemStack::new(it.bucket, 1),
                                Some(s) => {
                                    let _ = s.set_count(s.count() + 1);
                                }
                            }
                            let _ = v.set_item_slot(1, out);
                            let rest = v.item_slot(0).and_then(|s| s.to_owned()).and_then(|mut s| {
                                let c = s.count();
                                if c <= 1 {
                                    None
                                } else {
                                    let _ = s.set_count(c - 1);
                                    Some(s)
                                }
                            });
                            let _ = v.set_item_slot(0, rest);
                            if lava {
                                b.lava += 1000;
                            } else {
                                b.water += 1000;
                            }
                        }
                    });
                }
            }
        }
    }

    let mut exploded = false;
    let mut moved_any = false;
    let pollution = kind.pollution();
    let mut polluted = 0;
    // pollute(aTick)
    if b.energy > 0 && a_tick % 20 == 0 {
        polluted += pollution;
    }
    if a_tick > 20 {
        let host = sub.host();
        // MTEBoilerLava.onPostTick: every 20 ticks, up to 1,000 L of lava from the tank above.
        if kind == Kind::Lava && a_tick % 20 == 0 {
            drain_lava(host, level, pos, &mut b);
        }
        b.calculate_cooldown();
        // pushSteamToInventories.
        if b.steam > 0 {
            let push = b.push_sides(front);
            for side in 0..6 {
                if !push[side] || b.steam <= 0 {
                    continue;
                }
                if b.sides[side] == Side::Unknown {
                    b.sides[side] = steam::resolve(host, level, pos, side);
                }
                if let Some(k) = steam::KEYS.get() {
                    let n = steam::push(host, level, pos, side, b.sides[side], k.steam, (b.steam / 2).max(1));
                    b.steam -= n.min(b.steam);
                    moved_any |= n > 0;
                }
            }
        }
        // canNotCreateSteam (every 10 ticks).
        let mut stop = false;
        if a_tick % 10 == 0 {
            if b.temp > 100 {
                if b.water <= 0 {
                    b.had_no_water = true;
                } else if b.had_no_water {
                    exploded = true;
                    stop = true;
                } else {
                    let before_calc = b.calcified();
                    b.produce(b.production() / 2);
                    if b.calcified() != before_calc {
                        moved_any = true;
                    }
                }
            } else {
                b.had_no_water = false;
            }
        }
        if stop {
            if b.energy > 0 && a_tick % 20 == 0 {
                polluted += pollution;
            }
        } else {
            // ventSteamIfTankIsFull.
            if b.steam > b.capacity() {
                b.steam = b.capacity() * 3 / 4;
                vent_effect(host, level, pos, kind, front);
            }
            // updateFuelTimed.
            if b.energy <= 0 {
                update_fuel(sub, level, pos, &mut b, a_tick);
            }
            // calculateHeatUp.
            if b.temp < kind.max_temp() && b.energy > 0 && a_tick % 12 == 0 {
                b.energy -= kind.consumption();
                if kind == Kind::Lava {
                    b.cooled_lava += 3;
                }
                b.temp += kind.heat_up_amount();
            }
            if b.energy <= 0 {
                b.fuel_max = 0;
            }
            // MTEBoilerBronze.onPostTick's second pollution.
            if kind.coal() && b.energy > 0 && a_tick % 20 == 0 {
                polluted += pollution;
            }
        }
    }
    let host = sub.host();
    if polluted > 0 {
        steam::pollute(host, pos, polluted);
    }
    if exploded {
        steam::remove(key);
        steam::explode(host, level, pos, 2048);
        return;
    }

    // Asleep unless something would change: fuel energy, fuel to burn, water to boil, steam it handed on, the sun.
    let has_fuel = match kind {
        Kind::Lava => b.lava > 0,
        Kind::Bronze | Kind::Steel => sub
            .with_view(|v| v.item_slot(2).and_then(|s| s.item()))
            .flatten()
            .is_some_and(|i| fuel(&*sub.host(), i).is_some()),
        _ => false,
    };
    let host = sub.host();
    let sun = kind.solar() && level.can_see_sky(&*host, add(pos, [0, 1, 0])) == Some(true);
    let awake = a_tick <= 20 || b.energy > 0 || has_fuel || slot0.is_some() || (b.temp > 100 && b.water > 0) || moved_any || sun;
    if !awake {
        b.slept_at = Some(now);
    }
    let active = b.energy > 0;
    let calcified = b.calcified();
    let d = data(&b);
    steam::with(|t| {
        if let Some(Node::Boiler(slot)) = t.get_mut(&key) {
                        *slot = b;
        }
    });
    sub.with_view(|mut v| {
        v.set_data_slots(&d);
    });
    let host = sub.host();
    if a_tick % 20 == 0 || !awake {
        machine::ticking(|| {
            let _ = handle.set_changed(host);
        });
    }
    set_state(host, table, level, pos, state, active, calcified, awake);
}

fn data(b: &Boiler) -> [i32; DATA_SLOTS] {
    let c = |v: i32| v.clamp(0, i32::from(i16::MAX));
    [c(b.water), c(b.steam), c(b.temp), b.fuel_permille(), c(b.lava), b.kind.max_progress(), c(b.production()), 0]
}

/// Flip `active` (shown), `calcified` (shown) and `awake` (quiet) when they differ.
fn set_state(host: &mut dyn ServerHost, table: &StateTable, level: LevelRef, pos: Pos, state: BlockState, active: bool, calcified: bool, awake: bool) {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = table.values(&lookup, state) else { return };
    let mut want = v.to_vec();
    want[ACTIVE] = u8::from(active);
    if want.len() == 4 {
        want[2] = u8::from(calcified);
    }
    let last = want.len() - 1;
    want[last] = u8::from(awake);
    if want == v {
        return;
    }
    let shown = want[..last] != v[..last];
    if let Some(next) = table.state(&lookup, &want) {
        let _ = level.set_block(host, pos, next, if shown { machine::SHOWN } else { machine::QUIET });
    }
}

/// updateFuel for each kind.
fn update_fuel(sub: &mut BlockEntityScope<'_>, level: LevelRef, pos: Pos, b: &mut Boiler, a_tick: i64) {
    match b.kind {
        Kind::Bronze | Kind::Steel => {
            let Some(item) = sub.with_view(|v| v.item_slot(2).and_then(|s| s.item())).flatten() else { return };
            let host = sub.host();
            let Some(f) = fuel(&*host, item) else { return };
            let ash = ash_item(&*host, &f);
            let max = ash.and_then(|a| host.max_stack_size(a));
            b.add_energy(f.burn / 10);
            sub.with_view(|mut v| {
                let rest = v.item_slot(2).and_then(|s| s.to_owned()).and_then(|mut s| {
                    let c = s.count();
                    if c <= 1 {
                        None
                    } else {
                        let _ = s.set_count(c - 1);
                        Some(s)
                    }
                });
                let _ = v.set_item_slot(2, rest);
                if let Some(a) = ash {
                    let mut out = v.item_slot(3).and_then(|s| s.to_owned());
                    let ok = match out.as_mut() {
                        None => {
                            out = ItemStack::new(a, 1);
                            true
                        }
                        Some(s) if s.item() == a && s.count() < max.unwrap_or(64) => {
                            let _ = s.set_count(s.count() + 1);
                            true
                        }
                        _ => false,
                    };
                    if ok {
                        let _ = v.set_item_slot(3, out);
                    }
                }
            });
        }
        Kind::Lava => {
            // lavaToObsidian, then up to 1,000 L of the lava tank.
            if b.cooled_lava >= 1000 {
                let host = sub.host();
                let Some(obsidian) = items(&*host).map(|i| i.obsidian) else { return };
                let ok = sub
                    .with_view(|mut v| {
                        let mut out = v.item_slot(3).and_then(|s| s.to_owned());
                        let ok = match out.as_mut() {
                            None => {
                                out = ItemStack::new(obsidian, 1);
                                true
                            }
                            Some(s) if s.item() == obsidian && s.count() < 64 => {
                                let _ = s.set_count(s.count() + 1);
                                true
                            }
                            _ => false,
                        };
                        if ok {
                            let _ = v.set_item_slot(3, out);
                        }
                        ok
                    })
                    .unwrap_or(false);
                if !ok {
                    return;
                }
                b.cooled_lava -= 1000;
            }
            if b.lava <= 0 {
                return;
            }
            let n = b.lava.min(1000);
            b.lava -= n;
            b.add_energy(n);
        }
        Kind::Solar | Kind::SolarSteel => {
            // Every 240 ticks, not in a thunderstorm, with sky above it.
            let host = sub.host();
            if a_tick % 240 != 0 || level.is_thundering(&*host) == Some(true) {
                return;
            }
            let above = add(pos, [0, 1, 0]);
            if level.can_see_sky(&*host, above) != Some(true) {
                return;
            }
            let clear = level.is_raining_at(&*host, above) != Some(true);
            let dark = level.get_sky_darken(&*host).unwrap_or(0);
            if !clear && dark >= 4 {
                return;
            }
            // World.isDaytime: skylightSubtracted < 4.
            b.add_energy(if clear && dark < 4 { 8 * 5 } else { 5 });
        }
    }
}

/// MTEBoilerLava.drainLava: up to 1,000 L (what fits) of lava from the fluid handler on top.
fn drain_lava(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, b: &mut Boiler) {
    let Some(k) = steam::KEYS.get() else { return };
    let want = (b.capacity() - b.lava).min(1000);
    if want <= 0 {
        return;
    }
    let up = add(pos, [0, 1, 0]);
    let dim = level.dimension_id();
    // One of our pipes holding lava.
    let ours = steam::with(|t| match t.get_mut(&(dim, up)) {
        Some(Node::Pipe(p)) => Some(p.drain(k.lava, want)),
        Some(_) => Some(0),
        None => None,
    });
    let got = match ours {
        Some(n) => n,
        None => {
            let Some(cap) = level.capability(host, &FLUIDS, up, Some(Direction::Down)) else { return };
            let res = FluidResource::of(&FluidStack::new(k.lava, 1));
            host.transaction(|h, tx| cap.extract(h, tx, &res, want as u32)).map_or(0, |n| n.min(want as u32) as i32)
        }
    };
    b.lava += got;
}

/// SOUND_EVENT_LET_OFF_EXCESS_STEAM: a fizz and eight clouds (the lava boiler's from its back, moving out of it).
fn vent_effect(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, kind: Kind, front: usize) {
    let Some(keys) = crate::keys() else { return };
    let c = [f64::from(pos[0]) + 0.5, f64::from(pos[1]) + 0.5, f64::from(pos[2]) + 0.5];
    let _ = level.play_sound(host, "minecraft:block.fire.extinguish", c, SoundSource::Blocks, 1.0, 1.0, None);
    let (at, motion) = if kind == Kind::Lava {
        let r = step(steam::SIDES[steam::opposite_side(front)]);
        ([c[0] + f64::from(r[0]) / 2.0, c[1], c[2] + f64::from(r[2]) / 2.0], [f64::from(r[0]) / 20.0, 0.0, f64::from(r[2]) / 20.0])
    } else {
        (c, [0.0; 3])
    };
    for _ in 0..8 {
        let p = if kind == Kind::Lava { at } else { [c[0] - 0.5 + crate::client_random(), c[1], c[2] - 0.5 + crate::client_random()] };
        let _ = level.send_particles(host, &ParticleOptions::simple(keys.cloud), None, p, motion, 1.0, 0);
    }
}

/// onRightclick: a water bucket pours 1,000 L per item into the tank (the lava boiler also takes lava); creative keeps
/// the bucket. True when it took the click.
pub fn use_bucket(host: &mut dyn ServerHost, click: &BlockClick<'_>, kind: Kind) -> bool {
    let Some(stack) = click.stack else { return false };
    let Some(it) = items(&*host) else { return false };
    let water = stack.item() == it.water_bucket;
    let lava = kind == Kind::Lava && stack.item() == it.lava_bucket;
    if !water && !lava {
        return false;
    }
    let Some(p) = host.player(click.player) else { return false };
    let Some(level) = p.level(&*host) else { return false };
    let key = (level.dimension_id(), click.pos);
    let Some(k) = steam::KEYS.get() else { return false };
    // GT5u fills 1,000 L x the stack (clamped to the tank) and turns the whole stack into empty buckets.
    let n = stack.count();
    let filled = steam::with(|t| match t.get_mut(&key) {
        Some(Node::Boiler(b)) => {
            let amount = if lava { 1000 } else { 1000 * n as i32 };
            Some(b.fill(if lava { k.lava } else { k.water }, amount, true))
        }
        _ => None,
    });
    let Some(filled) = filled else { return false };
    if lava && filled <= 0 {
        return true;
    }
    if p.is_creative(&*host) != Some(true) {
        let e = p.entity();
        if lava && n > 1 {
            let mut rest = stack.clone();
            let _ = rest.set_count(n - 1);
            let _ = LivingRef::new(e).set_hand_item(host, click.hand, Some(rest));
            if let Some(b) = ItemStack::new(it.bucket, 1) {
                let _ = p.give_stack(host, b);
            }
        } else {
            let _ = LivingRef::new(e).set_hand_item(host, click.hand, ItemStack::new(it.bucket, if lava { 1 } else { n }));
        }
    }
    steam::wake_node(host, level, click.pos);
    true
}

/// onRandomDisplayTick (coal and lava boilers): smoke and a flame in front while active.
pub fn animate(host: &mut dyn ClientHost, index: usize, pos: Pos, state: BlockState, random: &mut dyn RandomSource) {
    if Kind::of(index).solar() {
        return;
    }
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = STATES[index].values(&lookup, state) else { return };
    if v[ACTIVE] != 1 {
        return;
    }
    let facing = STATES[index].props[machine::FACING].1[v[machine::FACING] as usize];
    let Some(keys) = crate::keys() else { return };
    let o = add(pos, step(facing));
    let (ox, oy, oz) = (f64::from(o[0]) + 0.5, f64::from(o[1]), f64::from(o[2]) + 0.5);
    let offset = -0.48;
    let horizontal = random.next_double() * 10.0 / 16.0 - 5.0 / 16.0;
    let y = oy + random.next_double() * 6.0 / 16.0;
    let (x, z) = match facing {
        "west" => (ox - offset, oz + horizontal),
        "east" => (ox + offset, oz + horizontal),
        "north" => (ox + horizontal, oz - offset),
        _ => (ox + horizontal, oz + offset),
    };
    let _ = host.add_particle(&ParticleOptions::simple(keys.smoke), [x, y, z], [0.0; 3]);
    let _ = host.add_particle(&ParticleOptions::simple(keys.flame), [x, y, z], [0.0; 3]);
}

// ---- The screen (MTEBoilerGui on the bronze or steel theme).

struct Theme {
    bg: &'static str,
    slot: &'static str,
    empty: &'static str,
    fuel: &'static str,
    logo: &'static str,
    coal: &'static str,
    dust: &'static str,
    block: &'static str,
    input: &'static str,
    output: &'static str,
    canister: &'static str,
    text: u32,
}

pub const BRONZE: ThemeRef = ThemeRef(0);
pub const STEEL: ThemeRef = ThemeRef(1);
#[derive(Clone, Copy)]
pub struct ThemeRef(usize);

const THEMES: [Theme; 2] = [
    Theme {
        bg: "gregtech:gui/background/bronze",
        slot: "gregtech:gui/slot/item_bronze",
        empty: "gregtech:gui/progressbar/boiler_empty_bronze",
        fuel: "gregtech:gui/progressbar/fuel_bronze",
        logo: "gregtech:gui/picture/gt_logo_17x17_transparent_bronze",
        coal: "gregtech:gui/overlay_slot/coal_bronze",
        dust: "gregtech:gui/overlay_slot/dust_bronze",
        block: "gregtech:gui/overlay_slot/block_bronze",
        input: "gregtech:gui/overlay_slot/in_bronze",
        output: "gregtech:gui/overlay_slot/out_bronze",
        canister: "gregtech:gui/overlay_slot/canister_bronze",
        text: 0xFF40_4040,
    },
    Theme {
        bg: "gregtech:gui/background/steel",
        slot: "gregtech:gui/slot/item_steel",
        empty: "gregtech:gui/progressbar/boiler_empty_steel",
        fuel: "gregtech:gui/progressbar/fuel_steel",
        logo: "gregtech:gui/picture/gt_logo_17x17_transparent_steel",
        coal: "gregtech:gui/overlay_slot/coal_steel",
        dust: "gregtech:gui/overlay_slot/dust_steel",
        block: "gregtech:gui/overlay_slot/block_steel",
        input: "gregtech:gui/overlay_slot/in_steel",
        output: "gregtech:gui/overlay_slot/out_steel",
        canister: "gregtech:gui/overlay_slot/canister_steel",
        text: 0xFFFA_FAFF,
    },
];

pub fn theme_slot(t: ThemeRef) -> &'static str {
    THEMES[t.0].slot
}
pub fn theme_bg(t: ThemeRef) -> &'static str {
    THEMES[t.0].bg
}
pub fn theme_logo(t: ThemeRef) -> &'static str {
    THEMES[t.0].logo
}
pub fn theme_text(t: ThemeRef) -> u32 {
    THEMES[t.0].text
}

/// A themed slot frame and its overlay.
pub fn slot(draw: &mut dyn DrawContext, t: ThemeRef, o: [f32; 2], at: [f32; 2], overlay: Option<&str>) {
    draw.sprite(THEMES[t.0].slot, [0.0, 0.0, 18.0, 18.0], [o[0] + at[0], o[1] + at[1], 18.0, 18.0], None);
    if let Some(ov) = overlay {
        draw.sprite(ov, [0.0, 0.0, 18.0, 18.0], [o[0] + at[0], o[1] + at[1], 18.0, 18.0], None);
    }
}

pub fn draw_inventory(draw: &mut dyn DrawContext, t: ThemeRef, o: [f32; 2]) {
    for r in 0..3 {
        for c in 0..9 {
            slot(draw, t, o, [7.0 + 18.0 * c as f32, 83.0 + 18.0 * r as f32], None);
        }
    }
    for c in 0..9 {
        slot(draw, t, o, [7.0 + 18.0 * c as f32, 141.0], None);
    }
}

// MTEBoilerGui's row at y 25, centred: water slots (43), the gauges (70, 83, 96: 10 x 54, 3 apart), fuel column (115).
const WATER_IN: [f32; 2] = [43.0, 25.0];
const CANISTER: [f32; 2] = [43.0, 43.0];
const WATER_OUT: [f32; 2] = [43.0, 61.0];
const GAUGES: [f32; 3] = [70.0, 83.0, 96.0];
const ASH: [f32; 2] = [115.0, 25.0];
const FUEL_BAR: [f32; 2] = [117.0, 45.0];
const FUEL: [f32; 2] = [115.0, 61.0];

fn gauge(draw: &mut dyn DrawContext, empty: &str, full: &str, o: [f32; 2], x: f32, frac: f32) {
    draw.sprite(empty, [0.0, 0.0, 10.0, 54.0], [o[0] + x, o[1] + 25.0, 10.0, 54.0], None);
    let h = (54.0 * frac.clamp(0.0, 1.0)).round();
    if h > 0.0 {
        draw.sprite(full, [0.0, 54.0 - h, 10.0, h], [o[0] + x, o[1] + 25.0 + 54.0 - h, 10.0, h], None);
    }
}

pub fn screen(host: &dyn ClientHost, open: MenuScreenOpen<'_>) -> Option<MenuScreen> {
    let index = MENUS.iter().position(|m| *m == open.menu)?;
    let kind = Kind::of(index);
    let t = if kind.steel_theme() { STEEL } else { BRONZE };
    let title = open.title.map(|x| host.text_string(x)).unwrap_or_default();
    let item = |at: [f32; 2]| Some(ScreenSlot { position: [at[0] + 1.0, at[1] + 1.0], no_item_icon: None, ..Default::default() });
    let fuel_slot = if kind.coal() { item(FUEL) } else { None };
    let ash_slot = if kind.solar() { None } else { item(ASH) };
    let layout = MenuScreenLayout {
        width: 176.0,
        height: 166.0,
        slots: vec![item(WATER_IN), item(WATER_OUT), fuel_slot, ash_slot],
        inventory_x: 8.0,
        inventory_y: 84.0,
        title_label: None,
        inventory_label: None,
        own_labels: true,
        own_background: true,
        ..MenuScreenLayout::default()
    };
    let cap = kind.capacity();
    Some(
        MenuScreen::new(layout)
            .with_draw(move |_host, frame, draw| {
                let o = frame.origin;
                let th = &THEMES[t.0];
                let d = |i: usize| frame.data.get(i).copied().unwrap_or(0);
                draw.sprite(th.bg, [0.0, 0.0, 176.0, 166.0], [o[0], o[1], 176.0, 166.0], None);
                draw_inventory(draw, t, o);
                slot(draw, t, o, WATER_IN, Some(th.input));
                draw.sprite(th.canister, [0.0, 0.0, 18.0, 18.0], [o[0] + CANISTER[0], o[1] + CANISTER[1], 18.0, 18.0], None);
                slot(draw, t, o, WATER_OUT, Some(th.output));
                gauge(draw, th.empty, "gregtech:gui/progressbar/boiler_steam", o, GAUGES[0], d(1) as f32 / cap as f32);
                gauge(draw, th.empty, "gregtech:gui/progressbar/boiler_water", o, GAUGES[1], d(0) as f32 / cap as f32);
                gauge(draw, th.empty, "gregtech:gui/progressbar/boiler_heat", o, GAUGES[2], d(2) as f32 / d(5).max(1) as f32);
                if !kind.solar() {
                    slot(draw, t, o, ASH, Some(if kind == Kind::Lava { th.block } else { th.dust }));
                }
                // The fuel bar (14 x 14, filled from the bottom).
                let [fx, fy] = if kind.solar() { [117.0, 45.0] } else { FUEL_BAR };
                draw.sprite(th.fuel, [0.0, 0.0, 14.0, 14.0], [o[0] + fx, o[1] + fy, 14.0, 14.0], None);
                let h = (14.0 * d(3) as f32 / 1000.0).round();
                if h > 0.0 {
                    draw.sprite(th.fuel, [0.0, 28.0 - h, 14.0, h], [o[0] + fx, o[1] + fy + 14.0 - h, 14.0, h], None);
                }
                if kind.coal() {
                    slot(draw, t, o, FUEL, Some(th.coal));
                } else if kind == Kind::Lava {
                    // The lava tank as a fluid slot (OVERLAY_FLUID_SLOT_IN).
                    slot(draw, t, o, FUEL, Some(th.input));
                    if d(4) > 0 {
                        draw.fluid("minecraft:lava", [o[0] + FUEL[0] + 1.0, o[1] + FUEL[1] + 1.0], 16.0);
                    }
                }
                draw.sprite(th.logo, [0.0, 0.0, 17.0, 17.0], [o[0] + 152.0, o[1] + 63.0, 17.0, 17.0], None);
                draw.text(&title, [o[0] + 7.0, o[1] + 6.0], th.text, false);
            })
            .with_tooltip(move |_host, frame, _slot, lines| {
                let at = frame.at;
                let d = |i: usize| frame.data.get(i).copied().unwrap_or(0);
                let inside = |x: f32, y: f32, w: f32, h: f32| at[0] >= x && at[0] < x + w && at[1] >= y && at[1] < y + h;
                let g = crate::coke_oven::group;
                let line = |k: &str, a: Vec<Text>| (Text::translate(k, a), u32::MAX);
                if inside(GAUGES[0], 25.0, 10.0, 54.0) {
                    lines.push(line("gregtech.gui.boiler.steam", vec![Text::literal(g(d(1))), Text::literal(g(cap))]));
                } else if inside(GAUGES[1], 25.0, 10.0, 54.0) {
                    lines.push(line("gregtech.gui.boiler.water", vec![Text::literal(g(d(0))), Text::literal(g(cap))]));
                } else if inside(GAUGES[2], 25.0, 10.0, 54.0) {
                    lines.push(line("gregtech.gui.boiler.heat", vec![Text::literal(g(d(2)))]));
                } else if kind == Kind::Lava && inside(FUEL[0], FUEL[1], 18.0, 18.0) {
                    lines.push(line("gregtech.gui.boiler.lava", vec![Text::literal(g(d(4))), Text::literal(g(cap))]));
                }
            }),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn steam_takes_water_per_160() {
        let mut b = Boiler::new(Kind::Bronze, 0);
        b.water = 1000;
        b.produce(60);
        // 60 L of steam: 0 water yet (the deficit is under 160 L), then 1 L once it is.
        assert_eq!(b.water, 1000);
        b.produce(60);
        b.produce(60);
        assert_eq!(b.water, 999);
        assert_eq!(b.steam, 180);
    }

    #[test]
    fn lazy_cooling_matches_ticking() {
        let mut a = Boiler::new(Kind::Bronze, 0);
        a.temp = 300;
        let mut b = a;
        for _ in 0..10_000 {
            a.calculate_cooldown();
        }
        b.cool(10_000);
        assert_eq!((a.temp, a.loss), (b.temp, b.loss));
    }

    #[test]
    fn solar_calcifies_to_the_minimum() {
        let mut b = Boiler::new(Kind::Solar, 0);
        b.temp = 200;
        assert_eq!(b.production(), 120);
        b.run_time = 1_080_000 + 540_000;
        assert_eq!(b.production(), 60);
        b.run_time = 3_000_000;
        assert_eq!(b.production(), 40);
        assert!(b.calcified());
    }

    #[test]
    fn ash_chances() {
        assert_eq!(ash_bound(0), 7);
        assert_eq!(ash_bound(1600), 3);
        assert_eq!(ash_bound(5000), 2);
    }
}
