#!/usr/bin/env python3
"""Writes the steam-age machine data of the GT5u port: the GT recipe maps of the coke oven and the bricked blast
furnace (`data/gregtech/gt_recipe_maps/*.json`, read by `src/recipes.rs`).

Sources (GT5-Unofficial @ b1aee6fa1a, LGPL-3.0):
- `loaders/postload/recipes/CokeOvenRecipes.java` (the coke oven map),
- `loaders/postload/recipes/BlastFurnaceRecipes.registerPrimitiveBlastFurnaceRecipes` and
  `loaders/oreprocessing/ProcessingOreSmelting` (the base BBF recipes),
- `api/recipe/RecipeMaps.primitiveBlastRecipes`'s recipe emitter (each base recipe becomes one per fuel: coal and
  charcoal gems and dusts, coal coke, and the block forms when every stack is at most 6).

Items follow the port's ids (`<material>_<prefix>`, `tools/make_gt5u_content.py`); where GT unifies to a vanilla item
and the port has no item of its own, the vanilla one is used (iron ingot, coal, charcoal, coal block, iron block).
Skipped, because their items don't exist in this port yet (listed in STATUS.md): GT++'s cactus/sugar charcoal and coke
and wood pellets (CokeOvenRecipes), cactus/sugar coke fuels, Thaumcraft's alumentum and a charcoal block fuel
(the emitter).

Run: python tools/make_gt5u_machines.py   (stdlib only; writes only the files named above)
"""
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = set(f[:-5] for f in os.listdir(os.path.join(HERE, "assets", "gregtech", "items")) if f.endswith(".json"))
OUT = os.path.join(HERE, "data", "gregtech", "gt_recipe_maps")

SECONDS = 20
MINUTES = 60 * SECONDS

# Vanilla items GT unifies to (GTOreDictUnificator), used when the port has no item of its own.
VANILLA = {
    "iron_ingot": "minecraft:iron_ingot",
    "gold_ingot": "minecraft:gold_ingot",
    "iron_block": "minecraft:iron_block",
    "coal": "minecraft:coal",
    "charcoal": "minecraft:charcoal",
    "coal_block": "minecraft:coal_block",
}

# CLEAN ROOM: Railcraft's coal coke and coke block, declared by tools/make_cleanroom_content.py (written from the specs).
COAL_COKE = "gregtech:coal_coke"
COKE_BLOCK = "gregtech:coke_block"


