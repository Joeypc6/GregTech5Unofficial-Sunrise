//! The coke oven (MTECokeOven, MTECokeOvenGui, CokeOvenRecipes).
//!
//! A 3x3x3 of coke oven bricks with a hollow centre and the controller front centre; any brick may be a coke oven
//! hatch (`hatch.rs`). Two slots (input 0, output 1) and a 64,000 L creosote tank. While formed it takes one recipe of
//! the `gregtech:coke_oven` map for its input when the output and the tank have room, counts its duration and then
//! adds the output and the fluid. Not formed: it stops counting and is inactive (the progress stays).
//!
//! Ticking (`machine.rs`): never per tick. A started recipe stores its timer once, puts its output in the hidden slot
//! 2 and its creosote under `mOutputFluids0`, and queues one block tick at its end; that tick wakes the oven for one
//! ticker run that finishes it and starts the next (the same tick, as GT5u) or goes idle.
//!
//! Automation: none on the controller itself (GT5u's `allowPutStack` admits only the hatches' unknown side; it lets
//! anything pull both slots, so hoppers may pull from the controller), the tank only through hatches and by a held
//! fluid container (right-click fills one container with 1,000 L when the tank holds that much, not in creative).
//! Active: smoke and flame in front of the controller (onRandomDisplayTick).
//!
//! Not ported: pollution (no pollution system yet), the furnace loop sound and the muffler button (GT's sound
//! resources are not in the port), the survival auto-build (StructureLib).

use crate::machine::{self, Tank, Timer, ACTIVE, FACING, MACHINE_PROPS};
use crate::recipes;
use crate::states::StateTable;
use crate::structure;
use crate::util::*;
use mod_api::*;

pub const ID: &str = "gregtech:coke_oven";
pub const MENU: &str = "gregtech:coke_oven";
pub const INPUT_SLOT: usize = 0;
pub const OUTPUT_SLOT: usize = 1;
/// The running recipe's output (mOutputItems[0]): hidden, not in the screen, the faces or the drops.
pub const PENDING_SLOT: usize = 2;
/// The slots the screen, the faces and the drops know.
pub const VISIBLE: usize = 2;
pub const SLOTS: usize = 3;
/// MTECokeOven.FLUID_CAPACITY.
pub const FLUID_CAPACITY: i32 = 64_000;
pub const CREOSOTE: &str = "gregtech:creosote";
/// The running recipe's fluid (mOutputFluids[0]), in the saved data.
const K_FLUID: &str = "mOutputFluids0";

pub static STATES: StateTable = StateTable::new(ID, MACHINE_PROPS);

/// The menu's data slots: progress (permille, as of the last ticker run; the screen computes it from the timer),
/// the tank's amount in two 15-bit halves, formed.
pub const DATA_SLOTS: usize = 4;

fn data(dim: &'static str, pos: Pos, permille: i32, formed: bool) -> [i32; DATA_SLOTS] {
    let a = machine::with_rt(dim, pos, |rt| rt.tank.amount.max(0));
    [permille, a & 0x7fff, a >> 15, i32::from(formed)]
}

