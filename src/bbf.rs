//! The bricked blast furnace (MTEBrickedBlastFurnace, MTEBrickedBlastFurnaceGui, `primitiveBlastRecipes`).
//!
//! 3 wide, 4 tall, 3 deep of firebricks with a lava-or-air core and an open top centre; the controller front centre
//! of the second layer. Three input slots (0..=2) and three outputs (3..=5), no automation (allowPullStack and
//! allowPutStack are false): everything goes through its screen. While formed it takes the first
//! `gregtech:primitive_blast` recipe its inputs cover when every output fits, counts its duration and adds the
//! recipe's outputs (all of them: GT5u's BBF never rolls output chances). Active, it keeps the two core cells lava
//! (setting lava where it finds air); inactive, it takes its lava out again. Active: smoke and flame in front, large
//! smoke rising from the core every tick (client).
//!
//! Ticking (`machine.rs`): never per tick. A started recipe stores its timer once and puts its outputs in the hidden
//! slots 6..=8; one block tick at its end wakes the furnace for one ticker run that adds them and starts the next
//! (counting from the following tick, as GT5u checks the recipe the tick after one finishes). The core's lava is
//! set and taken out on those runs only (GT5u re-sets it every tick: lava taken out while it works comes back at
//! the next start or finish, not at once).
//!
//! Not ported: pollution, the fire loop sound, the "steel" achievement, covers.

use crate::machine::{self, Timer, ACTIVE, FACING, MACHINE_PROPS};
use crate::recipes;
use crate::states::StateTable;
use crate::structure;
use crate::util::*;
use mod_api::*;

pub const ID: &str = "gregtech:bricked_blast_furnace";
pub const MENU: &str = "gregtech:bricked_blast_furnace";
pub const INPUT_SLOTS: usize = 3;
pub const OUTPUT_SLOTS: usize = 3;
/// The slots the screen and the drops know.
pub const VISIBLE: usize = INPUT_SLOTS + OUTPUT_SLOTS;
/// The running recipe's outputs (mOutputItems), hidden.
pub const PENDING: usize = VISIBLE;
pub const SLOTS: usize = VISIBLE + OUTPUT_SLOTS;
pub const DATA_SLOTS: usize = 2;

pub static STATES: StateTable = StateTable::new(ID, MACHINE_PROPS);

/// The core: the block behind the controller and the one above it.
fn core(pos: Pos, facing: &str) -> [Pos; 2] {
    let back = add(pos, step(opposite(facing)));
    [back, add(back, [0, 1, 0])]
}

fn data(permille: i32, formed: bool) -> [i32; DATA_SLOTS] {
    [permille, i32::from(formed)]
}

