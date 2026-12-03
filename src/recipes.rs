//! GT recipe maps (`RecipeMap`/`RecipeMapBackend`): one data file per map under `data/<ns>/gt_recipe_maps/`, read by
//! our own server reload listener, written by `tools/make_gt5u_machines.py`. A map is indexed by input item once per
//! data load (tag inputs expanded then), so a machine's lookup touches only the recipes that use one of its inputs;
//! it runs when a machine wakes, never per tick.
//!
//! Matching is GT's `findRecipeQuery().items(...)` + `isRecipeInputEqual`: every recipe input must be covered by the
//! machine's input stacks of that item (amounts summed over slots); the first matching recipe in map order wins.
//! Consuming takes each input's amount from the slots in order.

use crate::util::*;
use mod_api::serde_json::{self, Value};
use mod_api::*;
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

pub const COKE_OVEN: &str = "gregtech:coke_oven";
pub const PRIMITIVE_BLAST: &str = "gregtech:primitive_blast";
pub const MACERATOR: &str = "gregtech:macerator";
pub const EXTRACTOR: &str = "gregtech:extractor";
pub const COMPRESSOR: &str = "gregtech:compressor";
pub const HAMMER: &str = "gregtech:hammer";
pub const ALLOY_SMELTER: &str = "gregtech:alloy_smelter";

/// A map as read from its file (ids, not keys: the reload has no host).
#[derive(Clone, Debug, Default)]
pub struct RawMap {
    pub recipes: Vec<RawRecipe>,
}

#[derive(Clone, Debug)]
pub struct RawRecipe {
    /// (item id or `#tag`, count); `None` keeps a place (GT keeps nulls inside its arrays).
    pub inputs: Vec<Option<(String, u32)>>,
    /// (item id, count, chance in 1/10000).
    pub outputs: Vec<Option<(String, u32, u32)>>,
    pub fluid_outputs: Vec<(String, i32)>,
    pub duration: i32,
    /// GT's mEUt (0 for the primitive maps).
    pub eut: i32,
}

fn parse_stack(v: &Value) -> Option<(String, u32)> {
    if v.is_null() {
        return None;
    }
    let count = v.get("count").and_then(Value::as_u64).unwrap_or(1).clamp(1, 64) as u32;
    if let Some(t) = v.get("tag").and_then(Value::as_str) {
        return Some((format!("#{t}"), count));
    }
    Some((v.get("item")?.as_str()?.to_owned(), count))
}

pub fn parse(doc: &Value) -> Option<(String, RawMap)> {
    let name = doc.get("map")?.as_str()?.to_owned();
    let mut map = RawMap::default();
    for r in doc.get("recipes")?.as_array()? {
        let list = |key: &str| r.get(key).and_then(Value::as_array).cloned().unwrap_or_default();
        let inputs: Vec<_> = list("inputs").iter().map(parse_stack).collect();
        let outputs = list("outputs")
            .iter()
            .map(|o| {
                let (id, n) = parse_stack(o)?;
                Some((id, n, o.get("chance").and_then(Value::as_u64).unwrap_or(10_000) as u32))
            })
            .collect();
        let fluid_outputs = list("fluid_outputs")
            .iter()
            .filter_map(|f| Some((f.get("fluid")?.as_str()?.to_owned(), f.get("amount")?.as_i64()? as i32)))
            .collect();
        let duration = r.get("duration").and_then(Value::as_i64).unwrap_or(0).max(1) as i32;
        let eut = r.get("eut").and_then(Value::as_i64).unwrap_or(0).clamp(0, i64::from(i32::MAX)) as i32;
        if inputs.iter().all(Option::is_none) {
            continue;
        }
        map.recipes.push(RawRecipe { inputs, outputs, fluid_outputs, duration, eut });
    }
    Some((name, map))
}

static RAW: Mutex<Option<HashMap<String, Arc<RawMap>>>> = Mutex::new(None);
static GENERATION: AtomicU64 = AtomicU64::new(1);

/// The reload listener: reads every `gt_recipe_maps/*.json`.
struct MapsListener;

impl ServerReloadListener for MapsListener {
    fn prepare(&self, context: &ServerReloadContext) -> Result<Box<dyn FnOnce() + Send + 'static>, ReloadResourceError> {
        let mut maps: HashMap<String, Arc<RawMap>> = HashMap::new();
        for id in context.list() {
            let Some(bytes) = context.read(id) else { continue };
            match serde_json::from_slice::<Value>(bytes).ok().as_ref().and_then(parse) {
                Some((name, map)) => {
                    // Several files may add to one map (a pack's extra recipes): appended in file order.
                    let entry = maps.entry(name).or_default();
                    Arc::make_mut(entry).recipes.extend(map.recipes);
                }
                None => eprintln!("[gregtech] {id}: not a GT recipe map, skipped"),
            }
        }
        Ok(Box::new(move || {
            *RAW.lock().unwrap_or_else(|e| e.into_inner()) = Some(maps);
            GENERATION.fetch_add(1, Ordering::Relaxed);
        }))
    }
}

