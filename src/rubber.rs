//! CLEAN ROOM: the rubber chain (rubber wood with its resin spot, rubber leaves and sapling, the rubber tree, the
//! treetap). Written ONLY from `gt5u-cleanroom/SPEC-ic2-rubber.md` (a behaviour spec built from public wikis and GTNH's
//! quest book) plus this port's own code and the Sunrise API; no IndustrialCraft 2 code, data or art was read. Section
//! numbers ("rubber 2") point into that spec. The coke pieces (`SPEC-railcraft-coke.md`) are data only
//! (`tools/make_cleanroom_content.py`).
//!
//! Server-authoritative and free when idle (STATUS.md's budget): no block entity, no ticker, no random ticks. A tap
//! that leaves a dry spot queues ONE scheduled block tick (saved with the chunk) at a random delay drawn as the spec's
//! "1/7 per random tick" would give (exponential, mean 4 min); that tick turns it wet. A forest costs nothing.
//!
//! - Worldgen and saplings: the feature type `gregtech:rubber_tree` (rubber 1); `block_grow_feature` turns a rubber
//!   sapling's growth into it.
//! - Rubber wood: states `resin` (none / wet / dry) and `facing` (the spot's side). The treetap used on the spot's face
//!   of a wet spot gives 1-3 resin and dries it; on a dry spot 0-1 resin, and the spot may be gone for good
//!   (rubber 2). Logs with a spot don't move by piston. No stripping (GTNH has no rubber planks or stripped logs).
//! - The odds the spec marks unknown are the server config `config/gregtech/rubber.toml` (defaults below).

use crate::util::*;
use mod_api::*;
use std::sync::OnceLock;
use std::sync::atomic::{AtomicU32, Ordering};

pub const LOG: &str = "gregtech:rubber_log";
pub const LEAVES: &str = "gregtech:rubber_leaves";
pub const SAPLING: &str = "gregtech:rubber_sapling";
pub const TREETAP: &str = "gregtech:treetap";
pub const RESIN: &str = "gregtech:sticky_resin";
/// The configured feature a rubber sapling grows (data/gregtech/worldgen/feature/rubber_tree.json).
pub const TREE_FEATURE: &str = "gregtech:rubber_tree";

pub struct Keys {
    pub log: BlockKey,
    pub sapling: BlockKey,
    pub treetap: ItemKey,
}

static KEYS: OnceLock<Keys> = OnceLock::new();

// ---- The odds (rubber 2, unknown 2 and 3): server config, f32 bits. Defaults are the spec's.
/// Chance per resin count 1, 2, 3 on a wet spot: equally likely.
static WET_MIN: AtomicU32 = AtomicU32::new(1);
static WET_MAX: AtomicU32 = AtomicU32::new(3);
static DRY_RESIN: AtomicU32 = AtomicU32::new(0x3F00_0000); // 0.5
static DRY_LOSS: AtomicU32 = AtomicU32::new(0x3E80_0000); // 0.25
/// Mean regrowth delay in ticks (1/7 per random tick at randomTickSpeed 3: 16^3 / 3 * 7 / 20 s, about 4 min).
static REGROW_MEAN: AtomicU32 = AtomicU32::new(4800);
/// Durability a tap costs (rubber 4: one use; also on a dry spot, assumed).
static TAP_COST: AtomicU32 = AtomicU32::new(1);

const CONFIG_DEFAULT: &str = "\
# GregTech rubber trees (clean room, gt5u-cleanroom/SPEC-ic2-rubber.md). Values the spec marks unknown; defaults are
# the spec's. Saved changes apply within a second.
# Sticky resin from a wet spot: a whole number from wet_min to wet_max, each equally likely.
wet_min = 1
wet_max = 3
# A dry spot: chance of 1 resin per tap, and chance the spot is gone for good (the log turns plain).
dry_resin_chance = 0.5
dry_spot_loss_chance = 0.25
# Mean time, in ticks, before a dry spot turns wet again (4800 = 4 minutes; each delay is random around it, as the
# spec's 1/7 chance per random tick at randomTickSpeed 3 gives).
regrow_mean_ticks = 4800
# Treetap durability used per tap.
tap_cost = 1
# Tree frequency is data: data/gregtech/worldgen/placed_feature/rubber_tree_{swamp,forest}.json (rarity_filter);
# shape and spot odds: data/gregtech/worldgen/feature/rubber_tree.json.
";

