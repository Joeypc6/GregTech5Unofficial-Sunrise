"""F1 (materials x prefixes) and F2 (ore dictionary -> c: tags) content for the GT5u port.

    python -I tools/make_gt5u_content.py [--gt <GT5u checkout with resources>] [--only-steam]

Reads gen/generated_items.json, gen/materials.json, gen/prefixes.json (tools/extract_gt5u.py) and art/texture-audit.json
(the UU-Tex audit). Writes, under gt5u-fork/:
  data/gregtech/sunrise/item/<id>.json           one per meta item (GT5u's MetaGeneratedItem01/02/03)
  assets/gregtech/items/<id>.json                item definition: the shared icon model + the material's tint
  assets/gregtech/models/item/materialicons/...  one model per (icon set, prefix icon): layer0 tinted, layer1 overlay
  assets/gregtech/textures/item/materialicons/.. GT5u's icons whose audit status is "ship" (LGPL-3.0)
  assets/gregtech/lang/en_us.json                names: prefix pattern around the material's local name
  data/<ns>/tags/item/<form>/<material>.json     child tags (c:ingots/bronze...) + parents (c:ingots += #c:ingots/bronze)
  data/gregtech/sunrise/creative_tab/materials.json
  art/PLACEHOLDERS.md                            icons shown with a fallback until redrawn (audit "redraw" or missing)
Textures follow GT5u's own fallback (Textures.TextureSetFallback): a set without the icon uses the NONE set's.
Resource paths are lower snake case (Minecraft ids), so `METALLIC/dustImpure` becomes `metallic/dust_impure`.
"""
import json, os, re, shutil, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
GT = os.path.join(os.path.dirname(HERE), "deps", "GT5u-history")
if "--gt" in args:
    GT = args[args.index("--gt") + 1]
ONLY_STEAM = "--only-steam" in args
ICONS = os.path.join(GT, "src", "main", "resources", "assets", "gregtech", "textures", "items", "materialicons")
NS = "gregtech"


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def snake(s):
    s = re.sub(r"[^0-9A-Za-z]+", "_", s)
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)
    s = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", s)
    return re.sub(r"_+", "_", s).strip("_").lower()


def items_of(d):
    return d["items"] if isinstance(d, dict) else d


gen = items_of(load("gen/generated_items.json"))
mats = load("gen/materials.json")
mats = {m["name"]: m for m in (mats["materials"] if isinstance(mats, dict) else mats)}
prefixes = load("gen/prefixes.json")
prefixes = {p["name"]: p for p in (prefixes["prefixes"] if isinstance(prefixes, dict) else prefixes)}
audit = load("art/texture-audit.json")

STEAM = {"Bronze", "Copper", "Tin", "Iron", "Steel", "Lead", "Zinc", "Brass", "Coal", "Charcoal", "Lignite", "Clay",
         "Stone", "Wood", "Gold", "Silver", "Nickel", "Redstone", "Glass", "Flint", "Obsidian", "Diamond", "Emerald",
         "Lapis", "Saltpeter", "Sulfur", "Salt", "RockSalt", "Gypsum", "Calcite", "Magnetite", "BrownLimonite",
         "YellowLimonite", "BandedIron", "Pyrite", "Cassiterite", "Chalcopyrite", "Malachite", "Tetrahedrite",
         "Sphalerite", "Galena", "Bauxite", "Graphite", "Cobalt", "Netherrack", "Endstone", "Basalt", "Granite",
         "Marble", "Sand", "Brick", "Fireclay", "Firebrick", "Creosote", "Water", "Steam", "Lava", "Glowstone",
         "Blaze", "EnderPearl", "Paper", "Rubber", "Wheat", "Sugar", "Bone", "Meat", "Cocoa", "Apatite"}
if ONLY_STEAM:
    gen = [g for g in gen if g["material"] in STEAM]

A, D = os.path.join(HERE, "assets", NS), os.path.join(HERE, "data", NS)
for sub in (os.path.join(A, "items"), os.path.join(A, "models", "item", "materialicons"),
            os.path.join(A, "textures", "item", "materialicons"), os.path.join(D, "sunrise", "item")):
    shutil.rmtree(sub, ignore_errors=True)
shutil.rmtree(os.path.join(HERE, "data", "c", "tags", "item"), ignore_errors=True)
shutil.rmtree(os.path.join(D, "tags", "item", "meta"), ignore_errors=True)


