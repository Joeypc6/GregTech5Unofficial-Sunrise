//! The coke oven hatch (MTEHatchCokeOven): a coke oven brick that lets pipes and hoppers reach the controllers it is
//! part of.
//!
//! Modes (state `mode`, cycled by right-clicking it with a GT screwdriver, which wears by 1 point): Input (items
//! put in through the hatch's front go to the controller's input slot), Output Items (the output slot can be pulled
//! from any side, and once a second the hatch pushes it out of its front), Output Fluids (once a second it pushes up
//! to 1,000 L of the tank into the fluid handler in front).
//!
//! No ticker per tick: an output hatch with something to push (its controllers' output slot or tank) has a block
//! tick queued on the game's whole seconds (`kick`: by its controller when that has output, when its mode becomes an
//! output, on load). The tick wakes it (state `awake`, quietly) for one ticker run that pushes, queues the next
//! second's tick while there is more, and sleeps.
//!
//! A hatch shared by several ovens (wall sharing) works for one of them each second, in turn (GT5u's
//! `nextActiveController`). Differences: an input hatch, which never ticks, always fills the first oven it joined;
//! an Output Fluids hatch also lets pipes pull from the tank (GT5u's only pushes).

use crate::coke_oven::{self, ControllerFluids};
use crate::machine;
use crate::states::StateTable;
use crate::structure;
use crate::util::*;
use mod_api::*;
use std::collections::HashMap;
use std::sync::Mutex;

pub const ID: &str = "gregtech:coke_oven_hatch";
pub const FACING: usize = 0;
pub const MODE: usize = 1;
pub const AWAKE: usize = 2;
pub const MODES: [&str; 3] = ["input", "output_item", "output_fluid"];
pub static STATES: StateTable = StateTable::new(
    ID,
    &[("facing", &["down", "up", "north", "south", "west", "east"]), ("mode", &MODES), ("awake", &["false", "true"])],
);
/// FLUID_TRANSFER_RATE, litres a second.
const FLUID_TRANSFER_RATE: u32 = 1_000;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Mode {
    Input,
    OutputItem,
    OutputFluid,
}

/// The hatch's (facing, mode) from its state.
pub fn read(lookup: &dyn Fn(&str) -> Option<BlockState>, state: BlockState) -> Option<(&'static str, Mode)> {
    let v = STATES.values(lookup, state)?;
    let mode = match v[MODE] {
        0 => Mode::Input,
        1 => Mode::OutputItem,
        _ => Mode::OutputFluid,
    };
    Some((STATES.props[FACING].1[v[FACING] as usize], mode))
}

