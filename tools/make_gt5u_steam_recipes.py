#!/usr/bin/env python3
"""Writes the GT recipe maps of the steam-age machines of the GT5u port (bronze/steel macerator, extractor, compressor,
forge hammer, alloy smelter): `data/gregtech/gt_recipe_maps/{macerator,extractor,compressor,hammer,alloy_smelter}.json`,
read by `src/recipes.rs`. The steam furnace uses vanilla smelting, so there is no furnace map.

Sources (GT5-Unofficial @ b1aee6fa1a, LGPL-3.0), in the order GT registers them (first match wins in a GT map):
 1. Recycling (GTOreDictUnificator.processRecycling -> GTRecipeRegistrator.registerMaterialRecycling ->
    registerReverseMacerating), batch-registered when the load phase starts:
    - every item of a recyclable OrePrefix (`ItemData(prefix, material)`, the prefix's secondary material as byproduct),
    - the explicit compositions of loaders/preload/LoaderGTItemData (vanilla items; these also get the forge hammer
      CRYSTAL rule, as `aAllowHammer = mPrefix == null`).
 2. loaders/postload/MachineRecipeLoader, in its order: AlloySmelterRecipes, CompressorRecipes, ExtractorRecipes,
    ForgeHammerRecipes, Pulverizer.
 3. GTPostLoad.processOreDictRegistrations: the oreprocessing registrators (LoaderOreProcessing order) for every oredict
    entry, GT's own items first (MetaGeneratedItem order = gen/generated_items.json), then the vanilla items
    LoaderGTOreDictionary registers: ProcessingBlock, ProcessingCrushedOre, ProcessingDirty, ProcessingDust,
    ProcessingGem, ProcessingIngot, ProcessingLens, ProcessingNugget, ProcessingOre, ProcessingRawOre, ProcessingPlate,
    ProcessingPure, ProcessingStick (only their item-in/item-out macerator/extractor/compressor/hammer/alloy smelter
    recipes).
 The extractor's rubber recipes are the clean-room ones of tools/make_cleanroom_content.py's PENDING list (read from its
 source, not run), in place of GT's IC2 resin/rubber wood/sapling/leaves recipes.

Out of scope (counted in the summary): recipes with fluids, cells, molds (alloy smelter molding), programmed circuits,
IC2/Railcraft/AE2/Thaumcraft/other-mod items, GT's metal/gem storage blocks and ItemList items the port has no item for,
and GTRecipeRegistrator.registerUsagesForMaterials (crafting-shape recycling of tools/armour).

Port items: `gregtech:<id>` with the ids of gen/generated_items.json (all exist in assets/gregtech/items); where GT
unifies to a vanilla item it is used (iron/gold/copper ingot and nugget, diamond, emerald, lapis, quartz, coal,
charcoal, redstone, glowstone, sugar, blaze powder/rod, stick, paper, gunpowder, brick, nether brick, ender pearl/eye,
nether star and the vanilla storage blocks; copper's GT block becomes minecraft:copper_block). The oredict ore inputs
are the vanilla ore blocks (GT registers them as `ore<Material>`), plus their deepslate/nether variants and the vanilla
raw ores (raw_iron/raw_copper/raw_gold as `rawOre<Material>`), which 1.7.10 did not have.

Run: python -I tools/make_gt5u_steam_recipes.py   (stdlib only; writes only the five files named above)

GTNH_LATER (places where GTNH or GT5u's merged GTNH addons differ; not ported, revisit later):
 - gtnhlanth LanthanidesRecipeOutputs.convertOre, goodgenerator NaquadahRecipeOutputs.convert and bartworks
   PlatinumSludgeOutputs.convertSmelting rewrite ore-processing outputs for the lanthanide, naquadah and platinum-group
   materials; their source is not in deps, so they are treated as the identity here.
 - NewHorizonsCoreMod replaces/removes many of these recipes in GTNH (e.g. bronze/steel processing, wood, rubber); not
   applied (GT5u's own rules only).
 - Werkstoff-loader materials (Calcium, Magnesia, Salt, RockSalt, Spodumene...) are skipped by GT5u's own blacklists
   here and handled by bartworks in GTNH.
 - Ore re-registrations (AnyIron, AnyCopper, AnyBronze, AnyRubber...) give duplicate recipes with the same outputs in
   GT; not repeated.
"""
import ast
import json
import os
import re
from collections import Counter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTSRC = os.path.join(os.path.dirname(HERE), "deps", "GT5-Unofficial", "src", "main", "java", "gregtech")
ITEMS = set(f[:-5] for f in os.listdir(os.path.join(HERE, "assets", "gregtech", "items")) if f.endswith(".json"))
OUT = os.path.join(HERE, "data", "gregtech", "gt_recipe_maps")

M = 3628800
TICKS = 1
SECONDS = 20
MINUTES = 60 * SECONDS
STEAM_MAX_EUT = 32


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


mats_list = load("gen/materials.json")
mats_list = mats_list["materials"] if isinstance(mats_list, dict) else mats_list
MATS = {}
for _m in mats_list:
    MATS.setdefault(_m["name"], _m)
    MATS.setdefault(_m["java_field"], _m)
    for _a in _m.get("java_aliases") or []:
        MATS.setdefault(_a, _m)
prefixes_list = load("gen/prefixes.json")
prefixes_list = prefixes_list["prefixes"] if isinstance(prefixes_list, dict) else prefixes_list
PREFIX = {p["name"]: p for p in prefixes_list}
gen = load("gen/generated_items.json")
gen = gen["items"] if isinstance(gen, dict) else gen
GEN = {(g["prefix"], g["material"]): g["item_id"] for g in gen}