/// One ticker run (the oven was woken: its end came, its slots, tank or structure changed): GT5u's
/// checkRecipeProgress and setActive(mMaxProgresstime > 0 && mMachine) for every tick it slept, at once.
pub fn server_tick(sub: &mut BlockEntityScope<'_>) {
    let Some((level, pos, state, handle, timer, held)) = sub.with_view(|v| {
        let fluid = get_c(v.nbt(), K_FLUID).map(|c| Tank::read(&c)).unwrap_or_default();
        (v.level(), v.position(), v.state(), v.handle(), Timer::read(v.nbt()), fluid)
    }) else {
        return;
    };
    let dim = level.dimension_id();
    let now = machine::now(&*sub.host(), level);
    crate::ledger::settle(sub.host());
    // GT5u's onPostTickServer: checkRecipeProgress with the old mMachine, then (on a 20-tick boundary) the new one.
    let (counted, formed) = structure::formed_at(dim, pos, now);
    let mut t = timer;
    let mut fluid = held.clone();
    let mut tank_changed = false;
    let mut slots_changed = false;
    if counted || formed {
        t.resume(now);
        let due = counted && t.counting() && now >= t.end();
        if due || !t.running() {
            let Some(mut slots) = sub.with_view(|v| std::array::from_fn::<_, SLOTS, _>(|i| v.item_slot(i as u32).and_then(|s| s.to_owned())))
            else {
                return;
            };
            let before = slots.clone();
            let host = sub.host();
            // Formed only from this boundary: GT5u looks for a recipe on the next tick.
            let mut at = if counted { now } else { now + 1 };
            if due {
                // addOutput, addOutputFluid.
                if let Some(out) = slots[PENDING_SLOT].take() {
                    machine::add_output(&*host, &mut slots[OUTPUT_SLOT], &out);
                }
                if !fluid.is_empty() {
                    machine::with_rt(dim, pos, |rt| {
                        if rt.tank.is_empty() {
                            rt.tank = fluid.clone();
                        } else if rt.tank.fluid == fluid.fluid {
                            rt.tank.amount = (rt.tank.amount + fluid.amount).min(FLUID_CAPACITY);
                        }
                    });
                    tank_changed = true;
                    fluid = Tank::default();
                }
                at = machine::chain_start(t.end(), 0, now);
                t = Timer::default();
            }
            if let Some((duration, f)) = start(&*host, dim, pos, &mut slots) {
                t = Timer::new(duration, at);
                fluid = f;
            }
            if slots != before {
                slots_changed = true;
                sub.with_view(|mut v| {
                    for i in 0..SLOTS {
                        if slots[i] != before[i] {
                            let _ = v.set_item_slot(i as u32, slots[i].clone());
                        }
                    }
                });
            }
        }
    }
    if !formed {
        t.pause(now);
    }
    let timer_changed = t != timer || fluid != held;
    let d = data(dim, pos, machine::permille(t.progress(now), t.max), formed);
    let has_output = sub.with_view(|mut v| {
        if timer_changed {
            t.write(&mut v);
            let _ = v.set_nbt(java(K_FLUID), (!fluid.is_empty()).then(|| Tag::Compound(fluid.write())));
        }
        v.set_data_slots(&d);
        v.item_slot(OUTPUT_SLOT as u32).is_some()
    });
    let host = sub.host();
    if timer_changed || slots_changed || tank_changed {
        machine::ticking(|| {
            let _ = handle.set_changed(host);
        });
    }
    if timer_changed {
        let _ = handle.sync(host);
    }
    if t.counting() {
        machine::schedule(host, level, pos, state, t.end() - now);
    }
    // Output to move: the output hatches push it once a second from their next scheduled tick.
    if has_output == Some(true) || machine::with_rt(dim, pos, |rt| !rt.tank.is_empty()) {
        for h in structure::hatches(dim, pos) {
            crate::hatch::kick(host, level, h);
        }
    }
    // Asleep in any case: its end, a change of its slots, tank or structure wakes it.
    machine::show(host, &STATES, level, pos, state, t.counting(), false);
}

/// The recipe part of checkRecipeProgress: find, check room, consume, start. The duration and the fluid it gives.
fn start(host: &dyn Host, dim: &'static str, pos: Pos, slots: &mut [Option<ItemStack>; SLOTS]) -> Option<(i32, Tank)> {
    let map = recipes::map(host, recipes::COKE_OVEN)?;
    let input = [slots[INPUT_SLOT].clone()];
    let r = map.find(&input)?;
    let recipe = &map.recipes[r];
    let out = recipe.outputs.first().cloned().flatten();
    if !machine::room_for(host, slots[OUTPUT_SLOT].as_ref(), out.as_ref()) {
        return None;
    }
    let tank = machine::with_rt(dim, pos, |rt| rt.tank.clone());
    if let (false, Some((f, n))) = (tank.is_empty(), recipe.fluid_outputs.first())
        && (tank.amount + n > FLUID_CAPACITY || tank.fluid != *f)
    {
        return None;
    }
    let mut taken = input;
    map.consume(r, &mut taken);
    slots[INPUT_SLOT] = taken[0].take();
    slots[PENDING_SLOT] = out;
    let fluid = recipe.fluid_outputs.first().map(|(f, n)| Tank { fluid: f.clone(), amount: *n }).unwrap_or_default();
    Some((recipe.duration, fluid))
}

/// The block entity is loaded (or placed): its tank, the table entry, a structure check, its timer moved over the
/// time its chunk was away, and its first scheduled tick.
pub fn on_load(sub: &mut BlockEntityScope<'_>) {
    machine::on_load(sub, structure::Kind::CokeOven, |dim, pos, permille, formed| data(dim, pos, permille, formed));
}

/// onRandomDisplayTick: a smoke and a flame particle in front of the active controller.
pub fn animate(host: &mut dyn ClientHost, pos: Pos, state: BlockState, random: &mut dyn RandomSource) {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = STATES.values(&lookup, state) else { return };
    if v[ACTIVE] != 1 {
        return;
    }
    let facing = STATES.props[FACING].1[v[FACING] as usize];
    front_particles(host, pos, facing, random);
}

