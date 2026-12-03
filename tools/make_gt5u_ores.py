"""F7 ore blocks for the GT5u port: GT5u's ore blocks (GTBlockOre via GTOreAdapter) for every material that generates in
the steam-age dimensions, on GT5u's stone types there, big and small, plus the vanilla-ore removal, the vein table
for the code (src/ores_gen.rs) and the W guide page.

    python -I tools/make_gt5u_ores.py          (run tools/extract_gt5u_veins.py first: it writes gen/veins.json)

Reads gen/veins.json, gen/materials.json, gen/generated_items.json, art/texture-audit.json and GT5u's block icons in
deps/GT5u-history. Writes, under gt5u-fork/ (the files of the last run are listed in gen/ore_blocks.json and removed
first, so a rerun leaves no stale block):
  data/gregtech/sunrise/block/<ore>.json      template stone, the stone's hardness/resistance/sounds, state `natural`
  assets/gregtech/blockstates/<ore>.json      both `natural` states -> one shared model
  assets/gregtech/items/<ore>.json            the shared model with the material's tint
  data/gregtech/loot_table/blocks/<ore>.json  GT5u's drops (FortuneItem; small ores: SmallOreDrops + stone dust)
  assets/gregtech/models/block/ores/...       one model per (stone, icon set, big/small, glow): stone, tinted ore
                                              layer (tintindex 0), untinted overlay
  assets/gregtech/textures/block/materialicons/<set>/ore*.png   GT5u's files where the audit says "ship"
  tags (pickaxe, tool levels, dragon_immune, infiniburn, c:ores/<mat>), creative tab "GregTech Ores", lang,
  data/gregtech/neoforge/biome_modifier/{gt_ores_*,remove_vanilla_ores}.json, worldgen feature + placed feature per
  dimension, src/ores_gen.rs, assets/gregtech/ae2guide/ores.md, art/PLACEHOLDERS.md ("Ore blocks" section).
"""
import json, os, re, shutil, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTRES = os.path.join(os.path.dirname(HERE), "deps", "GT5u-history", "src", "main", "resources", "assets", "gregtech")
BICONS = os.path.join(GTRES, "textures", "blocks", "materialicons")
NS = "gregtech"
A, D = os.path.join(HERE, "assets", NS), os.path.join(HERE, "data", NS)


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def wj(path, obj, pretty=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        if pretty:
            json.dump(obj, f, indent=2, ensure_ascii=False)
            f.write("\n")
        else:
            json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def snake(s):
    s = re.sub(r"[^0-9A-Za-z]+", "_", s)
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)
    s = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", s)
    return re.sub(r"_+", "_", s).strip("_").lower()


veins_data = load("gen/veins.json")
mats = load("gen/materials.json")
mats = {m["name"]: m for m in (mats["materials"] if isinstance(mats, dict) else mats)}
gen = load("gen/generated_items.json")
gen = gen["items"] if isinstance(gen, dict) else gen
items = {(g["prefix"], g["material"]): "%s:%s" % (NS, g["item_id"]) for g in gen}
all_item_ids = set(items.values())
audit = load("art/texture-audit.json")