fn f(a: &AtomicU32) -> f32 {
    f32::from_bits(a.load(Ordering::Relaxed))
}

fn read_config(text: &str) -> Result<(), String> {
    for line in text.lines() {
        let line = line.split('#').next().unwrap_or("").trim();
        let Some((k, v)) = line.split_once('=') else { continue };
        let (k, v) = (k.trim(), v.trim());
        let num: f32 = v.parse().map_err(|_| format!("{k}: not a number: {v}"))?;
        let chance = |a: &AtomicU32| a.store(num.clamp(0.0, 1.0).to_bits(), Ordering::Relaxed);
        let count = |a: &AtomicU32| a.store(num.clamp(0.0, 64.0) as u32, Ordering::Relaxed);
        match k {
            "wet_min" => count(&WET_MIN),
            "wet_max" => count(&WET_MAX),
            "dry_resin_chance" => chance(&DRY_RESIN),
            "dry_spot_loss_chance" => chance(&DRY_LOSS),
            "regrow_mean_ticks" => REGROW_MEAN.store(num.clamp(20.0, 1.0e7) as u32, Ordering::Relaxed),
            "tap_cost" => count(&TAP_COST),
            _ => return Err(format!("unknown key {k}")),
        }
    }
    Ok(())
}

pub fn register(r: &mut dyn Registrar) {
    let log = r.block_key(LOG);
    let leaves = r.block_key(LEAVES);
    let sapling = r.block_key(SAPLING);
    let _ = KEYS.set(Keys { log, sapling, treetap: r.item_key(TREETAP) });
    r.block_part(log, LogPart);

    let spec = ConfigSpec::new(ConfigKind::Server, CONFIG_DEFAULT).file("gregtech/rubber.toml");
    let listener: std::sync::Arc<ConfigListener> =
        std::sync::Arc::new(|event: ConfigEvent<'_>, snap: &ConfigSnapshot| match event {
            ConfigEvent::Loading(_) | ConfigEvent::Reloading(_) => read_config(&snap.text),
            _ => Ok(()),
        });
    // A refusal (a duplicate file name) is logged by the game; the defaults then stay.
    let _ = r.register_config(spec, Some(listener));

    let config = vec![
        DatapackField::with_default("min_trunk", DatapackFieldKind::Int { min: 1, max: 32 }, DatapackValue::Int(4)),
        DatapackField::with_default("max_trunk", DatapackFieldKind::Int { min: 1, max: 32 }, DatapackValue::Int(8)),
        DatapackField::with_default("spot_chance", DatapackFieldKind::Float { min: 0.0, max: 1.0 }, DatapackValue::Float(0.25)),
        DatapackField::with_default("max_spots", DatapackFieldKind::Int { min: 0, max: 32 }, DatapackValue::Int(3)),
        DatapackField::with_default("spike_min", DatapackFieldKind::Int { min: 0, max: 8 }, DatapackValue::Int(2)),
        DatapackField::with_default("spike_max", DatapackFieldKind::Int { min: 0, max: 8 }, DatapackValue::Int(3)),
    ];
    let tree = RubberTree {
        log,
        leaves,
        sapling,
        dirt_block: r.block_key("minecraft:dirt"),
        // 26.3's `minecraft:dirt` is dirt, coarse dirt and rooted dirt only: grass, mud and moss are in
        // `substrate_overworld` (what `supports_vegetation`, a sapling's ground, builds on).
        soil: r.tag_key("minecraft:substrate_overworld"),
        keep_below: r.tag_key("minecraft:cannot_replace_below_tree_trunk"),
        replaceable: r.tag_key("minecraft:replaceable_by_trees"),
    };
    r.register_feature_type("rubber_tree", config, tree);
}

