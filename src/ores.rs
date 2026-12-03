//! F7: GT5u's ore generation as GTNH runs it (GTWorldgenerator, WorldgenGTOreLayer, WorldgenGTOreSmallPieces,
//! OreManager / GTOreAdapter), the small ores' fortune drops, and `/gregtech veins`.
//!
//! The tables (`ores_gen.rs`: stones, ore materials and their blocks, the vein list, the small ore list) are written by
//! `tools/make_gt5u_ores.py` from `gen/veins.json` (`tools/extract_gt5u_veins.py`: OreMixes + SmallOres).
//!
//! Generation is the feature type `gregtech:gt_ores` (one configured feature per dimension, `"dimension"` = GT's
//! dimension id 0 / -1 / 1), placed once per chunk in the last decoration step: GTWorldgenerator.WorldGenContainer.run
//! for that chunk. Server side, only while a chunk decorates; nothing per tick.
//!
//! - Small ores first (`GregTechAPI.sWorldgenList`), from GT's per-chunk XSTR (`abs(random.nextInt()) + 1`).
//! - Then every vein seed (an "ore chunk": `floorMod(c, 3) == 1` on both axes, GT's EQUAL_SPACING pattern of new
//!   worlds) within 2 chunks: GT's vein seed from the world seed, dimension and seed chunk; its XSTR roll against the
//!   dimension's vein chance (100); the vein picked by weight with GT's FNV-1a seeds for each attempt (64 attempts,
//!   8 placement attempts), its placement (min Y, west/east/north/south ends) and the dry run in the first chunk that
//!   asks; the result cached per vein seed (GT's `validOreveins`), then the vein's part inside this chunk (shifted 2
//!   blocks, as GT's cascade bias), layer by layer with GT's draws, and the vein's small "placer" ores.
//! - Ores go only into GT's stone types (StoneType.findStoneType): stone, netherrack, end stone, and in the Overworld
//!   deepslate and tuff (GTNH's Et Futurum stones); an ore never replaces another ore. Worldgen ores are `natural`
//!   (GT's NATURAL_ORE_META_OFFSET): only natural ores take fortune, as GTOreAdapter.getOreDrops.
//!
//! XSTR and FNV-1a are ported bit for bit, so for the same world seed the veins picked, their heights and ends, and
//! every layer draw are GT5u's; what can differ is terrain (26.3 isn't 1.7.10's), which changes which attempts' dry
//! runs pass and which blocks are stone.

use crate::ores_gen::{MATS, SMALL_ORES, STONES, VEINS};
use mod_api::*;
use std::collections::HashMap;
use std::sync::atomic::{AtomicBool, AtomicI64, Ordering};
use std::sync::{Mutex, OnceLock};

// ---- Tables (ores_gen.rs).

#[allow(dead_code)]
pub struct Stone {
    pub key: &'static str,
    pub block: &'static str,
    /// Deepslate and tuff: `addAllowedDimensions(OW)`.
    pub overworld_only: bool,
    /// StoneType.isRich (netherrack, end stone): two raw ores.
    pub rich: bool,
    pub dust: &'static str,
    pub dust_impure: &'static str,
}

pub struct Mat {
    pub name: &'static str,
    /// mMetaItemSubID, `IOreMaterial.getId()`: the FNV step of a vein's placement seed.
    pub id: i32,
    pub color: u32,
    /// mOreMultiplier.
    pub mult: i32,
    pub big: [Option<&'static str>; 5],
    pub small: [Option<&'static str>; 5],
    /// SmallOreDrops.getDropList: (item, weight).
    pub drops: &'static [(&'static str, u32)],
}

pub struct Vein {
    pub name: &'static str,
    pub weight: i32,
    pub density: i32,
    pub size: i32,
    /// primary, secondary, between, sporadic (indices into MATS).
    pub ores: [usize; 4],
    /// Bit 1 Overworld, 2 Nether, 4 The End.
    pub dims: u8,
    /// (min, max) Y per dimension in that order.
    pub heights: [(i32, i32); 3],
}

#[allow(dead_code)]
pub struct SmallOre {
    pub name: &'static str,
    pub min_y: i32,
    pub max_y: i32,
    pub amount: i32,
    pub ore: usize,
    pub dims: u8,
}

// ---- GT's dimensions (galacticgreg DimensionDef / ModDimensionDef defaults).

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Dim {
    Overworld,
    Nether,
    End,
}