# ---- GT5u's StoneType entries for the steam-age dimensions, in StoneType enum order (findStoneType walks that order).
# `block` is the 26.3 block the stone type matches (GT5u: Blocks.stone meta 0, Blocks.netherrack, Blocks.end_stone,
# EtFuturumRequiem's deepslate (any meta) and tuff, both only in the Overworld: addAllowedDimensions(OW)).
# Hardness, resistance and sounds are the stone's (GTBlockOre.getBlockHardness / getExplosionResistance / getSound).
# `rich`: isRich() (netherOreYieldMultiplier / endOreYieldMultiplier, both true by default). Dusts: StoneBuilder.setDust;
# deepslate and tuff take NewHorizonsCoreMod's dusts in GTNH, which are not in this port: the default stone dusts stand in.
STONES = [
    dict(key="stone", java="Stone", block="minecraft:stone", tex={"all": "minecraft:block/stone"}, hardness=1.5,
         resistance=6.0, sounds="minecraft:stone", name="", idp="", rich=False, dust="Stone", dims=None),
    dict(key="netherrack", java="Netherrack", block="minecraft:netherrack", tex={"all": "minecraft:block/netherrack"},
         hardness=0.4, resistance=0.4, sounds="minecraft:netherrack", name="Nether", idp="nether_", rich=True,
         dust="Netherrack", dims=None),
    dict(key="endstone", java="Endstone", block="minecraft:end_stone", tex={"all": "minecraft:block/end_stone"},
         hardness=3.0, resistance=9.0, sounds="minecraft:stone", name="End", idp="end_", rich=True, dust="Endstone",
         dims=None),
    dict(key="deepslate", java="Deepslate", block="minecraft:deepslate",
         tex={"side": "minecraft:block/deepslate", "end": "minecraft:block/deepslate_top"}, hardness=3.0,
         resistance=6.0, sounds="minecraft:deepslate", name="Deepslate", idp="deepslate_", rich=False, dust="Stone",
         dims=["Overworld"]),
    dict(key="tuff", java="Tuff", block="minecraft:tuff", tex={"all": "minecraft:block/tuff"}, hardness=1.5,
         resistance=6.0, sounds="minecraft:tuff", name="Tuff", idp="tuff_", rich=False, dust="Stone", dims=["Overworld"]),
]
SK = {s["key"]: i for i, s in enumerate(STONES)}
DIM_STONES = {"Overworld": ["stone", "deepslate", "tuff"], "Nether": ["netherrack"], "The End": ["endstone"]}
DIMS = ["Overworld", "Nether", "The End"]
DIM_BIT = {"Overworld": 1, "Nether": 2, "The End": 4}

# Vanilla items GTOreDictUnificator unifies GT's names to (F2's list); everything else is GT's generated item.
VANILLA = {("gem", "Diamond"): "minecraft:diamond", ("gem", "Emerald"): "minecraft:emerald",
           ("gem", "Lapis"): "minecraft:lapis_lazuli", ("gem", "Coal"): "minecraft:coal",
           ("gem", "Charcoal"): "minecraft:charcoal", ("gem", "NetherQuartz"): "minecraft:quartz",
           ("dust", "Redstone"): "minecraft:redstone", ("dust", "Glowstone"): "minecraft:glowstone_dust"}


def get(prefix, mat):
    return VANILLA.get((prefix, mat)) or items.get((prefix, mat))


def has_ore(name):
    m = mats.get(name)
    return bool(m and m["meta_item_sub_id"] >= 0 and m.get("has_parent_mod", True) and "ore" in m["generation_bits"]
                and "ICE_ORE" not in (m.get("sub_tags_effective") or []))


# ---- Which (material, stone) ore blocks exist: every GT material of a vein or small ore enabled in a steam-age dimension,
# on that dimension's stone types (big and small: veins place small "placer" ores of their own materials too).
veins = [v for v in veins_data["veins"] if v["enabled"] and set(v["dims"]) & set(DIMS) and "Stone" in v["stone_categories"]]
smalls = [s for s in veins_data["small_ores"] if s["enabled"] and set(s["dims"]) & set(DIMS)]
need = {}
for v in veins:
    for slot in ("primary", "secondary", "between", "sporadic"):
        m = v[slot]
        if not m["gt"] or not has_ore(m["material"]):
            sys.exit("vein %s: %s is not a GT ore material" % (v["name"], m["material"]))
        for d in v["dims"]:
            if d in DIM_STONES:
                need.setdefault(m["material"], set()).update(DIM_STONES[d])
for s in smalls:
    m = s["ore"]
    if not m["gt"] or not has_ore(m["material"]):
        sys.exit("small ore %s: %s is not a GT ore material" % (s["name"], m["material"]))
    for d in s["dims"]:
        if d in DIM_STONES:
            need.setdefault(m["material"], set()).update(DIM_STONES[d])
ore_mats = sorted(need, key=lambda n: mats[n]["meta_item_sub_id"])
MI = {n: i for i, n in enumerate(ore_mats)}

# ---- Remove the last run's files.
manifest_path = os.path.join(HERE, "gen", "ore_blocks.json")
if os.path.isfile(manifest_path):
    for rel in load("gen/ore_blocks.json").get("files", []):
        p = os.path.join(HERE, *rel.split("/"))
        if os.path.isfile(p):
            os.remove(p)
