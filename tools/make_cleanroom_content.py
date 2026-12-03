#!/usr/bin/env python3
"""CLEAN ROOM content of the GT5u port: the rubber chain and coal coke / coke block / creosote.

Written ONLY from the two behaviour specs `..\\gt5u-cleanroom\\SPEC-ic2-rubber.md` and
`..\\gt5u-cleanroom\\SPEC-railcraft-coke.md` (public sources: wikis, GTNH's quest book, GT5u's own LGPL code), plus
this port's own code and Sunrise/vanilla 26.3 data formats. No IndustrialCraft 2 or Railcraft code, data, textures or
language files were read. Section numbers below ("rubber 2", "coke 1") point into those specs.

Run AFTER make_gt5u_content.py (which wipes assets/gregtech/items and data/gregtech/sunrise/item) and
make_gt5u_machines.py; make_gt5u_content.py calls this script last. Art: art/tools/draw_cleanroom.py (run it first if
the textures are missing; this script does not draw).

    python -I tools/make_cleanroom_content.py

Writes (all under gt5u-fork/):
  data/gregtech/sunrise/{block,item}/...      declarations (templates: vanilla oak log/leaves/sapling, coal, coal block)
  data/gregtech/sunrise/fluid/creosote.json   creosote becomes a world fluid with its bucket (coke 3)
  data/gregtech/context_int_provider/cooking  furnace burn times (coke 1, coke 2)
  data/gregtech/loot_table/blocks/...         drops (rubber 2, rubber 3)
  data/gregtech/recipe/...                    crafting / smelting the specs list (machine recipes: PENDING below)
  data/gregtech/worldgen/{feature,placed_feature}, data/gregtech/neoforge/biome_modifier   rubber trees (rubber 1)
  data/{minecraft,c,gregtech}/tags/...         tags (merged into existing files)
  assets/gregtech/{blockstates,models,items}  models; lang keys merged into en_us.json
"""
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NS = "gregtech"
A = os.path.join(HERE, "assets", NS)
D = os.path.join(HERE, "data", NS)


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def merge_tag(ns, kind, path, values):
    """Append `values` to a tag file (created if missing), keeping what is there."""
    p = os.path.join(HERE, "data", ns, "tags", kind, *path.split("/")) + ".json"
    doc = {"replace": False, "values": []}
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    for v in values:
        if v not in doc["values"]:
            doc["values"].append(v)
    write(p, doc)


def g(name):
    return "%s:%s" % (NS, name)


# =====================================================================================================================
# Defaults for the values the specs mark unknown (each is configurable as noted; STATUS.md lists them).
# =====================================================================================================================
SWAMP_RARITY = 2      # rubber 1: swamp 1 tree in 2 chunks (data: placed_feature/rubber_tree_swamp.json)
FOREST_RARITY = 8     # rubber 1: forest, birch forest, taiga 1 in 8 (data: placed_feature/rubber_tree_forest.json)
SAPLING_CHANCE = 0.028  # rubber 3: per leaf without shears/silk touch (Fortune: no effect, unknown; loot table)
LOG_RESIN_CHANCE = 0.15  # rubber 2: GTNH, per rubber log broken (loot table)
# Tapping odds and regrowth live in the server config gregtech/rubber.toml (src/rubber.rs).

# =====================================================================================================================
# Coke (SPEC-railcraft-coke.md 1-3)
# =====================================================================================================================
BURN = {"time_coal_coke": 3200, "time_coal_coke_block": 32000}
for name, ticks in BURN.items():
    # The same shape as vanilla's own cooking times: halved in a fast-cooking furnace (blast furnace / smoker rule).
    write(os.path.join(D, "context_int_provider", "cooking", name + ".json"), {
        "type": "minecraft:div", "left": ticks,
        "right": {"type": "minecraft:conditional", "condition": "minecraft:block/fast_cooking",
                  "on_false": "minecraft:cooking/normal_burn_time_reduction_factor",
                  "on_true": "minecraft:cooking/fast_burn_time_reduction_factor"}})


