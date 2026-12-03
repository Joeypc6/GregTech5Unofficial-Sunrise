"""F8: GT5u's tools (MetaGeneratedTool01, steam age: no electric tools yet) for the GT5u port.

    python -I tools/make_gt5u_tools.py

Run by make_gt5u_content.py after the machines and the clean room (it wipes assets/gregtech/items and
data/gregtech/sunrise/item, so this script runs again after it). Reads gen/materials.json, gen/generated_items.json,
art/texture-audit.json and GT5u's Java source for the element masses (Element.java, for mHandleMaterial).

One item per (tool, primary material): GT5u's one meta item with `GT.ToolStats` NBT becomes `gregtech:<material>_<tool>`,
its stats as data components:
  GT's MaxDamage = 100 * (long)(mDurability * getMaxDurabilityMultiplier()) (GT's own units, 1/100 points, a long:
                     Magmatter's tools hold 16.8 billion) lives in src/tools_gen.rs; the stack's GT damage in our long
                     component `gregtech:tool_damage` (src/tools.rs). Vanilla's max_damage is a fixed bar scale
                     (BAR_SCALE) that src/tools.rs keeps at round(damage / MaxDamage * BAR_SCALE).
  minecraft:tool     rules: below the harvest level (`getBaseQuality() + mToolQuality`) nothing (speed 0, as GT's
                     getDigSpeed answers 0), else `gregtech:mineable/<tool>` (isMinableBlock as tags) at
                     getSpeedMultiplier() * mToolSpeed; default speed 0; no wear per block (the mod applies GT's
                     max(1, hardness * getToolDamagePerBlockBreak()) itself)
  minecraft:weapon   item_damage_per_attack = getToolDamagePerEntityAttack()
  attack damage      getBaseDamage() + mToolQuality (on top of the player's 1)
  enchantments       the material's tool enchantment, filtered by isWeapon / isMiningTool as isItemStackUsable does,
                     plus the tool's own (the butchery knife's looting)
Crafting damage (getContainerItem), the tooltip and the per-block wear are in src/tools.rs, which reads the table this
script writes to src/tools_gen.rs.

Writes:
  data/gregtech/sunrise/item/<id>.json, assets/gregtech/items/<id>.json      the tools
  assets/gregtech/models/item/tools/...                                       one model per (tool, icon sets)
  assets/gregtech/textures/item/{materialicons,iconsets}/...                  GT5u's tool icons the audit ships
  data/gregtech/tags/item/crafting_tool_<x>.json                              GT's ToolDictNames (oredict) as tags
  data/gregtech/tags/block/mineable/<tool>.json                               isMinableBlock as block tags
  data/gregtech/recipe/tools/...                                              the tools' recipes (ProcessingToolHead,
                                                                              ProcessingToolOther, MetaGeneratedTool01)
  data/gregtech/recipe/gt_crafting/...                                        GT5u's hand-tool crafting recipes the steam
                                                                              age needs (plates, rods, bolts, dusts...)
  data/c/tags/item/...                                                        vanilla items GT unifies into its oredict
  data/gregtech/sunrise/creative_tab/tools.json, lang keys, W guide pages, src/tools_gen.rs, art/PLACEHOLDERS.md (appended)
"""
import json, os, re, shutil, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTSRC = os.path.join(os.path.dirname(HERE), "deps", "GT5-Unofficial", "src", "main", "java", "gregtech")
GTRES = os.path.join(os.path.dirname(HERE), "deps", "GT5u-history", "src", "main", "resources", "assets", "gregtech",
                     "textures", "items")
NS = "gregtech"
A, D = os.path.join(HERE, "assets", NS), os.path.join(HERE, "data", NS)
M = 3628800
IV = 8192
# Vanilla max_damage of every tool: only the durability bar's scale (src/tools.rs BAR_SCALE).
BAR_SCALE = 10000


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


def snake(s):
    s = re.sub(r"[^0-9A-Za-z]+", "_", s)
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)
    s = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", s)
    return re.sub(r"_+", "_", s).strip("_").lower()


mats_list = load("gen/materials.json")
mats_list = mats_list["materials"] if isinstance(mats_list, dict) else mats_list
MATS = {}
for m in mats_list:
    MATS.setdefault(m["name"], m)
    MATS.setdefault(m["java_field"], m)
    for a in m.get("java_aliases") or []:
        MATS.setdefault(a, m)
gen = load("gen/generated_items.json")
gen = gen["items"] if isinstance(gen, dict) else gen
audit = load("art/texture-audit.json")
ITEM = {}  # (prefix, material name) -> (item id, tag)
FORM = {}  # prefix -> tag form ("c:ingots")
for g in gen:
    ITEM[(g["prefix"], g["material"])] = ("%s:%s" % (NS, g["item_id"]), g.get("tag"))
    if g.get("tag"):
        FORM.setdefault(g["prefix"], g["tag"].rsplit("/", 1)[0])
ALL_IDS = {g["item_id"] for g in gen}


def sub(m, tag):
    return tag in (m.get("sub_tags_effective") or [])


VOLT = ["ULV", "LV", "MV", "HV", "EV", "IV", "LuV", "ZPM", "UV", "UHV", "UEV", "UIV", "UMV", "UXV", "MAX"]


def tier(m):
    """getProcessingMaterialTierEU(): 0, or TierEU.RECIPE_<tier> = GTValues.VP (V * 15 / 16, V = 8 * 4^tier)."""
    v = m.get("processing_material_tier_eu")
    if isinstance(v, str):
        name = v.split("RECIPE_")[-1]
        return (8 * 4 ** VOLT.index(name)) * 15 // 16 if name in VOLT else 0
    return v or 0


def unif(m):
    # mUnifiable && mMaterialInto == this (no material of the steam age sets mMaterialInto elsewhere).
    return bool(m.get("unifiable", True))


def lname(m):
    return m.get("default_local_name") or m["name"]


# ---- mHandleMaterial (Materials.addToolValues): by getMass(), from Element.java.
ELEM = {}
with open(os.path.join(GTSRC, "api", "enums", "Element.java"), encoding="utf-8") as f:
    for mm in re.finditer(r"^\s+([A-Za-z0-9_]+)\((-?\d+)L?,\s*(-?\d+)L?,\s*(-?\d+)L?,", f.read(), re.M):
        ELEM[mm.group(1)] = int(mm.group(2)) + int(mm.group(3)) + int(mm.group(4))
TC = ELEM["Tc"]
_mass = {}


def mass(m, depth=0):
    """Materials.getMass(): the element's, else the density-weighted mean of the components (Tc's when none)."""
    key = m["name"]
    if key in _mass:
        return _mass[key]
    if m.get("element") and m["element"] in ELEM:
        r = ELEM[m["element"]]
    elif not m.get("components") or depth > 20:
        r = TC
    else:
        ra = ta = 0
        for c in m["components"]:
            cm = MATS.get(c["material"])
            ta += c["amount"]
            ra += c["amount"] * (mass(cm, depth + 1) if cm else TC)
        r = (m.get("density") or M) * ra // (ta * M) if ta else TC
    _mass[key] = r
    return r