for sub in (os.path.join(A, "models", "block", "ores"),):
    shutil.rmtree(sub, ignore_errors=True)
written = []


def out(rel, obj, pretty=False):
    wj(os.path.join(HERE, *rel.split("/")), obj, pretty)
    written.append(rel)


# ---- Textures: TextureSet.getOreTexture (ORE / ORE_SMALL of the material's set, GT's fallback to NONE), the
# untinted *_OVERLAY of the same set. Only "ship" files (art/texture-audit.json); a held-back file shows the NONE set's.
placeholders = []
shipped = {}


def block_icon(set_dir, stem):
    rel = "assets/gregtech/textures/blocks/materialicons/%s/%s.png" % (set_dir, stem)
    ours = os.path.join(HERE, "art", "redrawn", *rel.split("/"))
    if os.path.isfile(ours):
        return ours, "ship"
    p = os.path.join(BICONS, *set_dir.split("/"), stem + ".png")
    if not os.path.isfile(p):
        return None, "missing"
    st = audit.get(rel, {}).get("status", "ship")
    return (p, "ship") if st == "ship" else (None, st)


def tex_id(set_dir, stem, src):
    rel = "materialicons/%s/%s" % ("/".join(snake(x) for x in set_dir.split("/")), snake(stem))
    dst = os.path.join(A, "textures", "block", *rel.split("/")) + ".png"
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
    r = "assets/gregtech/textures/block/%s.png" % rel
    if r not in written:
        written.append(r)
    shipped[r] = 1
    return "%s:block/%s" % (NS, rel)


def ore_layers(set_dir, small):
    """[(texture id, tinted)] of the ore layer and its overlay for an icon set."""
    stem = "oreSmall" if small else "ore"
    base, why = block_icon(set_dir, stem)
    used = set_dir
    if not base:
        base, why2 = block_icon("NONE", stem)
        used = "NONE"
        if why != "missing" or set_dir != "NONE":
            placeholders.append(("%s/%s" % (set_dir, stem), "NONE/%s" % stem if base else "none", why))
        if not base:
            return []
    layers = [(tex_id(used, stem, base), True)]
    over, _ = block_icon(used, stem + "_OVERLAY")
    if over:
        layers.append((tex_id(used, stem + "_OVERLAY", over), False))
    return layers


def face_set(tex_key):
    return {f: {"uv": [0, 0, 16, 16], "texture": "#" + (tex_key(f)), "cullface": f}
            for f in ("down", "up", "north", "south", "west", "east")}


models = {}


def ore_model(stone, set_dir, small, glow):
    key = (stone["key"], set_dir, small, glow)
    if key in models:
        return models[key]
    layers = ore_layers(set_dir, small)
    textures = {}
    if "all" in stone["tex"]:
        textures["stone"] = stone["tex"]["all"]
        stone_faces = face_set(lambda f: "stone")
        textures["particle"] = stone["tex"]["all"]
    else:
        textures["side"], textures["end"] = stone["tex"]["side"], stone["tex"]["end"]
        stone_faces = face_set(lambda f: "end" if f in ("up", "down") else "side")
        textures["particle"] = stone["tex"]["side"]
    elements = [{"from": [0, 0, 0], "to": [16, 16, 16], "faces": stone_faces}]
    for i, (t, tinted) in enumerate(layers):
        textures["o%d" % i] = t
        faces = face_set(lambda f, i=i: "o%d" % i)
        if tinted:
            for fv in faces.values():
                fv["tintindex"] = 0
        el = {"from": [0, 0, 0], "to": [16, 16, 16], "faces": faces}
        if glow:  # Materials.hasGlowingOre: the ore layers drawn full bright (TextureFactory.glow)
            el["light_emission"] = 15
            el["shade"] = False
        elements.append(el)
    name = "block/ores/%s/%s%s%s" % (stone["key"], "/".join(snake(x) for x in set_dir.split("/")),
                                     "_small" if small else "", "_glow" if glow else "")
    out("assets/gregtech/models/%s.json" % name, {"parent": "minecraft:block/block", "render_type": "minecraft:cutout",
                                                  "textures": textures, "elements": elements})
    models[key] = "%s:%s" % (NS, name)
    return models[key]


def tint(mat):
    return 0xFF000000 | (int(mat.get("argb", "00ffffff"), 16) & 0xFFFFFF)