def fuel(name):
    return {"burn_time": "%s:cooking/%s" % (NS, name), "speed_multiplier": "minecraft:cooking/speed_default"}


# Coal coke: a template that is fuel already (coal) with its own burn time; stack 64. It is in no vanilla coal tag, so
# it can't stand in for coal or charcoal in crafting (coke 1).
write(os.path.join(D, "sunrise", "item", "coal_coke.json"),
      {"template": "minecraft:paper", "components": {"minecraft:cooking_fuel": fuel("time_coal_coke")}})
# The coke block: like a vanilla coal block (hardness 5, pickaxe: unknown, default), burns 32,000 ticks (coke 2). Not
# a fire source that burns forever (unknown, default no).
write(os.path.join(D, "sunrise", "block", "coke_block.json"), {
    "template": "minecraft:coal_block",
    "properties": {"hardness": 5.0, "explosion_resistance": 6.0, "requires_tool": True},
    "components": {"minecraft:cooking_fuel": fuel("time_coal_coke_block")}})
write(os.path.join(A, "items", "coal_coke.json"), {"model": {"type": "minecraft:model", "model": g("item/coal_coke")}})
write(os.path.join(A, "models", "item", "coal_coke.json"),
      {"parent": "minecraft:item/generated", "textures": {"layer0": g("item/coal_coke")}})
write(os.path.join(A, "models", "block", "coke_block.json"),
      {"parent": "minecraft:block/cube_all", "textures": {"all": g("block/coke_block")}})
write(os.path.join(A, "blockstates", "coke_block.json"), {"variants": {"": {"model": g("block/coke_block")}}})
write(os.path.join(A, "items", "coke_block.json"), {"model": {"type": "minecraft:model", "model": g("block/coke_block")}})

# Creosote (coke 3): GT's fluid becomes a world fluid (like water, not flammable: unknown 4, default) with a bucket.
# Its GT cell is GT5u's own `gregtech:creosote_cell` (make_gt5u_content.py). The tank-only declare_fluid in lib.rs is
# gone: this file now declares the fluid.
write(os.path.join(D, "sunrise", "fluid", "creosote.json"),
      {"sprite": g("block/fluids/creosote"), "temperature": 300, "world": {}})
write(os.path.join(A, "models", "block", "creosote.json"), {"textures": {"particle": g("block/fluids/creosote")}})
write(os.path.join(A, "blockstates", "creosote.json"), {"variants": {"": {"model": g("block/creosote")}}})
write(os.path.join(A, "items", "creosote_bucket.json"),
      {"model": {"type": "minecraft:model", "model": g("item/creosote_bucket")}})
write(os.path.join(A, "models", "item", "creosote_bucket.json"),
      {"parent": "minecraft:item/generated", "textures": {"layer0": g("item/creosote_bucket")}})

# =====================================================================================================================
# Rubber (SPEC-ic2-rubber.md 1-5)
# =====================================================================================================================
FACES = ["north", "south", "west", "east"]  # the spot's side; declared order, default first
RESIN = ["none", "wet", "dry"]
# The log: a vanilla oak log (axis, 300-tick fuel, hand/axe) with the spot's side and state (rubber 2). No random
# ticks: a dry spot regrows by one scheduled tick queued when it is tapped (src/rubber.rs). Hardness 1.0, blast
# resistance 5.0, any tool.
write(os.path.join(D, "sunrise", "block", "rubber_log.json"), {
    "template": "minecraft:oak_log",
    "properties": {"hardness": 1.0, "explosion_resistance": 5.0},
    "state_properties": {"facing": {"type": "enum", "values": FACES}, "resin": {"type": "enum", "values": RESIN}},
    "default_state": {"facing": "north", "resin": "none"}})