def handle_of(m):
    n = m["name"]
    if n == "Desh":
        return m
    if n in ("Diamond", "Thaumium"):
        return MATS["Wood"]
    if sub(m, "BURNING"):
        return MATS["Blaze"]
    # MAGICAL + CRYSTAL -> Thaumium only with Thaumcraft: not in this pack.
    w = mass(m)
    if w > TC * 2:
        return MATS["TungstenSteel"]
    if w > TC:
        return MATS["Steel"]
    return MATS["Wood"]


# ---- Ingredients: GT's oredict names as our tags (and the vanilla items GT unifies into them).
VANILLA = {("ingot", "Iron"): "minecraft:iron_ingot", ("ingot", "Gold"): "minecraft:gold_ingot",
           ("ingot", "Copper"): "minecraft:copper_ingot", ("nugget", "Iron"): "minecraft:iron_nugget",
           ("nugget", "Gold"): "minecraft:gold_nugget", ("nugget", "Copper"): "minecraft:copper_nugget",
           ("gem", "Diamond"): "minecraft:diamond", ("gem", "Emerald"): "minecraft:emerald",
           ("gem", "Lapis"): "minecraft:lapis_lazuli", ("gem", "NetherQuartz"): "minecraft:quartz",
           ("gem", "Coal"): "minecraft:coal", ("gem", "Charcoal"): "minecraft:charcoal",
           ("dust", "Redstone"): "minecraft:redstone", ("dust", "Glowstone"): "minecraft:glowstone_dust",
           ("dust", "Sugar"): "minecraft:sugar", ("dust", "Blaze"): "minecraft:blaze_powder",
           ("ingot", "Brick"): "minecraft:brick", ("ingot", "NetherBrick"): "minecraft:nether_brick"}
STICK_VANILLA = {"Wood": "minecraft:stick", "Blaze": "minecraft:blaze_rod"}
unified_tags = {}  # tag -> vanilla items to add


def ing(prefix, mat):
    """The ingredient for GT's `OrePrefixes.<prefix>.get(material)`, or None when nothing carries that name."""
    n = mat["name"]
    if prefix == "plank" and n == "Wood":
        return "#minecraft:planks"
    if prefix == "stick" and n in STICK_VANILLA:
        it = ITEM.get((prefix, n))
        if it and it[1]:
            unified_tags.setdefault(it[1], set()).add(STICK_VANILLA[n])
            return "#" + it[1]
        return STICK_VANILLA[n]
    it = ITEM.get((prefix, n))
    v = VANILLA.get((prefix, n))
    if it and it[1]:
        if v:
            unified_tags.setdefault(it[1], set()).add(v)
        return "#" + it[1]
    if it:
        return it[0]
    return v


def has(prefix, mat):
    return ing(prefix, mat) is not None


def out(prefix, mat):
    """The result item for `GTOreDictUnificator.get(prefix, material)` (GT unifies to the vanilla item when it has one)."""
    v = VANILLA.get((prefix, mat["name"]))
    if v:
        return v
    if prefix == "stick" and mat["name"] in STICK_VANILLA:
        return STICK_VANILLA[mat["name"]]
    it = ITEM.get((prefix, mat["name"]))
    return it[0] if it else None


# ---- The tools (IDMetaTool01 ids, GTTool defaults: block 100, drop 100, craft 800, attack 200).
# Icons: the (head, handle) passes MetaGeneratedToolRenderer draws, the handle (isToolHead false) first, each as
# (icon type, material role whose icon set holds it, tint role); "iconset:<NAME>" is Textures.ItemIcons.<NAME>.
T = {}


def tool(key, gt_id, name, tip, block=100, craft=800, attack=200, base=0.0, speed=1.0, dur=1.0, weapon=False,
         mining=True, dict_names=(), handle=None, head=None, ench=None):
    T[key] = dict(key=key, gt_id=gt_id, name=name, tip=tip, block=block, craft=craft, attack=attack, base=base,
                  speed=speed, dur=dur, weapon=weapon, mining=mining, dict=list(dict_names), handle=handle, head=head,
                  ench=ench)


tool("saw", 10, "Saw", "Can also harvest ice", block=50, craft=200, base=1.75, dict_names=["saw"],
     handle=("handleSaw", "s", "s"), head=("toolHeadSaw", "p", "p"))
tool("hammer", 12, "Hammer", "Crushes ores instead of harvesting them", block=50, craft=400, base=3.0, speed=0.75,
     weapon=True, dict_names=["hard_hammer"], handle=("stick", "s", "s"), head=("toolHeadHammer", "p", "p"))
tool("soft_mallet", 14, "Soft Mallet", "", block=50, base=3.0, speed=0.1, dur=8.0, weapon=True, mining=False,
     dict_names=["soft_mallet"], handle=("handleMallet", "s", "s"), head=("toolHeadMallet", "p", "p"))
tool("wrench", 16, "Wrench", "Hold left-click to dismantle machines", block=50, base=3.0, dict_names=["wrench"],
     head=("toolWrench", "p", "p"))
# File and screwdriver draw their head in the first pass (getIcon(false)) and the handle over it.
tool("file", 18, "File", "", block=50, craft=400, base=1.5, mining=False, dict_names=["file"],
     handle=("toolHeadFile", "p", "p"), head=("handleFile", "s", "s"))
tool("crowbar", 20, "Crowbar", "Dismounts covers and rotates rails", block=50, craft=100, base=2.0, weapon=True,
     dict_names=["crowbar"], head=("toolCrowbar", "p", "p"))
tool("screwdriver", 22, "Screwdriver", "Adjusts covers and machines", block=200, craft=400, base=1.5, mining=False,
     dict_names=["screwdriver"], handle=("toolHeadScrewdriver", "p", "p"), head=("handleScrewdriver", "s", "s"))
tool("mortar", 24, "Mortar", "", block=50, craft=400, base=2.0, mining=False, dict_names=["mortar"],
     head=("iconset:MORTAR", "p", "p"))
tool("wire_cutter", 26, "Wire Cutter", "", craft=400, base=1.25, dict_names=["wire_cutter"],
     head=("toolWireCutter", "p", "p"))
tool("scoop", 28, "Scoop", "", block=200, craft=200, base=1.0, dict_names=["scoop"], head=("toolScoop", "p", "p"))
tool("branch_cutter", 30, "Branch Cutter", "", base=2.5, speed=0.25, dur=0.25, dict_names=["branch_cutter"],
     head=("toolBranchCutter", "p", "p"))
# The knife tints its head with the secondary material (ToolKnife.getRGBa(true)).
tool("knife", 34, "Knife", "", craft=100, attack=600, base=0.0, speed=0.5, weapon=True, dict_names=["blade", "knife"],
     head=("toolKnife", "p", "s"))
tool("butchery_knife", 36, "Butchery Knife", "Has a slow attack rate", block=200, craft=100, base=3.0, speed=0.1,
     weapon=True, mining=False, dict_names=["blade"], head=("toolKnifeButchery", "p", "p"), ench=("looting", "butchery"))