def signed(v):
    return v - (1 << 32) if v >= 1 << 31 else v


# ---- Drops (26.3 loot format: `condition` and `modifier`, each with `type`).
def item_entry(name, count=None, fortune=False, condition=None, weight=None):
    mods = []
    if count and count != 1:
        mods.append({"type": "minecraft:set_count", "count": count})
    if fortune:
        mods.append({"type": "minecraft:apply_bonus", "enchantment": "minecraft:fortune", "formula": "minecraft:ore_drops"})
    e = {"type": "minecraft:item", "name": name}
    if condition:
        e["condition"] = condition
    if mods:
        e["modifier"] = mods if len(mods) > 1 else mods[0]
    if weight:
        e["weight"] = weight
    return e


def small_drop_list(mname):
    """SmallOreDrops.getDropList: (item, weight) with each grade's fallback; equal items merged."""
    order = [("gemExquisite", "gem", 1), ("gemFlawless", "gem", 2), ("gem", None, 12), ("gemFlawed", "crushed", 5),
             ("crushed", None, 10), ("gemChipped", "dustImpure", 5), ("dustImpure", None, 10)]
    res = []
    for primary, fallback, w in order:
        it = get(primary, mname) or (get(fallback, mname) if fallback else None)
        if it:
            for r in res:
                if r[0] == it:
                    r[1] += w
                    break
            else:
                res.append([it, w])
    return res


DECAY = {"type": "minecraft:explosion_decay"}


def big_loot(bid, mat, stone):
    raw = get("rawOre", mat["name"])
    if not raw:
        sys.exit("no rawOre item for %s" % mat["name"])
    n = 2 if stone["rich"] else 1
    natural = {"type": "minecraft:match_block", "blocks": "%s:%s" % (NS, bid), "state": {"natural": "true"}}
    # GT5u FortuneItem: (rich ? 2 : 1) * (max(0, rand(fortune + 2) - 1) + 1) raw ores, fortune only on natural ores
    # (vanilla's ore_drops formula is the same); silk touch (OreDropSystem.Block): the ore block itself, not natural.
    return {"type": "minecraft:block", "modifier": DECAY, "random_sequence": "%s:blocks/%s" % (NS, bid),
            "pools": [{"rolls": 1, "entries": [{"type": "minecraft:alternatives", "children": [
                item_entry("%s:%s" % (NS, bid), condition="minecraft:tool/can_silk_touch"),
                item_entry(raw, n, fortune=True, condition=natural),
                item_entry(raw, n)]}]}]}


def small_loot(bid, mat, stone):
    """Fortune 0 (explosions and any break without fortune): max(1, mOreMultiplier) picks from the list, then 1 in 3 a
    stone dust (rand(3 + 0) > 1), pure 1 in 3. Fortune is applied in code (ores.rs, loot_drops)."""
    drops = small_drop_list(mat["name"])
    pools = []
    if drops:
        pools.append({"rolls": max(1, mat.get("ore_multiplier", 1)),
                      "entries": [item_entry(i, weight=w) for i, w in drops]})
    pure, impure = get("dust", stone["dust"]), get("dustImpure", stone["dust"]) or get("dust", stone["dust"])
    pools.append({"rolls": 1, "condition": {"type": "minecraft:random_chance", "chance": 1.0 / 3.0},
                  "entries": [{"type": "minecraft:alternatives", "children": [
                      item_entry(pure, condition={"type": "minecraft:random_chance", "chance": 1.0 / 3.0}),
                      item_entry(impure)]}]})
    return {"type": "minecraft:block", "modifier": DECAY, "random_sequence": "%s:blocks/%s" % (NS, bid), "pools": pools}