def snake(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def item(local):
    """The port's item for a GT item, or None when it has none."""
    if local in ITEMS:
        return "gregtech:" + local
    return VANILLA.get(local)


def stack(local, count, chance=None):
    iid = item(local)
    if iid is None:
        return None
    s = {"item": iid, "count": count}
    if chance is not None and chance < 10000:
        s["chance"] = chance
    return s


def ingot(m):
    return item(snake(m) + "_ingot")


def must(s, what):
    if s is None:
        raise SystemExit("missing item: " + what)
    return s


# ---- Coke oven (CokeOvenRecipes; Railcraft is loaded in GTNH, so the map is filled).
coke_oven = [
    {"inputs": [{"item": "minecraft:coal", "count": 1}], "outputs": [{"item": COAL_COKE, "count": 1}],
     "fluid_outputs": [{"fluid": "gregtech:creosote", "amount": 500}], "duration": 1 * MINUTES + 30 * SECONDS},
    {"inputs": [{"item": "minecraft:coal_block", "count": 1}], "outputs": [{"item": COKE_BLOCK, "count": 1}],
     "fluid_outputs": [{"fluid": "gregtech:creosote", "amount": 4500}], "duration": 13 * MINUTES + 30 * SECONDS},
    # OreDictItemStack("logWood"): the logs that burn (1.7.10's logWood had no nether stems).
    {"inputs": [{"tag": "minecraft:logs_that_burn", "count": 1}], "outputs": [{"item": "minecraft:charcoal", "count": 1}],
     "fluid_outputs": [{"fluid": "gregtech:creosote", "amount": 250}], "duration": 1 * MINUTES + 30 * SECONDS},
]

# ---- Bricked blast furnace: the base recipes (input1, input2, output1, output2, duration, ADDITIVE_AMOUNT).
materials = json.load(open(os.path.join(HERE, "gen", "materials.json"), encoding="utf-8"))
by_field = {m["java_field"]: m for m in materials}
base = [
    (stack("iron_ingot", 1), None, stack("steel_ingot", 1), None, 6 * MINUTES, 4),
    (stack("iron_dust", 1), None, stack("steel_ingot", 1), None, 6 * MINUTES, 4),
    (stack("iron_block", 1), None, stack("steel_ingot", 9), None, 54 * MINUTES, 36),
]
# ProcessingOreSmelting, prefix "dust" (in materials.json order): an ore whose direct smelting is another material
# and needs no electric blast furnace gives 2 dust -> 3 ingots (mMixedOreOnlyYieldsTwoThirdsOfPureOre off).
for m in materials:
    ds = m.get("direct_smelting")
    tags = set(m.get("sub_tags_effective") or [])
    if not ds or ds == m["java_field"] or ds not in by_field:
        continue
    if "NO_ORE_PROCESSING" in tags or "NO_SMELTING" in tags:
        continue
    target = by_field[ds]
    if m["blast_furnace_required"] or target["blast_furnace_required"]:
        continue
    dust = stack(snake(m["name"]) + "_dust", 2)
    if dust is None:
        continue
    out = stack(snake(target["name"]) + "_ingot", 3)
    if "DONT_ADD_DEFAULT_BBF_RECIPE" not in tags and out is not None:
        base.append((dust, None, out, None, 2 * MINUTES, 2))
    elif m["java_field"] == "Chalcopyrite" and out is not None:
        fs = lambda n: stack("ferrosilite_dust_small", n)
        base.append((dust, {"item": "minecraft:sand", "count": 2}, out, fs(6), 2 * MINUTES, 2))
        base.append((dust, stack("glass_dust", 2), out, fs(21), 2 * MINUTES, 2))
        base.append((dust, stack("silicon_dioxide_dust", 2), out, fs(3), 2 * MINUTES, 2))
        base.append((dust, stack("nether_quartz_dust", 2), out, fs(3), 2 * MINUTES, 2))
        base.append((dust, stack("certus_quartz_dust", 2), out, fs(3), 2 * MINUTES, 2))
    elif m["java_field"] == "Tetrahedrite" and out is not None:
        base.append((dust, None, out, stack("antimony_nugget", 9), 2 * MINUTES, 2))
    elif m["java_field"] == "Galena" and out is not None:
        base.append((dust, None, out, stack("silver_nugget", 9), 2 * MINUTES, 2))


def mul(s, n):
    """GTUtility.multiplyStack: the count times n, at most 64."""
    if s is None:
        return None
    t = dict(s)
    t["count"] = min(64, s["count"] * n)
    return t


def trim(lst):
    """GTRecipe.setInputs/setOutputs: ArrayExt.removeTrailingNulls (a null in the middle keeps its place)."""
    while lst and lst[-1] is None:
        lst.pop()
    return lst


blast = []
for (i1, i2, o1, o2, duration, coal) in base:
    # The emitter's chances: the two outputs keep 100 %, the ash gets amount * 10000 / 9 below 9.
    def ash(material, amount):
        dust_amount = 1 if amount < 9 else amount // 9
        chance = amount * 10000 // 9 if amount < 9 else 10000
        return stack(material + "_dust", dust_amount, chance)

    def add(fuel, out3, dur):
        if fuel is None or out3 is None:
            return
        blast.append({"inputs": trim([i1, i2, fuel]), "outputs": trim([o1, o2, out3]), "duration": dur})

    for g in ("coal", "charcoal"):
        add(stack(g, coal), ash("dark_ash", coal), duration)
        add(stack(g + "_dust", coal), ash("dark_ash", coal), duration)
    coke = coal // 2
    add({"item": COAL_COKE, "count": coke} if coke > 0 else None, ash("ash", coke), duration * 2 // 3)
    small = all(s is None or s["count"] <= 6 for s in (i1, i2, o1, o2))
    if small:
        j1, j2, p1, p2 = mul(i1, 10), mul(i2, 10), mul(o1, 10), mul(o2, 10)
        for b in ("coal_block",):  # Materials.Charcoal.getBlocks has no item in this port yet
            fuel = stack(b, coal)
            if fuel is not None:
                blast.append({"inputs": trim([j1, j2, fuel]), "outputs": trim([p1, p2, stack("dark_ash_dust", coal)]),
                              "duration": duration * 10})
        if coal // 2 > 0:
            blast.append({"inputs": trim([j1, j2, {"item": COKE_BLOCK, "count": coal // 2}]),
                          "outputs": trim([p1, p2, stack("ash_dust", coal // 2)]), "duration": duration * 20 // 3})

for r in blast:
    for s in r["inputs"] + r["outputs"]:
        if s is not None:
            assert s["count"] <= 64, r

os.makedirs(OUT, exist_ok=True)
for name, gt_name, recipes, io in (
    ("coke_oven", "gt.recipe.cokeoven", coke_oven, (1, 1, 0, 1)),
    ("primitive_blast", "gt.recipe.primitiveblastfurnace", blast, (3, 3, 0, 0)),
):
    doc = {
        "_comment": "Written by tools/make_gt5u_machines.py from GT5-Unofficial (LGPL-3.0); edit the tool, not this file.",
        "map": "gregtech:" + name,
        "gt_name": gt_name,
        "max_io": {"items_in": io[0], "items_out": io[1], "fluids_in": io[2], "fluids_out": io[3]},
        "recipes": recipes,
    }
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    print(name, len(recipes), "recipes")


# =====================================================================================================================
# The machine blocks: declarations, block states, models, item definitions, loot, mining tags, menus, the creosote
# fluid, the creative tab, textures (only GT5u files the UU-Tex audit marks "ship") and language keys.
# make_gt5u_content.py clears assets/gregtech/items and data/gregtech/sunrise/item: run this tool after it.
# =====================================================================================================================
import shutil

NS = "gregtech"
A = os.path.join(HERE, "assets", NS)
D = os.path.join(HERE, "data", NS)
GT_RES = os.path.join(os.path.dirname(HERE), "deps", "GT5u-history", "src", "main", "resources")
AUDIT = json.load(open(os.path.join(HERE, "art", "texture-audit.json"), encoding="utf-8"))


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


# (GT5u texture under assets/gregtech/textures/, our path under assets/gregtech/textures/)
TEXTURES = [
    ("blocks/iconsets/COKE_OVEN_CASING.png", "block/casing/coke_oven_bricks.png"),
    ("blocks/iconsets/MACHINE_CASING_DENSEBRICKS.png", "block/casing/firebricks.png"),
    ("blocks/iconsets/COKE_OVEN_OVERLAY_INACTIVE.png", "block/overlay/coke_oven_inactive.png"),
    ("blocks/iconsets/COKE_OVEN_OVERLAY_ACTIVE.png", "block/overlay/coke_oven_active.png"),
    ("blocks/iconsets/COKE_OVEN_OVERLAY_ACTIVE_GLOW.png", "block/overlay/coke_oven_active_glow.png"),
    ("blocks/iconsets/MACHINE_CASING_BRICKEDBLASTFURNACE_INACTIVE.png", "block/overlay/bricked_blast_furnace_inactive.png"),
    ("blocks/iconsets/MACHINE_CASING_BRICKEDBLASTFURNACE_ACTIVE.png", "block/overlay/bricked_blast_furnace_active.png"),
    ("blocks/iconsets/MACHINE_CASING_BRICKEDBLASTFURNACE_ACTIVE_GLOW.png", "block/overlay/bricked_blast_furnace_active_glow.png"),
    ("blocks/iconsets/OVERLAY_PIPE_IN.png", "block/overlay/pipe_in.png"),
    ("blocks/iconsets/OVERLAY_PIPE_OUT.png", "block/overlay/pipe_out.png"),
    ("blocks/iconsets/ITEM_IN_SIGN.png", "block/overlay/item_in_sign.png"),
    ("blocks/iconsets/ITEM_OUT_SIGN.png", "block/overlay/item_out_sign.png"),
    ("blocks/iconsets/FLUID_OUT_SIGN.png", "block/overlay/fluid_out_sign.png"),
    ("blocks/fluids/fluid.creosote.png", "block/fluids/creosote.png"),
    ("gui/background/coke_oven.png", "gui/background/coke_oven.png"),
    ("gui/background/primitive.png", "gui/background/primitive.png"),
    ("gui/slot/item_primitive.png", "gui/slot/item_primitive.png"),
    ("gui/overlay_slot/dust_primitive.png", "gui/overlay_slot/dust_primitive.png"),
    ("gui/overlay_slot/ingot_primitive.png", "gui/overlay_slot/ingot_primitive.png"),
    ("gui/overlay_slot/furnace_primitive.png", "gui/overlay_slot/furnace_primitive.png"),
    ("gui/overlay_slot/overlay_coke_oven_fluid_slot_gauge.png", "gui/overlay_slot/coke_oven_fluid_slot_gauge.png"),
    ("gui/overlay_slot/background_coke_oven_fluid_slot.png", "gui/overlay_slot/coke_oven_fluid_slot.png"),
    ("gui/overlay_slot/coke_oven_coal.png", "gui/overlay_slot/coke_oven_coal.png"),
    ("gui/progressbar/arrow_bbf.png", "gui/progressbar/arrow_bbf.png"),
    ("gui/picture/gt_logo_17x17_transparent_gray.png", "gui/picture/gt_logo_17x17_transparent_gray.png"),
]
redraw = []
for src, dst in TEXTURES:
    key = "assets/gregtech/textures/" + src
    status = AUDIT.get(key, {}).get("status")
    if status != "ship":
        redraw.append((src, status))
        continue
    out = os.path.join(A, "textures", dst)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copyfile(os.path.join(GT_RES, key), out)
# The creosote sprite is 32 frames stacked (1.7.10 animates a tall texture with no .mcmeta, one frame a tick).
write(os.path.join(A, "textures", "block", "fluids", "creosote.png.mcmeta"), {"animation": {"frametime": 1}})
if redraw:
    print("textures the audit keeps out (need a redraw):", redraw)

# ---- Blocks: (id, hardness, explosion resistance, needs_iron_tool, kind)
# BlockCasingsAbstract: an iron block's hardness and resistance, metal sound. BlockMachines: hardness 1, resistance
# 10, metal sound. Harvest: coke oven bricks, the coke oven and its hatch pickaxe level 0; firebricks and the BBF level 2.
BLOCKS = [
    ("coke_oven_bricks", 5.0, 6.0, False, "casing"),
    ("firebricks", 5.0, 6.0, True, "casing"),
    ("coke_oven", 1.0, 10.0, False, "machine"),
    ("bricked_blast_furnace", 1.0, 10.0, True, "machine"),
    ("coke_oven_hatch", 1.0, 10.0, False, "hatch"),
]
MACHINE_STATES = {
    "facing": {"type": "enum", "values": ["north", "south", "west", "east"]},
    "active": {"type": "enum", "values": ["false", "true"]},
    "awake": {"type": "enum", "values": ["false", "true"]},
}
HATCH_STATES = {
    "facing": {"type": "enum", "values": ["down", "up", "north", "south", "west", "east"]},
    "mode": {"type": "enum", "values": ["input", "output_item", "output_fluid"]},
    # Server only: the ticker runs for one tick when a scheduled push tick wakes it (src/hatch.rs).
    "awake": {"type": "enum", "values": ["false", "true"]},
}
Y_ROT = {"north": 0, "east": 90, "south": 180, "west": 270}

for bid, hard, res, iron, kind in BLOCKS:
    decl = {"template": "minecraft:stone",
            "properties": {"hardness": hard, "explosion_resistance": res, "sounds": "minecraft:iron_block", "requires_tool": True}}
    if kind == "machine":
        decl["state_properties"] = MACHINE_STATES
        decl["default_state"] = {"facing": "north", "active": "false", "awake": "false"}
    elif kind == "hatch":
        decl["state_properties"] = HATCH_STATES
        decl["default_state"] = {"facing": "north", "mode": "input", "awake": "false"}
    write(os.path.join(D, "sunrise", "block", bid + ".json"), decl)
    write(os.path.join(D, "loot_table", "blocks", bid + ".json"), {
        "type": "minecraft:block",
        "pools": [{"condition": {"type": "minecraft:survives_explosion"},
                   "entries": [{"type": "minecraft:item", "name": "%s:%s" % (NS, bid)}], "rolls": 1}],
        "random_sequence": "%s:blocks/%s" % (NS, bid)})
    write(os.path.join(A, "items", bid + ".json"), {"model": {"type": "minecraft:model", "model": "%s:block/%s" % (NS, bid)}})

write(os.path.join(HERE, "data", "minecraft", "tags", "block", "mineable", "pickaxe.json"),
      {"values": ["%s:%s" % (NS, b[0]) for b in BLOCKS]})
write(os.path.join(HERE, "data", "minecraft", "tags", "block", "needs_iron_tool.json"),
      {"values": ["%s:%s" % (NS, b[0]) for b in BLOCKS if b[3]]})


def cube(tex):
    return {"parent": "minecraft:block/cube_all", "textures": {"all": tex}}


def overlay_model(casing, layers):
    """A full cube of `casing` with the overlay `layers` on its north face ((texture, glows) pairs)."""
    full = [0, 0, 16, 16]
    faces = {f: {"uv": full, "texture": "#casing", "cullface": f} for f in ("down", "up", "north", "south", "west", "east")}
    elements = [{"from": [0, 0, 0], "to": [16, 16, 16], "faces": faces}]
    textures = {"particle": casing, "casing": casing}
    for i, (tex, glow) in enumerate(layers):
        textures["o%d" % i] = tex
        e = {"from": [0, 0, 0], "to": [16, 16, 16], "faces": {"north": {"uv": full, "texture": "#o%d" % i, "cullface": "north"}}}
        if glow:
            e["light_emission"] = 15
            e["shade"] = False
        elements.append(e)
    return {"parent": "minecraft:block/block", "render_type": "minecraft:cutout", "textures": textures, "elements": elements}


T = NS + ":block/"
write(os.path.join(A, "models", "block", "coke_oven_bricks.json"), cube(T + "casing/coke_oven_bricks"))
write(os.path.join(A, "models", "block", "firebricks.json"), cube(T + "casing/firebricks"))
for bid, casing, ov in (("coke_oven", "casing/coke_oven_bricks", "coke_oven"),
                        ("bricked_blast_furnace", "casing/firebricks", "bricked_blast_furnace")):
    write(os.path.join(A, "models", "block", bid + ".json"), overlay_model(T + casing, [(T + "overlay/%s_inactive" % ov, False)]))
    write(os.path.join(A, "models", "block", bid + "_active.json"),
          overlay_model(T + casing, [(T + "overlay/%s_active" % ov, False), (T + "overlay/%s_active_glow" % ov, True)]))
    variants = {}
    for f in ("north", "south", "west", "east"):
        for act in ("false", "true"):
            for awake in ("false", "true"):
                v = {"model": "%s:block/%s%s" % (NS, bid, "_active" if act == "true" else "")}
                if Y_ROT[f]:
                    v["y"] = Y_ROT[f]
                variants["active=%s,awake=%s,facing=%s" % (act, awake, f)] = v
    write(os.path.join(A, "blockstates", bid + ".json"), {"variants": variants})
write(os.path.join(A, "blockstates", "coke_oven_bricks.json"), {"variants": {"": {"model": NS + ":block/coke_oven_bricks"}}})
write(os.path.join(A, "blockstates", "firebricks.json"), {"variants": {"": {"model": NS + ":block/firebricks"}}})
# MTEHatchCokeOven.getTexture: the casing, and on the front the pipe overlay and the mode's sign (indicators on).
HATCH_MODELS = {
    "input": [(T + "overlay/pipe_in", False), (T + "overlay/item_in_sign", False)],
    "output_item": [(T + "overlay/pipe_out", False), (T + "overlay/item_out_sign", False)],
    "output_fluid": [(T + "overlay/pipe_out", False), (T + "overlay/fluid_out_sign", False)],
}
for mode, layers in HATCH_MODELS.items():
    m = "coke_oven_hatch" if mode == "input" else "coke_oven_hatch_" + mode
    write(os.path.join(A, "models", "block", m + ".json"), overlay_model(T + "casing/coke_oven_bricks", layers))
variants = {}
for f in ("down", "up", "north", "south", "west", "east"):
    for mode in HATCH_MODELS:
        for awake in ("false", "true"):
            v = {"model": "%s:block/%s" % (NS, "coke_oven_hatch" if mode == "input" else "coke_oven_hatch_" + mode)}
            if f == "up":
                v["x"] = 270
            elif f == "down":
                v["x"] = 90
            elif Y_ROT[f]:
                v["y"] = Y_ROT[f]
            variants["awake=%s,facing=%s,mode=%s" % (awake, f, mode)] = v
write(os.path.join(A, "blockstates", "coke_oven_hatch.json"), {"variants": variants})

# ---- Menus (the machine's slots, the hidden pending-output slots last; data slots: see src/coke_oven.rs and
# src/bbf.rs).
write(os.path.join(D, "sunrise", "menu", "coke_oven.json"), {"slots": 3, "data_slots": 4, "results": [1], "inputs": [0]})
write(os.path.join(D, "sunrise", "menu", "bricked_blast_furnace.json"),
      {"slots": 9, "data_slots": 2, "results": [3, 4, 5], "inputs": [0, 1, 2]})

# ---- Creosote (GT's own fluid, Materials.Creosote): tank-only, declared in code (`declare_fluid`).
write(os.path.join(D, "sunrise", "fluid", "creosote.json"), {"sprite": NS + ":block/fluids/creosote", "temperature": 300})

# ---- Coal coke and the coke block (Railcraft's, clean room): declared by tools/make_cleanroom_content.py, which runs
# after this tool.

# ---- Creative tab.
write(os.path.join(D, "sunrise", "creative_tab", "machines.json"), {
    "title": "itemGroup.gregtech.machines", "icon": NS + ":coke_oven",
    "items": ["%s:%s" % (NS, b[0]) for b in BLOCKS] + [NS + ":coal_coke", NS + ":coke_block"]})

# ---- Language (merged into the one en_us.json; make_gt5u_content.py keeps keys outside item.gregtech.*).
LANG = {
    "itemGroup.gregtech.machines": "GregTech Machines",
    "block.gregtech.coke_oven_bricks": "Coke Oven Bricks",
    "block.gregtech.firebricks": "Firebricks",
    "block.gregtech.coke_oven": "Coke Oven",
    "block.gregtech.bricked_blast_furnace": "Bricked Blast Furnace",
    "block.gregtech.coke_oven_hatch": "Coke Oven Hatch",
    "fluid_type.gregtech.creosote": "Creosote Oil",
    "gregtech.tooltip.machine_type": "Machine Type: %s",
    "gregtech.machine_type.coke_oven": "Coke Oven",
    "gregtech.machine_type.bricked_blast_furnace": "Blast Furnace, BBF",
    "gregtech.tooltip.coke_oven.1": "Turns Logs into Charcoal and Coal into Coke",
    "gregtech.tooltip.coke_oven.2": "Produces Creosote Oil as a byproduct",
    "gregtech.tooltip.bricked_blast_furnace.1": "Usable for Steel and general Pyrometallurgy",
    "gregtech.tooltip.bricked_blast_furnace.2": "All input/output is done manually through the controller",
    "gregtech.tooltip.coke_oven_hatch.1": "Hatch for automating the Coke Oven",
    "gregtech.tooltip.coke_oven_hatch.2": "Modes: Input, Output, Output (Fluids)",
    "gregtech.tooltip.coke_oven_hatch.3": "Cycle mode with a Screwdriver (until GT tools exist: sneak and use with an empty hand)",
    "gregtech.coke_oven_hatch.mode.input": "Hatch now inputs items",
    "gregtech.coke_oven_hatch.mode.output_item": "Hatch now outputs items",
    "gregtech.coke_oven_hatch.mode.output_fluid": "Hatch now outputs fluids",
    "gregtech.gui.incomplete_structure": "Incomplete Structure.",
    "gregtech.gui.fluid_amount": "%s / %s L",
    "gregtech.guide.title": "GregTech",
}
lp = os.path.join(A, "lang", "en_us.json")
lang = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else {}
lang.update(LANG)
with open(lp, "w", encoding="utf-8", newline="\n") as f:
    json.dump(dict(sorted(lang.items())), f, ensure_ascii=False, separators=(",", ":"))
print("machine content written:", len(BLOCKS), "blocks,", len(TEXTURES) - len(redraw), "textures")