/// The particles GT5u's coke oven and bricked blast furnace draw in front of their face (onRandomDisplayTick).
pub fn front_particles(host: &mut dyn ClientHost, pos: Pos, facing: &str, random: &mut dyn RandomSource) {
    let Some(keys) = crate::keys() else { return };
    let o = add(pos, step(facing));
    let (ox, oy, oz) = (f64::from(o[0]) + 0.5, f64::from(o[1]), f64::from(o[2]) + 0.5);
    let offset = -0.48;
    let horizontal = random.next_double() * 8.0 / 16.0 - 4.0 / 16.0;
    let y = oy + random.next_double() * 10.0 / 16.0 + 5.0 / 16.0;
    let (x, z) = match facing {
        "north" => (ox + horizontal, oz - offset),
        "south" => (ox + horizontal, oz + offset),
        "west" => (ox - offset, oz + horizontal),
        _ => (ox + offset, oz + horizontal),
    };
    let _ = host.add_particle(&ParticleOptions::simple(keys.smoke), [x, y, z], [0.0; 3]);
    let _ = host.add_particle(&ParticleOptions::simple(keys.flame), [x, y, z], [0.0; 3]);
}

/// onRightclick with a fluid container: fill it with 1,000 L of the tank (server). True when it filled one.
pub fn fill_container(host: &mut dyn ServerHost, click: &BlockClick<'_>) -> bool {
    let Some(p) = host.player(click.player) else { return false };
    let Some(level) = p.level(&*host) else { return false };
    let dim = level.dimension_id();
    crate::ledger::settle(host);
    if p.is_creative(&*host) == Some(true) || machine::with_rt(dim, click.pos, |rt| rt.tank.amount) < 1000 {
        return false;
    }
    fluid_util::interact_with_fluid_handler(host, p, click.hand, level, click.pos, None)
}

/// The controller's tank as a fluid handler: drained only with no side (a hatch or a held container), never filled
/// (MTECokeOven.drain: `side != UNKNOWN` gives nothing). A drain is journaled (`ledger::OVEN`): resource_util's
/// probing extract, rolled back, gives its creosote back instead of draining it twice.
pub struct ControllerFluids {
    pub level: LevelRef,
    pub pos: Pos,
}

impl ResourceHandler<FluidResource> for ControllerFluids {
    fn size(&self, _host: &mut dyn ServerHost) -> usize {
        1
    }

    fn resource(&self, host: &mut dyn ServerHost, index: usize) -> Option<FluidResource> {
        crate::ledger::settle_node(host, (self.level.dimension_id(), self.pos));
        let t = machine::with_rt(self.level.dimension_id(), self.pos, |rt| rt.tank.clone());
        if index != 0 || t.is_empty() {
            return None;
        }
        let key = host.fluid_key(&t.fluid)?;
        Some(FluidResource::of(&FluidStack::new(key, 1)))
    }

    fn amount(&self, host: &mut dyn ServerHost, index: usize) -> u32 {
        crate::ledger::settle_node(host, (self.level.dimension_id(), self.pos));
        if index != 0 {
            return 0;
        }
        machine::with_rt(self.level.dimension_id(), self.pos, |rt| rt.tank.amount.max(0) as u32)
    }

    fn capacity(&self, _host: &mut dyn ServerHost, index: usize, _resource: Option<&FluidResource>) -> u32 {
        if index == 0 { FLUID_CAPACITY as u32 } else { 0 }
    }

    fn is_valid(&self, _host: &mut dyn ServerHost, _index: usize, _resource: &FluidResource) -> bool {
        false
    }

    fn insert_at(&self, _host: &mut dyn ServerHost, _tx: &TransactionContext, _index: usize, _resource: &FluidResource, _amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        Ok(0)
    }

    fn extract_at(&self, host: &mut dyn ServerHost, tx: &TransactionContext, index: usize, resource: &FluidResource, amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        if !host.transaction_matches(Some(tx)) {
            return Err(TransactionError::InvalidContext);
        }
        if index != 0 || amount == 0 {
            return Ok(0);
        }
        let Some(fluid) = resource.fluid().key().and_then(|k| k.id(&*host)).map(str::to_owned) else { return Ok(0) };
        let dim = self.level.dimension_id();
        crate::ledger::settle_node(host, (dim, self.pos));
        let n = machine::with_rt(dim, self.pos, |rt| {
            if rt.tank.is_empty() || rt.tank.fluid != fluid {
                return 0;
            }
            let n = (amount.min(i32::MAX as u32) as i32).min(rt.tank.amount);
            rt.tank.amount -= n;
            n
        });
        if n > 0 {
            crate::ledger::record(host, (dim, self.pos), crate::ledger::OVEN, -i64::from(n), None);
            // Room in the tank again: the oven may start the recipe it was waiting for.
            machine::wake(host, &STATES, self.level, self.pos);
            if let Some(e) = host.block_entity(self.level, self.pos) {
                let _ = e.set_changed(host);
            }
        }
        Ok(n.max(0) as u32)
    }
}