write(os.path.join(D, "sunrise", "block", "rubber_leaves.json"), {"template": "minecraft:oak_leaves"})
# The sapling: a vanilla sapling (random tick, 1/7 per stage, 2 stages, bone meal); src/rubber.rs swaps the tree it
# grows into for gregtech:rubber_tree (block_grow_feature).
write(os.path.join(D, "sunrise", "block", "rubber_sapling.json"), {"template": "minecraft:oak_sapling"})
# The treetap: 16 uses, stack 1 (rubber 4). Sticky resin and the plantball: stack 64, no fuel, no smelting.
write(os.path.join(D, "sunrise", "item", "treetap.json"),
      {"template": "minecraft:paper", "max_stack_size": 1,
       "components": {"minecraft:max_damage": 16, "minecraft:damage": 0}})
write(os.path.join(D, "sunrise", "item", "sticky_resin.json"), {"template": "minecraft:paper"})
write(os.path.join(D, "sunrise", "item", "plantball.json"), {"template": "minecraft:paper"})

T = NS + ":block/"
write(os.path.join(A, "models", "block", "rubber_log.json"),
      {"parent": "minecraft:block/cube_column", "textures": {"end": T + "rubber_log_top", "side": T + "rubber_log"}})
write(os.path.join(A, "models", "block", "rubber_log_horizontal.json"),
      {"parent": "minecraft:block/cube_column_horizontal",
       "textures": {"end": T + "rubber_log_top", "side": T + "rubber_log"}})
for wet in ("wet", "dry"):
    # The spot on the north face; the blockstate turns it to its side.
    write(os.path.join(A, "models", "block", "rubber_log_spot_%s.json" % wet), {
        "parent": "minecraft:block/cube",
        "textures": {"particle": T + "rubber_log", "down": T + "rubber_log_top", "up": T + "rubber_log_top",
                     "north": T + "rubber_log_spot_" + wet, "south": T + "rubber_log", "west": T + "rubber_log",
                     "east": T + "rubber_log"}})
Y_ROT = {"north": 0, "east": 90, "south": 180, "west": 270}
variants = {}
for axis in ("x", "y", "z"):
    for face in FACES:
        for resin in RESIN:
            if axis == "y" and resin != "none":
                v = {"model": g("block/rubber_log_spot_" + resin)}
                if Y_ROT[face]:
                    v["y"] = Y_ROT[face]
            elif axis == "y":
                v = {"model": g("block/rubber_log")}
            else:
                # Spots exist only on upright logs (worldgen); a sideways log shows plain bark whatever its state.
                v = {"model": g("block/rubber_log_horizontal"), "x": 90}
                if axis == "x":
                    v["y"] = 90
            variants["axis=%s,facing=%s,resin=%s" % (axis, face, resin)] = v
write(os.path.join(A, "blockstates", "rubber_log.json"), {"variants": variants})
write(os.path.join(A, "items", "rubber_log.json"), {"model": {"type": "minecraft:model", "model": g("block/rubber_log")}})

# Leaves: drawn in their own green (no biome tint), cut out like vanilla leaves.
write(os.path.join(A, "models", "block", "rubber_leaves.json"),
      {"parent": "minecraft:block/cube_all", "render_type": "minecraft:cutout_mipped",
       "textures": {"all": T + "rubber_leaves"}})
write(os.path.join(A, "blockstates", "rubber_leaves.json"), {"variants": {"": {"model": g("block/rubber_leaves")}}})
write(os.path.join(A, "items", "rubber_leaves.json"),
      {"model": {"type": "minecraft:model", "model": g("block/rubber_leaves")}})
write(os.path.join(A, "models", "block", "rubber_sapling.json"),
      {"parent": "minecraft:block/cross", "render_type": "minecraft:cutout", "textures": {"cross": T + "rubber_sapling"}})
write(os.path.join(A, "blockstates", "rubber_sapling.json"), {"variants": {"": {"model": g("block/rubber_sapling")}}})
write(os.path.join(A, "models", "item", "rubber_sapling.json"),
      {"parent": "minecraft:item/generated", "textures": {"layer0": T + "rubber_sapling"}})