def wj(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)


def shippable(set_dir, stem):
    """The GT5u icon file for (set, stem) when it exists and the audit lets it ship."""
    rel = "assets/gregtech/textures/items/materialicons/%s/%s.png" % (set_dir, stem)
    ours = os.path.join(HERE, "art", "redrawn", *rel.split("/"))
    if os.path.isfile(ours):  # our own redraw (art/REDRAWN.md) wins over GT5u's file
        return ours, "ship"
    path = os.path.join(ICONS, *set_dir.split("/"), stem + ".png")
    if not os.path.isfile(path):
        return None, "missing"
    st = audit.get(rel, {}).get("status", "ship")
    return (path, "ship") if st == "ship" else (None, st)


placeholders = []  # (wanted set/stem, used, why)
STAND_INS = ("DULL", "METALLIC", "SHINY", "ROUGH", "FINE", "SAND", "POWDER", "GEM_HORIZONTAL", "GEM_VERTICAL", "QUARTZ",
             "DIAMOND", "EMERALD", "RUBY", "LAPIS", "FLINT", "GLASS", "MAGNETIC", "FIERY", "LEAF", "WOOD", "PAPER")
models = {}  # (set_dir, stem) -> model id


def icon_model(set_dir, stem):
    """GT5u's icon lookup (set, then NONE) -> our model id; copies the textures it uses."""
    key = (set_dir, stem)
    if key in models:
        return models[key]
    layers = []
    # GT5u's chain is (set, NONE). Where the audit holds those back, the same icon from another shippable GT5u set
    # stands in (LGPL art of the same shape) until our redraw lands; each such use is listed in PLACEHOLDERS.md.
    why0 = None
    for candidate in (set_dir, "NONE") + STAND_INS:
        base, why = shippable(candidate, stem)
        if base:
            if candidate != set_dir and (candidate != "NONE" or why0 != "missing"):
                placeholders.append(("%s/%s" % (set_dir, stem), "%s/%s" % (candidate, stem), why0))
            over, _ = shippable(candidate, stem + "_OVERLAY")
            layers = [(candidate, stem, base)] + ([(candidate, stem + "_OVERLAY", over)] if over else [])
            break
        if candidate == set_dir or (candidate == "NONE" and why0 == "missing"):
            why0 = why if candidate == set_dir or why != "missing" else why0
    if not layers:
        placeholders.append(("%s/%s" % (set_dir, stem), "none", "no shippable icon in the set or NONE"))
        models[key] = None
        return None
    tex = []
    for cset, cstem, src in layers:
        rel = "materialicons/%s/%s" % ("/".join(snake(p) for p in cset.split("/")), snake(cstem))
        dst = os.path.join(A, "textures", "item", *rel.split("/")) + ".png"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            shutil.copyfile(src, dst)
            meta = src + ".mcmeta"
            if os.path.isfile(meta):
                shutil.copyfile(meta, dst + ".mcmeta")
        tex.append("%s:item/%s" % (NS, rel))
    mid = "item/materialicons/%s/%s" % ("/".join(snake(p) for p in set_dir.split("/")), snake(stem))
    wj(os.path.join(A, "models", *mid.split("/")) + ".json",
       {"parent": "minecraft:item/generated", "textures": {"layer%d" % i: t for i, t in enumerate(tex)}})
    models[key] = ("%s:%s" % (NS, mid), len(tex))
    return models[key]


def tint_of(mat):
    """GT5u draws the base layer in the material's RGBA colour (alpha ignored for items) and the overlay untinted."""
    rgb = int(mat.get("argb", "00ffffff"), 16) & 0xFFFFFF
    v = 0xFF000000 | rgb
    return v - (1 << 32)