tool("plunger", 44, "Plunger", "", base=1.25, dur=0.25, dict_names=["plunger"], head=("toolPlunger", "p", "p"))
tool("rolling_pin", 46, "Rolling Pin", "", block=50, craft=100, base=2.0, dict_names=["rolling_pin"],
     head=("iconset:ROLLING_PIN", "p", "p"))
tool("trowel", 194, "Decorator's Trowel", "", base=0.0, handle=("handleTrowel", "s", "s"),
     head=("toolTrowel", "p", "p"))
TOOL_DICT = {"saw": "craftingToolSaw", "hard_hammer": "craftingToolHardHammer", "soft_mallet": "craftingToolSoftMallet",
             "wrench": "craftingToolWrench", "file": "craftingToolFile", "crowbar": "craftingToolCrowbar",
             "screwdriver": "craftingToolScrewdriver", "mortar": "craftingToolMortar",
             "wire_cutter": "craftingToolWireCutter", "scoop": "craftingToolScoop",
             "branch_cutter": "craftingToolBranchCutter", "blade": "craftingToolBlade", "knife": "craftingToolKnife",
             "plunger": "craftingToolPlunger", "rolling_pin": "craftingToolRollingPin"}
# GTModHandler.addCraftingRecipe's tool letters.
LETTER = {"b": "blade", "c": "crowbar", "d": "screwdriver", "f": "file", "h": "hard_hammer", "k": "knife",
          "m": "mortar", "r": "soft_mallet", "s": "saw", "w": "wrench", "x": "wire_cutter"}


def tool_tag(d):
    return "#%s:crafting_tool_%s" % (NS, d)


# ---- isMinableBlock as block tags (vanilla 26.3's tags for 1.7.10's harvest tools and block materials).
ICE = ["minecraft:ice", "minecraft:packed_ice", "minecraft:blue_ice", "minecraft:frosted_ice"]
GLASS = ["#minecraft:impermeable", "minecraft:glass_pane", "#c:glass_panes"]
VINES = ["minecraft:vine", "minecraft:cave_vines", "minecraft:cave_vines_plant", "minecraft:weeping_vines",
         "minecraft:weeping_vines_plant", "minecraft:twisting_vines", "minecraft:twisting_vines_plant"]
CIRCUITS = ["minecraft:redstone_wire", "#minecraft:rails", "minecraft:lever", "#minecraft:buttons", "minecraft:repeater",
            "minecraft:comparator", "minecraft:torch", "minecraft:wall_torch", "minecraft:redstone_torch",
            "minecraft:redstone_wall_torch", "minecraft:soul_torch", "minecraft:soul_wall_torch", "minecraft:tripwire",
            "minecraft:tripwire_hook", "minecraft:ladder", "#minecraft:flower_pots"]
PLANTS = ["#minecraft:flowers", "#minecraft:saplings", "minecraft:short_grass", "minecraft:tall_grass", "minecraft:fern",
          "minecraft:large_fern", "minecraft:dead_bush", "#minecraft:crops", "minecraft:sugar_cane", "minecraft:lily_pad",
          "minecraft:brown_mushroom", "minecraft:red_mushroom", "minecraft:nether_wart"]
MINEABLE = {
    "saw": ["#minecraft:mineable/axe", "#minecraft:leaves", "#minecraft:logs", "#minecraft:planks", "minecraft:cactus",
            "minecraft:ladder"] + VINES + ICE,
    "hammer": ["#minecraft:mineable/pickaxe"] + GLASS + ICE,
    "wrench": ["minecraft:piston", "minecraft:sticky_piston", "minecraft:piston_head", "minecraft:crafting_table",
               "minecraft:bookshelf", "minecraft:dispenser", "minecraft:dropper", "minecraft:hopper",
               "minecraft:observer", "minecraft:furnace", "minecraft:chest", "minecraft:trapped_chest",
               "minecraft:ender_chest", "minecraft:jukebox", "minecraft:note_block", "#gregtech:mineable/wrench_machines"],
    "crowbar": CIRCUITS,
    "screwdriver": CIRCUITS,
    "knife": ["#minecraft:sword_efficient", "minecraft:cobweb", "#minecraft:leaves", "minecraft:pumpkin",
              "minecraft:carved_pumpkin", "minecraft:jack_o_lantern", "minecraft:melon", "#minecraft:wool",
              "#minecraft:wool_carpets", "minecraft:cactus", "minecraft:cake", "minecraft:tnt", "minecraft:sponge",
              "minecraft:wet_sponge"] + VINES + PLANTS,
    "branch_cutter": ["#minecraft:leaves"],
}
# Our own harvest tools ("softmallet", "file", "cutter", "scoop", "plunger"): GT blocks name them; none here yet.
for k in T:
    MINEABLE.setdefault(k, [])

TIER_TAG = {0: "wooden", 1: "stone", 2: "iron", 3: "diamond"}

# ---- Enchantments (isItemStackUsable).
ENCH = {"sharpness": "minecraft:sharpness", "smite": "minecraft:smite", "baneOfArthropods": "minecraft:bane_of_arthropods",
        "knockback": "minecraft:knockback", "fireAspect": "minecraft:fire_aspect", "looting": "minecraft:looting",
        "efficiency": "minecraft:efficiency", "silkTouch": "minecraft:silk_touch", "fortune": "minecraft:fortune",
        "power": "minecraft:power", "punch": "minecraft:punch", "flame": "minecraft:flame", "unbreaking": None}
WEAPON = {"sharpness", "smite", "baneOfArthropods", "knockback", "fireAspect", "looting"}
DIGGER = {"efficiency", "silkTouch", "fortune"}
BOW = {"power", "punch", "flame", "infinity"}
skipped_ench = set()


def enchantments(t, m):
    tmap = {}
    te = m.get("tool_enchantment")
    if te and te.get("enchantment"):
        e, lv = te["enchantment"], int(te.get("level") or 1)
        if e not in ENCH:
            skipped_ench.add(e)
        else:
            tmap[e] = lv
            if e == "fortune":
                tmap["looting"] = lv
            if e == "knockback":
                tmap["power"] = lv
            if e == "fireAspect":
                tmap["flame"] = lv
    if t["ench"]:
        e = t["ench"][0]
        lv = (2 + m["tool"]["quality"]) // 2
        if lv > 0:
            old = tmap.get(e)
            tmap[e] = lv if old is None else (old + 1 if old == lv else max(old, lv))
    res = {}
    for e, lv in tmap.items():
        if e == "silkTouch" or (e == "fireAspect" and lv > 2):
            ok = True
        elif e in WEAPON:
            ok = t["weapon"]
        elif e in DIGGER:
            ok = t["mining"]
        elif e in BOW:
            ok = False  # isRangedWeapon: none of these tools
        else:
            ok = False  # breakable (unbreaking) and the rest are dropped
        if ok and ENCH.get(e):
            res[ENCH[e]] = lv
    return res


# ---- Recipes.
recipes = {}  # path -> recipe json
tools = {}  # id -> (tool key, primary, secondary)
too_big = set()