impl Dim {
    pub fn from_gt_id(id: i64) -> Option<Dim> {
        match id {
            0 => Some(Dim::Overworld),
            -1 => Some(Dim::Nether),
            1 => Some(Dim::End),
            _ => None,
        }
    }
    pub fn from_level(id: &str) -> Option<Dim> {
        match id {
            "minecraft:overworld" => Some(Dim::Overworld),
            "minecraft:the_nether" => Some(Dim::Nether),
            "minecraft:the_end" => Some(Dim::End),
            _ => None,
        }
    }
    fn gt_id(self) -> i64 {
        match self {
            Dim::Overworld => 0,
            Dim::Nether => -1,
            Dim::End => 1,
        }
    }
    fn bit(self) -> u8 {
        match self {
            Dim::Overworld => 1,
            Dim::Nether => 2,
            Dim::End => 4,
        }
    }
    fn index(self) -> usize {
        match self {
            Dim::Overworld => 0,
            Dim::Nether => 1,
            Dim::End => 2,
        }
    }
    /// World.getActualHeight in 1.7.10 (the Nether has no sky: 128).
    fn actual_height(self) -> i32 {
        if self == Dim::Nether { 128 } else { 256 }
    }
    /// `respectsOreVeinHeights`: TheEnd calls `disableOreVeinHeightChecks()`.
    fn respects_heights(self) -> bool {
        self != Dim::End
    }
}

/// `oreveinPercentage` (ModDimensionDef's ore vein chance), GT's default.
const ORE_VEIN_CHANCE: i32 = 100;
const ORE_VEIN_ATTEMPTS: i32 = 64;
const ORE_VEIN_MAX_PLACEMENT_ATTEMPTS: i32 = 8;
const PLACER_ORES: bool = true;
const PLACER_ORES_MULTIPLIER: i32 = 2;
const MAX_VEIN_SIZE: i32 = 2;

// GTWorldgen results.
const WRONG_DIMENSION: i32 = 1;
const NO_OVERLAP: i32 = 2;
const ORE_PLACED: i32 = 3;
const NO_OVERLAP_AIR_BLOCK: i32 = 4;

// ---- XSTR (gregtech.api.objects.XSTR), bit for bit.

#[derive(Clone, Debug)]
pub struct Xstr {
    seed: i64,
}

impl Xstr {
    pub fn new(seed: i64) -> Self {
        Self { seed: if seed == 0 { 42 } else { seed } }
    }
    pub fn set_seed(&mut self, seed: i64) {
        self.seed = if seed == 0 { 42 } else { seed };
    }
    pub fn seed(&self) -> i64 {
        self.seed
    }
    fn step(&mut self) -> i64 {
        let mut x = self.seed;
        x ^= x << 21;
        x ^= ((x as u64) >> 35) as i64;
        x ^= x << 4;
        self.seed = x;
        x
    }
    /// `next(nbits)`.
    pub fn next_bits(&mut self, nbits: u32) -> i32 {
        let x = self.step();
        (x & ((1i64 << nbits) - 1)) as i32
    }
    /// `nextInt()`.
    pub fn next_int_any(&mut self) -> i32 {
        self.next_bits(32)
    }
    /// `nextInt(bound)`: `abs((int) last % bound)`; Java throws for 0, which GT never passes.
    pub fn next_int(&mut self, bound: i32) -> i32 {
        let last = self.step();
        if bound == 0 {
            return 0;
        }
        let out = (last as i32).wrapping_rem(bound);
        if out < 0 { out.wrapping_neg() } else { out }
    }
}

// ---- gtnhlib's Fnv1a64: bytes big-endian, each sign-extended (the library's documented quirk, kept for worldgen).

const FNV_OFFSET: i64 = 0xCBF2_9CE4_8422_2325_u64 as i64;
const FNV_PRIME: i64 = 0x0000_0100_0000_01B3;

fn fnv_byte(h: i64, b: i8) -> i64 {
    (h ^ i64::from(b)).wrapping_mul(FNV_PRIME)
}

pub fn fnv_int(mut h: i64, v: i32) -> i64 {
    for s in [24, 16, 8, 0] {
        h = fnv_byte(h, (v >> s) as i8);
    }
    h
}

pub fn fnv_long(mut h: i64, v: i64) -> i64 {
    for s in [56, 48, 40, 32, 24, 16, 8, 0] {
        h = fnv_byte(h, (v >> s) as i8);
    }
    h
}

// ---- The grid.

/// GTWorldgenerator.isOreChunk, EQUAL_SPACING (the pattern of every new world since 5.09.43.111).
pub fn is_ore_chunk(x: i32, z: i32) -> bool {
    x.rem_euclid(3) == 1 && z.rem_euclid(3) == 1
}

/// The ore chunk of the 3x3 cell holding chunk `c`.
pub fn cell_seed_chunk(c: i32) -> i32 {
    c.div_euclid(3) * 3 + 1
}

