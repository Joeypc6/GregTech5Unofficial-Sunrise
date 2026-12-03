//! Other mods' fluid transfers into and out of our own tables (GT5u's IFluidHandler.fill / drain on boilers, steam
//! machines, pipes and the coke oven), kept by the game's transaction journal.
//!
//! The hot state stays in the table (no NBT, no allocation per tick). A handler call changes the table at once and
//! writes the same change into a journaled block-entity attachment, the node's ledger (`gregtech:fluid_ledger`, session
//! only). The table always holds what our own code last saw plus `applied` (the ledger as we last read it): when the
//! journal rolls the ledger back (an aborted probe, a refused move, an outer transaction aborting), the difference is
//! put back into the table the next time the node is settled: at the next handler call on it (inside the caller's
//! transaction: the ledger then shows what the journal kept), at the start of our own ticks and pipe rounds, and at the
//! end of the tick (a 0-tick server task). A settle outside any transaction is final: ledger and `applied` go back to 0.

use crate::steam::{Key, Node, with};
use mod_api::*;
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

/// The tanks in a ledger: a steam-age node's fillable one (boiler water, machine steam in units, pipe fluid), the
/// boiler's steam, the lava boiler's lava, and the coke oven's tank.
const ROLES: usize = 4;
pub const FILL: usize = 0;
pub const STEAM: usize = 1;
pub const LAVA: usize = 2;
/// The coke oven's creosote tank (`machine::Runtime::tank`).
pub const OVEN: usize = 3;

static LEDGER: OnceLock<AttachmentKey<[i64; ROLES]>> = OnceLock::new();

/// What the handler calls applied to the table that the journal may still take back, by node.
#[derive(Clone, Copy, Default)]
struct Applied {
    delta: [i64; ROLES],
    /// The pipe's fluid when the handler last touched it (an undone drain that emptied it refills it with this).
    fluid: Option<FluidKey>,
}

static APPLIED: Mutex<Option<HashMap<Key, Applied>>> = Mutex::new(None);
/// Any node with an unsettled ledger (one load per tick when there is none).
static PENDING: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// The end-of-tick settle is scheduled.
static SCHEDULED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

pub fn register(r: &mut dyn Registrar) {
    if let Ok(k) = r.register_attachment_type(AttachmentDescriptor::new("gregtech:fluid_ledger", || [0i64; ROLES])) {
        let _ = LEDGER.set(k);
    }
}

fn clamp(v: i64) -> i32 {
    v.clamp(i64::from(i32::MIN), i64::from(i32::MAX)) as i32
}

fn applied<R>(f: impl FnOnce(&mut HashMap<Key, Applied>) -> R) -> R {
    let mut a = APPLIED.lock().unwrap_or_else(|e| e.into_inner());
    f(a.get_or_insert_with(HashMap::new))
}

/// Put `delta` of tank `role` back into (or out of) a steam-age node.
fn adjust(node: &mut Node, role: usize, delta: i64, fluid: Option<FluidKey>) {
    let d = clamp(delta);
    match (node, role) {
        (Node::Boiler(b), FILL) => b.water = b.water.saturating_add(d),
        (Node::Boiler(b), STEAM) => b.steam = b.steam.saturating_add(d).max(0),
        (Node::Boiler(b), LAVA) => b.lava = b.lava.saturating_add(d).max(0),
        (Node::Machine(m), FILL) => m.steam = m.steam.saturating_add(d).max(0),
        (Node::Pipe(p), FILL) => {
            if p.amount <= 0 && d > 0 {
                p.amount = 0;
                p.fluid = fluid.or(p.fluid);
            }
            p.amount = p.amount.saturating_add(d);
            if p.amount <= 0 {
                p.amount = 0;
                p.fluid = None;
            }
        }
        _ => {}
    }
}

/// Settle one node: put back what the journal took from its ledger; final (both cleared) outside a transaction.
pub fn settle_node(host: &mut dyn ServerHost, key: Key) {
    let Some(ledger) = LEDGER.get() else { return };
    let Some(mine) = applied(|a| a.get(&key).copied()) else { return };
    let holder = Holder::BlockEntity(key.1);
    let h: &mut dyn Host = host;
    let kept = ledger.get(h, holder, |v| *v).unwrap_or([0; ROLES]);
    let mut node_gone = false;
    let oven = kept[OVEN] - mine.delta[OVEN];
    if oven != 0 {
        crate::machine::with_rt(key.0, key.1, |rt| rt.tank.amount = (rt.tank.amount.saturating_add(clamp(oven))).max(0));
    }
    if (0..OVEN).any(|r| kept[r] != mine.delta[r]) {
        with(|t| match t.get_mut(&key) {
            Some(node) => {
                for r in 0..OVEN {
                    let back = kept[r] - mine.delta[r];
                    if back != 0 {
                        adjust(node, r, back, mine.fluid);
                    }
                }
            }
            None => node_gone = true,
        });
    }
    let outside = host.transaction_lifecycle() == TransactionLifecycle::None;
    if outside || node_gone {
        if kept != [0; ROLES] {
            let h: &mut dyn Host = host;
            let _ = ledger.set(h, holder, [0; ROLES]);
        }
        applied(|a| a.remove(&key));
    } else {
        applied(|a| {
            if let Some(e) = a.get_mut(&key) {
                e.delta = kept;
            }
        });
    }
}

/// Settle every node with an unsettled ledger (our ticks and pipe rounds call it first; nothing to do costs one load).
pub fn settle(host: &mut dyn ServerHost) {
    if !PENDING.load(std::sync::atomic::Ordering::Relaxed) {
        return;
    }
    let keys: Vec<Key> = applied(|a| a.keys().copied().collect());
    for key in keys {
        settle_node(host, key);
    }
    if host.transaction_lifecycle() == TransactionLifecycle::None && applied(|a| a.is_empty()) {
        PENDING.store(false, std::sync::atomic::Ordering::Relaxed);
    }
}

/// Record a handler's change of `delta` to tank `role` of a node (already made in the table) in its ledger.
pub fn record(host: &mut dyn ServerHost, key: Key, role: usize, delta: i64, fluid: Option<FluidKey>) {
    let Some(ledger) = LEDGER.get() else { return };
    let holder = Holder::BlockEntity(key.1);
    let h: &mut dyn Host = host;
    let mut now = ledger.get(h, holder, |v| *v).unwrap_or([0; ROLES]);
    now[role] += delta;
    let _ = ledger.set(h, holder, now);
    applied(|a| {
        let e = a.entry(key).or_default();
        e.delta[role] += delta;
        if fluid.is_some() {
            e.fluid = fluid;
        }
    });
    PENDING.store(true, std::sync::atomic::Ordering::Relaxed);
    if !SCHEDULED.swap(true, std::sync::atomic::Ordering::Relaxed) {
        let scheduled = host.schedule_task(
            0,
            Box::new(|host: &mut dyn ServerHost| {
                SCHEDULED.store(false, std::sync::atomic::Ordering::Relaxed);
                settle(host);
            }),
        );
        if scheduled.is_err() {
            SCHEDULED.store(false, std::sync::atomic::Ordering::Relaxed);
        }
    }
}

/// The world closed: nothing pending survives it.
pub fn clear() {
    *APPLIED.lock().unwrap_or_else(|e| e.into_inner()) = None;
    PENDING.store(false, std::sync::atomic::Ordering::Relaxed);
    SCHEDULED.store(false, std::sync::atomic::Ordering::Relaxed);
}