# ---- The blocks.
lang = {}
blocks = []  # (bid, material index, stone index, small)
tags = {}
tab = []
mat_rows = []
LEVEL_TAG = {1: "minecraft:needs_stone_tool", 2: "minecraft:needs_iron_tool", 3: "minecraft:needs_diamond_tool"}
for mname in ore_mats:
    mat = mats[mname]
    local = mat.get("default_local_name") or mname
    ms = snake(mname)
    row = {"big": [None] * len(STONES), "small": [None] * len(STONES)}
    for stone in STONES:
        if stone["key"] not in need[mname]:
            continue
        for small in (False, True):
            bid = "%s%s%s_ore" % ("small_" if small else "", stone["idp"], ms)
            if "%s:%s" % (NS, bid) in all_item_ids:
                sys.exit("ore block id %s collides with an item" % bid)
            si = SK[stone["key"]]
            blocks.append((bid, MI[mname], si, small))
            row["small" if small else "big"][si] = bid
            model = ore_model(stone, mat.get("icon_set") or "NONE", small, bool(mat.get("glowing_ore")))
            out("data/gregtech/sunrise/block/%s.json" % bid, {
                "template": "minecraft:stone",
                "properties": {"hardness": stone["hardness"], "explosion_resistance": stone["resistance"],
                               "sounds": stone["sounds"], "requires_tool": True},
                "state_properties": {"natural": {"type": "enum", "values": ["false", "true"]}},
                "default_state": {"natural": "false"}})
            out("assets/gregtech/blockstates/%s.json" % bid,
                {"variants": {"natural=false": {"model": model}, "natural=true": {"model": model}}})
            out("assets/gregtech/items/%s.json" % bid, {"model": {"type": "minecraft:model", "model": model,
                                                                  "tints": [{"type": "minecraft:constant", "value": signed(tint(mat))}]}})
            out("data/gregtech/loot_table/blocks/%s.json" % bid,
                small_loot(bid, mat, stone) if small else big_loot(bid, mat, stone))
            # StoneType.getLocalizedOreName: "<Mat> Ore" on stone, "<Stone> <Mat> Ore" elsewhere; "Small " before both.
            nm = ("%s %s Ore" % (stone["name"], local) if stone["name"] else "%s Ore" % local)
            lang["block.%s.%s" % (NS, bid)] = ("Small " if small else "") + nm
            # GTBlockOre.getHarvestLevel: the material's mToolQuality, -1 for small ores, clamped to 0..7 (pickaxe).
            lvl = max(0, min(7, mat["tool"]["quality"] - (1 if small else 0)))
            full = "%s:%s" % (NS, bid)
            tags.setdefault(("block", "minecraft:mineable/pickaxe"), []).append(full)
            if lvl >= 1:
                tags.setdefault(("block", LEVEL_TAG[min(lvl, 3)]), []).append(full)
            if lvl >= 4:  # above diamond: vanilla's netherite tier (GT tools of quality 4+ have no tier rule)
                tags.setdefault(("block", "minecraft:incorrect_for_diamond_tool"), []).append(full)
            tags.setdefault(("block", "minecraft:dragon_immune"), []).append(full)  # canEntityDestroy: not the dragon
            if stone["key"] == "netherrack":  # isFireSource on top, as netherrack
                tags.setdefault(("block", "minecraft:infiniburn_overworld"), []).append(full)
            if not small:
                for kind in ("block", "item"):
                    tags.setdefault((kind, "c:ores/%s" % ms), []).append(full)
            else:
                tags.setdefault(("item", "%s:small_ores" % NS), []).append(full)
            if stone["key"] in ("stone", "netherrack", "endstone"):  # GTBlockOre.getSubBlocks: not the extraneous stones
                tab.append(full)
    mat_rows.append((mname, mat, row))

# Parents of the c:ores/<mat> tags.
for kind in ("block", "item"):
    subs = sorted("#" + t for (k, t) in list(tags) if k == kind and t.startswith("c:ores/"))
    tags[(kind, "c:ores")] = subs
for (kind, tag), values in tags.items():
    ns, path = tag.split(":", 1)
    rel = "data/%s/tags/%s/%s.json" % (ns, kind, path)
    p = os.path.join(HERE, *rel.split("/"))
    if rel in written or not os.path.isfile(p):
        out(rel, {"replace": False, "values": values} if ns in ("minecraft", "c") else {"values": values})
    else:  # a shared tag file another tool writes: merge ours in
        old = json.load(open(p, encoding="utf-8"))
        keep = [v for v in old.get("values", []) if not (isinstance(v, str) and v in values)]
        old["values"] = keep + values
        wj(p, old)