// ---- The screen (MTECokeOvenGui on the coke oven theme: 176x166, the row of input, arrow, output and tank).

const BG: &str = "gregtech:gui/background/coke_oven";
const SLOT: &str = "gregtech:gui/slot/item_primitive";
const FURNACE: &str = "gregtech:gui/overlay_slot/furnace_primitive";
const COAL: &str = "gregtech:gui/overlay_slot/coke_oven_coal";
const ARROW: &str = "gregtech:gui/progressbar/arrow_bbf";
const TANK_BG: &str = "gregtech:gui/overlay_slot/coke_oven_fluid_slot";
const GAUGE: &str = "gregtech:gui/overlay_slot/coke_oven_fluid_slot_gauge";
const LOGO: &str = "gregtech:gui/picture/gt_logo_17x17_transparent_gray";
/// The primitive theme's text colour.
pub const TEXT: u32 = 0xFFFA_FAFF;

/// The row: input (52,41), arrow (78,41), output (106,41), tank (142,23) 18x54.
const INPUT_AT: [f32; 2] = [52.0, 41.0];
const ARROW_AT: [f32; 2] = [78.0, 41.0];
const OUTPUT_AT: [f32; 2] = [106.0, 41.0];
const TANK_AT: [f32; 4] = [142.0, 23.0, 18.0, 54.0];

/// The player inventory's slot frames on a GT panel (vanilla's places).
pub fn draw_inventory(draw: &mut dyn DrawContext, o: [f32; 2]) {
    for r in 0..3 {
        for c in 0..9 {
            slot(draw, o, [7.0 + 18.0 * c as f32, 83.0 + 18.0 * r as f32], None);
        }
    }
    for c in 0..9 {
        slot(draw, o, [7.0 + 18.0 * c as f32, 141.0], None);
    }
}

/// A primitive slot frame and its overlay icon.
pub fn slot(draw: &mut dyn DrawContext, o: [f32; 2], at: [f32; 2], overlay: Option<&str>) {
    draw.sprite(SLOT, [0.0, 0.0, 18.0, 18.0], [o[0] + at[0], o[1] + at[1], 18.0, 18.0], None);
    if let Some(ov) = overlay {
        draw.sprite(ov, [0.0, 0.0, 18.0, 18.0], [o[0] + at[0], o[1] + at[1], 18.0, 18.0], None);
    }
}

/// GTProgressWidget with PROGRESSBAR_ARROW_BBF: the empty arrow, then the full one revealed left to right.
pub fn arrow(draw: &mut dyn DrawContext, o: [f32; 2], at: [f32; 2], permille: i32) {
    draw.sprite(ARROW, [0.0, 0.0, 20.0, 18.0], [o[0] + at[0], o[1] + at[1], 20.0, 18.0], None);
    let w = (20.0 * permille.clamp(0, 1000) as f32 / 1000.0).floor();
    if w > 0.0 {
        draw.sprite(ARROW, [0.0, 18.0, w, 18.0], [o[0] + at[0], o[1] + at[1], w, 18.0], None);
    }
}

pub fn logo(draw: &mut dyn DrawContext, o: [f32; 2], at: [f32; 2]) {
    draw.sprite(LOGO, [0.0, 0.0, 17.0, 17.0], [o[0] + at[0], o[1] + at[1], 17.0, 17.0], None);
}

fn amount(frame: &MenuScreenFrame<'_>) -> i32 {
    let d = |i: usize| frame.data.get(i).copied().unwrap_or(0);
    (d(1) & 0x7fff) | (d(2) << 15)
}