pub fn add_reload_listener(event: &mut AddServerReloadListenersEvent<'_>) {
    let (Ok(id), Ok(conv)) = (Identifier::parse("gregtech:gt_recipe_maps"), FileToIdConverter::json("gt_recipe_maps")) else { return };
    if let Err(e) = event.listeners.add_listener(id, conv, Arc::new(MapsListener)) {
        eprintln!("[gregtech] recipe maps not read: {e:?}");
    }
}

/// An input as the machine matches it.
pub enum Matcher {
    Item(ItemKey),
    Tag(HashSet<ItemKey>),
}

impl Matcher {
    pub fn test(&self, item: ItemKey) -> bool {
        match self {
            Matcher::Item(k) => *k == item,
            Matcher::Tag(set) => set.contains(&item),
        }
    }
}

pub struct Recipe {
    pub inputs: Vec<Option<(Matcher, u32)>>,
    pub outputs: Vec<Option<ItemStack>>,
    /// Output chances in 1/10000, by output (the steam machines roll the first; the primitive ones never roll).
    pub chances: Vec<u32>,
    pub fluid_outputs: Vec<(String, i32)>,
    pub duration: i32,
    pub eut: i32,
}

/// A map with item keys resolved and its by-input index.
pub struct Resolved {
    pub recipes: Vec<Recipe>,
    by_item: HashMap<ItemKey, Vec<u32>>,
}