# Creative tab: GT5u's TAB_GREGTECH_ORES.
out("data/gregtech/sunrise/creative_tab/ores.json", {"title": "itemGroup.gregtech.ores", "icon": "gregtech:magnetite_ore",
                                                      "items": sorted(tab, key=lambda b: (b.split(":")[1].startswith("small_"), tab.index(b)))})
lang["itemGroup.gregtech.ores"] = "GregTech Ores"

# ---- Worldgen: one configured feature per dimension (GTWorldgenerator's run per chunk) and the vanilla ore removal.
GT_DIM_ID = {"Overworld": 0, "Nether": -1, "The End": 1}
TAGS = {"Overworld": "#minecraft:is_overworld", "Nether": "#minecraft:is_nether", "The End": "#minecraft:is_end"}
for d in DIMS:
    k = {"Overworld": "overworld", "Nether": "nether", "The End": "end"}[d]
    out("data/gregtech/worldgen/feature/gt_ores_%s.json" % k, {"type": "gregtech:gt_ores", "dimension": GT_DIM_ID[d]}, True)
    out("data/gregtech/worldgen/placed_feature/gt_ores_%s.json" % k, {"feature": "gregtech:gt_ores_%s" % k, "placement": []}, True)
    # GTWorldgenerator is forced to the end of the world generator list: the last decoration step here.
    out("data/gregtech/neoforge/biome_modifier/gt_ores_%s.json" % k,
        {"type": "neoforge:add_features", "biomes": TAGS[d], "features": "gregtech:gt_ores_%s" % k,
         "step": "top_layer_modification"}, True)
# GTProxy.onOreGenEvent: with disableVanillaOres (default true) WorldGenMinable is denied for COAL, IRON, GOLD, DIAMOND,
# REDSTONE, LAPIS and QUARTZ. Their 26.3 placed features (and copper's, which 1.7.10 didn't have: GT owns copper too);
# emerald (BiomeGenHills placed it directly, no event), dirt, gravel, stones, infested stone, magma, soul sand, clay
# and ancient debris stay.
REMOVED = ["ore_coal_upper", "ore_coal_lower", "ore_iron_upper", "ore_iron_middle", "ore_iron_small", "ore_gold",
           "ore_gold_lower", "ore_gold_extra", "ore_redstone", "ore_redstone_lower", "ore_diamond", "ore_diamond_medium",
           "ore_diamond_large", "ore_diamond_buried", "ore_lapis", "ore_lapis_buried", "ore_copper", "ore_copper_large",
           "ore_gold_nether", "ore_gold_deltas", "ore_quartz_nether", "ore_quartz_deltas"]
out("data/gregtech/neoforge/biome_modifier/remove_vanilla_ores.json",
    {"type": "neoforge:remove_features", "biomes": "#minecraft:is_overworld", "features": ["minecraft:" + f for f in REMOVED[:18]],
     "steps": "underground_ores"}, True)
out("data/gregtech/neoforge/biome_modifier/remove_vanilla_ores_nether.json",
    {"type": "neoforge:remove_features", "biomes": "#minecraft:is_nether", "features": ["minecraft:" + f for f in REMOVED[18:]],
     "steps": "underground_decoration"}, True)

# ---- src/ores_gen.rs: the tables the generator, the drops and the command read.
def rs_str(s):
    return "None" if s is None else 'Some("%s:%s")' % (NS, s)


def mat_index(m):
    return MI[m["material"]]


rs = ["//! Written by tools/make_gt5u_ores.py from gen/veins.json (GT5u OreMixes / SmallOres) and gen/materials.json; edit",
      "//! the tool, not this file.", "#![allow(dead_code)]", "", "use crate::ores::{Mat, SmallOre, Stone, Vein};", "",
      "/// GT5u's StoneType entries of the steam-age dimensions, in StoneType order: (key, 26.3 block, Overworld only,",
      "/// rich, pure dust, impure dust).", "pub const STONES: &[Stone] = &["]
for s in STONES:
    pure, impure = get("dust", s["dust"]), get("dustImpure", s["dust"]) or get("dust", s["dust"])
    rs.append('    Stone { key: "%s", block: "%s", overworld_only: %s, rich: %s, dust: "%s", dust_impure: "%s" },' % (
        s["key"], s["block"], "true" if s["dims"] else "false", "true" if s["rich"] else "false", pure, impure))