/// GTWorldgenerator.generateVein's oreveinSeed.
pub fn vein_seed(world_seed: i64, dim: Dim, sx: i32, sz: i32) -> i64 {
    (world_seed << 16)
        ^ (((dim.gt_id() & 0xff) << 56) | ((i64::from(sx) & 0x0fff_ffff) << 28) | (i64::from(sz) & 0x0fff_ffff))
}

/// WorldgenQuery.veins().inDimension(dim).findRandom(rng): weighted, in sList order.
pub fn find_random(rng: &mut Xstr, dim: Dim) -> Option<usize> {
    let total: i32 = VEINS.iter().filter(|v| v.dims & dim.bit() != 0).map(|v| v.weight).sum();
    if total == 0 {
        return None;
    }
    let mut remaining = rng.next_int(total);
    for (i, v) in VEINS.iter().enumerate() {
        if v.dims & dim.bit() == 0 {
            continue;
        }
        remaining -= v.weight;
        if remaining < 0 {
            return Some(i);
        }
    }
    None
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Placement {
    pub min_y: i32,
    pub west: i32,
    pub east: i32,
    pub north: i32,
    pub south: i32,
    pub generation_seed: i64,
}

/// A vein seed's decision (GTWorldgenerator.CachedOreVein): the vein (None: NoOresInVein), placement seed, placement.
#[derive(Clone, Copy, Debug)]
pub struct Cached {
    pub vein: Option<usize>,
    pub placement_seed: i64,
    pub placement: Option<Placement>,
}

/// GT's `validOreveins`, keyed by oreveinSeed (which holds the world seed and dimension). In memory only, as GT's:
/// the first chunk that asks decides; cleared when the server stops.
static CACHE: OnceLock<Mutex<HashMap<i64, Cached>>> = OnceLock::new();

fn cache() -> &'static Mutex<HashMap<i64, Cached>> {
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

pub fn cached(seed: i64) -> Option<Cached> {
    cache().lock().ok().and_then(|c| c.get(&seed).copied())
}

fn remember(seed: i64, value: Cached) -> Cached {
    match cache().lock() {
        Ok(mut c) => {
            if c.len() > 1 << 20 {
                c.clear(); // bound the memory of a long session; a vein asked again re-decides
            }
            *c.entry(seed).or_insert(value)
        }
        Err(_) => value,
    }
}

pub fn clear() {
    if let Ok(mut c) = cache().lock() {
        c.clear();
    }
}

// ---- The world seed (a feature context has none): stored when a level loads, before its spawn chunks generate.

static WORLD_SEED: AtomicI64 = AtomicI64::new(0);
static SEED_KNOWN: AtomicBool = AtomicBool::new(false);

pub fn note_seed(seed: i64) {
    WORLD_SEED.store(seed, Ordering::Relaxed);
    SEED_KNOWN.store(true, Ordering::Relaxed);
}

// ---- Keys.

pub struct Keys {
    /// STONES' blocks.
    stones: Vec<BlockKey>,
    /// (big, small) block per (material, stone).
    ores: Vec<[[Option<BlockKey>; 5]; 2]>,
    /// ore block -> (material, stone, small).
    by_block: HashMap<BlockKey, (usize, usize, bool)>,
}

static KEYS: OnceLock<Keys> = OnceLock::new();

pub fn register(r: &mut dyn Registrar) {
    let stones = STONES.iter().map(|s| r.block_key(s.block)).collect();
    let mut ores = Vec::with_capacity(MATS.len());
    let mut by_block = HashMap::new();
    for (mi, m) in MATS.iter().enumerate() {
        let mut row = [[None; 5]; 2];
        for si in 0..5 {
            for (k, ids) in [m.big, m.small].iter().enumerate() {
                if let Some(id) = ids[si] {
                    let key = r.block_key(id);
                    row[k][si] = Some(key);
                    by_block.insert(key, (mi, si, k == 1));
                }
            }
        }
        ores.push(row);
    }
    let _ = KEYS.set(Keys { stones, ores, by_block });
    let config = vec![DatapackField::with_default(
        "dimension",
        DatapackFieldKind::Int { min: -1, max: 1 },
        DatapackValue::Int(0),
    )];
    r.register_feature_type("gt_ores", config, GtOres);
}

/// GTBlockOre's colour: the ore layer (tintindex 0) of each block takes its material's mRGBa.
pub fn tint_sources(event: &mut RegisterBlockTintSourcesEvent<'_>) {
    for m in MATS {
        let blocks: Vec<String> = m.big.iter().chain(m.small.iter()).flatten().map(|s| (*s).to_owned()).collect();
        if !blocks.is_empty() {
            event.sources.register(vec![VanillaTint::Constant(m.color).into()], blocks);
        }
    }
}

// ---- The world, as the generator sees it.

trait World {
    fn block(&mut self, pos: [i32; 3]) -> Option<BlockState>;
    fn is_air(&self, state: BlockState) -> bool;
    fn natural(&self, state: BlockState) -> bool;
    fn place(&mut self, pos: [i32; 3], block: BlockKey) -> bool;
}

struct Ctx<'a> {
    cx: &'a mut dyn FeatureContext,
    states: HashMap<BlockKey, BlockState>,
}