# ---- Reused from tools/make_gt5u_tools.py (read from its source, not run: running it rewrites the tool files):
# Materials.getMass() from Element.java (`ELEM`, `mass`) and getProcessingMaterialTierEU() (`VOLT`, `tier`).
def _reuse(path, names, with_marker):
    with open(path, encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    parts = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            parts.append(ast.get_source_segment(src, node))
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
            parts.append(ast.get_source_segment(src, node))
        elif isinstance(node, ast.With) and with_marker in ast.get_source_segment(src, node):
            parts.append(ast.get_source_segment(src, node))
    return "\n".join(parts)


_ns = {"os": os, "re": re, "GTSRC": GTSRC, "MATS": MATS, "M": M, "ELEM": {}, "_mass": {}}
exec(_reuse(os.path.join(HERE, "tools", "make_gt5u_tools.py"), {"mass", "tier", "VOLT"}, "Element.java"), _ns)
_ns["TC"] = _ns["ELEM"]["Tc"]
mass = _ns["mass"]
tier = _ns["tier"]
IV = 8192  # TierEU.IV = V[IV]

# ---- Materials.setMultipliers (post-init calls, not in materials.json).
SMELT_MULT, BYPRODUCT_MULT = {}, {}
with open(os.path.join(GTSRC, "api", "enums", "Materials.java"), encoding="utf-8") as _f:
    _body = re.search(r"private static void setMultipliers\(\) \{(.*?)\n    \}", _f.read(), re.S).group(1)
for _st in _body.split(";"):
    _mm = re.match(r"\s*(\w+)", _st)
    if not _mm:
        continue
    for _kind, _n in re.findall(r"\.set(Smelting|ByProduct)Multiplier\((\d+)\)", _st):
        (SMELT_MULT if _kind == "Smelting" else BYPRODUCT_MULT)[_mm.group(1)] = int(_n)


def mat(name):
    return MATS.get(name)


def sub(m, tag):
    return tag in (m.get("sub_tags_effective") or [])


def is_(m, *names):
    return m["name"] in names or m["java_field"] in names


def macerate_into(m):
    return MATS.get(m.get("macerating_into") or "", m)


def smelt_into(m):
    return MATS.get(m.get("smelting_into") or "", m)


def direct_smelting(m):
    return MATS.get(m.get("direct_smelting") or "", m)


def byproducts(m):
    return [MATS[b] for b in (m.get("ore_byproducts") or []) if b in MATS]


def bp_mult(m):
    return BYPRODUCT_MULT.get(m["java_field"], BYPRODUCT_MULT.get(m["name"], 1))


def calc_eu(m, default):
    """GTUtility.calculateRecipeEU."""
    return tier(m) or default


def prefix_amount(name):
    return PREFIX[name]["material_amount"]


def _eval_amount(expr):
    """`dust.materialAmount * 2 + ring.materialAmount` -> material units."""
    e = re.sub(r"([A-Za-z]\w*)\.materialAmount", lambda mm: str(prefix_amount(mm.group(1))), expr)
    if not re.fullmatch(r"[\d\s+\-*/()L]+", e):
        raise SystemExit("can't evaluate amount: " + expr)
    return eval(e.replace("L", ""), {"__builtins__": {}}) // 1


def secondary(prefix):
    """OrePrefixes.mSecondaryMaterial as (material, amount), or None."""
    s = PREFIX[prefix].get("secondary_material")
    if not s:
        return None
    name, expr = s.split(",", 1)
    m = mat(name.strip().replace("Materials.", ""))
    return (m, int(_eval_amount(expr))) if m else None


BLOCK_IGNORED = set(PREFIX["block"]["ignored_materials"] or [])

# ---- Vanilla items GT registers in its oredict (LoaderGTOreDictionary, and the unification used by the port in
# tools/make_gt5u_tools.py). Copper: 1.7.10 had none; the port unifies GT's copper ingot/nugget/block to vanilla.
V = lambda i: "minecraft:" + i
VANILLA = {
    ("ingot", "Iron"): V("iron_ingot"), ("ingot", "Gold"): V("gold_ingot"), ("ingot", "Copper"): V("copper_ingot"),
    ("nugget", "Iron"): V("iron_nugget"), ("nugget", "Gold"): V("gold_nugget"), ("nugget", "Copper"): V("copper_nugget"),
    ("gem", "Diamond"): V("diamond"), ("gem", "Emerald"): V("emerald"), ("gem", "Lapis"): V("lapis_lazuli"),
    ("gem", "NetherQuartz"): V("quartz"), ("gem", "Coal"): V("coal"), ("gem", "Charcoal"): V("charcoal"),
    ("gem", "EnderPearl"): V("ender_pearl"), ("gem", "EnderEye"): V("ender_eye"), ("gem", "NetherStar"): V("nether_star"),
    ("dust", "Redstone"): V("redstone"), ("dust", "Glowstone"): V("glowstone_dust"), ("dust", "Sugar"): V("sugar"),
    ("dust", "Blaze"): V("blaze_powder"), ("dust", "Gunpowder"): V("gunpowder"),
    ("ingot", "Brick"): V("brick"), ("ingot", "NetherBrick"): V("nether_brick"),
    ("stick", "Wood"): V("stick"), ("stick", "Blaze"): V("blaze_rod"), ("plate", "Paper"): V("paper"),
    ("block", "Iron"): V("iron_block"), ("block", "Gold"): V("gold_block"), ("block", "Diamond"): V("diamond_block"),
    ("block", "Emerald"): V("emerald_block"), ("block", "Lapis"): V("lapis_block"), ("block", "Coal"): V("coal_block"),
    ("block", "Redstone"): V("redstone_block"), ("block", "NetherQuartz"): V("quartz_block"),
    ("block", "Copper"): V("copper_block"),
}
# Oredict members with no 1.7.10 counterpart (inputs only): the deepslate/nether ore variants and the raw ores.
ORES = {
    "Coal": ["coal_ore", "deepslate_coal_ore"], "Iron": ["iron_ore", "deepslate_iron_ore"],
    "Lapis": ["lapis_ore", "deepslate_lapis_ore"], "Redstone": ["redstone_ore", "deepslate_redstone_ore"],
    "Gold": ["gold_ore", "deepslate_gold_ore", "nether_gold_ore"], "Diamond": ["diamond_ore", "deepslate_diamond_ore"],
    "Emerald": ["emerald_ore", "deepslate_emerald_ore"], "NetherQuartz": ["nether_quartz_ore"],
    "Copper": ["copper_ore", "deepslate_copper_ore"],
}
EXTRA = {("rawOre", "Iron"): [V("raw_iron")], ("rawOre", "Copper"): [V("raw_copper")],
         ("rawOre", "Gold"): [V("raw_gold")]}
for _k, _v in ORES.items():
    EXTRA[("ore", _k)] = [V(x) for x in _v]


def gt_has(prefix, m):
    """GTOreDictUnificator.get(prefix, m, 1) != null (GT has an item of that name; the port has all of GT's)."""
    return m is not None and ((prefix, m["name"]) in GEN or (prefix, m["name"]) in VANILLA)


def unified(prefix, m):
    if m is None:
        return None
    v = VANILLA.get((prefix, m["name"]))
    if v:
        return v
    g = GEN.get((prefix, m["name"]))
    return "gregtech:" + g if g and g in ITEMS else None


def members(prefix, m):
    """Every item carrying the oredict name `prefix + material` (GT matches a recipe input by oredict unification)."""
    out = []
    g = GEN.get((prefix, m["name"]))
    if g and g in ITEMS:
        out.append("gregtech:" + g)
    for x in [VANILLA.get((prefix, m["name"]))] + EXTRA.get((prefix, m["name"]), []):
        if x and x not in out:
            out.append(x)
    return out


def st(iid, count):
    return {"item": iid, "count": int(count)} if iid and count > 0 else None


def get(prefix, m, count=1, replacement=None):
    """GTOreDictUnificator.get(prefix, material, [replacement,] amount)."""
    s = st(unified(prefix, m), count)
    if s is None and replacement is not None:
        return dict(replacement, count=int(count))
    return s


def get_dust(m, amount):
    """GTOreDictUnificator.getDust(material, amount): the dust grade the amount fits."""
    if m is None or amount <= 0:
        return None
    r = None
    if amount % M == 0 or amount >= M * 16:
        r = get("dust", m, amount // M)
    if r is None and ((amount * 4) % M == 0 or amount >= M * 8):
        r = get("dustSmall", m, (amount * 4) // M)
    if r is None and amount * 9 >= M:
        r = get("dustTiny", m, (amount * 9) // M)
    return r


def amount(s, n):
    return dict(s, count=n) if s else None


def first(*xs):
    for x in xs:
        if x is not None:
            return x
    return None


def select_in_list(i, default, lst):
    """GTUtility.selectItemInList."""
    if not lst:
        return default
    if len(lst) <= i:
        return lst[-1]
    return lst[max(i, 0)]


# ---- The maps.
MAPS = {
    "macerator": ("gt.recipe.macerator", (1, 4)),
    "extractor": ("gt.recipe.extractor", (1, 1)),
    "compressor": ("gt.recipe.compressor", (1, 1)),
    "hammer": ("gt.recipe.hammer", (1, 2)),
    "alloy_smelter": ("gt.recipe.alloysmelter", (2, 1)),
}
RECIPES = {k: [] for k in MAPS}
SEEN = {k: set() for k in MAPS}
SKIPS = Counter()
DUPES = Counter()


def add(mp, inputs, outputs, duration, eut, chances=None, why=""):
    """GTRecipeBuilder...addTo(map). `inputs`/`outputs` are stacks or None (a missing item); chances in 1/10000."""
    tag = "%s: %s" % (mp, why) if why else mp
    if not inputs or any(s is None for s in inputs):
        SKIPS[tag + " (input item not in port)"] += 1
        return
    outs = list(outputs)
    if chances:
        outs = [None if (o is None or c <= 0) else (dict(o, chance=c) if c < 10000 else o)
                for o, c in zip(outs, list(chances) + [10000] * (len(outs) - len(chances)))]
    while outs and outs[-1] is None:
        outs.pop()
    if not outs:
        SKIPS[tag + " (output item not in port)"] += 1
        return
    for s in inputs + [o for o in outs if o]:
        if not (1 <= s["count"] <= 64):
            SKIPS[tag + " (stack count outside 1..64)"] += 1
            return
    key = json.dumps(inputs, sort_keys=True)
    if key in SEEN[mp]:
        DUPES[mp] += 1  # GT keeps both; the later one can never match (first match wins)
        return
    SEEN[mp].add(key)
    r = {"inputs": inputs, "outputs": outs, "duration": int(duration), "eut": int(eut)}
    if eut > STEAM_MAX_EUT:
        r["above_steam_eut"] = True
    RECIPES[mp].append(r)


def add_each(mp, input_options, outputs, duration, eut, chances=None, why=""):
    """One recipe per combination of oredict members (input_options: list of lists of stacks)."""
    combos = [[]]
    for opts in input_options:
        if not opts:
            SKIPS["%s: %s (input item not in port)" % (mp, why) if why else mp + " (input item not in port)"] += 1
            return
        combos = [c + [o] for c in combos for o in opts]
    for c in combos:
        add(mp, c, outputs, duration, eut, chances, why)


def opts(prefix, m, count):
    return [st(i, count) for i in members(prefix, m)] if m else []


# =====================================================================================================================
# 1. Recycling: registerMaterialRecycling -> registerReverseMacerating (GTRecipeRegistrator.java:184, 456)
# =====================================================================================================================
def reverse_macerate(stack, main, byprods, allow_hammer, why):
    """registerReverseMacerating(stack, ItemData(main, byprods...), aAllowHammer)."""
    stacks = [(macerate_into(m), a) for (m, a) in [main] + byprods if m is not None]
    if not stacks or stacks[0][1] < 0:
        return
    t_amount = sum(a * mass(m) for m, a in stacks)
    outs = [get_dust(m, a) for m, a in stacks]
    outs = [o for o in outs if o is not None]
    if outs:
        dur = 1 if is_(stacks[0][0], "Marble") else max(16, t_amount // M)
        add("macerator", [stack], outs, dur * TICKS, 4, why=why)
    else:
        SKIPS["macerator: %s (no dust for the material)" % why] += 1
    if not allow_hammer:
        return
    for m, a in stacks:
        if sub(m, "CRYSTAL") and not sub(m, "METAL") and not is_(m, "Glass") and get_dust(m, a) is not None:
            add("hammer", [dict(stack, count=1)], [get_dust(m, a)], 10 * SECONDS, 30, why=why)
            break


def material_recycling(stack, main, byprods, explicit, why):
    """registerMaterialRecycling(ItemStack, ItemData) guards (GTRecipeRegistrator.java:184)."""
    m, a = main
    if stack["item"] in (V("blaze_rod"), V("quartz_block"), V("obsidian"), V("bricks")):
        SKIPS["macerator: %s (GT excludes this item)" % why] += 1
        return
    if m is None or not m.get("auto_generate_recycle_recipes", True) or a <= 0:
        return
    reverse_macerate(stack, main, byprods, explicit, why)


# Prefixed items: shouldRegisterMaterialRecycling (prefix recyclable), not a fluid container (cells, buckets).
for g in gen:
    p = PREFIX.get(g["prefix"])
    if not p or not p["recyclable"] or not p["material_based"]:
        continue
    if p["container"]:
        SKIPS["macerator: recycling (cells/buckets out of scope)"] += 1
        continue
    m = mat(g["material"])
    if m is None or g["item_id"] not in ITEMS:
        continue
    sec = secondary(g["prefix"])
    material_recycling(st("gregtech:" + g["item_id"], 1), (m, p["material_amount"]), [sec] if sec else [], False,
                       "recycling")
for (pname, mname), iid in VANILLA.items():
    p = PREFIX[pname]
    if p["recyclable"] and not p["container"] and mat(mname):
        sec = secondary(pname)
        material_recycling(st(iid, 1), (mat(mname), p["material_amount"]), [sec] if sec else [], False, "recycling")

# LoaderGTItemData: explicit compositions of vanilla items (1.7.10 ids -> today's; a wildcard meta -> every variant).
COLORS = ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray", "light_gray", "cyan", "purple",
          "blue", "brown", "green", "red", "black"]
WOODS = ["oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry", "pale_oak", "bamboo"]
_m = mat
ITEM_DATA = [
    (["hay_block"], ("Wheat", 32659200), []), (["wheat"], ("Wheat", 3628800), []),
    (["snowball"], ("Snow", 3628800), []), (["snow_block"], ("Snow", 14515200), []),
    (["glowstone"], ("Glowstone", 14515200), []),
    (["redstone_lamp"], ("Glowstone", 14515200), [("Redstone", 4 * M)]),
    (["ice"], ("Ice", 3628800), []), (["packed_ice"], ("Ice", 7257600), []),
    (["clay_ball"], ("Clay", 1814400), []), (["clay"], ("Clay", 7257600), []),
    (["terracotta"], ("Clay", 3628800), []), ([c + "_terracotta" for c in COLORS], ("Clay", 3628800), []),
    (["bricks"], ("Brick", 3628800), []),
    (["book", "written_book", "writable_book", "enchanted_book"], ("Paper", 10886400), []),
    (["enchanted_golden_apple"], ("Gold", 9 * M * 8), []), (["golden_apple"], ("Gold", M * 8), []),
    (["golden_carrot"], ("Gold", M // 9 * 8), []), (["glistering_melon_slice"], ("Gold", M // 9 * 8), []),
    (["minecart"], ("Iron", 18144000), []), (["iron_door"], ("Iron", 21772800), []),
    (["cauldron"], ("Iron", 25401600), []), (["iron_bars"], ("Iron", 10886400 // 8), []),
    (["anvil"], ("Iron", 108864000), []), (["chipped_anvil"], ("Iron", 72576000), []),
    (["damaged_anvil"], ("Iron", 36288000), []),
    (["hopper"], ("Iron", 18144000), [("Wood", 29030400)]),
    (["tripwire_hook"], ("Iron", prefix_amount("ring") * 2), [("Wood", 3628800)]),
    (["glass_bottle"], ("Glass", 3628800), []),
    ([c + "_stained_glass" for c in COLORS], ("Glass", 3628800), []), (["glass"], ("Glass", 3628800), []),
    ([c + "_stained_glass_pane" for c in COLORS], ("Glass", 1360800), []), (["glass_pane"], ("Glass", 1360800), []),
    (["clock"], ("Gold", 14515200), [("Redstone", 3628800)]),
    (["compass"], ("Iron", 14515200), [("Redstone", 3628800)]),
    (["iron_horse_armor"], ("Iron", 29030400), [("Leather", 21772800)]),
    (["golden_horse_armor"], ("Gold", 29030400), [("Leather", 21772800)]),
    (["diamond_horse_armor"], ("Diamond", 29030400), [("Leather", 21772800)]),
    (["leather"], ("Leather", 3628800), []),
    (["beacon"], ("NetherStar", 3628800), [("Obsidian", 10886400), ("Glass", 18144000)]),
    (["enchanting_table"], ("Diamond", 7257600), [("Obsidian", 14515200), ("Paper", 10886400)]),
    (["ender_chest"], ("EnderEye", 3628800), [("Obsidian", 29030400)]),
    (["bookshelf"], ("Paper", 32659200), [("Wood", 21772800)]),
    (["lever"], ("Stone", 3628800), [("Wood", 1814400)]),
    (["sand", "red_sand"], ("Sand", 3628800), []),
    (["sandstone", "chiseled_sandstone", "cut_sandstone"], ("Sand", 3628800), []),
    (["smooth_stone_slab"], ("Stone", 1814400), []), (["sandstone_slab"], ("Sand", 1814400), []),
    (["petrified_oak_slab"], ("Wood", 1814400), []), (["cobblestone_slab"], ("Stone", 1814400), []),
    (["stone_brick_slab"], ("Stone", 1814400), []),
    (["stone"], ("Stone", 3628800), []), (["furnace"], ("Stone", 29030400), []),
    (["stone_bricks", "mossy_stone_bricks", "cracked_stone_bricks", "chiseled_stone_bricks"], ("Stone", 3628800), []),
    (["cobblestone"], ("Stone", 3628800), []), (["mossy_cobblestone"], ("Stone", 3628800), []),
    (["stone_button"], ("Stone", 3628800), []), (["stone_pressure_plate"], ("Stone", 7257600), []),
    (["ladder"], ("Wood", 3628800), []), ([w + "_button" for w in WOODS], ("Wood", 3628800), []),
    ([w + "_pressure_plate" for w in WOODS], ("Wood", 7257600), []),
    ([w + "_fence" for w in WOODS], ("Wood", 5443200), []), (["bowl"], ("Wood", 3628800), []),
    ([w + "_sign" for w in WOODS], ("Wood", 7257600), []), ([w + "_door" for w in WOODS], ("Wood", 21772800), []),
    (["chest"], ("Wood", 29030400), []), (["trapped_chest"], ("Wood", 29030400), []),
    (["redstone_torch"], ("Wood", 1814400), [("Redstone", 3628800)]),
    (["note_block"], ("Wood", 29030400), [("Redstone", 3628800)]),
    (["jukebox"], ("Wood", 29030400), [("Diamond", 3628800)]),
    (["crafting_table"], ("Wood", 14515200), []),
    (["piston", "sticky_piston"], ("Stone", 14515200), [("Wood", 10886400)]),
    (["dispenser", "dropper"], ("Stone", 25401600), [("Redstone", 3628800)]),
    (["light_weighted_pressure_plate"], ("Gold", 7257600), []),
    (["heavy_weighted_pressure_plate"], ("Iron", 7257600), []),
    (["porkchop", "beef", "chicken", "cod", "salmon", "tropical_fish", "pufferfish"], ("MeatRaw", 3628800),
     [("Bone", 403200)]),
    (["cooked_porkchop", "cooked_beef", "cooked_chicken", "cooked_cod", "cooked_salmon"], ("MeatCooked", 3628800),
     [("Bone", 403200)]),
]
# Not ported from LoaderGTItemData: mod items (TwilightForest, AE2, Forestry, IC2, Railcraft, Thaumcraft, HarvestCraft,
# NewHorizonsCoreMod, EnderIO), ItemList items (IC2 casings/cans/fuel rods, cells), the double slabs (no item today),
# the snow layer (amount -1: never recycled) and potions (fluid containers).
SKIPS["macerator: LoaderGTItemData mod/ItemList items, double slabs, potions (not in port)"] += 26
for ids, (mname, a), bps in ITEM_DATA:
    for i in ids:
        material_recycling(st(V(i), 1), (_m(mname), a), [(_m(b), ba) for b, ba in bps], True, "item data")


# =====================================================================================================================
# 2. MachineRecipeLoader
# =====================================================================================================================
# ---- AlloySmelterRecipes.java (alloys from their components).
ALLOYS = [
    ("Tetrahedrite", 3, "Tin", 1, "Bronze", 3), ("Tetrahedrite", 3, "Zinc", 1, "Brass", 3),
    ("Copper", 3, "Tin", 1, "Bronze", 4), ("Copper", 3, "Zinc", 1, "Brass", 4),
    ("Copper", 1, "Nickel", 1, "Cupronickel", 2), ("Copper", 1, "Redstone", 4, "RedAlloy", 1),
    ("AnnealedCopper", 3, "Tin", 1, "Bronze", 4), ("AnnealedCopper", 3, "Zinc", 1, "Brass", 4),
    ("AnnealedCopper", 1, "Nickel", 1, "Cupronickel", 2), ("AnnealedCopper", 1, "Redstone", 4, "RedAlloy", 1),
    ("Iron", 1, "Tin", 1, "TinAlloy", 2), ("CastIron", 1, "Tin", 1, "TinAlloy", 2),
    ("Iron", 2, "Nickel", 1, "Invar", 3), ("CastIron", 2, "Nickel", 1, "Invar", 3),
    ("Tin", 9, "Antimony", 1, "SolderingAlloy", 10), ("Lead", 4, "Antimony", 1, "BatteryAlloy", 5),
    ("Gold", 1, "Silver", 1, "Electrum", 2), ("Magnesium", 1, "Aluminium", 2, "Magnalium", 3),
    ("Silver", 1, "Electrotine", 4, "BlueAlloy", 1), ("Boron", 1, "Glass", 7, "BorosilicateGlass", 8),
]
for a, na, b, nb, c, nc in ALLOYS:
    ma, mb, mc = mat(a), mat(b), mat(c)
    out = get("ingot", mc, nc)
    if out is None:
        SKIPS["alloy_smelter: alloy (no output ingot)"] += 1
        continue
    dur, eut = nc * 50, 30 // 2
    has1, has2 = gt_has("ingot", ma), gt_has("ingot", mb)
    if has1:
        add_each("alloy_smelter", [opts("ingot", ma, na), opts("dust", mb, nb)], [out], dur, eut, why="alloy")
        if has2:
            add_each("alloy_smelter", [opts("ingot", ma, na), opts("ingot", mb, nb)], [out], dur, eut, why="alloy")
    if has2:
        add_each("alloy_smelter", [opts("dust", ma, na), opts("ingot", mb, nb)], [out], dur, eut, why="alloy")
    add_each("alloy_smelter", [opts("dust", ma, na), opts("dust", mb, nb)], [out], dur, eut, why="alloy")
add_each("alloy_smelter", [opts("dust", mat("RubberRaw"), 3), opts("dust", mat("Sulfur"), 1)],
         [get("ingot", mat("Rubber"), 1)], 10 * SECONDS, 7, why="rubber")
SKIPS["alloy_smelter: glass tube (mold)"] += 1
# Glass dyeing (from ProcessingDye): Dyes.VALUES is dyeBlack..dyeWhite; stained glass meta 15 - index = the same colour.
for color in reversed(COLORS):
    out = st(V(color + "_stained_glass"), 8)
    add("alloy_smelter", [get("dust", mat("Glass"), 8), st(V(color + "_dye"), 1)], [out], 10 * SECONDS, 7, why="dye")
    add("alloy_smelter", [st(V("glass"), 8), st(V(color + "_dye"), 1)], [out], 10 * SECONDS, 7, why="dye")

# ---- CompressorRecipes.java
C = "compressor"
add(C, [get("dust", mat("Netherrack"), 4)], [st(V("netherrack"), 3)], 5 * SECONDS, 2)
add(C, [get("dust", mat("Endstone"), 4)], [st(V("end_stone"), 3)], 5 * SECONDS, 2)
SKIPS[C + ": IC2/AE2/ItemList/cell/fluid recipes (not in port)"] += 14
add(C, [get("dust", mat("Lapis"), 1)], [get("plate", mat("Lapis"), 1)], 15 * SECONDS, 2)
add(C, [st(V("sand"), 4)], [st(V("sandstone"), 1)], 15 * SECONDS, 2)
add(C, [st(V("clay_ball"), 4)], [st(V("clay"), 1)], 15 * SECONDS, 2)
add(C, [st(V("brick"), 4)], [st(V("bricks"), 1)], 15 * SECONDS, 2)
add(C, [st(V("nether_brick"), 4)], [st(V("nether_bricks"), 1)], 15 * SECONDS, 2)
add(C, [st(V("water_bucket"), 1)], [st(V("snow_block"), 1)], 15 * SECONDS, 2)
add(C, [st(V("snowball"), 4)], [st(V("snow_block"), 1)], 15 * SECONDS, 2)
add(C, [st(V("snow_block"), 1)], [st(V("ice"), 1)], 15 * SECONDS, 2)
add(C, [get("dust", mat("Wood"), 8)], [get("plate", mat("Wood"), 1)], 15 * SECONDS, 2)
add(C, [st(V("ice"), 2)], [st(V("packed_ice"), 1)], 15 * SECONDS, 2)
add(C, [get("dust", mat("Ice"), 1)], [st(V("ice"), 1)], 15 * SECONDS, 2)
add(C, [st(V("quartz"), 4)], [st(V("quartz_block"), 1)], 15 * SECONDS, 2)
add(C, [get("dust", mat("Glowstone"), 4)], [st(V("glowstone"), 1)], 15 * SECONDS, 2)
# OreDictItemStack("treeSapling", 8) -> IC2 plantball (the clean room's gregtech:plantball).
RECIPES[C].append({"inputs": [{"tag": "minecraft:saplings", "count": 8}],
                   "outputs": [{"item": "gregtech:plantball", "count": 1}], "duration": 15 * SECONDS, "eut": 2})

# ---- ExtractorRecipes.java; the rubber recipes are the clean room's (tools/make_cleanroom_content.py PENDING).
with open(os.path.join(HERE, "tools", "make_cleanroom_content.py"), encoding="utf-8") as _f:
    _src = _f.read()
PENDING = next(ast.literal_eval(n.value) for n in ast.parse(_src).body
               if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PENDING" for t in n.targets))
_ns_id = lambda i: i if ":" in i else "gregtech:" + i


def pending(machine, first_input):
    for mach, ins, outs, fl, dur, eut in PENDING:
        if mach == machine and ins[0][0] == first_input and not fl:
            add("extractor", [st(_ns_id(i), n) for i, n in ins], [st(_ns_id(o), n) for o, n, _c in outs], dur, eut,
                chances=[c for _o, _n, c in outs], why="clean room")


E = "extractor"
pending("extractor", "rubber_log")  # OreDictItemStack("logRubber")
add(E, [st(V("bookshelf"), 1)], [st(V("book"), 3)], 15 * SECONDS, 2)
add(E, [st(V("slime_ball"), 1)], [get("dust", mat("RubberRaw"), 2)], 15 * SECONDS, 2)
pending("extractor", "sticky_resin")  # IC2_Resin
pending("extractor", "rubber_sapling")
pending("extractor", "rubber_leaves")
SKIPS[E + ": cells, food cans, batteries (not in port)"] += 2 + 1 + 24
add(E, [st(V("clay"), 1)], [st(V("clay_ball"), 4)], 15 * SECONDS, 2)
add(E, [st(V("bricks"), 1)], [st(V("brick"), 4)], 15 * SECONDS, 2)
add(E, [st(V("nether_bricks"), 1)], [st(V("nether_brick"), 4)], 15 * SECONDS, 2)
add(E, [st(V("snow_block"), 1)], [st(V("snowball"), 4)], 15 * SECONDS, 2)

# ---- ForgeHammerRecipes.java
H = "hammer"
add(H, [st(V("stone_bricks"), 1)], [st(V("cracked_stone_bricks"), 1)], 10 * TICKS, 15)
add(H, [st(V("stone"), 1)], [st(V("cobblestone"), 1)], 10 * TICKS, 15)
add(H, [st(V("cobblestone"), 1)], [st(V("gravel"), 1)], 10 * TICKS, 15)
add(H, [st(V("gravel"), 1)], [st(V("sand"), 1)], 10 * TICKS, 15)
for _i in ("sandstone", "chiseled_sandstone", "cut_sandstone"):
    add(H, [st(V(_i), 1)], [st(V("sand"), 1)], 10 * TICKS, 15)
add(H, [st(V("ice"), 1)], [get("dust", mat("Ice"), 1)], 10 * TICKS, 15)
add(H, [st(V("packed_ice"), 1)], [get("dust", mat("Ice"), 2)], 10 * TICKS, 15)
add(H, [st(V("bricks"), 1)], [st(V("brick"), 3)], 10 * TICKS, 15)
add(H, [st(V("nether_bricks"), 1)], [st(V("nether_brick"), 3)], 10 * TICKS, 15)
for c in COLORS:
    add(H, [st(V(c + "_stained_glass"), 1)], [get("dust", mat("Glass"), 1)], 10 * TICKS, 15)
add(H, [st(V("glass"), 1)], [get("dust", mat("Glass"), 1)], 10 * TICKS, 10)
for c in COLORS:
    add(H, [st(V(c + "_stained_glass_pane"), 1)], [get("dustTiny", mat("Glass"), 3)], 10 * TICKS, 15)
add(H, [st(V("glass_pane"), 1)], [get("dustTiny", mat("Glass"), 3)], 10 * TICKS, 15)
add(H, [get("ingot", mat("Brick"), 1)], [get("dustSmall", mat("Brick"), 1)], 10 * TICKS, 15)
add(H, [None], [get("dust", mat("Fireclay"), 1)], 10 * TICKS, 15, why="ItemList.Firebrick")
add(H, [st("gregtech:firebricks", 1)], [None], 10 * TICKS, 15, why="ItemList.Firebrick")
SKIPS[H + ": HEE/BiomesOPlenty/ProjectRed ores (not in port)"] += 3

# ---- Pulverizer.java
P = "macerator"
RECIPES[P].append({"inputs": [{"tag": "minecraft:logs_that_burn", "count": 1}],  # OreDictItemStack("logWood")
                   "outputs": [get("dust", mat("Wood"), 6), dict(get("dust", mat("Wood"), 1), chance=8000)],
                   "duration": 20 * SECONDS, "eut": 2})
SKIPS[P + ": mod items, ItemList machines/coils/pipes, Werkstoff gems, non-vanilla stone oredicts (not in port)"] += 63
add(P, [st(V("chainmail_boots"), 1)], [get("dust", mat("Steel"), 1)], mass(mat("Steel")) * TICKS, 4)
for _i in ("quartz_block", "chiseled_quartz_block", "quartz_pillar"):
    add(P, [st(V(_i), 1)], [get("dust", mat("NetherQuartz"), 4)], 19 * SECONDS + 12 * TICKS, 4)
add(P, [st(V("sugar_cane"), 1)], [get("dust", mat("Sugar"), 1)], 2 * SECONDS + 10 * TICKS, 2)
add(P, [st(V("blaze_rod"), 1)], [st(V("blaze_powder"), 3), st(V("blaze_powder"), 1)], 20 * SECONDS, 2,
    chances=[10000, 5000])
add(P, [st(V("cobweb"), 1)], [st(V("string"), 1), st(V("string"), 1)], 20 * SECONDS, 2, chances=[10000, 5000])
add(P, [st(V("bone"), 1)], [st(V("bone_meal"), 4)], 15 * SECONDS, 2)
add(P, [st(V("quartz_stairs"), 1)], [get("dust", mat("NetherQuartz"), 6)], 15 * SECONDS, 30)
add(P, [st(V("item_frame"), 1)], [st(V("leather"), 1), get_dust(mat("Wood"), prefix_amount("stick") * 4)],
    20 * SECONDS, 2, chances=[10000, 9500])
add(P, [st(V("bow"), 1)], [st(V("string"), 3), get_dust(mat("Wood"), prefix_amount("stick") * 3)], 20 * SECONDS, 2,
    chances=[10000, 9500])
add(P, [get("ingot", mat("Brick"), 1)], [get("dustSmall", mat("Brick"), 1)], 5 * SECONDS, 2)
add(P, [st(V("bricks"), 1)], [get("dust", mat("Brick"), 1)], 10 * SECONDS, 2)
add(P, [st(V("brick_stairs"), 1)], [get("dustSmall", mat("Brick"), 6)], 20 * SECONDS, 2)
add(P, [st("gregtech:bricked_blast_furnace", 1)], [get("dust", mat("Brick"), 8), get("dust", mat("Iron"), 1)],
    20 * SECONDS, 2)
RECIPES[P].append({"inputs": [{"tag": "minecraft:saplings", "count": 1}],  # OreDictItemStack("treeSapling")
                   "outputs": [get("dustSmall", mat("Wood"), 2)], "duration": 20 * SECONDS, "eut": 2})
for _i in ("sandstone", "chiseled_sandstone", "cut_sandstone"):  # stoneSand
    add(P, [st(V(_i), 1)], [st(V("sand"), 1)], 20 * SECONDS, 2)
add(P, [st(V("end_stone"), 1)], [get("dustImpure", mat("Endstone"), 1), get("dustTiny", mat("Tungstate"), 1)],
    20 * SECONDS, 2, chances=[10000, 500])
add(P, [st(V("netherrack"), 1)], [get("dustImpure", mat("Netherrack"), 1), get("nugget", mat("Gold"), 1)],
    20 * SECONDS, 2, chances=[10000, 500])


# =====================================================================================================================
# 3. Ore processing (LoaderOreProcessing registrators, per oredict entry)
# =====================================================================================================================
def p_block(m, s):
    """ProcessingBlock."""
    if is_(m, "Ichorium", "NetherQuartz"):
        return
    gem, ingot = gt_has("gem", m), gt_has("ingot", m)
    if gem:
        add("hammer", [s], [get("gem", m, 9)], 5 * SECONDS, 24, why="block")
    if ingot and m["name"] not in BLOCK_IGNORED and not is_(m, "Obsidian"):
        add_each("compressor", [opts("ingot", m, 9)], [get("block", m, 1)], mass(m) * 2 * TICKS, calc_eu(m, 2),
                 why="block")


def p_dirty(m, s):
    """ProcessingDirty (crushed)."""
    if sub(m, "NO_ORE_PROCESSING"):
        return
    mi = macerate_into(m)
    add("hammer", [s], [get("dustImpure", mi, 1)], 10, 15, why="crushed")
    add("macerator", [s], [get("dustImpure", mi, 1, get("dust", mi, 1)),
                           get("dust", select_in_list(0, mi, byproducts(m)), 1)], 20 * SECONDS, 2,
        chances=[10000, 1000], why="crushed")


def p_pure(m, s):
    """ProcessingPure (crushedPurified)."""
    if sub(m, "NO_ORE_PROCESSING"):
        return
    mi = macerate_into(m)
    add("hammer", [s], [get("dustPure", mi, 1)], 10, 15, why="purified")
    add("macerator", [s], [get("dustPure", mi, 1, get("dust", mi, 1)),
                           get("dust", select_in_list(1, mi, byproducts(m)), 1)], 20 * SECONDS, 2,
        chances=[10000, 1000], why="purified")


def p_centrifuged(m, s):
    """ProcessingCrushedOre (crushedCentrifuged)."""
    if sub(m, "NO_ORE_PROCESSING"):
        return
    mi = macerate_into(m)
    add("hammer", [s], [get("dust", mi, 1)], 10 * TICKS, 15, why="centrifuged")
    add("macerator", [s], [get("dust", mi, 1), get("dust", select_in_list(2, mi, byproducts(m)), 1)], 20 * SECONDS, 2,
        chances=[10000, 1000], why="centrifuged")


def p_dust(m, s):
    """ProcessingDust, prefix dust: the compressor recipes (only when the dust doesn't smelt to an ingot)."""
    if gt_has("ingot", smelt_into(m)) and not sub(m, "NO_SMELTING"):
        return
    if sub(m, "NO_WORKING"):
        return
    ignored = m["name"] in BLOCK_IGNORED
    if (not ignored and not gt_has("gem", m) and gt_has("block", m)
            and not is_(m, "Clay", "Netherrack", "Prismarine")):
        add("compressor", [dict(s, count=9)], [get("block", m, 1)], 15 * SECONDS, 2, why="dust")
    if ((ignored or not gt_has("block", m))
            and not is_(m, "GraniteRed", "GraniteBlack", "Basalt", "Marble", "Glass", "Obsidian", "Glowstone", "Paper",
                        "TranscendentMetal", "Clay", "Wood", "Carbon", "Stone")):
        if gt_has("plate", m):
            add("compressor", [s], [get("plate", m, 1)], 15 * SECONDS, 2, why="dust")


GEM_SKIP = ("Salt", "RockSalt", "Spodumene", "NetherQuartz")


def p_gem(m, s, prefix):
    """ProcessingGem."""
    if is_(m, *GEM_SKIP):
        return
    if prefix == "gem":
        if m["name"] not in BLOCK_IGNORED and gt_has("block", m) and not is_(m, "Iridium"):
            add("compressor", [dict(s, count=9)], [get("block", m, 1)], 15 * SECONDS, 2, why="gem")
        elif not gt_has("block", m):
            SKIPS["compressor: gem (GT gem block not in port)"] += 1
        if sub(m, "NO_SMASHING"):
            if gt_has("gemFlawed", m):
                add("hammer", [s], [get("gemFlawed", m, 2)], 3 * SECONDS + 4 * TICKS, 15, why="gem")
        elif gt_has("plate", m) and not is_(m, "Iridium"):
            add("hammer", [s], [get("plate", m, 1)], max(mass(m), 1), calc_eu(m, 16), why="gem")
    elif prefix == "gemExquisite":
        add("hammer", [s], [get("gemFlawless", m, 2)], 3 * SECONDS + 4 * TICKS, 15, why="gem")
    elif prefix == "gemFlawed":
        add("hammer", [s], [get("gemChipped", m, 2)], 3 * SECONDS + 4 * TICKS, 15, why="gem")
    elif prefix == "gemFlawless":
        add("hammer", [s], [get("gem", m, 2)], 3 * SECONDS + 4 * TICKS, 15, why="gem")


def p_ingot(m, s):
    """ProcessingIngot, prefix ingot."""
    if is_(m, "Calcium", "Magnesia"):
        return
    reverse_macerate(s, (m, prefix_amount("ingot")), [], False, "ingot")
    if not sub(m, "NO_SMASHING"):
        if tier(m) < IV and gt_has("plate", m):
            add("hammer", [dict(s, count=3)], [get("plate", m, 2)], max(mass(m), 1), calc_eu(m, 16), why="ingot")
    if not gt_has("block", m):
        SKIPS["compressor: 9 ingots -> block (GT metal block not in port)"] += 1


def p_lens(m, s):
    """ProcessingLens: the compressor recipe (ChromaticGlass only)."""
    if is_(m, "ChromaticGlass"):
        add_each("compressor", [opts("dust", m, 16)], [get("lens", m, 1)], 10 * MINUTES, 1966080, why="lens")


def p_nugget(m, s):
    """ProcessingNugget: the reverse macerating (the alloy smelter mold recipes are out of scope)."""
    if is_(m, "Calcium", "Magnesia"):
        return
    reverse_macerate(s, (m, prefix_amount("nugget")), [], False, "nugget")
    SKIPS["alloy_smelter: nugget/ingot molding (molds)"] += 1


def ore_recipes(m, s, raw, stone_dust, multiplier=1):
    """ProcessingOre.registerStandardOreRecipes / ProcessingRawOre.registerStandardOreRecipes."""
    t = m  # mOreReplacement is the material itself for every material
    gem = get("gem", t, 1)
    dust = get("dust", t, 1, gem)
    cleaned = get("crushedPurified", t, 1, dust)
    n = m["ore_multiplier"] * multiplier
    crushed = get("crushed", t, n)
    if crushed is None:
        crushed = get("dustImpure", t, n, amount(first(cleaned, dust, gem), n))
    prim_mat, prim = None, None
    for b in byproducts(m):
        if prim is None:
            prim_mat, prim = b, get("dust", b, 1)
    if prim_mat is None:
        prim_mat = t
    if prim is None:
        prim = dust
    if crushed is None or (not raw and is_(m, "Knightmetal")):
        return
    add("hammer", [s], [amount(gem, crushed["count"]) if gem else crushed], 10, 15, why="ore")
    byp = get("gem", prim_mat, 1, amount(prim, 1) if prim else None)
    if sub(t, "PULVERIZING_CINNABAR"):
        byp = get("crystal", mat("Cinnabar"), 1, byp)
    chance = 0 if prim is None else prim["count"] * (5 if raw else 10) * multiplier * bp_mult(m) * 100
    add("macerator", [s], [amount(crushed, 2 * crushed["count"]), byp, stone_dust], 20 * SECONDS, 2,
        chances=[10000, chance, 5000], why="raw ore" if raw else "ore")


def p_ore(m, s):
    if sub(m, "NO_ORE_PROCESSING") or is_(m, "Oilsands"):
        return
    # vanilla ore blocks: OreManager knows no stone type, so the stone dust is the `ore` prefix's secondary (Stone)
    sm, sa = secondary("ore")
    ore_recipes(m, s, False, get_dust(sm, sa))


def p_raw(m, s):
    if sub(m, "NO_ORE_PROCESSING") or sub(m, "ICE_ORE") or is_(m, "Oilsands"):
        return
    sm, sa = secondary("rawOre")
    ore_recipes(m, s, True, get_dust(sm, sa))


def p_superdense(m, s):
    """ProcessingPlate.registerPlateSuperdense."""
    if not sub(m, "NO_SMASHING") or sub(m, "STRETCHY"):
        add_each("compressor", [opts("plate", m, 64)], [s], max(mass(m) * 32, 1), calc_eu(m, 96), why="superdense")


def p_stick(m, s):
    """ProcessingStick: the forge hammer recipe."""
    if is_(m, "Salt", "RockSalt", "Spodumene", "Calcium", "Magnesia"):
        return
    if not sub(m, "NO_SMASHING") and gt_has("stickLong", m):
        add("hammer", [dict(s, count=2)], [get("stickLong", m, 1)], max(mass(m), 1), calc_eu(m, 16), why="stick")


HANDLERS = {  # in LoaderOreProcessing's order per prefix
    "block": [p_block], "crushedCentrifuged": [p_centrifuged], "crushed": [p_dirty], "dust": [p_dust],
    "gem": [lambda m, s: p_gem(m, s, "gem")], "gemExquisite": [lambda m, s: p_gem(m, s, "gemExquisite")],
    "gemFlawed": [lambda m, s: p_gem(m, s, "gemFlawed")], "gemFlawless": [lambda m, s: p_gem(m, s, "gemFlawless")],
    "ingot": [p_ingot], "lens": [p_lens], "nugget": [p_nugget], "ore": [p_ore], "rawOre": [p_raw],
    "plateSuperdense": [p_superdense], "crushedPurified": [p_pure], "stick": [p_stick],
}


def register(prefix, m, iid):
    for h in HANDLERS.get(prefix, []):
        h(m, st(iid, 1))


for g in gen:  # GT's own items, MetaGeneratedItem order
    m = mat(g["material"])
    if m is not None and g["item_id"] in ITEMS and g["prefix"] in HANDLERS:
        register(g["prefix"], m, "gregtech:" + g["item_id"])
for (pname, mname), iid in VANILLA.items():  # LoaderGTOreDictionary's vanilla items
    if mat(mname) is not None:
        register(pname, mat(mname), iid)
for (pname, mname), iids in EXTRA.items():  # today's extra oredict members (deepslate/nether ores, raw ores)
    for iid in iids:
        register(pname, mat(mname), iid)

# =====================================================================================================================
# Write
# =====================================================================================================================
os.makedirs(OUT, exist_ok=True)
for name, (gt_name, (ins, outs)) in MAPS.items():
    recipes = RECIPES[name]
    assert all(len(r["inputs"]) <= ins and len(r["outputs"]) <= outs for r in recipes), name
    doc = {
        "_comment": "Written by tools/make_gt5u_steam_recipes.py from GT5-Unofficial (LGPL-3.0); edit the tool, "
                    "not this file.",
        "map": "gregtech:" + name,
        "gt_name": gt_name,
        # RecipeMaps maxIO item slots (hammer: GT allows 2 inputs, every recipe here has 1); no fluid recipes here.
        "max_io": {"items_in": ins, "items_out": outs, "fluids_in": 0, "fluids_out": 0},
        "recipes": recipes,
    }
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    over = sum(1 for r in recipes if r.get("above_steam_eut"))
    print("%-14s %5d recipes (%d above %d EU/t), %d duplicate inputs dropped"
          % (name, len(recipes), over, STEAM_MAX_EUT, DUPES[name]))
print("skipped:")
for k, v in sorted(SKIPS.items()):
    print("  %5d  %s" % (v, k))