rs += ["];", "", "/// Ore materials: GT name, mMetaItemSubID (getId), tint, mOreMultiplier, harvest level, big and small ore",
       "/// block per stone, the small ore drop list (SmallOreDrops: item, weight).", "pub const MATS: &[Mat] = &["]
for mname, mat, row in mat_rows:
    drops = ", ".join('("%s", %d)' % (i, w) for i, w in small_drop_list(mname))
    rs.append('    Mat { name: "%s", id: %d, color: 0x%08X, mult: %d, big: [%s], small: [%s], drops: &[%s] },' % (
        mname, mat["meta_item_sub_id"], tint(mat), max(1, mat.get("ore_multiplier", 1)),
        ", ".join(rs_str(b) for b in row["big"]), ", ".join(rs_str(b) for b in row["small"]), drops))
rs += ["];", "", "/// WorldgenGTOreLayer.sList (OreMixes order), the enabled veins of the steam-age dimensions. `dims`: bit 1",
       "/// Overworld, 2 Nether, 4 The End; `heights`: (min, max) per dimension in that order (dimVeinHeights or the default).",
       "pub const VEINS: &[Vein] = &["]
for v in veins:
    bits = sum(DIM_BIT[d] for d in v["dims"] if d in DIM_BIT)
    hs = ", ".join("(%d, %d)" % tuple(v["height_overrides"].get(d, [v["min_y"], v["max_y"]])) for d in DIMS)
    rs.append('    Vein { name: "%s", weight: %d, density: %d, size: %d, ores: [%s], dims: %d, heights: [%s] },' % (
        v["name"], v["weight"], v["density"], v["size"],
        ", ".join(str(mat_index(v[k])) for k in ("primary", "secondary", "between", "sporadic")), bits, hs))
rs += ["];", "", "/// GregTechAPI.sWorldgenList's small ores (SmallOres order).", "pub const SMALL_ORES: &[SmallOre] = &["]
for s in smalls:
    bits = sum(DIM_BIT[d] for d in s["dims"] if d in DIM_BIT)
    rs.append('    SmallOre { name: "%s", min_y: %d, max_y: %d, amount: %d, ore: %d, dims: %d },' % (
        s["name"], s["min_y"], s["max_y"], s["amount"], mat_index(s["ore"]), bits))
rs += ["];", ""]
write_text(os.path.join(HERE, "src", "ores_gen.rs"), "\n".join(rs))

# ---- Lang (merged), the vein names (GT5u's lang file: ore.mix.* / ore.small.* keys are the vein ids).
lp = os.path.join(A, "lang", "en_us.json")
old = json.load(open(lp, encoding="utf-8")) if os.path.isfile(lp) else {}
old = {k: v for k, v in old.items() if not (k.startswith("block.%s." % NS) and k.endswith("_ore"))}