write(os.path.join(A, "items", "rubber_sapling.json"),
      {"model": {"type": "minecraft:model", "model": g("item/rubber_sapling")}})
for item in ("treetap", "sticky_resin", "plantball"):
    write(os.path.join(A, "models", "item", item + ".json"),
          {"parent": "minecraft:item/handheld" if item == "treetap" else "minecraft:item/generated",
           "textures": {"layer0": g("item/" + item)}})
    write(os.path.join(A, "items", item + ".json"), {"model": {"type": "minecraft:model", "model": g("item/" + item)}})

# ---- Loot (26.3 format).
SE = {"type": "minecraft:survives_explosion"}


def self_drop(bid):
    return {"type": "minecraft:block",
            "pools": [{"condition": SE, "entries": [{"type": "minecraft:item", "name": g(bid)}], "rolls": 1}],
            "random_sequence": "%s:blocks/%s" % (NS, bid)}


write(os.path.join(D, "loot_table", "blocks", "coke_block.json"), self_drop("coke_block"))
write(os.path.join(D, "loot_table", "blocks", "rubber_sapling.json"), self_drop("rubber_sapling"))
log = self_drop("rubber_log")
log["pools"].append({"condition": {"type": "minecraft:all_of", "terms": [SE, {"type": "minecraft:random_chance", "chance": LOG_RESIN_CHANCE}]},
                     "entries": [{"type": "minecraft:item", "name": g("sticky_resin")}], "rolls": 1})
write(os.path.join(D, "loot_table", "blocks", "rubber_log.json"), log)
SHEARS_OR_SILK = {"type": "minecraft:any_of", "terms": ["minecraft:tool/can_shear", "minecraft:tool/can_silk_touch"]}
write(os.path.join(D, "loot_table", "blocks", "rubber_leaves.json"), {
    "type": "minecraft:block",
    "pools": [{"entries": [{"type": "minecraft:alternatives", "children": [
        {"type": "minecraft:item", "condition": SHEARS_OR_SILK, "name": g("rubber_leaves")},
        {"type": "minecraft:item",
         "condition": {"type": "minecraft:all_of",
                       "terms": [SE, {"type": "minecraft:random_chance", "chance": SAPLING_CHANCE}]},
         "name": g("rubber_sapling")}]}], "rolls": 1}],
    "random_sequence": "%s:blocks/rubber_leaves" % NS})

# ---- Tags.
merge_tag("minecraft", "block", "logs_that_burn", [g("rubber_log")])
merge_tag("minecraft", "item", "logs_that_burn", [g("rubber_log")])
merge_tag("minecraft", "block", "mineable/axe", [g("rubber_log")])
merge_tag("minecraft", "block", "leaves", [g("rubber_leaves")])
merge_tag("minecraft", "item", "leaves", [g("rubber_leaves")])
merge_tag("minecraft", "block", "mineable/hoe", [g("rubber_leaves")])
merge_tag("minecraft", "block", "saplings", [g("rubber_sapling")])
merge_tag("minecraft", "item", "saplings", [g("rubber_sapling")])
merge_tag("minecraft", "block", "mineable/pickaxe", [g("coke_block")])
for kind in ("block", "item"):
    merge_tag("c", kind, "logs/rubber", [g("rubber_log")])  # GT5u's logRubber / woodRubber
    merge_tag("c", kind, "storage_blocks/coal_coke", [g("coke_block")])
    merge_tag("c", kind, "storage_blocks", ["#c:storage_blocks/coal_coke"])