// ---- The spot's states. The block's states are axis (x, y, z) x facing (north, south, west, east) x resin (none,
// wet, dry), laid out by property name with the last varying fastest (the content loader's StateDefinition order), so
// `resin` is ordinal % 3. The piston answer needs this: it has no host to read a property with.

fn has_spot_ordinal(state: BlockState) -> bool {
    state.ordinal() % 3 != 0
}

fn face_name(v: [i32; 3]) -> Option<&'static str> {
    Some(match v {
        [0, 0, -1] => "north",
        [0, 0, 1] => "south",
        [-1, 0, 0] => "west",
        [1, 0, 0] => "east",
        _ => return None,
    })
}

/// (resin, facing) of a rubber wood state.
fn spot_of(meta: &dyn BlockMetadata, state: BlockState) -> Option<(&'static str, &'static str)> {
    let resin = match state.property(meta, "resin").ok()?? {
        "wet" => "wet",
        "dry" => "dry",
        _ => "none",
    };
    let facing = match state.property(meta, "facing").ok()?? {
        "south" => "south",
        "west" => "west",
        "east" => "east",
        _ => "north",
    };
    Some((resin, facing))
}

struct LogPart;

#[mod_api::sunrise_part]
impl BlockPart for LogPart {
    /// The treetap on the spot's face (rubber 2).
    fn use_item_on(&self, host: HostSide, event: &mut UseItemOnEvent<'_>) -> Option<InteractionResult> {
        let keys = KEYS.get()?;
        let click = event.click;
        if click.stack.map(|s| s.item()) != Some(keys.treetap) {
            return None;
        }
        match host {
            HostSide::Client(h) => {
                let (resin, facing) = spot_of(&h.block_states(), event.state)?;
                (resin != "none" && face_name(click.hit.face) == Some(facing)).then_some(InteractionResult::Success)
            }
            HostSide::Server(h) => tap(h, click, event.state),
        }
    }

    /// A dry spot turns wet again over time, on its own (rubber 2): the tick a tap queued.
    fn tick_block(&self, level: &mut dyn LevelWriteHost, event: &mut TickBlockEvent) -> Flow {
        let dry = spot_of(&level.block_states(), event.state).is_some_and(|(resin, _)| resin == "dry");
        if dry {
            let flags = BlockUpdateFlags::NEIGHBORS | BlockUpdateFlags::CLIENTS;
            let _ = level.set_block_property(bp(event.pos), "resin", "wet", flags);
        }
        Flow::Continue
    }

    /// A log with a spot can't be pushed or pulled (rubber 2).
    fn piston_push_reaction(&self, event: &mut PistonPushReactionEvent) -> Option<PushReaction> {
        has_spot_ordinal(event.state).then_some(PushReaction::Immoveable)
    }

    /// No stripped rubber wood: an axe leaves it as it is.
    fn tool_modified_state(&self, _host: &dyn Host, event: &mut ToolModifiedStateEvent<'_>) -> Flow {
        *event.final_state = None;
        Flow::Cancel
    }
}