impl World for Ctx<'_> {
    fn block(&mut self, pos: [i32; 3]) -> Option<BlockState> {
        self.cx.block(pos)
    }
    fn is_air(&self, state: BlockState) -> bool {
        self.cx.is_air(state)
    }
    fn natural(&self, state: BlockState) -> bool {
        state.property(self.cx.metadata(), "natural") == Ok(Some("true"))
    }
    fn place(&mut self, pos: [i32; 3], block: BlockKey) -> bool {
        if !self.cx.ensure_can_write(pos) {
            return false;
        }
        let state = match self.states.get(&block) {
            Some(s) => *s,
            None => {
                let s = self.cx.state_with(block, &[("natural", "true")]);
                self.states.insert(block, s);
                s
            }
        };
        self.cx.set_block(pos, state, BlockUpdateFlags::NEIGHBORS | BlockUpdateFlags::CLIENTS)
    }
}

struct Gen<'w> {
    w: &'w mut dyn World,
    keys: &'static Keys,
    dim: Dim,
}

impl Gen<'_> {
    /// StoneType.findStoneType(world, x, y, z): the stone type there, in this dimension.
    fn stone_at(&mut self, pos: [i32; 3]) -> Option<usize> {
        let state = self.w.block(pos)?;
        let block = state.block();
        let si = self.keys.stones.iter().position(|k| *k == block)?;
        (!STONES[si].overworld_only || self.dim == Dim::Overworld).then_some(si)
    }

    /// OreManager.getOreBlockForWorldGen: the ore block for (material, the stone there, small), if any.
    fn ore_for(&mut self, pos: [i32; 3], mat: usize, small: bool) -> Option<BlockKey> {
        if pos[1] < 0 || pos[1] >= self.dim.actual_height() {
            return None;
        }
        let si = self.stone_at(pos)?;
        self.keys.ores[mat][usize::from(small)][si]
    }

    /// OreManager.setOreForWorldGen.
    fn set_ore(&mut self, pos: [i32; 3], mat: usize, small: bool) -> bool {
        match self.ore_for(pos, mat, small) {
            Some(block) => self.w.place(pos, block),
            None => false,
        }
    }

    /// OreManager.canSetOreForWorldGenOrAlreadySet.
    fn can_set_or_set(&mut self, pos: [i32; 3], mat: usize, small: bool) -> bool {
        if self.ore_for(pos, mat, small).is_some() {
            return true;
        }
        let Some(state) = self.w.block(pos) else { return false };
        match self.keys.by_block.get(&state.block()) {
            Some(&(m, _, s)) => m == mat && s == small && self.w.natural(state),
            None => false,
        }
    }

    /// WorldgenGTOreSmallPieces.executeWorldgen for every small ore of the dimension, in sWorldgenList order.
    fn small_ores(&mut self, rng: &mut Xstr, chunk_x: i32, chunk_z: i32) {
        for s in SMALL_ORES {
            if s.dims & self.dim.bit() == 0 {
                continue;
            }
            let n = 1.max(s.amount / 2 + rng.next_int(s.amount) / 2);
            for _ in 0..n {
                let x = chunk_x + 8 + rng.next_int(16);
                let y = s.min_y + rng.next_int(1.max(s.max_y - s.min_y));
                let z = chunk_z + 8 + rng.next_int(16);
                self.set_ore([x, y, z], s.ore, true);
            }
        }
    }

    /// WorldgenGTOreLayer.resolveVeinPlacement. `column`: the End's solid range at (chunkX + 7, chunkZ + 9), read once.
    fn resolve(&mut self, vein: &Vein, rng: &mut Xstr, chunk: [i32; 2], seed: [i32; 2], column: &mut Option<(i32, i32)>) -> Placement {
        let (lo, hi) = vein.heights[self.dim.index()];
        let mut min_y = lo + rng.next_int(hi - lo - 5);
        let west = seed[0] - rng.next_int(vein.size);
        let east = seed[0] + 16 + rng.next_int(vein.size);
        if !self.dim.respects_heights() {
            let (lo, hi) = *column.get_or_insert_with(|| {
                let (x, z) = (chunk[0] + 7, chunk[1] + 9);
                let (mut lo, mut hi) = (self.dim.actual_height(), 0);
                for y in 0..self.dim.actual_height() {
                    if let Some(s) = self.w.block([x, y, z])
                        && !self.w.is_air(s)
                    {
                        lo = lo.min(y);
                        hi = hi.max(y);
                    }
                }
                (lo, hi)
            });
            min_y = lo + rng.next_int(hi - lo + 1);
        }
        let north = seed[1] - rng.next_int(vein.size);
        let south = seed[1] + 16 + rng.next_int(vein.size);
        Placement { min_y, west, east, north, south, generation_seed: rng.seed() }
    }

    /// WorldgenGTOreLayer.executeWorldgenChunkified (the private one): dry run or the real thing for this chunk.
    fn execute(&mut self, vi: usize, rng: &mut Xstr, chunk: [i32; 2], seed: [i32; 2], p: Placement, dry: bool) -> i32 {
        let vein = &VEINS[vi];
        if vein.dims & self.dim.bit() == 0 {
            return WRONG_DIMENSION;
        }
        let lw = p.west.max(chunk[0] + 2);
        let le = p.east.min(chunk[0] + 2 + 16);
        let ln = p.north.max(chunk[1] + 2);
        let ls = p.south.min(chunk[1] + 2 + 16);
        if lw >= le || ln >= ls {
            // Check for stone at the centre of the chunk and the bottom of the vein.
            let hits = (0..9).filter(|i| self.stone_at([chunk[0] + 7, p.min_y + i, chunk[1] + 9]).is_some()).count();
            return if hits >= 5 { NO_OVERLAP } else { NO_OVERLAP_AIR_BLOCK };
        }
        self.layers(vein, rng, chunk, seed, p, [lw, le, ln, ls], dry)
    }

    /// generateWithPlacement: the 9 layers (bottom first), then the vein's small placer ores.
    #[allow(clippy::too_many_arguments)]
    fn layers(&mut self, vein: &Vein, rng: &mut Xstr, chunk: [i32; 2], seed: [i32; 2], p: Placement, limit: [i32; 4], dry: bool) -> i32 {
        let dx = f64::from(chunk[0] / 16 - seed[0] / 16);
        let dz = f64::from(chunk[1] / 16 - seed[1] / 16);
        let local = 1.max(vein.density / ((2.0 + dx * dx + dz * dz).sqrt() as i32));
        let [primary, secondary, between, sporadic] = vein.ores;
        let mut level = p.min_y - 1;
        let mut placed = false;
        let plan = [
            (true, false, false),
            (true, false, false),
            (true, false, false),
            (true, true, false),
            (false, true, false),
            (false, true, true),
            (false, true, true),
            (false, false, true),
            (false, false, true),
        ];
        for (sec, bet, pri) in plan {
            if dry && placed {
                break;
            }
            'layer: for tx in limit[0]..limit[1] {
                let chance_x = 1.max((p.west - tx).abs().max((p.east - tx).abs()) / local);
                for tz in limit[2]..limit[3] {
                    let chance_z = 1.max((p.south - tz).abs().max((p.north - tz).abs()) / local);
                    let pos = [tx, level, tz];
                    let hit = |rng: &mut Xstr| rng.next_int(chance_z) == 0 || rng.next_int(chance_x) == 0;
                    if pri && hit(rng) {
                        if self.place_ore(pos, primary, dry) {
                            placed = true;
                            if dry {
                                break 'layer;
                            }
                        }
                        continue;
                    }
                    if bet && hit(rng) {
                        if self.place_ore(pos, between, dry) {
                            placed = true;
                            if dry {
                                break 'layer;
                            }
                        }
                        continue;
                    }
                    if sec && hit(rng) {
                        if self.place_ore(pos, secondary, dry) {
                            placed = true;
                            if dry {
                                break 'layer;
                            }
                        }
                        continue;
                    }
                    // Sporadics are reduced by 1/7 to compensate.
                    if rng.next_int(7) == 0 && hit(rng) && self.place_ore(pos, sporadic, dry) {
                        placed = true;
                        if dry {
                            break 'layer;
                        }
                    }
                }
            }
            level += 1;
        }
        if !placed {
            return NO_OVERLAP_AIR_BLOCK;
        }
        if PLACER_ORES && !dry {
            let [lw, le, ln, ls] = limit;
            let n = (le - lw) * (ls - ln) * vein.density / 10 * PLACER_ORES_MULTIPLIER;
            for _ in 0..n {
                for (mat, span) in [(primary, 160), (secondary, 160), (between, 160), (sporadic, 190)] {
                    let x = rng.next_int(16) + chunk[0] + 2;
                    let z = rng.next_int(16) + chunk[1] + 2;
                    let y = rng.next_int(span) + 10;
                    self.set_ore([x, y, z], mat, true);
                }
            }
        }
        ORE_PLACED
    }

    fn place_ore(&mut self, pos: [i32; 3], mat: usize, dry: bool) -> bool {
        if dry { self.can_set_or_set(pos, mat, false) } else { self.set_ore(pos, mat, false) }
    }

    /// GTWorldgenerator.WorldGenContainer.generateVein for the seed chunk (sx, sz), seen from `chunk` (block coords).
    fn vein(&mut self, world_seed: i64, chunk: [i32; 2], sx: i32, sz: i32) {
        let vseed = vein_seed(world_seed, self.dim, sx, sz);
        let mut rng = Xstr::new(vseed);
        let roll = rng.next_int(100);
        let seed = [sx * 16, sz * 16];
        let decided = match cached(vseed) {
            Some(c) => c,
            None => remember(vseed, self.decide(vseed, roll, chunk, seed)),
        };
        // generateCachedVein
        let (Some(vi), Some(p)) = (decided.vein, decided.placement) else { return };
        rng.set_seed(decided.placement_seed);
        rng.set_seed(p.generation_seed); // executeWorldgenChunkified(..., resetRng = true)
        self.execute(vi, &mut rng, chunk, seed, p, false);
    }

    /// The selection loop of generateVein (cache miss): dry runs in this chunk.
    fn decide(&mut self, vseed: i64, roll: i32, chunk: [i32; 2], seed: [i32; 2]) -> Cached {
        let empty = Cached { vein: None, placement_seed: vseed, placement: None };
        if roll >= ORE_VEIN_CHANCE {
            return empty;
        }
        let mut vrng = Xstr::new(0);
        let mut column = None;
        let mut placement_attempts = 0;
        let mut i = 0;
        while i < ORE_VEIN_ATTEMPTS && placement_attempts < ORE_VEIN_MAX_PLACEMENT_ATTEMPTS {
            let h = fnv_int(fnv_long(FNV_OFFSET, vseed), i);
            vrng.set_seed(h);
            let Some(vi) = find_random(&mut vrng, self.dim) else { break };
            let pseed = fnv_int(h, MATS[VEINS[vi].ores[0]].id);
            vrng.set_seed(pseed);
            let p = self.resolve(&VEINS[vi], &mut vrng, chunk, seed, &mut column);
            match self.execute(vi, &mut vrng, chunk, seed, p, true) {
                ORE_PLACED | NO_OVERLAP => return Cached { vein: Some(vi), placement_seed: pseed, placement: Some(p) },
                NO_OVERLAP_AIR_BLOCK => placement_attempts += 1,
                _ => {}
            }
            i += 1;
        }
        empty
    }
}