/// The item tags recipe inputs may name (tag keys are requested at registration).
pub const RECIPE_TAGS: [&str; 5] = ["minecraft:logs_that_burn", "minecraft:planks", "minecraft:saplings", "minecraft:leaves", "minecraft:wool"];
static TAGS: std::sync::OnceLock<Vec<(&'static str, TagKey<ItemKey>)>> = std::sync::OnceLock::new();

pub fn register_tags(r: &mut dyn Registrar) {
    let _ = TAGS.set(RECIPE_TAGS.iter().map(|t| (*t, r.tag_key(t).typed::<ItemKey>())).collect());
}

static RESOLVED: Mutex<Vec<(&'static str, u64, Arc<Resolved>)>> = Mutex::new(Vec::new());

fn resolve(host: &dyn Host, raw: &RawMap) -> Resolved {
    let mut tags: HashMap<String, HashSet<ItemKey>> = HashMap::new();
    for r in &raw.recipes {
        for (id, _) in r.inputs.iter().flatten() {
            if let Some(tag) = id.strip_prefix('#') {
                tags.entry(tag.to_owned()).or_default();
            }
        }
    }
    if !tags.is_empty() {
        // Once per data load: which items each tag input names.
        let known = TAGS.get();
        let keys: Vec<(String, TagKey<ItemKey>)> =
            tags.keys().filter_map(|t| Some((t.clone(), known?.iter().find(|(n, _)| *n == t.as_str())?.1))).collect();
        for t in tags.keys().filter(|t| !keys.iter().any(|(n, _)| n == *t)) {
            eprintln!("[gregtech] recipe tag #{t} is not one of RECIPE_TAGS; its recipes match nothing");
        }
        for item in host.item_keys() {
            for (name, tag) in &keys {
                if item.is_in_tag(host.tags(), *tag) == Some(true)
                    && let Some(set) = tags.get_mut(name)
                {
                    set.insert(item);
                }
            }
        }
    }
    let mut recipes = Vec::new();
    let mut by_item: HashMap<ItemKey, Vec<u32>> = HashMap::new();
    'recipe: for r in &raw.recipes {
        let mut inputs = Vec::new();
        for i in &r.inputs {
            match i {
                None => inputs.push(None),
                Some((id, n)) => {
                    let m = match id.strip_prefix('#') {
                        Some(tag) => Matcher::Tag(tags.get(tag).cloned().unwrap_or_default()),
                        None => match item_key(host, id) {
                            Some(k) => Matcher::Item(k),
                            None => {
                                eprintln!("[gregtech] recipe input {id} is no item; recipe skipped");
                                continue 'recipe;
                            }
                        },
                    };
                    inputs.push(Some((m, *n)));
                }
            }
        }
        let mut outputs = Vec::new();
        let mut chances = Vec::new();
        for o in &r.outputs {
            match o {
                None => {
                    outputs.push(None);
                    chances.push(10_000);
                }
                Some((id, n, c)) => {
                    let Some(stack) = item_key(host, id).and_then(|k| ItemStack::new(k, *n)) else {
                        eprintln!("[gregtech] recipe output {id} is no item; recipe skipped");
                        continue 'recipe;
                    };
                    outputs.push(Some(stack));
                    chances.push(*c);
                }
            }
        }
        let index = recipes.len() as u32;
        for (m, _) in inputs.iter().flatten() {
            match m {
                Matcher::Item(k) => by_item.entry(*k).or_default().push(index),
                Matcher::Tag(set) => {
                    for k in set {
                        by_item.entry(*k).or_default().push(index);
                    }
                }
            }
        }
        recipes.push(Recipe { inputs, outputs, chances, fluid_outputs: r.fluid_outputs.clone(), duration: r.duration, eut: r.eut });
    }
    for list in by_item.values_mut() {
        list.dedup();
    }
    Resolved { recipes, by_item }
}

/// The map `name`, resolved for the current data (rebuilt after a reload).
pub fn map(host: &dyn Host, name: &'static str) -> Option<Arc<Resolved>> {
    let generation = GENERATION.load(Ordering::Relaxed);
    let mut cache = RESOLVED.lock().unwrap_or_else(|e| e.into_inner());
    if let Some((_, _, m)) = cache.iter().find(|(n, g, _)| *n == name && *g == generation) {
        return Some(m.clone());
    }
    let raw = RAW.lock().unwrap_or_else(|e| e.into_inner()).as_ref()?.get(name)?.clone();
    let resolved = Arc::new(resolve(host, &raw));
    cache.retain(|(n, _, _)| *n != name);
    cache.push((name, generation, resolved.clone()));
    Some(resolved)
}

impl Resolved {
    /// Whether `inputs` hold every input of recipe `r` (isRecipeInputEqual without consuming).
    pub fn matches(&self, r: usize, inputs: &[Option<ItemStack>]) -> bool {
        self.recipes[r].inputs.iter().flatten().all(|(m, n)| {
            let have: u32 = inputs.iter().flatten().filter(|s| m.test(s.item())).map(|s| s.count()).sum();
            have >= *n
        })
    }

    /// findRecipeQuery().items(inputs).find(): the first recipe, in map order, the inputs cover.
    pub fn find(&self, inputs: &[Option<ItemStack>]) -> Option<usize> {
        self.find_max_eut(inputs, i32::MAX)
    }

    /// `find` with `.voltage(v)`: only recipes of at most `max_eut` EU/t.
    pub fn find_max_eut(&self, inputs: &[Option<ItemStack>], max_eut: i32) -> Option<usize> {
        let mut best: Option<u32> = None;
        for s in inputs.iter().flatten() {
            if let Some(list) = self.by_item.get(&s.item()) {
                for &i in list {
                    if best.is_some_and(|b| i >= b) {
                        break;
                    }
                    if self.recipes[i as usize].eut <= max_eut && self.matches(i as usize, inputs) {
                        best = Some(i);
                        break;
                    }
                }
            }
        }
        best.map(|b| b as usize)
    }

    /// isRecipeInputEqual(true, ...): take each input's amount from the slots in order (emptied slots become None).
    pub fn consume(&self, r: usize, inputs: &mut [Option<ItemStack>]) {
        for (m, n) in self.recipes[r].inputs.iter().flatten() {
            let mut left = *n;
            for slot in inputs.iter_mut() {
                if left == 0 {
                    break;
                }
                let Some(s) = slot.as_mut() else { continue };
                if !m.test(s.item()) {
                    continue;
                }
                let take = left.min(s.count());
                left -= take;
                if take == s.count() {
                    *slot = None;
                } else {
                    let _ = s.set_count(s.count() - take);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_shipped_maps_parse() {
        for (file, name, at_least) in [
            ("data/gregtech/gt_recipe_maps/coke_oven.json", COKE_OVEN, 3),
            ("data/gregtech/gt_recipe_maps/primitive_blast.json", PRIMITIVE_BLAST, 100),
        ] {
            let text = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/").to_owned() + file).unwrap();
            let (n, map) = parse(&serde_json::from_str(&text).unwrap()).unwrap();
            assert_eq!(n, name);
            assert!(map.recipes.len() >= at_least, "{name}: {}", map.recipes.len());
            for r in &map.recipes {
                assert!(r.inputs.len() <= 3 && r.outputs.len() <= 3);
                assert!(r.inputs.iter().flatten().all(|(_, n)| *n <= 64));
            }
        }
    }

    #[test]
    fn steel_from_iron_and_coal_keeps_the_ash_in_the_third_slot() {
        let text = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/data/gregtech/gt_recipe_maps/primitive_blast.json")).unwrap();
        let (_, map) = parse(&serde_json::from_str(&text).unwrap()).unwrap();
        let r = &map.recipes[0];
        assert_eq!(r.inputs[0], Some(("minecraft:iron_ingot".into(), 1)));
        assert_eq!(r.inputs[1], None);
        assert_eq!(r.inputs[2], Some(("minecraft:coal".into(), 4)));
        assert_eq!(r.outputs[0].as_ref().map(|o| o.0.as_str()), Some("gregtech:steel_ingot"));
        assert_eq!(r.outputs[2].as_ref().map(|o| (o.0.as_str(), o.2)), Some(("gregtech:dark_ash_dust", 4444)));
        assert_eq!(r.duration, 7200);
    }
}