def make_tool(key, prim, secd):
    if prim is None or secd is None:
        return None
    t = T[key]
    maxd = 100 * int(prim["tool"]["durability"] * t["dur"])
    if maxd <= 0:
        return None
    if maxd > 9223372036854775807:
        # Over GT's own long MaxDamage: no material comes near (Magmatter's saw is 1.7e10).
        too_big.add("%s_%s" % (snake(prim["name"]), key))
        return None
    iid = "%s_%s" % (snake(prim["name"]), key)
    if iid in ALL_IDS:
        raise SystemExit("tool id %s collides with a meta item" % iid)
    old = tools.get(iid)
    if old and old[2]["name"] != secd["name"]:
        raise SystemExit("tool %s made with two handle materials: %s, %s" % (iid, old[2]["name"], secd["name"]))
    tools[iid] = (key, prim, secd)
    return "%s:%s" % (NS, iid)


def resolve(v):
    if isinstance(v, (list, tuple)):
        return list(v)
    return v


def shaped(path, result, count, rows, keys):
    """GTModHandler.addCraftingRecipe: tool letters become the tool tags; a missing ingredient drops the recipe (its
    oredict name would be empty in GT5u too)."""
    if result is None:
        return
    key = {}
    for row in rows:
        for c in row:
            if c == " ":
                continue
            if c in LETTER:
                key[c] = tool_tag(LETTER[c])
            elif c in keys:
                v = keys[c]
                if v is None:
                    return
                key[c] = resolve(v)
            else:
                raise SystemExit("%s: symbol %s has no key" % (path, c))
    width = max(len(r) for r in rows)
    rows = [r.ljust(width) for r in rows]
    recipes[path] = {"type": "minecraft:crafting_shaped", "category": "misc", "key": key, "pattern": rows,
                     "result": dict({"id": result}, **({"count": count} if count != 1 else {}))}


def shapeless(path, result, count, parts):
    if result is None or any(p is None for p in parts):
        return
    recipes[path] = {"type": "minecraft:crafting_shapeless", "category": "misc",
                     "ingredients": [resolve(p) for p in parts],
                     "result": dict({"id": result}, **({"count": count} if count != 1 else {}))}


# The steam age's materials (and the few mortar / rolling pin ones): the guide's tables list these.
STEAM = {"Bronze", "Copper", "Tin", "Iron", "Steel", "Lead", "Zinc", "Brass", "Wood", "Gold", "Silver", "Nickel",
         "Flint", "Stone", "Diamond", "Emerald", "Rubber", "Cobalt", "WroughtIron", "CastIron", "Polyethylene",
         "Aluminium", "StainlessSteel", "Invar", "Electrum", "RoseGold", "SterlingSilver", "BlackBronze",
         "BismuthBronze", "Ruby", "Sapphire", "Obsidian", "Lapis", "RedSteel", "BlueSteel", "BlackSteel",
         "DamascusSteel", "Thaumium", "IronWood"}
HEAD_MATS = sorted({g["material"] for g in gen if g["prefix"] == "toolHeadHammer"})


def m_(n):
    return MATS[n]


# ProcessingToolHead: hammer / soft mallet, file, saw (+ their heads), the other heads' hand recipes.
for prefix in ("toolHeadHammer", "toolHeadFile", "toolHeadSaw", "toolHeadWrench", "toolHeadBuzzSaw",
               "toolHeadChainsaw", "toolHeadDrill"):
    for n in sorted({g["material"] for g in gen if g["prefix"] == prefix}):
        m = m_(n)
        h = handle_of(m)
        req1 = unif(m) and not sub(m, "NO_SMASHING")
        req2 = unif(m) and not sub(m, "NO_WORKING")
        soft = sub(m, "BOUNCY") or sub(m, "WOOD") or sub(m, "SOFT")
        s = snake(n)
        head = ing(prefix, m)
        if prefix == "toolHeadHammer":
            kind = "soft_mallet" if soft else "hammer"
            if n not in ("Stone", "Flint"):
                r = make_tool(kind, m, h)
                shapeless("tools/%s_%s" % (s, kind), r, 1, [head, ing("stick", h)])
                x = ing("plank", m) if n == "Wood" else ing("ingot", m)
                shaped("tools/%s_%s_from_ingots" % (s, kind), r, 1, ["XX ", "XXS", "XX "], {"X": x, "S": ing("stick", h)})
                if n != "Wood":
                    shaped("tools/%s_%s_from_gems" % (s, kind), r, 1, ["XX ", "XXS", "XX "],
                           {"X": ing("gem", m), "S": ing("stick", h)})
            if req1:
                shaped("tools/heads/%s_tool_head_hammer" % s, out(prefix, m), 1, ["II ", "IIh", "II "], {"I": ing("ingot", m)})
        elif prefix == "toolHeadFile":
            if tier(m) < IV:
                r = make_tool("file", m, h)
                shapeless("tools/%s_file" % s, r, 1, [head, ing("stick", h)])
                if not sub(m, "NO_SMASHING") and not sub(m, "BOUNCY"):
                    shaped("tools/%s_file_from_plates" % s, r, 1, ["P", "P", "S"], {"P": ing("plate", m), "S": ing("stick", h)})
        elif prefix == "toolHeadSaw":
            if tier(m) < IV:
                r = make_tool("saw", m, h)
                shapeless("tools/%s_saw" % s, r, 1, [head, ing("stick", h)])
                if req1:
                    shaped("tools/heads/%s_tool_head_saw" % s, out(prefix, m), 1, ["PP ", "fh "], {"P": ing("plate", m)})
                if not sub(m, "NO_WORKING"):
                    shaped("tools/heads/%s_tool_head_saw_from_gems" % s, out(prefix, m), 1, ["GGf"], {"G": ing("gem", m)})
        elif prefix == "toolHeadWrench" and req2:
            shaped("tools/heads/%s_tool_head_wrench" % s, out(prefix, m), 1, ["hXW", "XRX", "WXd"],
                   {"X": ing("plate", m), "R": ing("ring", MATS["Steel"]), "W": ing("screw", MATS["Steel"])})
        elif prefix == "toolHeadBuzzSaw" and req2:
            shaped("tools/heads/%s_tool_head_buzz_saw" % s, out(prefix, m), 1, ["wXh", "X X", "fXx"], {"X": ing("plate", m)})
        elif prefix == "toolHeadChainsaw" and req2:
            shaped("tools/heads/%s_tool_head_chainsaw" % s, out(prefix, m), 1, ["SRS", "XhX", "SRS"],
                   {"X": ing("plate", m), "S": ing("plate", MATS["Steel"]), "R": ing("ring", MATS["Steel"])})
        elif prefix == "toolHeadDrill" and req2:
            shaped("tools/heads/%s_tool_head_drill" % s, out(prefix, m), 1, ["XSX", "XSX", "ShS"],
                   {"X": ing("plate", m), "S": ing("plate", MATS["Steel"])})

# ProcessingToolOther (registered on toolHeadHammer): plunger, wrench, crowbar, screwdriver, wire cutter, scoop, branch
# cutter, knife, butchery knife, trowel. (Soldering irons and the pocket multitool: electric / not ported.)
ANY_RUBBER = [n for n in ("Rubber", "StyreneButadieneRubber", "Silicone") if n in MATS and ITEM.get(("plate", n))]
any_rubber = None
if ANY_RUBBER:
    any_rubber = "#%s:plate_any_rubber" % NS