struct GtOres;

impl FeatureType for GtOres {
    fn place(&self, cx: &mut dyn FeatureContext, origin: [i32; 3]) -> Result<bool, FeatureError> {
        let Some(keys) = KEYS.get() else { return Ok(false) };
        let dim = match cx.config().get("dimension") {
            Some(DatapackValue::Int(v)) => Dim::from_gt_id(*v),
            _ => Some(Dim::Overworld),
        };
        let Some(dim) = dim else { return Ok(false) };
        let (mx, mz) = (origin[0] >> 4, origin[2] >> 4);
        // DimensionDef.getEffectiveDefForChunk: outside the End's main island it is EndAsteroids, which makes no veins.
        if dim == Dim::End && mx * mx + mz * mz > 16 * 16 {
            return Ok(false);
        }
        let world_seed = WORLD_SEED.load(Ordering::Relaxed);
        if !SEED_KNOWN.load(Ordering::Relaxed) {
            return Ok(false);
        }
        let first = cx.random().next_int();
        let mut rng = Xstr::new(i64::from(first.wrapping_abs().wrapping_add(1)));
        let mut world = Ctx { cx, states: HashMap::new() };
        let mut g = Gen { w: &mut world, keys, dim };
        let chunk = [mx * 16, mz * 16];
        g.small_ores(&mut rng, chunk[0], chunk[1]);
        for x in mx - MAX_VEIN_SIZE..mx + MAX_VEIN_SIZE + 1 {
            for z in mz - MAX_VEIN_SIZE..mz + MAX_VEIN_SIZE + 1 {
                if is_ore_chunk(x, z) {
                    g.vein(world_seed, chunk, x, z);
                }
            }
        }
        Ok(true)
    }
}