/// One ticker run (woken: its end came, its slots or structure changed): onPostTick's structure gate, progress or
/// checkRecipe, setActive and the lava, for every tick it slept, at once.
pub fn server_tick(sub: &mut BlockEntityScope<'_>) {
    let Some((level, pos, state, handle, timer)) = sub.with_view(|v| (v.level(), v.position(), v.state(), v.handle(), Timer::read(v.nbt())))
    else {
        return;
    };
    let dim = level.dimension_id();
    let now = machine::now(&*sub.host(), level);
    let formed = structure::formed(dim, pos);
    // GT5u checks before the progress: a change on this tick counts from the tick before.
    let since = if structure::changed_at(dim, pos, now) { now - 1 } else { now };
    let mut t = timer;
    let mut slots_changed = false;
    if !formed {
        t.pause(since);
    } else {
        t.resume(since);
        let due = t.counting() && now >= t.end();
        if due || !t.running() {
            let Some(mut slots) = sub.with_view(|v| std::array::from_fn::<_, SLOTS, _>(|i| v.item_slot(i as u32).and_then(|s| s.to_owned())))
            else {
                return;
            };
            let before = slots.clone();
            let host = sub.host();
            let mut at = now;
            if due {
                // addOutputProducts.
                for i in 0..OUTPUT_SLOTS {
                    if let Some(out) = slots[PENDING + i].take() {
                        machine::add_output(&*host, &mut slots[INPUT_SLOTS + i], &out);
                    }
                }
                at = machine::chain_start(t.end(), 1, now);
                t = Timer::default();
            }
            if let Some(duration) = check_recipe(&*host, &mut slots) {
                t = Timer::new(duration, at);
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
    let timer_changed = t != timer;
    let d = data(machine::permille(t.progress(now), t.max), formed);
    sub.with_view(|mut v| {
        if timer_changed {
            t.write(&mut v);
        }
        v.set_data_slots(&d);
    });
    let host = sub.host();
    let active = t.counting();
    if lava(host, level, pos, state, active) {
        // mUpdate = 1.
        structure::lava_changed(dim, pos, now);
    }
    if timer_changed || slots_changed {
        machine::ticking(|| {
            let _ = handle.set_changed(host);
        });
    }
    if timer_changed {
        let _ = handle.sync(host);
    }
    if active {
        machine::schedule(host, level, pos, state, t.end() - now);
    }
    machine::show(host, &STATES, level, pos, state, active, false);
}

/// checkRecipe: the first recipe the three inputs cover, if every output fits its slot; consumes the inputs and
/// holds the outputs in the hidden slots. Its duration.
fn check_recipe(host: &dyn Host, slots: &mut [Option<ItemStack>; SLOTS]) -> Option<i32> {
    let map = recipes::map(host, recipes::PRIMITIVE_BLAST)?;
    let mut inputs: [Option<ItemStack>; INPUT_SLOTS] = std::array::from_fn(|i| slots[i].clone());
    let r = map.find(&inputs)?;
    let recipe = &map.recipes[r];
    for i in 0..OUTPUT_SLOTS {
        if !machine::room_for(host, slots[INPUT_SLOTS + i].as_ref(), recipe.outputs.get(i).and_then(Option::as_ref)) {
            return None;
        }
    }
    map.consume(r, &mut inputs);
    slots[..INPUT_SLOTS].clone_from_slice(&inputs);
    for i in 0..OUTPUT_SLOTS {
        slots[PENDING + i] = recipe.outputs.get(i).cloned().flatten();
    }
    Some(recipe.duration)
}

/// The core's lava: set where air while active, taken out (only lava, as GT5u checks `Blocks.lava`) while not.
/// True when it set or took out any.
fn lava(host: &mut dyn ServerHost, level: LevelRef, pos: Pos, state: BlockState, active: bool) -> bool {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(facing) = STATES.value(&lookup, state, FACING) else { return false };
    let Some(keys) = structure::KEYS.get() else { return false };
    // Blocks.lava with meta 1 and flag 2: a lava block that doesn't flow (no onPlace, no neighbour updates).
    let (Some(lava), Some(air)) = (host.block_state_id("minecraft:lava[level=1]"), host.block_state_id("minecraft:air")) else { return false };
    let flags = BlockUpdateFlags::from_bits_retain(BlockUpdateFlags::CLIENTS.bits() | BlockUpdateFlags::SKIP_ON_PLACE.bits());
    let mut changed = false;
    for p in core(pos, facing) {
        let Some(here) = level.block_state(&*host, p) else { continue };
        if active {
            if host.block_states().is_air(here) == Some(true) {
                changed |= level.set_block(host, p, lava, flags).unwrap_or(false);
            }
        } else if here.block() == keys.lava {
            changed |= level.set_block(host, p, air, BlockUpdateFlags::CLIENTS).unwrap_or(false);
        }
    }
    changed
}

pub fn on_load(sub: &mut BlockEntityScope<'_>) {
    // GT5u's mUpdate = 5: the first check on its 6th update after load.
    machine::on_load(sub, structure::Kind::BrickedBlastFurnace, |_, _, permille, formed| data(permille, formed));
}

/// The client tick while active: a large smoke particle rising from the core.
pub fn client_tick(sub: &mut BlockEntityClientScope<'_>) {
    let Some((pos, state)) = sub.with_view(|v| (v.position(), v.state())) else { return };
    let host = sub.host();
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = STATES.values(&lookup, state) else { return };
    if v[ACTIVE] != 1 {
        return;
    }
    let facing = STATES.props[FACING].1[v[FACING] as usize];
    let Some(keys) = crate::keys() else { return };
    let [lx, ly, lz] = core(pos, facing)[0];
    let (rx, rz) = (crate::client_random(), crate::client_random());
    let _ = host.add_particle(&ParticleOptions::simple(keys.large_smoke), [f64::from(lx) + rx, f64::from(ly), f64::from(lz) + rz], [0.0, 0.3, 0.0]);
}

pub fn animate(host: &mut dyn ClientHost, pos: Pos, state: BlockState, random: &mut dyn RandomSource) {
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = STATES.values(&lookup, state) else { return };
    if v[ACTIVE] != 1 {
        return;
    }
    let facing = STATES.props[FACING].1[v[FACING] as usize];
    crate::coke_oven::front_particles(host, pos, facing, random);
}

// ---- The screen (MTEBrickedBlastFurnaceGui on the primitive theme).

const BG: &str = "gregtech:gui/background/primitive";
const INGOT: &str = "gregtech:gui/overlay_slot/ingot_primitive";
const DUST: &str = "gregtech:gui/overlay_slot/dust_primitive";
const FURNACE: &str = "gregtech:gui/overlay_slot/furnace_primitive";
/// The inputs in a column at (33,15), the outputs in a row at (85,24), the arrow at (58,24).
const INPUT_AT: [[f32; 2]; 3] = [[33.0, 15.0], [33.0, 33.0], [33.0, 51.0]];
const OUTPUT_AT: [[f32; 2]; 3] = [[85.0, 24.0], [103.0, 24.0], [121.0, 24.0]];
const INPUT_ICON: [&str; 3] = [INGOT, DUST, FURNACE];
const OUTPUT_ICON: [&str; 3] = [INGOT, DUST, DUST];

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
        // The pending outputs (slots 6..=8) stay hidden.
        slots: INPUT_AT.iter().chain(OUTPUT_AT.iter()).map(|&at| item(at)).chain([None, None, None]).collect(),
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
    Some(MenuScreen::new(layout).with_draw(move |host, frame, draw| {
        let o = frame.origin;
        draw.sprite(BG, [0.0, 0.0, 176.0, 166.0], [o[0], o[1], 176.0, 166.0], None);
        crate::coke_oven::draw_inventory(draw, o);
        for i in 0..3 {
            crate::coke_oven::slot(draw, o, INPUT_AT[i], Some(INPUT_ICON[i]));
            crate::coke_oven::slot(draw, o, OUTPUT_AT[i], Some(OUTPUT_ICON[i]));
        }
        let p = machine::client_permille(host, pos, &mut progress).unwrap_or_else(|| frame.data.first().copied().unwrap_or(0));
        crate::coke_oven::arrow(draw, o, [58.0, 24.0], p);
        crate::coke_oven::logo(draw, o, [152.0, 63.0]);
        draw.text(&title, [o[0] + 7.0, o[1] + 4.0], crate::coke_oven::TEXT, false);
        if frame.data.get(1).copied() == Some(0) {
            draw.text(&incomplete, [o[0] + 7.0, o[1] + 72.0], 0xFFFF_5555, false);
        }
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_core_is_behind_the_controller() {
        assert_eq!(core([0, 64, 0], "north"), [[0, 64, 1], [0, 65, 1]]);
        assert_eq!(core([0, 64, 0], "east"), [[-1, 64, 0], [-1, 65, 0]]);
    }
}