for n in HEAD_MATS:
    m = m_(n)
    if n in ("Stone", "Flint"):
        continue
    s = snake(n)
    if n != "Rubber":
        shaped("tools/%s_plunger" % s, make_tool("plunger", m, m), 1, ["xRR", " SR", "S f"],
               {"S": ing("stick", m), "R": any_rubber})
    if not sub(m, "WOOD") and not sub(m, "BOUNCY") and not sub(m, "NO_SMASHING"):
        st, pl, sc = ing("stick", m), ing("plate", m), ing("screw", m)
        h = handle_of(m)
        shaped("tools/%s_wrench" % s, make_tool("wrench", m, m), 1, ["IhI", "III", " I "], {"I": ing("ingot", m)})
        shaped("tools/%s_crowbar" % s, make_tool("crowbar", m, m), 1, ["hDS", "DSD", "SDf"],
               {"S": st, "D": ["minecraft:blue_dye", "minecraft:lapis_lazuli"]})
        shaped("tools/%s_screwdriver" % s, make_tool("screwdriver", m, h), 1, [" fS", " Sh", "W  "],
               {"S": st, "W": ing("stick", h)})
        shaped("tools/%s_wire_cutter" % s, make_tool("wire_cutter", m, m), 1, ["PfP", "hPd", "STS"],
               {"S": st, "P": pl, "T": sc})
        shaped("tools/%s_scoop" % s, make_tool("scoop", m, m), 1, ["SWS", "SSS", "xSh"], {"S": st, "W": "#minecraft:wool"})
        shaped("tools/%s_branch_cutter" % s, make_tool("branch_cutter", m, m), 1, ["PfP", "PdP", "STS"],
               {"S": st, "P": pl, "T": sc})
        shaped("tools/%s_knife" % s, make_tool("knife", m, m), 1, ["fPh", " S "], {"S": st, "P": pl})
        shaped("tools/%s_butchery_knife" % s, make_tool("butchery_knife", m, m), 1, ["PPf", "PP ", "Sh "], {"S": st, "P": pl})
        shaped("tools/%s_trowel" % s, make_tool("trowel", m, h), 1, ["  d", "SSC", "fPP"],
               {"S": ing("stick", h), "C": sc, "P": pl})

# MetaGeneratedTool01.initCraftingShapedRecipes / ShapelessRecipes.
for n, x in (("Flint", "minecraft:flint"), ("Bronze", None), ("Iron", None), ("Steel", None), ("CastIron", None),
             ("RedSteel", None), ("BlueSteel", None), ("BlackSteel", None), ("DamascusSteel", None), ("Thaumium", None)):
    if n not in MATS:
        continue
    m = m_(n)
    shaped("tools/%s_mortar" % snake(n), make_tool("mortar", m, MATS["Stone"]), 1, [" I ", "SIS", "SSS"],
           {"I": x or ing("ingot", m), "S": "minecraft:stone"})
for n in ("Wood", "Polyethylene", "Aluminium", "StainlessSteel", "IronWood"):
    if n not in MATS:
        continue
    m = m_(n)
    shaped("tools/%s_rolling_pin" % snake(m["name"]), make_tool("rolling_pin", m, m), 1, ["  S", " I ", "S f"],
           {"I": ing("plank", m) if n == "Wood" else ing("ingot", m), "S": ing("stick", m)})
shaped("tools/flint_knife", make_tool("knife", MATS["Flint"], MATS["Wood"]), 1, ["F", "S"],
       {"F": "minecraft:flint", "S": ing("stick", MATS["Wood"])})
mortar = tool_tag("mortar")
shapeless("gt_crafting/coal_dust_mortar", out("dust", MATS["Coal"]), 1, [mortar, "minecraft:coal"])
shapeless("gt_crafting/clay_dust_mortar", out("dust", MATS["Clay"]), 1, [mortar, "minecraft:clay"])
shapeless("gt_crafting/wheat_dust_mortar", out("dust", MATS["Wheat"]), 1, [mortar, "minecraft:wheat"])
shapeless("gt_crafting/flint_from_gravel_mortar", "minecraft:flint", 1, [mortar, "minecraft:gravel"])
shapeless("gt_crafting/blaze_powder_mortar", "minecraft:blaze_powder", 2, [mortar, "minecraft:blaze_rod"])