/// One tap on the server.
fn tap(host: &mut dyn ServerHost, click: &BlockClick<'_>, state: BlockState) -> Option<InteractionResult> {
    let (resin, facing) = spot_of(&host.block_states(), state)?;
    if resin == "none" || face_name(click.hit.face) != Some(facing) {
        return None; // the wrong face, or no hole: nothing happens
    }
    let level = host.level(click.dimension.key().id())?;
    let (lo, hi) = (WET_MIN.load(Ordering::Relaxed), WET_MAX.load(Ordering::Relaxed));
    let (dry_resin, dry_loss) = (f(&DRY_RESIN), f(&DRY_LOSS));
    let mean = f64::from(REGROW_MEAN.load(Ordering::Relaxed));
    let (count, next, delay) = level
        .with_random(host, |r| {
            let (n, next) = if resin == "wet" {
                let span = hi.saturating_sub(lo) as i32 + 1;
                (lo + r.next_int_bound(span.max(1)).max(0) as u32, "dry")
            } else {
                let n = u32::from(r.next_float() < dry_resin);
                (n, if r.next_float() < dry_loss { "none" } else { "dry" })
            };
            (n, next, regrow_delay(mean, r.next_double()))
        })
        .unwrap_or((0, "dry", mean as i32));
    let pos = click.pos;
    let flags = BlockUpdateFlags::NEIGHBORS | BlockUpdateFlags::CLIENTS;
    if next != resin {
        let _ = level.set_block_property(host, pos, "resin", next, flags);
    }
    if next == "dry" {
        // Vanilla keeps one scheduled tick per block and position: a second tap doesn't push the regrowth back.
        let _ = level.schedule_block_tick(host, pos, state.block(), delay, TickPriority::Normal);
    }
    let out = step(facing);
    let at = [
        f64::from(pos[0]) + 0.5 + f64::from(out[0]) * 0.7,
        f64::from(pos[1]) + 0.5,
        f64::from(pos[2]) + 0.5 + f64::from(out[2]) * 0.7,
    ];
    if count > 0
        && let Some(stack) = item_key(&*host, RESIN).and_then(|k| ItemStack::new(k, count))
    {
        let motion = [f64::from(out[0]) * 0.1, 0.1, f64::from(out[2]) * 0.1];
        let _ = level.spawn_item_with_motion(host, at[0], at[1], at[2], stack, motion, 10);
    }
    let _ = level.play_sound(host, "minecraft:block.honey_block.slide", at, SoundSource::Blocks, 0.8, 1.0, None);
    if let Some(player) = host.player(click.player)
        && player.is_creative(&*host) != Some(true)
    {
        let slot = if click.hand == Hand::Main { EquipmentSlot::MainHand } else { EquipmentSlot::OffHand };
        let cost = TAP_COST.load(Ordering::Relaxed) as i32;
        if cost > 0 {
            let _ = LivingRef::new(player.entity()).hurt_and_break(host, slot, cost);
        }
    }
    Some(InteractionResult::Success)
}

/// An exponential delay with mean `mean` ticks (what a fixed chance per random tick gives), from a uniform draw `u`
/// in [0, 1); at least 20 ticks.
pub fn regrow_delay(mean: f64, u: f64) -> i32 {
    let d = -(1.0 - u.clamp(0.0, 0.999_999)).ln() * mean;
    d.clamp(20.0, f64::from(i32::MAX / 2)) as i32
}

/// A rubber sapling grows a rubber tree (rubber 3).
pub fn grow(level: &mut dyn LevelRandomHost, event: &mut BlockGrowFeatureEvent<'_>) {
    let Some(keys) = KEYS.get() else { return };
    if level.block_state(bp(event.pos)).is_some_and(|s| s.block() == keys.sapling) {
        *event.feature = Some(TREE_FEATURE.to_owned());
    }
}

// ---- The tree (rubber 1): a birch-like crown with a spike of leaves on top; 0-3 wet spots on the trunk.

struct RubberTree {
    log: BlockKey,
    leaves: BlockKey,
    sapling: BlockKey,
    dirt_block: BlockKey,
    /// The ground a rubber tree stands on (`minecraft:substrate_overworld`).
    soil: TagKey,
    /// Ground left as it is under the trunk (vanilla's `soil_beneath_tree` rule); the rest turns to dirt.
    keep_below: TagKey,
    replaceable: TagKey,
}

fn int(cx: &dyn FeatureContext, key: &str, default: i64) -> i32 {
    match cx.config().get(key) {
        Some(DatapackValue::Int(v)) => *v as i32,
        _ => default as i32,
    }
}