/// Each output hatch's turn among its controllers (controllerIndex).
static TURN: Mutex<Option<HashMap<(&'static str, Pos), usize>>> = Mutex::new(None);

/// The controller this hatch works for now (activeController).
fn active(dim: &'static str, pos: Pos) -> Option<Pos> {
    let list = structure::controllers_of(dim, pos);
    if list.is_empty() {
        return None;
    }
    let i = TURN.lock().unwrap_or_else(|e| e.into_inner()).get_or_insert_with(HashMap::new).get(&(dim, pos)).copied().unwrap_or(0);
    list.get(i % list.len()).copied()
}

fn next_turn(dim: &'static str, pos: Pos) {
    let n = structure::controllers_of(dim, pos).len().max(1);
    let mut t = TURN.lock().unwrap_or_else(|e| e.into_inner());
    let e = t.get_or_insert_with(HashMap::new).entry((dim, pos)).or_insert(0);
    *e = (*e + 1) % n;
}

/// The placement state: facing away from the placer (any of the six sides), Input.
pub fn placement(level: &dyn LevelHost, yaw: f32, pitch: f32) -> Option<BlockState> {
    let lookup = |n: &str| level.block_state_id(n);
    STATES.state(&lookup, &[STATES.index(FACING, facing_from_look(yaw, pitch)), 0, 0])
}

/// onScrewdriverRightClick: the next mode, and its chat line.
pub fn cycle(host: &mut dyn ServerHost, click: &BlockClick<'_>) -> InteractionResult {
    let Some(p) = host.player(click.player) else { return InteractionResult::Fail };
    let Some(level) = p.level(&*host) else { return InteractionResult::Fail };
    let Some(state) = level.block_state(&*host, click.pos) else { return InteractionResult::Fail };
    let lookup = |n: &str| host.block_state_id(n);
    let Some(v) = STATES.values(&lookup, state).map(<[u8]>::to_vec) else { return InteractionResult::Pass };
    let next = (v[MODE] + 1) % 3;
    let Some(new) = STATES.state(&lookup, &[v[FACING], next, v[AWAKE]]) else { return InteractionResult::Fail };
    let _ = level.set_block(host, click.pos, new, BlockUpdateFlags::CLIENTS);
    let _ = p.tell(host, Text::translate(format!("gregtech.coke_oven_hatch.mode.{}", MODES[next as usize]), Vec::new()));
    kick(host, level, click.pos);
    InteractionResult::Success
}

/// Queue an output hatch's next push tick, on the game's next whole second (GT5u pushes every 20th tick). Nothing
/// for an input hatch; vanilla merges repeats.
pub fn kick(host: &mut dyn ServerHost, level: LevelRef, pos: Pos) {
    let Some(state) = level.block_state(&*host, pos) else { return };
    let lookup = |n: &str| host.block_state_id(n);
    if !matches!(read(&lookup, state), Some((_, Mode::OutputItem | Mode::OutputFluid))) {
        return;
    }
    let now = machine::now(&*host, level);
    machine::schedule(host, level, pos, state, 20 - now.rem_euclid(20));
}

/// Whether any of the hatch's controllers has something for it to push.
fn has_more(host: &dyn Host, level: LevelRef, dim: &'static str, pos: Pos, mode: Mode) -> bool {
    structure::controllers_of(dim, pos).into_iter().any(|c| match mode {
        Mode::Input => false,
        Mode::OutputItem => host
            .block_entity(level, c)
            .is_some_and(|e| matches!(e.item_slot(host, coke_oven::OUTPUT_SLOT as u32), Ok(Some(_)))),
        Mode::OutputFluid => machine::with_rt(dim, c, |rt| !rt.tank.is_empty()),
    })
}

/// onPostTick's once-a-second work for an output hatch (one ticker run, woken by its push tick): the active
/// controller's transfer, the next controller's turn, the next second's tick while there is more, then asleep.
pub fn server_tick(sub: &mut BlockEntityScope<'_>) {
    let Some((level, pos, state)) = sub.with_view(|v| (v.level(), v.position(), v.state())) else { return };
    let host = sub.host();
    let dim = level.dimension_id();
    let found = {
        let lookup = |n: &str| host.block_state_id(n);
        read(&lookup, state)
    };
    if let Some((facing, mode)) = found.filter(|(_, m)| *m != Mode::Input) {
        if let Some(ctrl) = active(dim, pos) {
            let front = add(pos, step(facing));
            let into = Some(direction(opposite(facing)));
            let moved = match mode {
                Mode::Input => 0,
                // GTItemTransfer.outOfMachine: the output slot into the inventory in front, up to a stack.
                Mode::OutputItem => match level.capability(host, &ITEMS, front, into) {
                    Some(to) => {
                        let from = HatchItems { level, pos, side: None };
                        resource_util::move_resources(host, &from as &dyn ResourceHandler<ItemResource>, &to, |_| true, 64, None).unwrap_or(0)
                    }
                    None => 0,
                },
                Mode::OutputFluid => match level.capability(host, &FLUIDS, front, into) {
                    Some(to) => {
                        let from = ControllerFluids { level, pos: ctrl };
                        resource_util::move_resources(host, &from as &dyn ResourceHandler<FluidResource>, &to, |_| true, FLUID_TRANSFER_RATE, None)
                            .unwrap_or(0)
                    }
                    None => 0,
                },
            };
            next_turn(dim, pos);
            // The move's own probe, rolled back, is put back before anything reads the tank again.
            crate::ledger::settle(host);
            if moved > 0 {
                machine::wake(host, &coke_oven::STATES, level, ctrl);
            }
        }
        if has_more(&*host, level, dim, pos, mode) {
            machine::schedule(host, level, pos, state, 20);
        }
    }
    machine::sleep(host, &STATES, level, pos, state);
}

/// The hatch's item handler (getSizeInventory, getAccessibleSlotsFromSide, canInsertItem, canExtractItem): the
/// active controller's input slot (Input) or output slot (Output Items); nothing in Output Fluids or without a
/// controller.
pub struct HatchItems {
    pub level: LevelRef,
    pub pos: Pos,
    pub side: Option<Direction>,
}

impl HatchItems {
    /// (controller, its slot, may insert).
    fn reach(&self, host: &dyn Host) -> Option<(BlockEntityRef, usize, bool)> {
        let state = self.level.block_state(host, self.pos)?;
        let lookup = |n: &str| host.block_state_id(n);
        let (facing, mode) = read(&lookup, state)?;
        let ctrl = active(self.level.dimension_id(), self.pos)?;
        let entity = host.block_entity(self.level, ctrl)?;
        match mode {
            // canInsertItem: only through the front.
            Mode::Input => Some((entity, coke_oven::INPUT_SLOT, self.side.is_none_or(|s| s == direction(facing)))),
            Mode::OutputItem => Some((entity, coke_oven::OUTPUT_SLOT, false)),
            Mode::OutputFluid => None,
        }
    }
}

impl ResourceHandler<ItemResource> for HatchItems {
    fn size(&self, host: &mut dyn ServerHost) -> usize {
        usize::from(self.reach(&*host).is_some())
    }

    fn resource(&self, host: &mut dyn ServerHost, index: usize) -> Option<ItemResource> {
        let (e, slot, _) = self.reach(&*host).filter(|_| index == 0)?;
        e.item_slot(&*host, slot as u32).ok().flatten().as_ref().map(ItemResource::of)
    }

    fn amount(&self, host: &mut dyn ServerHost, index: usize) -> u32 {
        let Some((e, slot, _)) = self.reach(&*host).filter(|_| index == 0) else { return 0 };
        e.item_slot(&*host, slot as u32).ok().flatten().map_or(0, |s| s.count())
    }

    fn capacity(&self, host: &mut dyn ServerHost, index: usize, resource: Option<&ItemResource>) -> u32 {
        if index != 0 || self.reach(&*host).is_none() {
            return 0;
        }
        resource.map_or(64, |r| host.max_stack_size(r.item()).unwrap_or(64))
    }

    fn insert_at(&self, host: &mut dyn ServerHost, tx: &TransactionContext, index: usize, resource: &ItemResource, amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        let Some((e, slot, may)) = self.reach(&*host) else { return Ok(0) };
        if index != 0 || !may || amount == 0 {
            return Ok(0);
        }
        let stack = resource.as_stack();
        let limit = host.max_stack_size(stack.item()).unwrap_or(64);
        let held = e.item_slot(&*host, slot as u32).ok().flatten();
        let (have, room) = match held.as_ref() {
            Some(h) if !h.is_stackable_with(stack) => return Ok(0),
            Some(h) => (h.count(), limit.saturating_sub(h.count())),
            None => (0, limit),
        };
        let n = room.min(amount);
        let Some(next) = resource.to_stack(have + n).filter(|_| n > 0) else { return Ok(0) };
        if !matches!(e.set_item_slot(host, tx, slot as u32, Some(next)), Ok(true)) {
            return Ok(0);
        }
        // The oven's input changed: wake it (setChanged notifies its contents_changed).
        let _ = e.set_changed(host);
        Ok(n)
    }

    fn extract_at(&self, host: &mut dyn ServerHost, tx: &TransactionContext, index: usize, resource: &ItemResource, amount: u32) -> Result<u32, TransactionError<Overanswered>> {
        let Some((e, slot, _)) = self.reach(&*host) else { return Ok(0) };
        if index != 0 || amount == 0 {
            return Ok(0);
        }
        let Some(held) = e.item_slot(&*host, slot as u32).ok().flatten() else { return Ok(0) };
        if !resource.matches(&held) {
            return Ok(0);
        }
        let n = held.count().min(amount);
        let rest = if n == held.count() { None } else { resource.to_stack(held.count() - n) };
        if !matches!(e.set_item_slot(host, tx, slot as u32, rest), Ok(true)) {
            return Ok(0);
        }
        let _ = e.set_changed(host);
        Ok(n)
    }
}

/// The hatch's fluid handler: Output Fluids mode only, the active controller's tank (drain only).
pub fn fluids(level: &dyn LevelHost, at: BlockSide, state: BlockState) -> Option<ControllerFluids> {
    let lookup = |n: &str| level.block_state_id(n);
    let (_, mode) = read(&lookup, state)?;
    if mode != Mode::OutputFluid {
        return None;
    }
    let ctrl = active(at.level.dimension_id(), at.pos)?;
    Some(ControllerFluids { level: at.level, pos: ctrl })
}