# ---- GT5u's hand-tool recipes for the materials (OreProcessing), the steam-age set: plates, foil, rods, long rods,
# bolts, screws, rounds, nuggets, rings, gears, springs, item casings, mortar dusts, multi plates, raw ore crushing.
MAT_NAMES = sorted({g["material"] for g in gen})
for n in MAT_NAMES:
    m = MATS.get(n)
    if m is None or n in ("Calcium", "Magnesia"):
        continue
    s = snake(n)
    low = tier(m) < IV
    u = unif(m)
    nosmash, nowork = sub(m, "NO_SMASHING"), sub(m, "NO_WORKING")
    g = "gt_crafting/%s_" % s
    # ProcessingPlate.registerPlate
    if has("plate", m) and low:
        shaped(g + "foil", out("foil", m), 2, ["hX"], {"X": ing("plate", m)})
    if u and not nosmash and low and out("plate", m):
        shaped(g + "plate", out("plate", m), 1, ["h", "X", "X"], {"X": ing("ingot", m)})
        shaped(g + "plate_from_gem", out("plate", m), 1, ["h", "X"], {"X": ing("gem", m)})
    if u and sub(m, "MORTAR_GRINDABLE") and low and has("plate", m):
        shapeless(g + "dust_from_plate", out("dust", m), 1, [mortar, ing("plate", m)])
    # ProcessingIngot: mortar
    if u and not nowork and not sub(m, "SMELTING_TO_GEM") and sub(m, "MORTAR_GRINDABLE") and has("ingot", m):
        shapeless(g + "dust_from_ingot", out("dust", m), 1, [mortar, ing("ingot", m)])
    # ProcessingPlate: double .. quintuple ("I", "B", "h")
    if not nosmash and low:
        prev = "plate"
        for pre in ("plateDouble", "plateTriple", "plateQuadruple", "plateQuintuple"):
            if has(pre, m) and has(prev, m):
                shaped(g + snake(pre), out(pre, m), 1, ["I", "B", "h"], {"I": ing(prev, m), "B": ing("plate", m)})
            prev = pre
    if u and not nosmash and low and has("plate", m):
        shaped(g + "item_casing", out("itemCasing", m), 1, ["h X"], {"X": ing("plate", m)})
    # ProcessingStick
    if low and has("stick", m):
        shaped(g + "spring_small", out("springSmall", m), 1, [" s ", "fPx"], {"P": ing("stick", m)})
    if not nowork and u and low:
        shaped(g + "rod_from_long_rod", out("stick", m), 2, ["s", "X"], {"X": ing("stickLong", m)})
        shaped(g + "rod", out("stick", m), 1, ["f ", " X"], {"X": ing("ingot", m)})
    # ProcessingStickLong
    if low and has("stickLong", m):
        shaped(g + "spring", out("spring", m), 1, [" s ", "fSx", " S "], {"S": ing("stickLong", m)})
    if not nowork and u and low:
        shaped(g + "long_rod_from_flawless", out("stickLong", m), 1, ["sf", "G "], {"G": ing("gemFlawless", m)})
        shaped(g + "long_rods_from_exquisite", out("stickLong", m), 2, ["sf", "G "], {"G": ing("gemExquisite", m)})
    if not nosmash and u and low:
        shaped(g + "long_rod", out("stickLong", m), 1, ["ShS"], {"S": ing("stick", m)})
    # ProcessingBolt / ProcessingScrew
    if low and u and not nowork and has("bolt", m):
        shaped(g + "bolt", out("bolt", m), 2, ["s ", " X"], {"X": ing("stick", m)})
    if not nowork and has("bolt", m) and u and low:
        shaped(g + "screw", out("screw", m), 1, ["fX", "X "], {"X": ing("bolt", m)})
    # ProcessingRound
    if not nowork and has("nugget", m) and u:
        shaped(g + "round", out("round", m), 1, ["fX", "Xh"], {"X": ing("nugget", m)})
        shaped(g + "rounds_from_ingot", out("round", m), 4, ["fXh"], {"X": ing("ingot", m)})
    # ProcessingNugget
    if not sub(m, "NO_SMELTING") and has("ingot", m) and low and n != "Unstable" and has("nugget", m):
        shaped(g + "nuggets", out("nugget", m), 8, ["sI "], {"I": ing("ingot", m)})
    # ProcessingShaping: ring
    if (has("ingot", m) or n == "Glass") and u and not nosmash and low and has("ring", m):
        shaped(g + "ring", out("ring", m), 1, ["h ", "fX"], {"X": ing("stick", m)})
    # ProcessingGear
    if u and not nowork:
        if n == "Wood":
            shaped(g + "gear", out("gearGt", m), 1, ["SPS", "PsP", "SPS"], {"P": ing("plank", m), "S": ing("stick", m)})
            shaped(g + "small_gear", out("gearGtSmall", m), 1, ["P ", " s"], {"P": ing("plank", m)})
        elif n == "Stone":
            shaped(g + "gear", out("gearGt", m), 1, ["SPS", "PfP", "SPS"],
                   {"P": "minecraft:smooth_stone", "S": "minecraft:stone_button"})
            shaped(g + "small_gear", out("gearGtSmall", m), 1, ["P ", " f"], {"P": "minecraft:smooth_stone"})
        elif low:
            shaped(g + "gear", out("gearGt", m), 1, ["SPS", "PwP", "SPS"], {"P": ing("plate", m), "S": ing("stick", m)})
            shaped(g + "small_gear", out("gearGtSmall", m), 1, [" S ", "hPx", " S "], {"S": ing("stick", m), "P": ing("plate", m)})
    # ProcessingRotor
    if u and not nowork and low and has("plate", m) and has("ring", m):
        shaped(g + "rotor", out("rotor", m), 1, ["PhP", "SRf", "PdP"],
               {"P": ing("plank", m) if n == "Wood" else ing("plate", m), "R": ing("ring", m), "S": ing("screw", m)})
    # ProcessingRawOre: raw ore + hammer -> crushed ore (mOreMultiplier)
    if has("rawOre", m) and not sub(m, "NO_ORE_PROCESSING") and out("crushed", m):
        shapeless(g + "crushed_from_raw_ore", out("crushed", m), max(1, int(m.get("ore_multiplier") or 1)),
                  [ing("rawOre", m), tool_tag("hard_hammer")])

# Drop recipes whose result or an ingredient is missing (already skipped), and those producing nothing new.
# ---- Write.
for sub_dir in (os.path.join(D, "recipe", "tools"), os.path.join(D, "recipe", "gt_crafting"),
                os.path.join(A, "models", "item", "tools"), os.path.join(D, "tags", "block", "mineable")):
    shutil.rmtree(sub_dir, ignore_errors=True)
for p in os.listdir(os.path.join(D, "tags", "item")) if os.path.isdir(os.path.join(D, "tags", "item")) else []:
    if p.startswith("crafting_tool_"):
        os.remove(os.path.join(D, "tags", "item", p))

for path, r in recipes.items():
    wj(os.path.join(D, "recipe", *path.split("/")) + ".json", r)


def merge_tag(ns, kind, path, values):
    p = os.path.join(HERE, "data", ns, "tags", kind, *path.split("/")) + ".json"
    doc = {"values": []}
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    for v in values:
        if v not in doc["values"]:
            doc["values"].append(v)
    wj(p, doc)


for tag, vs in unified_tags.items():
    ns, path = tag.split(":", 1)
    merge_tag(ns, "item", path, sorted(vs))
if ANY_RUBBER:
    wj(os.path.join(D, "tags", "item", "plate_any_rubber.json"), {"values": ["#" + ITEM[("plate", n)][1] for n in ANY_RUBBER]})
for k, vs in MINEABLE.items():
    wj(os.path.join(D, "tags", "block", "mineable", k + ".json"),
       {"values": [v if not v.startswith("#c:") else {"id": v, "required": False} for v in vs]})
wj(os.path.join(D, "tags", "block", "mineable", "wrench_machines.json"), {"values": []})


# ---- Icons and models.
def shippable(set_dir, stem):
    if set_dir.startswith("iconset:"):
        rel = "assets/gregtech/textures/items/iconsets/%s.png" % stem
        path = os.path.join(GTRES, "iconsets", stem + ".png")
    else:
        rel = "assets/gregtech/textures/items/materialicons/%s/%s.png" % (set_dir, stem)
        path = os.path.join(GTRES, "materialicons", *set_dir.split("/"), stem + ".png")
    ours = os.path.join(HERE, "art", "redrawn", *rel.split("/"))
    if os.path.isfile(ours):
        return ours, "ship"
    if not os.path.isfile(path):
        return None, "missing"
    st = audit.get(rel, {}).get("status", "ship")
    return (path, "ship") if st == "ship" else (None, st)


placeholders = []
STAND_INS = ("METALLIC", "DULL", "SHINY", "ROUGH", "DIAMOND", "WOOD", "FLINT", "RUBY", "GEM_HORIZONTAL")
icon_cache = {}


def icon(set_dir, stem):
    """GT5u's lookup (the set, then NONE); where the audit holds a file back, the same icon of another shipping set
    stands in (listed in PLACEHOLDERS.md). -> [texture ids] (base, overlay?) or None."""
    if stem.startswith("iconset:"):
        chain, stem = [("iconset:", stem[8:])], stem[8:]
    else:
        chain = [(c, stem) for c in (set_dir, "NONE") + STAND_INS]
    key = (chain[0][0], stem)
    if key in icon_cache:
        return icon_cache[key]
    found, why0 = None, None
    for i, (cand, st) in enumerate(chain):
        base, why = shippable(cand if not cand.startswith("iconset:") else "iconset:", st)
        if base:
            if i > 1 or (i == 1 and why0 not in (None, "missing")):
                placeholders.append(("%s/%s" % (set_dir, stem), "%s/%s" % (cand, st), why0 or "missing"))
            over, owhy = shippable(cand, st + "_OVERLAY")
            if not over and owhy != "missing":
                placeholders.append(("%s/%s_OVERLAY" % (cand, st), "none (base only)", owhy))
            found = [(cand, st, base)] + ([(cand, st + "_OVERLAY", over)] if over else [])
            break
        if i == 0:
            why0 = why
    if not found:
        placeholders.append(("%s/%s" % (set_dir, stem), "none", why0 or "missing"))
        icon_cache[key] = None
        return None
    tex = []
    for cand, st, src in found:
        if cand.startswith("iconset:"):
            rel = "iconsets/%s" % snake(st)
        else:
            rel = "materialicons/%s/%s" % ("/".join(snake(p) for p in cand.split("/")), snake(st))
        dst = os.path.join(A, "textures", "item", *rel.split("/")) + ".png"
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
        tex.append("%s:item/%s" % (NS, rel))
    icon_cache[key] = tex
    return tex