fn float(cx: &dyn FeatureContext, key: &str, default: f64) -> f32 {
    match cx.config().get(key) {
        Some(DatapackValue::Float(v)) => *v as f32,
        Some(DatapackValue::Int(v)) => *v as f32,
        _ => default as f32,
    }
}

/// The crown's layer radii, bottom to top, for `n` leafy trunk layers: radius 2 twice in the middle, 1 at the very
/// top, and a radius-1 skirt at the bottom of tall trees. About 30 leaves at 4 logs, 60 at 6, 70 at 8.
pub fn crown(n: usize) -> Vec<i32> {
    let mut out = Vec::with_capacity(n);
    let mut wide = 0;
    for i in 0..n {
        let r = if i + 1 == n || (n >= 4 && i == 0) || wide >= 2 { 1 } else { 2 };
        if r == 2 {
            wide += 1;
        }
        out.push(r);
    }
    out
}

/// The first leafy layer above the ground: the 3rd block for 4-6 logs, the 4th for 7-8 (rubber 1).
pub fn leaf_start(height: i32) -> i32 {
    if height <= 6 { 2 } else { 3 }
}

impl RubberTree {
    fn free(&self, cx: &mut dyn FeatureContext, pos: Pos) -> bool {
        match cx.block(pos) {
            Some(s) if cx.is_air(s) => true,
            Some(s) => s.block() != self.log && cx.block_in_tag(pos, self.replaceable) == Some(true),
            None => false,
        }
    }
}

impl FeatureType for RubberTree {
    fn place(&self, cx: &mut dyn FeatureContext, origin: [i32; 3]) -> Result<bool, FeatureError> {
        let (lo, hi) = (int(cx, "min_trunk", 4), int(cx, "max_trunk", 8).max(int(cx, "min_trunk", 4)));
        let (slo, shi) = (int(cx, "spike_min", 2), int(cx, "spike_max", 3).max(int(cx, "spike_min", 2)));
        let spot_chance = float(cx, "spot_chance", 0.25);
        let max_spots = int(cx, "max_spots", 3);
        // Every draw first, in a fixed order, so the tree depends only on the stream.
        let rnd = cx.random();
        let height = lo + rnd.next_int_bound(hi - lo + 1);
        let spike = slo + rnd.next_int_bound(shi - slo + 1);
        let spots: Vec<Option<i32>> =
            (0..height).map(|_| (rnd.next_float() < spot_chance).then(|| rnd.next_int_bound(4))).collect();
        let below = [origin[0], origin[1] - 1, origin[2]];
        if cx.block_in_tag(below, self.soil) != Some(true) {
            return Ok(false);
        }
        let top = origin[1] + height - 1;
        if cx.max_y().is_none_or(|m| top + spike > m) {
            return Ok(false);
        }
        for dy in 0..height {
            let p = [origin[0], origin[1] + dy, origin[2]];
            let sapling = dy == 0 && cx.block(p).is_some_and(|s| s.block() == self.sapling);
            if !cx.ensure_can_write(p) || !(sapling || self.free(cx, p)) {
                return Ok(false);
            }
        }
        // Leaves: the crown, then the spike straight up from the trunk's top.
        let mut leaves: Vec<Pos> = Vec::new();
        let start = leaf_start(height);
        for (i, r) in crown((height - start).max(0) as usize).into_iter().enumerate() {
            let y = origin[1] + start + i as i32;
            for dx in -r..=r {
                for dz in -r..=r {
                    if (dx == 0 && dz == 0) || (r == 2 && dx.abs() == 2 && dz.abs() == 2) {
                        continue;
                    }
                    leaves.push([origin[0] + dx, y, origin[2] + dz]);
                }
            }
        }
        for k in 1..=spike {
            leaves.push([origin[0], top + k, origin[2]]);
        }
        let flags = BlockUpdateFlags::from_bits_retain(19); // Feature.setBlock for trees: update all, known shape
        if cx.block_in_tag(below, self.keep_below) == Some(false) {
            let dirt = cx.state(self.dirt_block);
            cx.set_block(below, dirt, flags);
        }
        let mut placed_spots = 0;
        let trunk: Vec<Pos> = (0..height).map(|dy| [origin[0], origin[1] + dy, origin[2]]).collect();
        for (dy, p) in trunk.iter().enumerate() {
            let spot = spots[dy].filter(|_| placed_spots < max_spots);
            let state = match spot {
                Some(face) => {
                    placed_spots += 1;
                    let facing = ["north", "south", "west", "east"][face.clamp(0, 3) as usize];
                    cx.state_with(self.log, &[("axis", "y"), ("facing", facing), ("resin", "wet")])
                }
                None => cx.state_with(self.log, &[("axis", "y")]),
            };
            if !cx.set_block(*p, state, flags) {
                return Ok(dy > 0);
            }
        }
        let placed: Vec<Pos> = leaves.into_iter().filter(|p| cx.ensure_can_write(*p) && self.free(cx, *p)).collect();
        for (p, d) in distances(&trunk, &placed) {
            let d = d.to_string();
            let state = cx.state_with(self.leaves, &[("distance", d.as_str()), ("persistent", "false")]);
            cx.set_block(p, state, flags);
        }
        Ok(true)
    }
}