merge_tag("c", "item", "gems/coal_coke", [g("coal_coke")])
merge_tag("c", "item", "gems", ["#c:gems/coal_coke"])
merge_tag(NS, "item", "fuel_coke", [g("coal_coke")])  # GT5u's fuelCoke (the bronze boiler's coke fuel)
# Optional entries: the fluids exist (the game's fluid registry has both), but at pin 54595dff31 the worldgen data
# loader binds fluid tags against vanilla's five fluids only (sunrise-world generator/data.rs load_fluid_tags), and a
# required entry it can't find drops the whole tag there with a warning. Gameplay tags bind against the real registry.
write(os.path.join(HERE, "data", "c", "tags", "fluid", "creosote.json"),
      {"replace": False, "values": [{"id": g(n), "required": False} for n in ("creosote", "flowing_creosote")]})

# ---- Recipes the specs list that a vanilla workstation makes (26.3 format).
R = os.path.join(D, "recipe")
write(os.path.join(R, "coke_block.json"), {
    "type": "minecraft:crafting_shaped", "category": "building", "key": {"#": g("coal_coke")},
    "pattern": ["###", "###", "###"], "result": {"id": g("coke_block")}})
write(os.path.join(R, "coal_coke_from_coke_block.json"), {
    # 1 block -> 9 coke: assumed (coke 2, unknown 2), the usual storage-block rule.
    "type": "minecraft:crafting_shapeless", "ingredients": [g("coke_block")], "result": {"count": 9, "id": g("coal_coke")}})
write(os.path.join(R, "torch_from_coal_coke.json"), {
    "type": "minecraft:crafting_shaped", "key": {"#": "minecraft:stick", "X": g("coal_coke")},
    "pattern": ["X", "#"], "result": {"count": 8, "id": "minecraft:torch"}})
write(os.path.join(R, "sticky_resin_from_slime_ball.json"), {
    # GT5u SmelterRecipes: a slimeball smelts into sticky resin (vanilla furnace default time).
    "type": "minecraft:smelting", "cookingtime": 200, "experience": 0.0, "ingredient": "minecraft:slime_ball",
    "result": {"id": g("sticky_resin")}})
# No rubber planks (GTNH), no resin smelting (GT5u removes it), no planks treetap recipe (GTNH removes it).

# GT machine recipes from the specs whose machines are not in this port yet (STATUS.md, "pending"). Kept here as data
# for the machines' recipe maps once they exist: (map, inputs, outputs (id, count, chance/10000), fluids, ticks, EU/t).
PENDING = [
    ("extractor", [("sticky_resin", 1)], [("raw_rubber_dust", 3, 10000)], [], 300, 2),
    ("extractor", [("rubber_log", 1)], [("raw_rubber_dust", 1, 10000)], [], 300, 2),
    ("extractor", [("rubber_sapling", 1)], [("raw_rubber_dust", 1, 10000)], [], 300, 2),
    ("extractor", [("rubber_leaves", 16)], [("raw_rubber_dust", 1, 10000)], [], 300, 2),
    ("centrifuge", [("sticky_resin", 1)], [("raw_rubber_dust", 3, 10000), ("plantball", 1, 1000)],
     [("glue", 100)], 300, 5),
    ("centrifuge", [("rubber_log", 1), ("circuit", 2)],
     [("sticky_resin", 1, 5000), ("plantball", 1, 3750), ("carbon_dust", 1, 2500), ("wood_dust", 1, 2500)],
     [("methane", 60)], 200, 20),
    ("assembler", [("minecraft:piston", 1), ("sticky_resin", 1)], [("minecraft:sticky_piston", 1, 10000)], [], 100, 4),
    ("assembler", [("minecraft:stick", 1), ("sticky_resin", 1)], [("minecraft:torch", 6, 10000)], [], 40, 20),
    ("assembler", [("wood_fluid_pipe_medium", 3), ("wood_screw", 1)], [("treetap", 1, 10000)], [], 200, 8),
]

# ---- Rubber trees (rubber 1): our feature type (src/rubber.rs), the spec's biomes, one placed feature per rate.
write(os.path.join(D, "worldgen", "feature", "rubber_tree.json"), {
    "type": g("rubber_tree"), "min_trunk": 4, "max_trunk": 8, "spot_chance": 0.25, "max_spots": 3,
    "spike_min": 2, "spike_max": 3})