def tint(m):
    rgb = int(m.get("argb", "00ffffff"), 16) & 0xFFFFFF
    return (0xFF000000 | rgb) - (1 << 32)


models = {}
lang = {"itemGroup.gregtech.tools": "GregTech Tools",
        "gregtech.tool.durability": "Durability: §a%s / %s",
        "gregtech.tool.level": "%s§e lvl %s",
        "gregtech.tool.damage": "Attack Damage: §9%s",
        "gregtech.tool.mine_speed": "Mining Speed: §6%s"}
tab = []
rows = []
kind_index = {k: i for i, k in enumerate(T)}
for iid in sorted(tools, key=lambda i: (list(T).index(tools[i][0]), i)):
    key, prim, secd = tools[iid]
    t = T[key]
    layers, tints, sets = [], [], []
    for part in (t["handle"], t["head"]):
        if not part:
            continue
        stem, role, trole = part
        im = prim if role == "p" else secd
        tm = prim if trole == "p" else secd
        sd = (im.get("icon_set") or "NONE") if not stem.startswith("iconset:") else "iconset"
        tex = icon(sd, stem)
        sets.append(snake(sd) if not stem.startswith("iconset:") else "iconset")
        if not tex:
            continue
        layers.append(tex[0])
        tints.append(tint(tm))
        for o in tex[1:]:
            layers.append(o)
            tints.append(-1)
    if not layers:
        raise SystemExit("no icon for " + iid)
    mkey = (key, tuple(layers))
    if mkey not in models:
        mid = "item/tools/%s/%s" % (key, "_".join(sets) or "none")
        n = 2
        while any(v == mid for v in models.values()):
            mid = "item/tools/%s/%s_%d" % (key, "_".join(sets), n)
            n += 1
        models[mkey] = mid
        wj(os.path.join(A, "models", *mid.split("/")) + ".json",
           {"parent": "minecraft:item/handheld", "textures": {"layer%d" % i: l for i, l in enumerate(layers)}})
    wj(os.path.join(A, "items", iid + ".json"),
       {"model": {"type": "minecraft:model", "model": "%s:%s" % (NS, models[mkey]),
                  "tints": [{"type": "minecraft:constant", "value": v} for v in tints]}})
    q = prim["tool"]["quality"]
    speed = max(1.1754944e-38, t["speed"] * prim["tool"]["speed"])
    combat = t["base"] + q
    maxd = 100 * int(prim["tool"]["durability"] * t["dur"])
    rules = []
    if q < 4:
        rules.append({"blocks": "#minecraft:incorrect_for_%s_tool" % TIER_TAG[max(0, q)], "correct_for_drops": False})
    if MINEABLE[key]:
        rules.append({"blocks": "#%s:mineable/%s" % (NS, key), "correct_for_drops": True, "speed": round(speed, 6)})
    comps = {
        "minecraft:max_damage": BAR_SCALE,
        "minecraft:damage": 0,
        "minecraft:tool": {"rules": rules, "default_mining_speed": 0.0, "damage_per_block": 0},
        "minecraft:weapon": {"item_damage_per_attack": t["attack"]},
        "minecraft:attribute_modifiers": [{"type": "minecraft:attack_damage", "amount": float(combat),
                                           "id": "minecraft:base_attack_damage", "operation": "add_value",
                                           "slot": "mainhand"}],
    }
    en = enchantments(t, prim)
    if en:
        comps["minecraft:enchantments"] = en
    wj(os.path.join(D, "sunrise", "item", iid + ".json"),
       {"template": "minecraft:paper", "max_stack_size": 1, "components": comps})
    lang["item.%s.%s" % (NS, iid)] = t["name"]
    mkey_l = "gregtech.material.%s" % snake(prim["name"])
    lang[mkey_l] = lname(prim)
    tab.append("%s:%s" % (NS, iid))
    rows.append((iid, kind_index[key], mkey_l, q, speed, combat, maxd))
for k, t in T.items():
    if t["tip"]:
        lang["gregtech.tool.%s.tooltip" % k] = t["tip"]

# Tool tags (GT's ToolDictNames).
dict_tags = {}
for iid, (key, _, _) in tools.items():
    for d in T[key]["dict"]:
        dict_tags.setdefault(d, []).append("%s:%s" % (NS, iid))
for d, vs in dict_tags.items():
    wj(os.path.join(D, "tags", "item", "crafting_tool_%s.json" % d), {"values": sorted(vs)})
missing_dict = sorted(set(LETTER.values()) - set(dict_tags))
for d in missing_dict:
    wj(os.path.join(D, "tags", "item", "crafting_tool_%s.json" % d), {"values": []})

wj(os.path.join(D, "sunrise", "creative_tab", "tools.json"),
   {"title": "itemGroup.gregtech.tools", "icon": "gregtech:bronze_hammer", "items": tab})

lp = os.path.join(A, "lang", "en_us.json")
with open(lp, encoding="utf-8") as f:
    old = json.load(f)
old.update(lang)
wj(lp, dict(sorted(old.items())))

# ---- src/tools_gen.rs: the table the code reads (kinds, then items).
with open(os.path.join(HERE, "src", "tools_gen.rs"), "w", encoding="utf-8", newline="\n") as f:
    f.write("// Generated by tools/make_gt5u_tools.py from GT5u's tool classes and gen/materials.json. Do not edit.\n")
    f.write("#![allow(dead_code)]\n\n")
    f.write("use crate::tools::{Kind, Tool};\n\n")
    f.write("pub const KINDS: &[Kind] = &[\n")
    for k, t in T.items():
        f.write("    Kind { id: %s, block: %d, craft: %d, attack: %d, tip: %s },\n" % (
            json.dumps(k), t["block"], t["craft"], t["attack"],
            ("Some(%s)" % json.dumps("gregtech.tool.%s.tooltip" % k)) if t["tip"] else "None"))
    f.write("];\n\n")
    for k in T:
        f.write("pub const %s: u8 = %d;\n" % (k.upper(), kind_index[k]))
    f.write("\npub const TOOLS: &[Tool] = &[\n")
    for iid, kind, mk, q, speed, combat, maxd in rows:
        f.write("    Tool { id: %s, kind: %d, material: %s, level: %d, speed: %r, damage: %r, max: %d },\n" % (
            json.dumps("%s:%s" % (NS, iid)), kind, json.dumps(mk), q, float(speed), float(combat), maxd))
    f.write("];\n")