// ---- Small ore drops with fortune (GTOreAdapter.getSmallOreDrops). Fortune 0 (and explosions) is the loot table.

struct Fortune;

impl Component for Fortune {
    type Value = i32;
    fn id(&self) -> &str {
        "minecraft:enchantments"
    }
    fn decode(&self, value: &Tag) -> Option<i32> {
        let Tag::Compound(c) = value else { return None };
        let levels = match c.get(&crate::util::java("levels")) {
            Some(Tag::Compound(l)) => l,
            _ => c,
        };
        match levels.get(&crate::util::java("minecraft:fortune")) {
            Some(Tag::Int(v)) => Some(*v),
            Some(Tag::Short(v)) => Some(i32::from(*v)),
            Some(Tag::Byte(v)) => Some(i32::from(*v)),
            _ => Some(0),
        }
    }
    fn encode(&self, value: i32) -> Tag {
        Tag::Int(value) // never written: the port only reads a tool's enchantments
    }
}

pub fn loot_drops(host: &mut dyn ServerHost, event: &mut LootDropsEvent<'_, '_>) {
    let Some(keys) = KEYS.get() else { return };
    let cx = event.context;
    let Some((_, state)) = cx.block else { return };
    let Some(&(mi, si, true)) = keys.by_block.get(&state.block()) else { return };
    if cx.explosion.is_some() || cx.player.is_none() {
        return;
    }
    if state.property(&host.block_states(), "natural") != Ok(Some("true")) {
        return; // GTOreAdapter.getOreDrops: `if (!info.isNatural) fortune = 0;`
    }
    let fortune = cx.tool.and_then(|t| t.get(&Fortune)).unwrap_or(0).max(0);
    if fortune == 0 {
        return;
    }
    let m = &MATS[mi];
    let stone = &STONES[si];
    let Some(level) = host.level(cx.dimension) else { return };
    let total: u32 = m.drops.iter().map(|d| d.1).sum();
    let picks: Option<Vec<&'static str>> = level.with_random(host, |r| {
        let mut out = Vec::new();
        if total > 0 {
            let n = 1.max(m.mult + r.next_int_bound(1 + fortune * m.mult) / 2);
            for _ in 0..n {
                let mut k = r.next_int_bound(total as i32) as u32;
                for (id, w) in m.drops {
                    if k < *w {
                        out.push(*id);
                        break;
                    }
                    k -= w;
                }
            }
        }
        if r.next_int_bound(3 + fortune) > 1 {
            out.push(if r.next_int_bound(3) == 0 { stone.dust } else { stone.dust_impure });
        }
        out
    });
    let Some(picks) = picks else { return };
    event.drops.clear();
    for id in picks {
        if let Some(stack) = crate::util::item_key(&*host, id).and_then(|k| ItemStack::new(k, 1)) {
            let _ = event.drops.push(stack);
        }
    }
}