lang, tab, tags = {}, [], {}
for g in gen:
    mat, pre = mats[g["material"]], prefixes[g["prefix"]]
    iid = g["item_id"]
    icon = g.get("icon") or {}
    set_dir = icon.get("set_dir") if isinstance(icon, dict) else None
    stem = icon.get("stem") if isinstance(icon, dict) else None
    if not set_dir or not stem:
        m = re.match(r"materialicons/(.+)/([^/]+)$", icon if isinstance(icon, str) else "")
        set_dir, stem = (m.group(1), m.group(2)) if m else (mat.get("icon_set") or "NONE", pre.get("texture_icon") or g["prefix"])
    model = icon_model(set_dir, stem)
    wj(os.path.join(D, "sunrise", "item", iid + ".json"), {"template": "minecraft:paper"})
    if model:
        mid, n = model
        tints = [{"type": "minecraft:constant", "value": tint_of(mat)}] + [{"type": "minecraft:constant", "value": -1}] * (n - 1)
        wj(os.path.join(A, "items", iid + ".json"), {"model": {"type": "minecraft:model", "model": mid, "tints": tints}})
    name = mat.get("default_local_name") or mat["name"]
    lang["item.%s.%s" % (NS, iid)] = "%s%s%s" % (pre.get("material_prefix") or "", name, pre.get("material_suffix") or "")
    tab.append("%s:%s" % (NS, iid))
    tag = g.get("tag")
    if tag:
        tags.setdefault(tag, []).append("%s:%s" % (NS, iid))

# F2: child tags and their parents (GTOreDictUnificator's names as c: / gregtech: tags).
parents = {}
for tag, values in tags.items():
    ns, path = tag.split(":", 1)
    wj(os.path.join(HERE, "data", ns, "tags", "item", *path.split("/")) + ".json", {"values": values})
    parent = tag.rsplit("/", 1)[0]
    parents.setdefault(parent, []).append("#" + tag)
for parent, values in parents.items():
    ns, path = parent.split(":", 1)
    wj(os.path.join(HERE, "data", ns, "tags", "item", *path.split("/")) + ".json", {"replace": False, "values": values})

wj(os.path.join(D, "sunrise", "creative_tab", "materials.json"),
   {"title": "itemGroup.gregtech.materials", "icon": "gregtech:bronze_ingot", "items": tab})
lang["itemGroup.gregtech.materials"] = "GregTech Materials"
lp = os.path.join(A, "lang", "en_us.json")
old = {}
if os.path.isfile(lp):
    with open(lp, encoding="utf-8") as f:
        old = {k: v for k, v in json.load(f).items() if not k.startswith("item.%s." % NS) or k in lang}
old.update(lang)
wj(lp, dict(sorted(old.items())))

with open(os.path.join(HERE, "art", "PLACEHOLDERS.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("# Item icons shown with a fallback until redrawn\n\nWritten by tools/make_gt5u_content.py. `redraw` = the UU-Tex "
            "audit (art/REDRAWN.md) keeps GT5u's file out; `missing` = GT5u has no such file and falls back the same way.\n\n"
            "| Wanted (set/icon) | Shown | Why |\n|---|---|---|\n")
    for w, u, why in sorted(set(placeholders)):
        f.write("| %s | %s | %s |\n" % (w, u, why))
nfiles = sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "assets"))) + sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "data")))
print("%d items, %d icon models, %d tags, %d placeholders, %d content files" % (len(gen), len([m for m in models.values() if m]), len(tags) + len(parents), len(set(placeholders)), nfiles))

# The machine blocks (tools/make_gt5u_machines.py) share assets/gregtech/items and data/gregtech/sunrise/item, which
# this script clears above: write them again so one run leaves the whole mod's content in place.
import subprocess
subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "make_gt5u_machines.py")], check=True, cwd=HERE)
# The clean-room rubber chain and coke (tools/make_cleanroom_content.py) last: it merges into the machines' tab, tags
# and language file.
subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "make_cleanroom_content.py")], check=True, cwd=HERE)
# F8 tools (tools/make_gt5u_tools.py) last of all: its items, recipes, tags, lang and guide pages merge into the rest,
# and it appends its section to art/PLACEHOLDERS.md, which this script rewrote above.
subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "make_gt5u_tools.py")], check=True, cwd=HERE)
# The steam age (tools/make_gt5u_steam.py: boilers, steam machines, hulls, pipes) after everything: it merges into the
# lang, tags, guide index and PLACEHOLDERS.md, and checks the 50,000 file guard.
subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "make_gt5u_steam.py")], check=True, cwd=HERE)
# F7 ores (tools/make_gt5u_ores.py) after the steam age: its blocks, item definitions, loot, tags, lang, guide page and
# src/ores_gen.rs merge into the rest (gen/veins.json comes from tools/extract_gt5u_veins.py); it checks the guard too.
subprocess.run([sys.executable, "-I", os.path.join(HERE, "tools", "make_gt5u_ores.py")], check=True, cwd=HERE)
