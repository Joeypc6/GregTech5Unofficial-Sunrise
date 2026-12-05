#!/usr/bin/env python3
"""Writes the steam-age blocks of the GT5u port (F4 looks, boilers, steam machines, hulls, F9 fluid pipes): block
declarations, block states, layered block models, item definitions, loot, mining tags, menus, the steam fluid, the
crafting recipes, the creative tab, language keys and the W guide pages. Behaviour: src/boiler.rs, src/steam_machine.rs,
src/pipe.rs, src/steam.rs. Recipe maps: tools/make_gt5u_steam_recipes.py.

F4 (GT5u's layered machine textures, `Textures.BlockIcons` + each machine's `getTexture`): every face of a block is a
list of layers (casing, overlays, glow overlays) read from GT5u's Java where it is a pattern (the steam machines'
get{Side,Front,Top,Bottom}Facing{Active,Inactive}, MTEBasicMachineBronze/Steel's casings and pipe face) and written
out here where it is hand code (MTEBoiler*.getTextureSet/getTexture, MTEBasicHull*). A layer only exists when GT5u has
the file (`createOptional` icons without a file draw nothing in GT5u too) and the UU-Tex audit says "ship"; anything
else is listed in art/PLACEHOLDERS.md. One model per (block, active[, calcified]); facing is a block-state rotation.
Glow layers are elements with light_emission 15 and no shade (GT5u's `.glow()`).

Pipes (MTEFluidPipe): GT5u's NONE icon set pipe textures (pipeSide for the walls, pipe<Size> for an open end), multiplied
by the material's RGBa as GT5u's renderer does, baked into the PNGs (Pillow) since the blocks have no tint source.

Run: python -I tools/make_gt5u_steam.py   (after make_gt5u_tools.py; make_gt5u_content.py calls it last)
Needs Pillow (art tools already do). Writes only steam-age files and merges its keys into the shared lang, tags and
guide index.
"""
import json
import os
import re
import shutil
import sys

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NS = "gregtech"
A = os.path.join(HERE, "assets", NS)
D = os.path.join(HERE, "data", NS)
GT_RES = os.path.join(os.path.dirname(HERE), "deps", "GT5u-history", "src", "main", "resources")
GT_TEX = os.path.join(GT_RES, "assets", "gregtech", "textures")
GT_JAVA = os.path.join(os.path.dirname(HERE), "deps", "GT5-Unofficial", "src", "main", "java", "gregtech")
AUDIT = json.load(open(os.path.join(HERE, "art", "texture-audit.json"), encoding="utf-8"))
ITEMS = set(f[:-5] for f in os.listdir(os.path.join(A, "items")) if f.endswith(".json"))
T = NS + ":block/"


def write(path, obj, indent=2):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=indent)
        f.write("\n")


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


placeholders = []  # (wanted, shown, why)
shipped = {}