// ---- `/gregtech veins [radius]`: the vein of each grid cell around the player.

/// What a cell's vein is: the decision made this session (exact), or the first attempt's pick, which is the vein
/// unless its dry run fails in the terrain (then GT tries the next attempt).
pub fn describe(world_seed: i64, dim: Dim, sx: i32, sz: i32) -> String {
    let vseed = vein_seed(world_seed, dim, sx, sz);
    let (bx, bz) = (sx * 16, sz * 16);
    let text = |vi: usize, p: Option<Placement>, how: &str| {
        let v = &VEINS[vi];
        let ores: Vec<&str> = v.ores.iter().map(|&m| MATS[m].name).collect();
        let at = match p {
            Some(p) if dim.respects_heights() => format!(
                "y {}..{}, x {}..{}, z {}..{}",
                p.min_y - 1,
                p.min_y + 7,
                p.west,
                p.east - 1,
                p.north,
                p.south - 1
            ),
            Some(p) => format!("y set by the terrain, x {}..{}, z {}..{}", p.west, p.east - 1, p.north, p.south - 1),
            None => String::new(),
        };
        format!("[{bx}, {bz}] {} ({}) {at} [{how}]", v.name, ores.join(" / "))
    };
    if let Some(c) = cached(vseed) {
        return match c.vein {
            Some(vi) => text(vi, c.placement, "generated"),
            None => format!("[{bx}, {bz}] no vein [generated]"),
        };
    }
    let mut rng = Xstr::new(vseed);
    if rng.next_int(100) >= ORE_VEIN_CHANCE {
        return format!("[{bx}, {bz}] no vein (chance roll)");
    }
    let h = fnv_int(fnv_long(FNV_OFFSET, vseed), 0);
    let mut vrng = Xstr::new(h);
    let Some(vi) = find_random(&mut vrng, dim) else { return format!("[{bx}, {bz}] no veins in this dimension") };
    if dim == Dim::End && sx * sx + sz * sz > 256 {
        return format!("[{bx}, {bz}] no vein (End asteroid zone)");
    }
    vrng.set_seed(fnv_int(h, MATS[VEINS[vi].ores[0]].id));
    let v = &VEINS[vi];
    let (lo, hi) = v.heights[dim.index()];
    let min_y = lo + vrng.next_int(hi - lo - 5);
    let west = bx - vrng.next_int(v.size);
    let east = bx + 16 + vrng.next_int(v.size);
    let north = bz - vrng.next_int(v.size);
    let south = bz + 16 + vrng.next_int(v.size);
    let p = Placement { min_y, west, east, north, south, generation_seed: 0 };
    text(vi, Some(p), "predicted: first pick, not generated this session")
}