pub fn screen(host: &dyn ClientHost, open: MenuScreenOpen<'_>) -> Option<MenuScreen> {
    if open.menu != MENU {
        return None;
    }
    let title = open.title.map(|t| host.text_string(t)).unwrap_or_default();
    let incomplete = host.text_string(&Text::translate("gregtech.gui.incomplete_structure", Vec::new()));
    let item = |at: [f32; 2]| Some(ScreenSlot { position: [at[0] + 1.0, at[1] + 1.0], no_item_icon: None, ..Default::default() });
    let layout = MenuScreenLayout {
        width: 176.0,
        height: 166.0,
        // The pending output (slot 2) stays hidden.
        slots: vec![item(INPUT_AT), item(OUTPUT_AT), None],
        inventory_x: 8.0,
        inventory_y: 84.0,
        title_label: None,
        inventory_label: None,
        own_labels: true,
        own_background: true,
        ..MenuScreenLayout::default()
    };
    let pos = open.pos;
    let mut progress = (i64::MIN, 0);
    Some(
        MenuScreen::new(layout)
            .with_draw(move |host, frame, draw| {
                let o = frame.origin;
                draw.sprite(BG, [0.0, 0.0, 176.0, 166.0], [o[0], o[1], 176.0, 166.0], None);
                draw_inventory(draw, o);
                slot(draw, o, INPUT_AT, Some(FURNACE));
                slot(draw, o, OUTPUT_AT, Some(COAL));
                let p = machine::client_permille(host, pos, &mut progress).unwrap_or_else(|| frame.data.first().copied().unwrap_or(0));
                arrow(draw, o, ARROW_AT, p);
                // The tank: its background, the creosote from the bottom, the gauge over it.
                let [x, y, w, h] = TANK_AT;
                draw.sprite(TANK_BG, [0.0, 0.0, 18.0, 50.0], [o[0] + x, o[1] + y, w, h], None);
                let fill = ((amount(&frame) as f32 / FLUID_CAPACITY as f32) * (h - 2.0)).round();
                let bottom = o[1] + y + h - 1.0;
                let mut drawn = 0.0;
                while drawn + 16.0 <= fill {
                    draw.fluid(CREOSOTE, [o[0] + x + 1.0, bottom - drawn - 16.0], 16.0);
                    drawn += 16.0;
                }
                if drawn < fill {
                    // The last square laid with its top at the surface; below 16 it reaches under the tank, where
                    // the tank's frame is drawn back.
                    draw.fluid(CREOSOTE, [o[0] + x + 1.0, bottom - fill], 16.0);
                    if fill < 16.0 {
                        let under = 16.0 - fill;
                        draw.sprite(TANK_BG, [0.0, 49.0, 18.0, 1.0], [o[0] + x, bottom, 18.0, 1.0], None);
                        draw.sprite(BG, [x, y + h, 18.0, under - 1.0], [o[0] + x, bottom + 1.0, 18.0, under - 1.0], None);
                    }
                }
                draw.sprite(GAUGE, [0.0, 0.0, 18.0, 54.0], [o[0] + x, o[1] + y, w, h], None);
                logo(draw, o, [8.0, 63.0]);
                draw.text(&title, [o[0] + 7.0, o[1] + 6.0], TEXT, false);
                if frame.data.get(3).copied() == Some(0) {
                    draw.text(&incomplete, [o[0] + 7.0, o[1] + 16.0], 0xFFFF_5555, false);
                }
            })
            .with_tooltip(|_host, frame, _slot, lines| {
                let at = frame.at;
                let [x, y, w, h] = TANK_AT;
                if at[0] >= x && at[0] < x + w && at[1] >= y && at[1] < y + h {
                    let a = amount(&frame);
                    if a > 0 {
                        lines.push((Text::translate("fluid_type.gregtech.creosote", Vec::new()), u32::MAX));
                    }
                    lines.push((
                        Text::translate("gregtech.gui.fluid_amount", vec![Text::literal(group(a)), Text::literal(group(FLUID_CAPACITY))]),
                        u32::MAX,
                    ));
                }
            }),
    )
}

/// 64000 -> "64,000".
pub fn group(n: i32) -> String {
    let s = n.abs().to_string();
    let mut out = String::new();
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i) % 3 == 0 {
            out.push(',');
        }
        out.push(c);
    }
    if n < 0 { format!("-{out}") } else { out }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grouping_and_the_tank_halves() {
        assert_eq!(group(64_000), "64,000");
        assert_eq!(group(500), "500");
        let (dim, pos) = ("gregtech:test_tank", [0, 0, 0]);
        machine::with_rt(dim, pos, |rt| rt.tank = Tank { fluid: CREOSOTE.into(), amount: 64_000 });
        let d = data(dim, pos, 1000, true);
        assert_eq!((d[1] & 0x7fff) | (d[2] << 15), 64_000);
        assert!(d.iter().all(|v| *v <= i32::from(i16::MAX)));
    }
}