def ship(gt_rel, our_rel):
    """Copy GT5u's texture `gt_rel` (under textures/) to ours if it exists and the audit ships it. True if shipped."""
    key = "assets/gregtech/textures/" + gt_rel
    src = os.path.join(GT_TEX, gt_rel)
    if not os.path.exists(src):
        return False
    status = AUDIT.get(key, {}).get("status")
    if status != "ship":
        placeholders.append((gt_rel, "(layer left out)", status or "not audited"))
        return False
    out = os.path.join(A, "textures", our_rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copyfile(src, out)
    mc = src + ".mcmeta"
    if os.path.exists(mc):
        shutil.copyfile(mc, out + ".mcmeta")
    shipped[gt_rel] = our_rel
    return True


def icon(name):
    """A BlockIcons iconset texture as a model texture id, or None (no file: GT5u's createOptional draws nothing)."""
    our = "block/gt/" + name.lower() + ".png"
    if ship("blocks/iconsets/%s.png" % name, our):
        return T + "gt/" + name.lower()
    return None


# ---- Layered models.
FACES = ("down", "up", "north", "south", "west", "east")


def layered_model(faces):
    """`faces`: face -> [(texture, glow)], the first entry the casing. Elements: the casing cube, then one cube per
    (layer index, glow) holding the faces that have that layer."""
    full = [0, 0, 16, 16]
    textures = {}
    names = {}

    def ref(tex):
        if tex not in names:
            names[tex] = "t%d" % len(names)
            textures[names[tex]] = tex
        return "#" + names[tex]

    casing = {f: faces[f][0][0] for f in FACES}
    textures["particle"] = casing["north"]
    elements = [{"from": [0, 0, 0], "to": [16, 16, 16],
                 "faces": {f: {"uv": full, "texture": ref(casing[f]), "cullface": f} for f in FACES}}]
    depth = max(len(v) for v in faces.values())
    for k in range(1, depth):
        for glow in (False, True):
            fs = {f: {"uv": full, "texture": ref(faces[f][k][0]), "cullface": f}
                  for f in FACES if len(faces[f]) > k and faces[f][k][1] == glow}
            if not fs:
                continue
            e = {"from": [0, 0, 0], "to": [16, 16, 16], "faces": fs}
            if glow:
                e["light_emission"] = 15
                e["shade"] = False
            elements.append(e)
    return {"parent": "minecraft:block/block", "render_type": "minecraft:cutout", "textures": textures,
            "elements": elements}


def layers(*names_glow):
    """[(icon name, glow)] -> [(texture, glow)], dropping layers GT5u has no file for."""
    out = []
    for n, g in names_glow:
        t = icon(n)
        if t:
            out.append((t, g))
    return out


Y_ROT = {"north": 0, "east": 90, "south": 180, "west": 270}
HORIZONTAL = ("north", "south", "west", "east")

# ---- Blocks: (id, name, kind, extra)
blocks = []          # (id, hardness, resistance, needs_iron)
lang = {}
creative = []
menus = {}


def machine_block(bid, name, states, default, models_for, hard=1.0, res=10.0, iron=False, extra_decl=None):
    """A facing machine: `states` its declared properties, `models_for(values)` -> model id for a state's values."""
    decl = {"template": "minecraft:stone",
            "properties": {"hardness": hard, "explosion_resistance": res, "sounds": "minecraft:iron_block",
                           "requires_tool": True},
            "state_properties": {k: {"type": "enum", "values": v} for k, v in states},
            "default_state": default}
    if extra_decl:
        decl.update(extra_decl)
    write(os.path.join(D, "sunrise", "block", bid + ".json"), decl)
    variants = {}
    names = [k for k, _ in states]

    def rec(i, vals):
        if i == len(states):
            v = {"model": models_for(dict(zip(names, vals)))}
            r = Y_ROT[dict(zip(names, vals))["facing"]]
            if r:
                v["y"] = r
            key = ",".join("%s=%s" % (k, x) for k, x in sorted(zip(names, vals)))
            variants[key] = v
            return
        for x in states[i][1]:
            rec(i + 1, vals + [x])

    rec(0, [])
    write(os.path.join(A, "blockstates", bid + ".json"), {"variants": variants})
    common_block(bid, name, hard, res, iron, "%s:block/%s" % (NS, bid))


def common_block(bid, name, hard, res, iron, item_model):
    blocks.append((bid, hard, res, iron))
    write(os.path.join(D, "loot_table", "blocks", bid + ".json"), {
        "type": "minecraft:block",
        "pools": [{"condition": {"type": "minecraft:survives_explosion"},
                   "entries": [{"type": "minecraft:item", "name": "%s:%s" % (NS, bid)}], "rolls": 1}],
        "random_sequence": "%s:blocks/%s" % (NS, bid)})
    write(os.path.join(A, "items", bid + ".json"), {"model": {"type": "minecraft:model", "model": item_model}})
    lang["block.%s.%s" % (NS, bid)] = name
    creative.append("%s:%s" % (NS, bid))


FAB = [("facing", list(HORIZONTAL)), ("active", ["false", "true"]), ("awake", ["false", "true"])]
FAB_DEFAULT = {"facing": "north", "active": "false", "awake": "false"}

# ---- Hulls (MTEBasicHullBronze/BronzeBricks/Steel/SteelBricks): bottom, top, side casings.
HULLS = [
    ("bronze_hull", "Bronze Hull", "MACHINE_BRONZE"),
    ("bricked_bronze_hull", "Bricked Bronze Hull", "MACHINE_BRONZEBRICKS"),
    ("steel_hull", "Steel Hull", "MACHINE_STEEL"),
    ("bricked_cast_iron_hull", "Bricked Cast Iron Hull", "MACHINE_STEELBRICKS"),
]
for bid, name, base in HULLS:
    b, t, s = icon(base + "_BOTTOM"), icon(base + "_TOP"), icon(base + "_SIDE")
    write(os.path.join(A, "models", "block", bid + ".json"), {
        "parent": "minecraft:block/cube",
        "textures": {"particle": s, "down": b, "up": t, "north": s, "south": s, "west": s, "east": s}})
    write(os.path.join(D, "sunrise", "block", bid + ".json"), {
        "template": "minecraft:stone",
        "properties": {"hardness": 1.0, "explosion_resistance": 10.0, "sounds": "minecraft:iron_block",
                       "requires_tool": True}})
    write(os.path.join(A, "blockstates", bid + ".json"), {"variants": {"": {"model": "%s:block/%s" % (NS, bid)}}})
    common_block(bid, name, 1.0, 10.0, False, "%s:block/%s" % (NS, bid))

# ---- Boilers (MTEBoiler*.getTextureSet + getTexture).
# Coal boilers: getTexture drops the second layer of every non-front face (tmp.length == 2), so OVERLAY_PIPE never
# shows; the front is casing side + BOILER_FRONT(_ACTIVE) + its glow (BOILER_FRONT_GLOW has no file).
BOILERS = [
    # id, name, casing set, kind
    ("small_coal_boiler", "Small Coal Boiler", "MACHINE_BRONZEBRICKS", "coal"),
    ("large_coal_boiler", "Large Coal Boiler", "MACHINE_STEELBRICKS", "coal"),
    ("simple_solar_boiler", "Simple Solar Boiler", "MACHINE_BRONZEBRICKS", "solar"),
    ("advanced_solar_boiler", "Advanced Solar Boiler", "MACHINE_STEELBRICKS", "solar_steel"),
    ("lava_boiler", "Reinforced Lava Boiler", "MACHINE_STEELBRICKS", "lava"),
]
for bid, name, base, kind in BOILERS:
    bottom = layers((base + "_BOTTOM", False))
    top = layers((base + "_TOP", False))
    side = layers((base + "_SIDE", False))

    def face_model(front, top_l=top, sides=side, back=None):
        return {"down": bottom, "up": top_l, "north": front, "south": back or sides, "west": sides, "east": sides}

    models = {}
    if kind == "coal":
        models["false"] = face_model(side + layers(("BOILER_FRONT", False), ("BOILER_FRONT_GLOW", True)))
        models["true"] = face_model(side + layers(("BOILER_FRONT_ACTIVE", False), ("BOILER_FRONT_ACTIVE_GLOW", True)))
    elif kind in ("solar", "solar_steel"):
        # MTEBoilerSolar.getTexture: front = side + OVERLAY_PIPE, top = top + BOILER_SOLAR (calcified: the bronze one
        # BOILER_SOLAR_CALCIFIED, the steel one BOILER_SOLAR again); active doesn't change the look.
        front = side + layers(("OVERLAY_PIPE", False))
        calc = "BOILER_SOLAR_CALCIFIED" if kind == "solar" else "BOILER_SOLAR"
        models["false"] = face_model(front, top + layers(("BOILER_SOLAR", False)))
        models["calcified"] = face_model(front, top + layers((calc, False)))
    else:
        # MTEBoilerLava: top drain + fluid-in sign, sides pipe-out + fluid-in sign, rear pipe-out + fluid-out sign;
        # front BOILER_LAVA_FRONT (+ its plain "glow" layer, no file), active BOILER_LAVA_FRONT_ACTIVE + glow.
        t = top + layers(("OVERLAY_DRAIN", False), ("FLUID_IN_SIGN", False))
        s = side + layers(("OVERLAY_PIPE_OUT", False), ("FLUID_IN_SIGN", False))
        r = side + layers(("OVERLAY_PIPE_OUT", False), ("FLUID_OUT_SIGN", False))
        models["false"] = face_model(side + layers(("BOILER_LAVA_FRONT", False), ("BOILER_LAVA_FRONT_GLOW", False)), t, s, r)
        models["true"] = face_model(side + layers(("BOILER_LAVA_FRONT_ACTIVE", False),
                                                  ("BOILER_LAVA_FRONT_ACTIVE_GLOW", True)), t, s, r)
    for suffix, faces in models.items():
        m = bid if suffix == "false" else bid + "_" + ("active" if suffix == "true" else suffix)
        write(os.path.join(A, "models", "block", m + ".json"), layered_model(faces))
    if kind in ("solar", "solar_steel"):
        states = FAB[:2] + [("calcified", ["false", "true"])] + FAB[2:]
        default = dict(FAB_DEFAULT, calcified="false")
        machine_block(bid, name, states, default,
                      lambda v, bid=bid: "%s:block/%s%s" % (NS, bid, "_calcified" if v["calcified"] == "true" else ""),
                      iron=True)
    else:
        machine_block(bid, name, FAB, FAB_DEFAULT,
                      lambda v, bid=bid: "%s:block/%s%s" % (NS, bid, "_active" if v["active"] == "true" else ""),
                      iron=kind != "coal" or "STEEL" in base)
    menus[bid] = {"slots": 4, "data_slots": 8, "results": [1, 3], "inputs": [0, 2]}

# ---- Steam machines (MTEBasicMachineBronze/Steel + MTESteam*): main face (overlay front) north, the pipe face (GT5u's
# front facing, the vent and output side) opposite it, south.
STEAM = [
    # id stem, GT class stem, name, inputs
    ("macerator", "Macerator", "Steam Macerator", 1),
    ("extractor", "Extractor", "Steam Extractor", 1),
    ("compressor", "Compressor", "Steam Compressor", 1),
    ("forge_hammer", "ForgeHammer", "Steam Forge Hammer", 1),
    ("alloy_smelter", "AlloySmelter", "Steam Alloy Smelter", 2),
    ("furnace", "Furnace", "Steam Furnace", 1),
]


def java_layers(path):
    s = open(path, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r"public ITexture\[\] get(\w+)Facing(Active|Inactive)\(byte aColor\) \{(.*?)\n    \}", s, re.S):
        out[(m.group(1), m.group(2))] = [(n, bool(g)) for n, g in
                                         re.findall(r"(?:TextureFactory\.of\(|addIcon\()(\w+)\)(\s*\.glow\(\))?", m.group(3))]
    bricked = bool(re.search(r"isBricked\(\)\s*\{\s*return true;", s))
    return out, bricked


steam_ids = []
for stem, cls, name, n_in in STEAM:
    for tier, pre, mat in (("Bronze", "steam_", "BRONZE"), ("Steel", "hp_steam_", "STEEL")):
        bid = pre + stem
        steam_ids.append(bid)
        lay, bricked = java_layers(os.path.join(GT_JAVA, "common", "tileentities", "machines", "steam",
                                                "MTESteam%s%s.java" % (cls, tier)))
        base = "MACHINE_%s%s" % (mat, "BRICKS" if bricked else "")
        cas = {"Side": base + "_SIDE", "Front": base + "_SIDE", "Top": base + "_TOP", "Bottom": base + "_BOTTOM"}
        for act in ("Inactive", "Active"):
            def f(role):
                return layers((cas[role], False), *lay.get((role, act), []))
            faces = {"down": f("Bottom"), "up": f("Top"), "north": f("Front"), "west": f("Side"), "east": f("Side"),
                     # get{Side}FacingPipe: casing side + OVERLAY_PIPE_OUT (no machine overlay on the pipe face)
                     "south": layers((cas["Side"], False), ("OVERLAY_PIPE_OUT", False))}
            m = bid if act == "Inactive" else bid + "_active"
            write(os.path.join(A, "models", "block", m + ".json"), layered_model(faces))
        full = ("High Pressure " + name) if tier == "Steel" else name
        machine_block(bid, full, FAB, FAB_DEFAULT,
                      lambda v, bid=bid: "%s:block/%s%s" % (NS, bid, "_active" if v["active"] == "true" else ""),
                      iron=tier == "Steel")
        slots = n_in + 2
        menus[bid] = {"slots": slots, "data_slots": 4, "results": [n_in], "inputs": list(range(n_in))}

# ---- Fluid pipes (MTEFluidPipe via LoaderMetaPipeEntities.FluidPipeBuilder): capacity per size and the thickness.
MATS = json.load(open(os.path.join(HERE, "gen", "materials.json"), encoding="utf-8"))
MAT = {m["java_field"]: m for m in MATS}
PIPE_MATS = [("bronze", "Bronze", 120, 2000), ("steel", "Steel", 240, 2500), ("cast_iron", "WroughtIron", 180, 2250)]
SIZES = [  # size, GT prefix icon, thickness, capacity factor (num, den), name prefix
    ("tiny", "pipeTiny", 0.25, (1, 6), "Tiny "),
    ("small", "pipeSmall", 0.375, (1, 3), "Small "),
    ("medium", "pipeMedium", 0.5, (1, 1), ""),
    ("large", "pipeLarge", 0.75, (2, 1), "Large "),
    ("huge", "pipeHuge", 0.875, (4, 1), "Huge "),
]
NONE_SET = os.path.join(GT_TEX, "blocks", "materialicons", "NONE")


def tinted(src_name, rgb, out_rel):
    """GT5u's RGBa multiply of a NONE-set pipe texture, baked into our PNG."""
    gt_rel = "blocks/materialicons/NONE/%s.png" % src_name
    if AUDIT.get("assets/gregtech/textures/" + gt_rel, {}).get("status") != "ship":
        # Stand-in until redrawn (our art): the pipe wall's rim around a dark opening sized like GT5u's icon.
        hole = {"pipeTiny": 4, "pipeSmall": 6, "pipeMedium": 8, "pipeLarge": 12, "pipeHuge": 14}.get(src_name, 8)
        im = Image.open(os.path.join(GT_TEX, "blocks/materialicons/NONE/pipeSide.png")).convert("RGBA")
        px = im.load()
        lo, hi = (16 - hole) // 2 + 1, (16 + hole) // 2 - 1
        for y in range(16):
            for x in range(16):
                if lo <= x < hi and lo <= y < hi:
                    px[x, y] = (24, 24, 24, 255)
                elif lo - 1 <= x <= hi and lo - 1 <= y <= hi:
                    px[x, y] = (96, 96, 96, 255)
        placeholders.append((gt_rel, "stand-in: pipeSide with a dark opening", "redraw"))
    else:
        im = Image.open(os.path.join(GT_TEX, gt_rel)).convert("RGBA")
    px = im.load()
    for y in range(im.size[1]):
        for x in range(im.size[0]):
            r, g, b, a = px[x, y]
            px[x, y] = (r * rgb[0] // 255, g * rgb[1] // 255, b * rgb[2] // 255, a)
    out = os.path.join(A, "textures", out_rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out)
    return True


pipe_ids = []
pipe_table = []  # for src/pipe.rs: (id, mCapacity)
for mid, field, base_cap, heat in PIPE_MATS:
    argb = MAT[field]["argb"]
    rgb = (int(argb[2:4], 16), int(argb[4:6], 16), int(argb[6:8], 16))
    side_tex = "block/pipe/%s_side.png" % mid
    tinted("pipeSide", rgb, side_tex)
    for size, gt_icon, thick, (num, den), prefix in SIZES:
        bid = "%s_pipe_%s" % (mid, size)
        pipe_ids.append(bid)
        cap = base_cap * num // den
        pipe_table.append((bid, cap))
        end_tex = "block/pipe/%s_%s.png" % (mid, size)
        tinted(gt_icon, rgb, end_tex)
        side, end = T + "pipe/%s_side" % mid, T + "pipe/%s_%s" % (mid, size)
        lo, hi = (1 - thick) * 8, 16 - (1 - thick) * 8
        core = {"from": [lo, lo, lo], "to": [hi, hi, hi],
                "faces": {f: {"texture": "#side"} for f in FACES}}
        write(os.path.join(A, "models", "block", "pipe", bid + "_core.json"),
              {"parent": "minecraft:block/block", "textures": {"particle": side, "side": side, "end": end},
               "elements": [core]})
        arms = {
            "north": ([lo, lo, 0], [hi, hi, lo]), "south": ([lo, lo, hi], [hi, hi, 16]),
            "west": ([0, lo, lo], [lo, hi, hi]), "east": ([hi, lo, lo], [16, hi, hi]),
            "down": ([lo, 0, lo], [hi, lo, hi]), "up": ([lo, hi, lo], [hi, 16, hi]),
        }
        opposite = {"north": "south", "south": "north", "west": "east", "east": "west", "down": "up", "up": "down"}
        arm_elems = {}
        for d, (fr, to) in arms.items():
            faces = {f: {"texture": "#side"} for f in FACES if f not in (d, opposite[d])}
            faces[d] = {"texture": "#end", "cullface": d}
            arm_elems[d] = {"from": fr, "to": to, "faces": faces}
            write(os.path.join(A, "models", "block", "pipe", "%s_%s.json" % (bid, d)),
                  {"parent": "minecraft:block/block", "textures": {"particle": side, "side": side, "end": end},
                   "elements": [arm_elems[d]]})
        # The item: a straight pipe along north-south (GT5u's inventory render of a pipe).
        write(os.path.join(A, "models", "item", "pipe", bid + ".json"),
              {"parent": "minecraft:block/block", "textures": {"particle": side, "side": side, "end": end},
               "elements": [core, arm_elems["north"], arm_elems["south"]],
               "display": {"gui": {"rotation": [30, 45, 0], "scale": [0.625, 0.625, 0.625]}}})
        mp = [{"apply": {"model": "%s:block/pipe/%s_core" % (NS, bid)}}]
        for d in arms:
            mp.append({"when": {d: "true"}, "apply": {"model": "%s:block/pipe/%s_%s" % (NS, bid, d)}})
        write(os.path.join(A, "blockstates", bid + ".json"), {"multipart": mp})
        write(os.path.join(D, "sunrise", "block", bid + ".json"), {
            "template": "minecraft:chorus_plant", "connects_to": "#gregtech:fluid_pipe_connects",
            "thickness": int(round(thick * 16)),
            "properties": {"hardness": 1.0, "explosion_resistance": 10.0, "sounds": "minecraft:iron_block",
                           "requires_tool": True}})
        name = "%s%s Fluid Pipe" % (prefix, "Cast Iron" if mid == "cast_iron" else field)
        common_block(bid, name, 1.0, 10.0, False, "%s:item/pipe/%s" % (NS, bid))
        lang["gregtech.tooltip.%s" % bid] = "Fluid Capacity: %s L/sec" % format(cap * 20, ",")

write(os.path.join(D, "tags", "block", "fluid_pipe_connects.json"),
      {"values": ["%s:%s" % (NS, b) for b in pipe_ids + [b for b, *_ in BOILERS] + steam_ids + ["coke_oven_hatch"]]})

# ---- Menus.
for bid, m in menus.items():
    write(os.path.join(D, "sunrise", "menu", bid + ".json"), m)

# ---- Steam (Materials.Steam's gas): tank-only, GT5u's sprite. Heat damage for vented steam (GTDamageSources heat).
ship("blocks/fluids/fluid.steam.png", "block/fluids/steam.png")
write(os.path.join(D, "sunrise", "fluid", "steam.json"), {"sprite": NS + ":block/fluids/steam", "temperature": 375})
write(os.path.join(D, "damage_type", "heat.json"), {"message_id": "gregtech.heat", "scaling": "never", "exhaustion": 0.0})

# ---- GUI textures (the bronze and steel themes, boiler and machine widgets).
GUI = []
for v in ("bronze", "steel"):
    GUI += ["background/%s.png" % v, "slot/item_%s.png" % v, "background/steam_dial%s.png" % ("" if v == "bronze" else "_steel"),
            "picture/gt_logo_17x17_transparent_%s.png" % v, "progressbar/boiler_empty_%s.png" % v,
            "progressbar/fuel_%s.png" % v, "progressbar/arrow_%s.png" % v]
    for p in ("macerate", "extract", "compress", "hammer", "hammer_base"):
        GUI.append("progressbar/%s_%s.png" % (p, v))
    for o in ("in", "out", "coal", "dust", "canister", "block", "crushed_ore", "centrifuge", "compressor", "hammer",
              "furnace"):
        GUI.append("overlay_slot/%s_%s.png" % (o, v))
GUI += ["progressbar/boiler_heat.png", "progressbar/boiler_steam.png", "progressbar/boiler_water.png",
        "picture/stalled_steam.png"]
gui_missing = [g for g in GUI if not ship("gui/" + g, "gui/" + g)]
if gui_missing:
    print("GUI textures not shipped:", gui_missing)

# ---- Mining tags (merged: other generators write these files too).


def merge_tag(path, values):
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"values": []}
    vals = old["values"] + [v for v in values if v not in old["values"]]
    write(path, {"values": vals})


merge_tag(os.path.join(HERE, "data", "minecraft", "tags", "block", "mineable", "pickaxe.json"),
          ["%s:%s" % (NS, b[0]) for b in blocks])
merge_tag(os.path.join(HERE, "data", "minecraft", "tags", "block", "needs_iron_tool.json"),
          ["%s:%s" % (NS, b[0]) for b in blocks if b[3]])
# GT's wrench harvests GT machines (#gregtech:mineable/wrench_machines, empty until now).
merge_tag(os.path.join(D, "tags", "block", "mineable", "wrench_machines.json"), ["%s:%s" % (NS, b[0]) for b in blocks])
merge_tag(os.path.join(D, "tags", "item", "crafting_piston.json"), ["minecraft:piston", "minecraft:sticky_piston"])

# ---- Crafting recipes (MTERecipeLoader, ProcessingPipe). Tools as GT's ToolDictNames tags; the tools stay in the grid.
TOOL = {"h": "#gregtech:crafting_tool_hard_hammer", "w": "#gregtech:crafting_tool_wrench"}
recipes = {}
skipped = []


def plate(mat, kind="plate"):
    item = "%s_%s" % (mat, kind)
    if kind == "plate":
        return "#c:plates/%s" % mat if os.path.exists(os.path.join(HERE, "data", "c", "tags", "item", "plates", mat + ".json")) else None
    return "gregtech:" + item if item in ITEMS else None


def recipe(rid, out, count, pattern, key):
    keys = dict(key)
    for row in pattern:
        for ch in row:
            if ch in TOOL and ch not in keys:
                keys[ch] = TOOL[ch]
    if any(v is None for v in keys.values()):
        skipped.append((rid, [k for k, v in keys.items() if v is None]))
        return
    recipes[rid] = {"type": "minecraft:crafting_shaped", "category": "misc",
                    "key": {k: v for k, v in keys.items() if any(k in r for r in pattern)},
                    "pattern": pattern, "result": {"id": "%s:%s" % (NS, out), "count": count}}


G = lambda i: "%s:%s" % (NS, i)
BRICKS, FURNACE, BLAST, GLASS = "minecraft:bricks", "minecraft:furnace", "minecraft:blast_furnace", "minecraft:glass"
recipe("bronze_hull", "bronze_hull", 1, ["PPP", "PhP", "PPP"], {"P": plate("bronze")})
recipe("bricked_bronze_hull", "bricked_bronze_hull", 1, ["PPP", "PhP", "BBB"], {"P": plate("bronze"), "B": BRICKS})
recipe("steel_hull", "steel_hull", 1, ["PPP", "PhP", "PPP"], {"P": plate("steel")})
recipe("bricked_cast_iron_hull", "bricked_cast_iron_hull", 1, ["PPP", "PhP", "BBB"], {"P": plate("cast_iron"), "B": BRICKS})
# craftingBlastFurnace is Et Futurum's blast furnace in GTNH: vanilla's here.
recipe("small_coal_boiler", "small_coal_boiler", 1, ["PPP", "PwP", "BFB"], {"P": plate("bronze"), "B": BRICKS, "F": BLAST})
recipe("large_coal_boiler", "large_coal_boiler", 1, ["PPP", "PwP", "BFB"], {"P": plate("steel"), "B": BRICKS, "F": BLAST})
recipe("lava_boiler", "lava_boiler", 1, ["PPP", "PTP", "PMP"], {"P": plate("steel"), "M": G("steel_hull"), "T": None})  # BuildCraft tank
recipe("simple_solar_boiler", "simple_solar_boiler", 1, ["GGG", "SSS", "PMP"],
       {"G": GLASS, "S": plate("silver", "plate_double"), "M": G("bricked_bronze_hull"), "P": G("bronze_pipe_small")})
recipe("advanced_solar_boiler", "advanced_solar_boiler", 1, ["GGG", "WSW", "PMP"],
       {"G": None, "S": plate("silver", "plate_triple"), "W": plate("cast_iron", "plate_double"),
        "M": G("simple_solar_boiler"), "P": G("steel_pipe_small")})  # ItemList.ReinforcedGlass: not in the port
X, PIST = G("bronze_pipe_small"), "#gregtech:crafting_piston"
recipe("steam_furnace", "steam_furnace", 1, ["XXX", "XMX", "XFX"], {"X": X, "M": G("bricked_bronze_hull"), "F": FURNACE})
recipe("steam_macerator", "steam_macerator", 1, ["DXD", "XMX", "PXP"], {"X": X, "M": G("bronze_hull"), "P": PIST, "D": "minecraft:diamond"})
recipe("steam_extractor", "steam_extractor", 1, ["XXX", "PMG", "XXX"], {"X": X, "M": G("bronze_hull"), "P": PIST, "G": GLASS})
recipe("steam_forge_hammer", "steam_forge_hammer", 1, ["XPX", "XMX", "XAX"], {"X": X, "M": G("bronze_hull"), "P": PIST, "A": "minecraft:anvil"})
recipe("steam_compressor", "steam_compressor", 1, ["XXX", "PMP", "XXX"], {"X": X, "M": G("bronze_hull"), "P": PIST})
recipe("steam_alloy_smelter", "steam_alloy_smelter", 1, ["XXX", "FMF", "XXX"], {"X": X, "M": G("bricked_bronze_hull"), "F": FURNACE})
CX, CP, SP = G("cast_iron_pipe_small"), plate("cast_iron"), plate("steel")
for stem in ("furnace", "extractor", "compressor"):
    recipe("hp_steam_" + stem, "hp_steam_" + stem, 1, ["XSX", "PMP", "XXX"], {"X": CX, "P": CP, "S": SP, "M": G("steam_" + stem)})
for stem in ("macerator", "forge_hammer"):
    recipe("hp_steam_" + stem, "hp_steam_" + stem, 1, ["PSP", "XMX", "PPP"], {"X": CX, "P": CP, "S": SP, "M": G("steam_" + stem)})
recipe("hp_steam_alloy_smelter", "hp_steam_alloy_smelter", 1, ["PSP", "PMP", "PXP"],
       {"X": CX, "P": CP, "S": SP, "M": G("steam_alloy_smelter")})
for mid, *_ in PIPE_MATS:
    P, DP = plate(mid), plate(mid, "plate_double")
    recipe("%s_pipe_tiny" % mid, "%s_pipe_tiny" % mid, 8, ["PPP", "h w", "PPP"], {"P": P})
    recipe("%s_pipe_small" % mid, "%s_pipe_small" % mid, 6, ["PwP", "P P", "PhP"], {"P": P})
    recipe("%s_pipe_medium" % mid, "%s_pipe_medium" % mid, 2, ["PPP", "w h", "PPP"], {"P": P})
    recipe("%s_pipe_large" % mid, "%s_pipe_large" % mid, 1, ["PhP", "P P", "PwP"], {"P": P})
    recipe("%s_pipe_huge" % mid, "%s_pipe_huge" % mid, 1, ["DhD", "D D", "DwD"], {"D": DP})
rdir = os.path.join(D, "recipe", "steam")
if os.path.isdir(rdir):
    shutil.rmtree(rdir)
for rid, r in recipes.items():
    os.makedirs(rdir, exist_ok=True)
    with open(os.path.join(rdir, rid + ".json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(r, f, separators=(",", ":"))
print("steam recipes:", len(recipes), "skipped:", skipped)

# ---- Creative tab.
write(os.path.join(D, "sunrise", "creative_tab", "steam.json"),
      {"title": "itemGroup.gregtech.steam", "icon": NS + ":small_coal_boiler", "items": creative})

# ---- Language.
lang.update({
    "itemGroup.gregtech.steam": "GregTech Steam Age",
    "fluid_type.gregtech.steam": "Steam",
    "death.attack.gregtech.heat": "%1$s was boiled alive",
    "death.attack.gregtech.heat.player": "%1$s was boiled alive by %2$s",
    "gregtech.gui.boiler.heat": "%s°C",
    "gregtech.gui.boiler.water": "Water: %s / %s L",
    "gregtech.gui.boiler.steam": "Steam: %s / %s L",
    "gregtech.gui.boiler.lava": "Lava: %s / %s L",
    "gregtech.gui.steam.amount": "Steam: %s / %s L",
    "gregtech.gui.stalled_steam": "Not enough Steam",
    "gregtech.gui.stalled_vent": "Vent blocked: remove the block in front of the steam output",
    "gregtech.tooltip.small_coal_boiler": "An early way to get Steam Power|Produces 120L of Steam per second|Causes 20 Pollution per second",
    "gregtech.tooltip.large_coal_boiler": "Faster than the Bronze Boiler|Produces 300L of Steam per second|Causes 30 Pollution per second",
    "gregtech.tooltip.lava_boiler": "A Boiler running off Lava|Produces 600L of Steam per second|Causes 20 Pollution per second|Consumes 3.0L of Lava every 20 ticks when fully heat up",
    "gregtech.tooltip.simple_solar_boiler": "Steam Power by the Sun|Produces 120L of Steam per second|Calcifies over time, reducing Steam output to 40L/s|Break and replace to decalcify",
    "gregtech.tooltip.advanced_solar_boiler": "Steam Power by the Sun|Produces 360L of Steam per second|Calcifies over time, reducing Steam output to 120L/s|Break and replace to decalcify",
})
DESCR = {"macerator": "Macerating your Ores", "extractor": "Extracting your Rubber", "compressor": "Compressing Material",
         "forge_hammer": "Forging your Ores", "alloy_smelter": "Combination Smelter", "furnace": "Smelting things with compressed Steam"}
for stem, cls, name, n_in in STEAM:
    for pre, eu in (("steam_", "Bronze"), ("hp_steam_", "Steel")):
        lang["gregtech.tooltip." + pre + stem] = DESCR[stem]
lp = os.path.join(A, "lang", "en_us.json")
old = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else {}

# Tooltips: "a|b|c" values become one key per line, listed for src/steam_gen.rs.
tooltips = {}
for k in [k for k in lang if k.startswith("gregtech.tooltip.")]:
    bid = k[len("gregtech.tooltip."):]
    parts = lang.pop(k).split("|")
    tooltips[bid] = []
    for i, line in enumerate(parts, 1):
        lang["%s.%d" % (k, i)] = line
        tooltips[bid].append("%s.%d" % (k, i))
    old.pop(k, None)
old.update(lang)
with open(lp, "w", encoding="utf-8", newline="\n") as f:
    json.dump(dict(sorted(old.items())), f, ensure_ascii=False, separators=(",", ":"))

# ---- Placeholders (art/PLACEHOLDERS.md: this tool's own section, replaced on each run).
pp = os.path.join(HERE, "art", "PLACEHOLDERS.md")
text = open(pp, encoding="utf-8").read() if os.path.exists(pp) else ""
text = re.sub(r"\n## Steam age blocks\n.*?(?=\n## |\Z)", "", text, flags=re.S)
sec = "\n## Steam age blocks\n\nWritten by tools/make_gt5u_steam.py. GT5u textures used by boilers, steam machines, hulls, pipes and their screens.\n\n"
if placeholders:
    sec += "| Wanted | Shown | Why |\n|---|---|---|\n" + "".join("| %s | %s | %s |\n" % p for p in sorted(set(placeholders)))
else:
    sec += "None: every layer GT5u has a file for is \"ship\" in the audit (%d textures shipped).\n" % len(shipped)
write_text(pp, text.rstrip("\n") + "\n" + sec)

# ---- src/steam_gen.rs: the pipe table (id, GT mCapacity) for src/pipe.rs.
rs = ["//! Written by tools/make_gt5u_steam.py (LoaderMetaPipeEntities.FluidPipeBuilder); edit the tool, not this file.",
      "", "/// (block id, GT5u's mCapacity: litres a pipe moves per distribution is at most mCapacity * 10, it holds mCapacity * 20).",
      "pub const PIPES: &[(&str, i32)] = &["]
rs += ['    ("%s:%s", %d),' % (NS, b, c) for b, c in pipe_table]
rs += ["];", "", "/// (item id, tooltip lang keys): GT5u's descriptions.", "pub const TOOLTIPS: &[(&str, &[&str])] = &["]
rs += ['    ("%s:%s", &[%s]),' % (NS, b, ", ".join('"%s"' % k for k in ks)) for b, ks in sorted(tooltips.items())]
rs += ["];", ""]
write_text(os.path.join(HERE, "src", "steam_gen.rs"), "\n".join(rs))

# ---- W guide pages (assets/gregtech/ae2guide): one page per block family, item_ids for every block on it.
GD = os.path.join(A, "ae2guide")
pages = {}


def page(fname, title, icon_id, items, body, position):
    fm = "---\nnavigation:\n  title: %s\n  parent: steam.md\n  position: %d\n  icon: %s\nitem_ids:\n%s---\n\n" % (
        title, position, icon_id, "".join("- %s\n" % i for i in items))
    write_text(os.path.join(GD, fname), fm + body.strip() + "\n")
    for i in items:
        pages[i] = fname


exec(open(os.path.join(HERE, "tools", "steam_guide_pages.py"), encoding="utf-8").read(), {"page": page, "G": G})
idx_path = os.path.join(GD, "index.json")
idx = json.load(open(idx_path, encoding="utf-8"))
idx["items"].update(pages)
write(idx_path, idx)
ip = os.path.join(GD, "index.md")
it = open(ip, encoding="utf-8").read()
line = "- [Steam Age](steam.md): boilers, steam machines, machine hulls and fluid pipes.\n"
if "(steam.md)" not in it:
    it = it.replace("- [Tools](tools.md)", line + "- [Tools](tools.md)")
    write_text(ip, it)

# ---- File count guard (PACKAGES.md: at most 50,000 content files in the gregtech package).
nfiles = sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "assets"))) + sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "data")))
print("steam age: %d blocks, %d textures, %d recipes, %d guide pages; package content files: %d" % (
    len(blocks), len(shipped), len(recipes), len(set(pages.values())), nfiles))
if nfiles > 50000:
    sys.exit("package over the 50,000 file guard (PACKAGES.md): move recipes/tags to load-time tables first")