pub fn commands(event: &mut RegisterCommandsEvent<'_>) {
    for usage in ["gregtech veins", "gregtech veins <radius:integer(0,6)>"] {
        event.commands.push(Command::op(usage, 2).executes(|host, _source, inv| {
            let radius = match inv.argument("radius") {
                Some(CommandArgumentValue::Integer(r)) => *r,
                _ => 0,
            };
            let fail = |s: &str| Box::new(Text::literal(s.to_owned()));
            let dim_id = inv.dimension.id(&*host).map(str::to_owned).ok_or_else(|| fail("unknown dimension"))?;
            let dim = Dim::from_level(&dim_id).ok_or_else(|| fail("GregTech makes no ore veins in this dimension"))?;
            let seed = host.level(&dim_id).and_then(|l| l.seed(&*host)).ok_or_else(|| fail("no world seed"))?;
            let (cx, cz) = ((inv.position[0].floor() as i32) >> 4, (inv.position[2].floor() as i32) >> 4);
            let (ox, oz) = (cell_seed_chunk(cx), cell_seed_chunk(cz));
            let mut lines = vec![format!(
                "Ore vein cells around chunk {cx}, {cz} ({dim_id}); seed chunks every 3 chunks, block corner shown:"
            )];
            for dz in -radius..=radius {
                for dx in -radius..=radius {
                    lines.push(describe(seed, dim, ox + 3 * dx, oz + 3 * dz));
                }
            }
            let Some(player) = inv.player() else { return Err(fail(&lines.join("\n"))) };
            for l in &lines {
                let _ = player.tell(host, Text::literal(l.clone()));
            }
            Ok(lines.len() as i32 - 1)
        }));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn xstr_matches_java() {
        // new XSTR(0) uses 42; values hand-derived from the shift sequence.
        let mut a = Xstr::new(0);
        let mut b = Xstr::new(42);
        assert_eq!(a.next_int(100), b.next_int(100));
        let mut r = Xstr::new(1);
        let mut x: i64 = 1;
        x ^= x << 21;
        x ^= ((x as u64) >> 35) as i64;
        x ^= x << 4;
        assert_eq!(r.next_int_any(), (x & 0xFFFF_FFFF) as i32);
    }

    #[test]
    fn fnv_sign_extends() {
        // One byte 0x80 sign-extends to -128 before the xor.
        assert_eq!(fnv_byte(0, -128), (-128i64).wrapping_mul(FNV_PRIME));
        assert_eq!(fnv_int(FNV_OFFSET, 0), {
            let mut h = FNV_OFFSET;
            for _ in 0..4 {
                h = h.wrapping_mul(FNV_PRIME);
            }
            h
        });
    }

    #[test]
    fn grid() {
        assert!(is_ore_chunk(1, 1) && is_ore_chunk(-2, 4) && !is_ore_chunk(0, 1));
        assert_eq!(cell_seed_chunk(0), 1);
        assert_eq!(cell_seed_chunk(-1), -2);
        assert_eq!(cell_seed_chunk(5), 4);
    }

    #[test]
    fn weights_cover_the_table() {
        let mut seen = vec![false; VEINS.len()];
        for s in 0..20_000 {
            let mut r = Xstr::new(s);
            if let Some(i) = find_random(&mut r, Dim::Overworld) {
                assert!(VEINS[i].dims & 1 != 0);
                seen[i] = true;
            }
        }
        assert!(VEINS.iter().enumerate().all(|(i, v)| v.dims & 1 == 0 || seen[i]));
    }
}