def mix_name(v):
    names = v.get("localized_name") or [v["primary"]["material"]]
    names = [mats[n].get("default_local_name", n) if n in mats else n for n in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " & " + names[-1]


for v in veins:
    lang["gregtech.%s" % v["name"]] = mix_name(v)
lang["gregtech.command.veins.header"] = "Ore vein cells around %s (dimension %s, grid every 3 chunks):"
old.update(lang)
wj(lp, dict(sorted(old.items())))

# ---- W guide page.
G = os.path.join(A, "ae2guide")


def mname_local(m):
    return mats[m].get("default_local_name") or m


rows = {d: [] for d in DIMS}
for v in veins:
    for d in DIMS:
        if d in v["dims"]:
            lo, hi = v["height_overrides"].get(d, [v["min_y"], v["max_y"]])
            rows[d].append("| %s | %d-%d | %d | %d | %d | %s | %s | %s | %s |" % (
                mix_name(v), lo, hi, v["weight"], v["density"], v["size"],
                *(mname_local(v[k]["material"]) for k in ("primary", "secondary", "between", "sporadic"))))
srows = {d: [] for d in DIMS}
for s in smalls:
    for d in DIMS:
        if d in s["dims"]:
            srows[d].append("| %s | %d-%d | %d |" % (mname_local(s["ore"]["material"]), s["min_y"], s["max_y"], s["amount"]))
ids = sorted({"%s:%s" % (NS, b) for b, _, si, _ in blocks if STONES[si]["key"] in ("stone", "netherrack", "endstone")})
body = ["---", "navigation:", "  title: Ores and Veins", "  position: 5", "  icon: gregtech:magnetite_ore", "item_ids:"]
body += ["- %s" % i for i in ids]
body += ["---", "", "# Ores and Veins", "",
         "GregTech replaces vanilla's scattered ores (coal, iron, gold, copper, redstone, lapis, diamond, nether quartz",
         "and nether gold) with large ore veins. Emerald, ancient debris and the stone blobs stay.", "",
         "## How veins work", "",
         "- The world is cut into cells of 3 by 3 chunks. The middle chunk of each cell (chunk coordinates 1, 4, 7...",
         "  on both axes) is a vein seed. Each seed picks one vein from the dimension's list below, by weight.",
         "- A vein is 4 layers deep in each kind of ore and 8 blocks tall in all: secondary ore in the bottom 4 layers,",
         "  the in-between ore in the middle 4, primary ore in the top 4, and sporadic ore scattered all through.",
         "- The vein is widest and densest around its seed chunk and thins out over the next two chunks. Its height is",
         "  picked inside the vein's range; if the spot is air or water another vein is tried.",
         "- Around a vein, small ores of its four materials are scattered in its chunks from y 10 to 170 (sporadic up to",
         "  200): a small ore near the surface hints at the vein below. Each dimension also has its own small ores.",
         "- Mining an ore gives raw ore (two in the Nether and the End); Fortune gives more. Silk Touch gives the ore",
         "  block. Small ores give crushed ore, impure dust or gems, and sometimes stone dust.",
         "- `/gregtech veins` (operators) lists the vein of your cell and the cells around it.", ""]
for d in DIMS:
    body += ["## %s veins" % d, "", "| Vein | Y | Weight | Density | Size | Primary | Secondary | In between | Sporadic |",
             "|---|---|---|---|---|---|---|---|---|"] + rows[d] + [""]
    body += ["### %s small ores" % d, "", "| Ore | Y | Amount per chunk |", "|---|---|---|"] + srows[d] + [""]
body += ["In the End, veins form only on the main island (within 256 blocks of the centre).", ""]
write_text(os.path.join(G, "ores.md"), "\n".join(body))
written.append("assets/gregtech/ae2guide/ores.md")
idx_path = os.path.join(G, "index.json")
idx = json.load(open(idx_path, encoding="utf-8"))
idx["items"] = {k: v for k, v in idx["items"].items() if v != "ores.md"}
idx["items"].update({i: "ores.md" for i in ids})
wj(idx_path, idx, True)
ip = os.path.join(G, "index.md")
it = open(ip, encoding="utf-8").read()
if "(ores.md)" not in it:
    it = it.replace("- [Coke Oven](coke_oven.md)", "- [Ores and Veins](ores.md): where GregTech's ores are and how veins work.\n- [Coke Oven](coke_oven.md)")
    write_text(ip, it)

# ---- Placeholders.
pp = os.path.join(HERE, "art", "PLACEHOLDERS.md")
text = open(pp, encoding="utf-8").read() if os.path.exists(pp) else ""
text = re.sub(r"\n## Ore blocks\n.*?(?=\n## |\Z)", "", text, flags=re.S)
sec = "\n## Ore blocks\n\nWritten by tools/make_gt5u_ores.py. Ore layers GT5u has but the audit holds back (\"redraw\"): the NONE set's file stands in, as GT5u's own fallback.\n\n"
sec += "| Wanted | Shown | Why |\n|---|---|---|\n" + "".join("| %s | %s | %s |\n" % p for p in sorted(set(placeholders)))
write_text(pp, text.rstrip("\n") + "\n" + sec)

wj(manifest_path, {"note": "files written by tools/make_gt5u_ores.py (removed and rewritten on each run)",
                   "files": sorted(set(written))}, True)
nfiles = sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "assets"))) + sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "data")))
print("ores: %d materials, %d blocks, %d models, %d textures, %d veins, %d small ores, %d placeholders; package content files: %d" % (
    len(ore_mats), len(blocks), len(models), len(shipped), len(veins), len(smalls), len(set(placeholders)), nfiles))
if nfiles > 50000:
    sys.exit("package over the 50,000 file guard (PACKAGES.md): move the ores to their own package")