def placed(rarity):
    return {"feature": g("rubber_tree"), "placement": [
        {"type": "minecraft:rarity_filter", "chance": rarity},
        {"type": "minecraft:in_square"},
        {"type": "minecraft:surface_water_depth_filter", "max_water_depth": 0},
        {"type": "minecraft:heightmap", "heightmap": "OCEAN_FLOOR"},
        {"type": "minecraft:biome"},
        {"type": "minecraft:block_predicate_filter",
         "predicate": {"type": "minecraft:would_survive", "state": g("rubber_sapling")}}]}


write(os.path.join(D, "worldgen", "placed_feature", "rubber_tree_swamp.json"), placed(SWAMP_RARITY))
write(os.path.join(D, "worldgen", "placed_feature", "rubber_tree_forest.json"), placed(FOREST_RARITY))
BM = os.path.join(D, "neoforge", "biome_modifier")
write(os.path.join(BM, "rubber_trees_swamp.json"), {
    "type": "neoforge:add_features", "biomes": "minecraft:swamp", "features": g("rubber_tree_swamp"),
    "step": "vegetal_decoration"})
write(os.path.join(BM, "rubber_trees_forest.json"), {
    "type": "neoforge:add_features", "biomes": ["minecraft:forest", "minecraft:birch_forest", "minecraft:taiga"],
    "features": g("rubber_tree_forest"), "step": "vegetal_decoration"})

# ---- Creative tab: the machines tab keeps coke; the rubber chain follows it.
tab_p = os.path.join(D, "sunrise", "creative_tab", "machines.json")
with open(tab_p, encoding="utf-8") as f:
    tab = json.load(f)
for i in ("coal_coke", "coke_block", "creosote_bucket", "rubber_log", "rubber_leaves", "rubber_sapling", "treetap",
          "sticky_resin", "plantball"):
    if g(i) not in tab["items"]:
        tab["items"].append(g(i))
write(tab_p, tab)

# ---- Language (merged into the one en_us.json).
LANG = {
    "item.gregtech.coal_coke": "Coal Coke",
    "block.gregtech.coke_block": "Block of Coal Coke",
    "block.gregtech.creosote": "Creosote Oil",
    "item.gregtech.creosote_bucket": "Creosote Bucket",
    "block.gregtech.rubber_log": "Rubber Wood",
    "block.gregtech.rubber_leaves": "Rubber Leaves",
    "block.gregtech.rubber_sapling": "Rubber Sapling",
    "item.gregtech.treetap": "Treetap",
    "item.gregtech.sticky_resin": "Sticky Resin",
    "item.gregtech.plantball": "Plantball",
    "gregtech.tooltip.treetap": "Use on a rubber wood's resin spot to collect sticky resin",
}
lp = os.path.join(A, "lang", "en_us.json")
lang = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else {}
lang.pop("gregtech.cleanroom.coal_coke", None)
lang.update(LANG)
with open(lp, "w", encoding="utf-8", newline="\n") as f:
    json.dump(dict(sorted(lang.items())), f, ensure_ascii=False, separators=(",", ":"))

missing = [p for p in ("block/rubber_log", "block/rubber_log_top", "block/rubber_log_spot_wet", "block/rubber_log_spot_dry",
                       "block/rubber_leaves", "block/rubber_sapling", "block/coke_block", "item/coal_coke",
                       "item/treetap", "item/sticky_resin", "item/plantball", "item/creosote_bucket")
           if not os.path.isfile(os.path.join(A, "textures", *p.split("/")) + ".png")]
if missing:
    print("clean-room textures missing (run art/tools/draw_cleanroom.py):", missing)
print("clean-room content written: 5 blocks, 6 items, %d pending machine recipes" % len(PENDING))