/// Vanilla leaf distance: steps through leaves to the nearest log (1..=7), as `LeavesBlock.updateDistance` keeps it.
pub fn distances(logs: &[Pos], leaves: &[Pos]) -> Vec<(Pos, u8)> {
    let mut dist: Vec<u8> = vec![7; leaves.len()];
    let mut frontier: Vec<Pos> = logs.to_vec();
    for d in 1..7u8 {
        let mut next = Vec::new();
        for (i, l) in leaves.iter().enumerate() {
            if dist[i] == 7 && frontier.iter().any(|f| (f[0] - l[0]).abs() + (f[1] - l[1]).abs() + (f[2] - l[2]).abs() == 1) {
                dist[i] = d;
                next.push(*l);
            }
        }
        if next.is_empty() {
            break;
        }
        frontier = next;
    }
    leaves.iter().copied().zip(dist).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn crown_shapes() {
        assert_eq!(crown(2), vec![2, 1]);
        assert_eq!(crown(4), vec![1, 2, 2, 1]);
        assert_eq!(crown(5), vec![1, 2, 2, 1, 1]);
        assert_eq!(leaf_start(6), 2);
        assert_eq!(leaf_start(7), 3);
    }

    #[test]
    fn regrowth_delay() {
        assert_eq!(regrow_delay(4800.0, 0.0), 20);
        let m = regrow_delay(4800.0, 1.0 - (-1.0f64).exp());
        assert!((4790..=4810).contains(&m));
    }

    #[test]
    fn leaf_distance() {
        let logs = [[0, 0, 0], [0, 1, 0]];
        let leaves = [[1, 1, 0], [2, 1, 0], [0, 2, 0], [0, 3, 0], [5, 5, 5]];
        let d: Vec<u8> = distances(&logs, &leaves).into_iter().map(|(_, d)| d).collect();
        assert_eq!(d, vec![1, 2, 1, 2, 7]);
    }

    #[test]
    fn config_reads() {
        assert!(read_config("wet_min = 2\nregrow_mean_ticks = 100 # 5 s\n").is_ok());
        assert_eq!(WET_MIN.load(Ordering::Relaxed), 2);
        assert_eq!(REGROW_MEAN.load(Ordering::Relaxed), 100);
        assert!(read_config("nope = 1").is_err());
        assert!(read_config(CONFIG_DEFAULT).is_ok());
        assert_eq!(WET_MIN.load(Ordering::Relaxed), 1);
    }
}