# ---- W guide: one page per tool kind (front matter lists its items), and the index's item map.
GUIDE = os.path.join(A, "ae2guide")
PAGES = {
    "saw": "Cuts wood and planks, and is the tool for bolts (rod to two bolts), nuggets and the other cut parts in the "
           "crafting grid. Mines what an axe mines, plus leaves, vines, cactus, ladders and ice.",
    "hammer": "The steam age's main tool: two ingots become a plate, a plate becomes double plates, rods become rings and "
              "long rods, and raw ore becomes crushed ore. Mines what a pickaxe mines, plus glass and ice.",
    "soft_mallet": "The rubber or wooden mallet. It switches GregTech machines on and off (machines with that come later). "
                   "It mines nothing but lasts eight times as long as a hammer of the same material.",
    "wrench": "Made from six ingots with a hammer. Turns and dismantles machines (machine wrenching comes with the steam "
              "machines). Mines pistons, crafting tables, bookshelves and similar blocks.",
    "file": "Files an ingot into a rod, bolts into screws, nuggets into rounds. A tool for the grid only: it mines nothing.",
    "crowbar": "Takes covers off machines and turns rails (both come later). Mines rails and redstone parts.",
    "screwdriver": "Adjusts machines: right-click a [Coke Oven Hatch](coke_oven_hatch.md) to cycle its mode. Mines "
                   "redstone parts, rails and torches.",
    "mortar": "Grinds ingots, plates, coal, clay and wheat to dust, gravel to flint, a blaze rod to two blaze powder. "
              "Mines nothing.",
    "wire_cutter": "Cuts wires (cables come later) and is part of the spring and small gear recipes.",
    "scoop": "Catches bees (with a bee mod). Made from rods and wool.",
    "branch_cutter": "Trims leaves for more saplings (the higher the level, the better the chance; drops come later). "
                     "Lasts a quarter as long as other tools.",
    "knife": "A light blade for the grid (cutting food and parts). Mines what a sword mines and soft blocks. The flint "
             "knife is the first one you can make.",
    "butchery_knife": "A slow, heavy blade that brings Looting with it: more drops from animals.",
    "plunger": "Clears fluids and items out of pipes (pipes come later). Made with rubber plates.",
    "rolling_pin": "For dough and food recipes. Wooden, plastic, aluminium, stainless steel or ironwood.",
    "trowel": "The decorator's trowel: places blocks from the hotbar (its behaviour comes later).",
}
nav = []
item_map = {}
for pos, (k, t) in enumerate(T.items()):
    ids = sorted(("%s:%s" % (NS, i)) for i, v in tools.items() if v[0] == k)
    if not ids:
        continue
    icon_id = "%s:bronze_%s" % (NS, k) if "%s:bronze_%s" % (NS, k) in ids else ids[0]
    lines = ["---", "navigation:", "  title: %s" % t["name"], "  parent: tools.md", "  position: %d" % (pos + 1),
             "  icon: %s" % icon_id, "item_ids:"] + ["- %s" % i for i in ids] + ["---", "",
             "# %s" % t["name"], "", PAGES.get(k, ""), "",
             "Crafting with it costs %g durability (the tool stays in the grid and breaks at zero); breaking a "
             "block costs %g per point of hardness (at least 0.01); a hit costs %g." % (
                 t["craft"] / 100.0, t["block"] / 100.0, t["attack"] / 100.0), "",
             "| Material | Durability | Level | Mining speed | Attack damage |", "|---|---|---|---|---|"]
    shown = [i for i in ids if tools[i.split(":", 1)[1]][1]["name"] in STEAM] or ids[:12]
    for i in shown:
        iid = i.split(":", 1)[1]
        _, prim, _ = tools[iid]
        maxd = 100 * int(prim["tool"]["durability"] * t["dur"])
        lines.append("| %s | %s | %d | %g | %g |" % (lname(prim), "{:,}".format(maxd // 100), prim["tool"]["quality"],
                                                     round(t["speed"] * prim["tool"]["speed"], 3),
                                                     t["base"] + prim["tool"]["quality"]))
    if len(ids) > len(shown):
        lines += ["", "Also made from %d more materials (the steam age's are listed); each one's stats are in its "
                  "tooltip." % (len(ids) - len(shown))]
    with open(os.path.join(GUIDE, "tool_%s.md" % k), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    nav.append("- [%s](tool_%s.md)" % (t["name"], k))
    for i in ids:
        item_map[i] = "tool_%s.md" % k
with open(os.path.join(GUIDE, "tools.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(["---", "navigation:", "  title: Tools", "  parent: index.md", "  position: 30",
                       "  icon: gregtech:bronze_hammer", "---", "", "# Tools", "",
                       "GregTech's hand tools: a head of one material on a handle (wood for most metals, steel or "
                       "tungstensteel for heavy ones). They stack to one. Used in a crafting recipe a tool is not used "
                       "up: it stays in the grid with less durability and breaks when none is left. Their durability, "
                       "level and speed come from the head's material; hover over a tool to see them.", ""] + nav) + "\n")
ip = os.path.join(GUIDE, "index.json")
with open(ip, encoding="utf-8") as f:
    index = json.load(f)
index["items"] = {k: v for k, v in index.get("items", {}).items() if not v.startswith("tool_")}
index["items"].update(item_map)
wj(ip, index, pretty=True)

# ---- PLACEHOLDERS.md: append the tools' section (make_gt5u_content.py rewrites the file before this runs).
pp = os.path.join(HERE, "art", "PLACEHOLDERS.md")
with open(pp, encoding="utf-8") as f:
    text = f.read()
text = text.split("\n## Tools (tools/make_gt5u_tools.py)")[0].rstrip("\n") + "\n"
text += ("\n## Tools (tools/make_gt5u_tools.py)\n\nTool icons shown with a stand-in: GT5u's own file is `redraw` in the "
         "audit (UU-Tex) or missing in the set and in NONE.\n\n| Wanted (set/icon) | Shown | Why |\n|---|---|---|\n")
for w, u, why in sorted(set(placeholders)):
    text += "| %s | %s | %s |\n" % (w, u, why)
with open(pp, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)

nfiles = sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "assets"))) + sum(len(fs) for _, _, fs in os.walk(os.path.join(HERE, "data")))
print("%d tools (%s), %d recipes (%d tool, %d tool-use), %d models, %d placeholders, %d content files%s" % (
    len(tools), ", ".join("%s %d" % (k, sum(1 for v in tools.values() if v[0] == k)) for k in T), len(recipes),
    sum(1 for p in recipes if p.startswith("tools/")), sum(1 for p in recipes if p.startswith("gt_crafting/")),
    len(models), len(set(placeholders)), nfiles,
    ("; enchantments not ported: %s" % ", ".join(sorted(skipped_ench))) if skipped_ench else ""))
if too_big:
    print("not made (durability over a long in GT units): %s" % ", ".join(sorted(too_big)))
if nfiles > 65536:
    raise SystemExit("over the 65,536 content files of a package")
