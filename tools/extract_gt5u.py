#!/usr/bin/env python3
"""Extract GregTech 5 Unofficial material / prefix / generated-item data.

Reads the Java sources in deps/GT5-Unofficial (LGPL-3.0) and writes
gen/materials.json, gen/prefixes.json, gen/generated_items.json and the
numbers used in gen/README.md.  Stdlib only.

    python tools/extract_gt5u.py [--src PATH] [--out PATH]
"""
import argparse
import json
import os
import re
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_SRC = os.path.normpath(os.path.join(
    ROOT, "..", "deps", "GT5-Unofficial", "src", "main", "java", "gregtech"))
M = 3628800

# --------------------------------------------------------------------------
# Java lexing helpers
# --------------------------------------------------------------------------


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def strip_comments(t):
    """Blank out comments (keeping newlines so offsets / line numbers stay)."""
    out = []
    i, n = 0, len(t)
    while i < n:
        c = t[i]
        if c == '"':
            j = i + 1
            while j < n and t[j] != '"':
                j += 2 if t[j] == "\\" else 1
            out.append(t[i:j + 1])
            i = j + 1
        elif c == "'":
            j = i + 1
            while j < n and t[j] != "'":
                j += 2 if t[j] == "\\" else 1
            out.append(t[i:j + 1])
            i = j + 1
        elif t.startswith("//", i):
            j = t.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif t.startswith("/*", i):
            j = t.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in t[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def match_paren(t, i):
    """t[i] == '(' ; return index of the matching ')'."""
    depth = 0
    n = len(t)
    while i < n:
        c = t[i]
        if c == '"':
            i += 1
            while t[i] != '"':
                i += 2 if t[i] == "\\" else 1
        elif c == "'":
            i += 1
            while t[i] != "'":
                i += 2 if t[i] == "\\" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unbalanced paren")


def match_brace(t, i):
    depth = 0
    n = len(t)
    while i < n:
        c = t[i]
        if c == '"':
            i += 1
            while t[i] != '"':
                i += 2 if t[i] == "\\" else 1
        elif c == "'":
            i += 1
            while t[i] != "'":
                i += 2 if t[i] == "\\" else 1
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unbalanced brace")


def split_args(s):
    args, depth, cur, i, n = [], 0, [], 0, len(s)
    while i < n:
        c = s[i]
        if c == '"':
            j = i + 1
            while s[j] != '"':
                j += 2 if s[j] == "\\" else 1
            cur.append(s[i:j + 1])
            i = j + 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    last = "".join(cur).strip()
    if last or args:
        args.append(last)
    return args


def parse_chain(t, i):
    """Parse '.a(..).b(..)...' starting at index i (after the constructor).
    Returns (calls, end_index) where calls = [(name, argstr, offset)]
    and parsing stops at the first ';' (or a non-chain token)."""
    calls = []
    n = len(t)
    while i < n:
        while i < n and t[i].isspace():
            i += 1
        if i >= n or t[i] != ".":
            break
        i += 1
        while t[i].isspace():
            i += 1
        m = re.compile(r"[A-Za-z_]\w*").match(t, i)
        name = m.group(0)
        off = m.start()
        i = m.end()
        while t[i].isspace():
            i += 1
        if t[i] != "(":  # field access, not a call
            break
        j = match_paren(t, i)
        calls.append((name, t[i + 1:j], off))
        i = j + 1
    return calls, i


def lineno(t, off):
    return t.count("\n", 0, off) + 1


def jstr(s):
    """Return python str if s is exactly one Java string literal, else None."""
    s = s.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        body = s[1:-1]
        if '"' not in re.sub(r'\\.', '', body):
            return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", _unesc, body)
    return None


def _unesc(m):
    g = m.group(1)
    if g.startswith("u") and len(g) == 5:
        return chr(int(g[1:], 16))
    return {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}.get(g, g)


INT_RE = re.compile(r"^[0-9a-fA-FxX_+\-*/()\s|<>L]*$")


def jint(expr, consts=None):
    """Evaluate a simple Java integer expression; None if not possible."""
    e = expr.strip()
    if consts:
        for k in sorted(consts, key=len, reverse=True):
            e = re.sub(r"\b%s\b" % re.escape(k), str(consts[k]), e)
    e = re.sub(r"(?<=[0-9a-fA-F])_(?=[0-9a-fA-F])", "", e)
    e = re.sub(r"\b(0[xX][0-9a-fA-F]+|\d+)[lL]\b", r"\1", e)
    e = re.sub(r"\([a-z]+\)\s*", "", e)  # casts (int) (short)
    if not e or not INT_RE.match(e):
        return None
    e = e.replace("/", "//")
    try:
        return int(eval(e, {"__builtins__": {}}, {}))
    except Exception:
        return None


def jfloat(expr):
    e = expr.strip().rstrip("fFdD")
    try:
        return float(e)
    except ValueError:
        return None


def lastname(expr):
    """'Materials.Copper' / '() -> Materials.Copper' / 'SubTag.METAL' -> last id."""
    e = expr.split("->")[-1].strip()
    m = re.search(r"([A-Za-z_]\w*)\s*$", e)
    return m.group(1) if m else e


def amount_str(v):
    f = Fraction(v, M)
    if f == 0:
        return "0"
    if f.denominator == 1:
        return "M" if f.numerator == 1 else "M*%d" % f.numerator
    if f.numerator == 1:
        return "M/%d" % f.denominator
    return "%dM/%d" % (f.numerator, f.denominator)


def snake(s):
    s = re.sub(r"[^0-9A-Za-z]+", "_", s)
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)
    s = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", s)
    return re.sub(r"_+", "_", s).strip("_").lower()


# Sunrise's material forms (sunrise#7131, sunrise-mod-vocab/src/material.rs): GT prefix -> (id pattern, c: parent).
FORMS = {
    "ingot": ("{m}_ingot", "c:ingots"), "nugget": ("{m}_nugget", "c:nuggets"), "dust": ("{m}_dust", "c:dusts"),
    "gem": ("{m}", "c:gems"), "stick": ("{m}_rod", "c:rods"), "rawOre": ("raw_{m}", "c:raw_materials"),
    "ore": ("{m}_ore", "c:ores"), "block": ("{m}_block", "c:storage_blocks"),
}


def form_id_and_tag(prefix, m):
    """The item id and its child convention tag: a Form where Sunrise has one (bronze_ingot, c:ingots/bronze),
    else the same material-first shape with the prefix's own plural tag (bronze_plate, c:plates/bronze)."""
    if prefix in FORMS:
        pat, parent = FORMS[prefix]
        return pat.format(m=m), "%s/%s" % (parent, m)
    # Shapes other mods also tag under c: (plates, gears); every other GT shape is GT's own tag.
    common = {"plate": ("{m}_plate", "c:plates"), "gearGt": ("{m}_gear", "c:gears"),
              "gearGtSmall": ("small_{m}_gear", "gregtech:small_gears")}
    if prefix in common:
        pat, parent = common[prefix]
        return pat.format(m=m), "%s/%s" % (parent, m)
    p = snake(prefix)
    return "%s_%s" % (m, p), "gregtech:%s/%s" % (p, m)


# --------------------------------------------------------------------------
# Small enums: Dyes, IconType, TextureSet
# --------------------------------------------------------------------------


def parse_dyes(src):
    t = strip_comments(read(os.path.join(src, "api/enums/Dyes.java")))
    out = {}
    for m in re.finditer(r"^\s*(dye\w+|_NULL)\(\s*(-?\d+),\s*(0x[0-9a-fA-F]+),\s*\"([^\"]*)\"", t, re.M):
        out[m.group(1)] = {"index": int(m.group(2)), "rgb": "%06x" % int(m.group(3), 16),
                           "name": m.group(4)}
    return out


def parse_icon_types(src):
    t = strip_comments(read(os.path.join(src, "api/enums/MaterialIconRegistry.java")))
    a = t.index("enum IconType")
    a = t.index("{", a)
    b = t.index(";", a)
    body = t[a:b]
    types = []
    for m in re.finditer(r"([A-Z][A-Z0-9_]*)\(\"([^\"]*)\",\s*TextureType\.(\w+)\)", body):
        types.append({"name": m.group(1), "suffix": m.group(2), "texture": m.group(3)})
    return types


def parse_texture_sets(src):
    t = strip_comments(read(os.path.join(src, "api/enums/TextureSet.java")))
    sets = {}
    for m in re.finditer(r"(SET_\w+)\s*=\s*new TextureSet\(\"([^\"]*)\"(?:,\s*(true|false))?\)", t):
        name, setname, custom = m.group(1), m.group(2), m.group(3)
        sets[name] = ("CUSTOM/" + setname) if custom is not None else setname
    return sets


class IconSet:
    """Resolved icon set: a base directory plus per-IconType overrides."""

    def __init__(self, base, expr):
        self.base = base
        self.expr = expr
        self.over = {}  # icon type name -> directory

    def dir_for(self, icon_type):
        return self.over.get(icon_type, self.base)


def resolve_iconset(expr, tsets):
    expr = expr.strip()
    m = re.match(r"TextureSet\.(SET_\w+)", expr)
    if not m or m.group(1) not in tsets:
        return None
    ics = IconSet(tsets[m.group(1)], expr)
    rest = expr[m.end():]
    calls, _ = parse_chain(rest + ";", 0)
    for name, args, _ in calls:
        a = split_args(args)
        if name == "withCustomTextures":
            newname = "CUSTOM/" + jstr(a[0])
            for x in a[1:]:
                ics.over[lastname(x)] = newname
        elif name == "withStoneOreTextures":
            pass  # only changes ORE / ORE_SMALL per stone type, not item icons
    return ics


# --------------------------------------------------------------------------
# Materials
# --------------------------------------------------------------------------

GEN_FLAGS = {
    "addDustItems": "dust", "addMetalItems": "metal", "addGemItems": "gem",
    "addOreItems": "ore", "addCell": "cell", "addPlasma": "plasma",
    "addToolHeadItems": "toolhead", "addGearItems": "gear", "addEmpty": "empty",
    "addFluid": "fluid", "addGas": "gas",
}


def new_material():
    return {
        "java_field": None, "name": None, "default_local_name": None, "java_aliases": [],
        "meta_item_sub_id": None, "icon_set": "NONE", "icon_set_expr": None,
        "argb": "00ffffff", "molten_argb": "00ffffff", "dye": None,
        "element": None, "chemical_formula": None, "chemical_formula_expr": None,
        "formula_needs_localization": False, "unifiable": True,
        "tool": {"durability": 0, "quality": 0, "speed": 1.0}, "mining_level": 0,
        "tool_enchantment": None, "armor_enchantment": None,
        "turbine": None,
        "melting_point": -1, "melting_point_effective": None,
        "blast_furnace_temp": 0, "blast_furnace_required": False,
        "auto_generate_blast_furnace_recipes": True,
        "auto_generate_vacuum_freezer_recipes": True,
        "auto_generate_recycle_recipes": True,
        "density_multiplier": 1, "density_divider": 1, "density": M,
        "ore_multiplier": 1,
        "fuel": {"type": "Diesel", "power": 0},
        "generation_bits": [],
        "electrolyzer_recipe": False, "centrifuge_recipe": False, "can_be_cracked": False,
        "heat_damage": 0.0, "glowing_ore": False, "alias_key": "", "flavor_text": None,
        "sub_tags": [], "sub_tags_effective": [],
        "components": [], "aspects": [], "ore_byproducts": [],
        "smelting_into": None, "macerating_into": None, "arc_smelting_into": None,
        "arc_smelting_into_with_gas": [], "direct_smelting": None,
        "ore_prefix_blacklist": [], "ore_prefix_whitelist": [],
        "processing_material_tier_eu": None, "liquid_temperature": None,
        "gas_temperature": None,
        "other": [],
        "source_line": None,
    }


def apply_builder_call(mat, name, args, line, dyes, tsets, iconsets):
    a = split_args(args) if args.strip() else []
    other = lambda: mat["other"].append("%s(%s)" % (name, " ".join(args.split())))  # noqa: E731
    if name == "setName":
        mat["name"] = jstr(a[0])
    elif name == "setDefaultLocalName":
        s = jstr(a[0])
        mat["default_local_name"] = s if s is not None else a[0]
    elif name == "setElement":
        mat["element"] = lastname(a[0])
    elif name == "setChemicalFormula":
        s = jstr(a[0])
        if s is not None:
            mat["chemical_formula"] = s
            mat["chemical_formula_expr"] = None
        else:
            mat["chemical_formula"] = None
            mat["chemical_formula_expr"] = a[0]
        mat["formula_needs_localization"] = (len(a) > 1 and a[1].strip() == "true")
    elif name == "setFlavorText":
        mat["flavor_text"] = jstr(a[0])
    elif name == "setUnifiable":
        mat["unifiable"] = a[0].strip() == "true"
    elif name == "setIconSet":
        mat["icon_set_expr"] = " ".join(a[0].split())
        ics = resolve_iconset(a[0], tsets)
        if ics:
            mat["icon_set"] = ics.base
            iconsets[mat["java_field"]] = ics
        else:
            other()
    elif name == "setColor":
        mat["dye"] = lastname(a[0])
    elif name == "setARGB":
        v = jint(a[0])
        if v is None:
            other()
        else:
            mat["argb"] = mat["molten_argb"] = "%08x" % (v & 0xFFFFFFFF)
    elif name == "setMoltenARGB":
        v = jint(a[0])
        if v is None:
            other()
        else:
            mat["molten_argb"] = "%08x" % (v & 0xFFFFFFFF)
    elif name == "setTool":
        mat["tool"] = {"durability": jint(a[0]), "quality": jint(a[1]), "speed": jfloat(a[2])}
        mat["mining_level"] = mat["tool"]["quality"]
    elif name == "setMiningLevel":
        mat["tool"]["quality"] = mat["mining_level"] = jint(a[0])
    elif name == "setToolEnchantment":
        mat["tool_enchantment"] = {"enchantment": lastname(a[0]), "level": jint(a[1])}
    elif name == "setArmorEnchantment":
        mat["armor_enchantment"] = {"enchantment": lastname(a[0]), "level": jint(a[1])}
    elif name == "setTurbine":
        mat["turbine"] = {"steam": jfloat(a[0]), "gas": jfloat(a[1]), "plasma": jfloat(a[2])}
    elif name == "setFuel":
        mat["fuel"] = {"type": lastname(a[0]), "power": jint(a[1])}
    elif name in GEN_FLAGS:
        if GEN_FLAGS[name] not in mat["generation_bits"]:
            mat["generation_bits"].append(GEN_FLAGS[name])
    elif name == "addElectrolyzerRecipe":
        mat["electrolyzer_recipe"] = True
    elif name == "addCentrifugeRecipe":
        mat["centrifuge_recipe"] = True
    elif name == "addCrackingRecipes":
        mat["can_be_cracked"] = True
    elif name == "setHeatDamage":
        mat["heat_damage"] = jfloat(a[0])
    elif name == "setMeltingPoint":
        mat["melting_point"] = jint(a[0])
    elif name == "setBlastFurnaceTemp":
        mat["blast_furnace_temp"] = jint(a[0])
    elif name == "setBlastFurnaceRequired":
        mat["blast_furnace_required"] = a[0].strip() == "true"
    elif name == "setAutoGenerateBlastFurnaceRecipes":
        mat["auto_generate_blast_furnace_recipes"] = a[0].strip() == "true"
    elif name == "setAutoGeneratedVacuumFreezerRecipe":
        mat["auto_generate_vacuum_freezer_recipes"] = a[0].strip() == "true"
    elif name == "setAutoGeneratedRecycleRecipes":
        mat["auto_generate_recycle_recipes"] = a[0].strip() == "true"
    elif name == "setDensity":
        mat["density_multiplier"], mat["density_divider"] = jint(a[0]), jint(a[1])
    elif name == "setOreMultiplier":
        mat["ore_multiplier"] = jint(a[0])
    elif name == "addMaterial":
        n = jint(a[1])
        mat["components"].append({"material": lastname(a[0]), "amount": n if n is not None else a[1]})
    elif name == "addAspect":
        mat["aspects"].append({"aspect": lastname(a[0]), "amount": jint(a[1])})
    elif name == "addOreByproduct":
        mat["ore_byproducts"].append(lastname(a[0]))
    elif name == "setSmeltingInto":
        mat["smelting_into"] = lastname(a[0])
    elif name == "setMaceratingInto":
        mat["macerating_into"] = lastname(a[0])
    elif name == "setArcSmeltingInto":
        mat["arc_smelting_into"] = lastname(a[0])
    elif name == "setArcSmeltingIntoWithGas":
        mat["arc_smelting_into_with_gas"].append({"gas": lastname(a[0]), "material": lastname(a[1])})
    elif name == "setDirectSmelting":
        mat["direct_smelting"] = lastname(a[0])
    elif name == "addSubTag":
        mat["sub_tags"].append(lastname(a[0]))
    elif name == "removeOrePrefix":
        mat["ore_prefix_blacklist"].append(lastname(a[0]))
    elif name == "addOrePrefix":
        mat["ore_prefix_whitelist"].append(lastname(a[0]))
    elif name == "hasGlowingOre":
        mat["glowing_ore"] = True
    elif name == "setAliasKey":
        mat["alias_key"] = jstr(a[0])
    # Calls on the finished Materials object (after constructMaterial()):
    elif name == "setProcessingMaterialTierEU":
        mat["processing_material_tier_eu"] = a[0].strip() if jint(a[0]) is None else jint(a[0])
    elif name == "setLiquidTemperature":
        mat["liquid_temperature"] = jint(a[0])
    elif name == "setGasTemperature":
        mat["gas_temperature"] = jint(a[0])
    elif name == "constructMaterial":
        pass
    else:
        other()


def parse_load_order(t):
    """Order in which the loadX() group methods are called from load()."""
    m = re.search(r"public static void load\(\)\s*\{", t)
    b = match_brace(t, m.end() - 1)
    return re.findall(r"\b(load\w+)\(\);", t[m.end():b])


def parse_materials(src, dyes, tsets):
    path = os.path.join(src, "loaders/materials/MaterialsInit.java")
    raw = read(path)
    t = strip_comments(raw)
    # per-material factory methods: private static Materials loadX() { return new MaterialBuilder()...; }
    factories = {}
    for m in re.finditer(r"private static Materials (load\w+)\(\)\s*\{", t):
        b = match_brace(t, m.end() - 1)
        body = t[m.end():b]
        r = body.find("new MaterialBuilder()")
        if r < 0:
            factories[m.group(1)] = None
            continue
        start = m.end() + r + len("new MaterialBuilder()")
        calls, end = parse_chain(t, start)
        factories[m.group(1)] = (calls, lineno(t, m.start()))
    # groups
    order = parse_load_order(t)
    assigns = []  # (java_field, factory, line)
    group_methods = {}
    for m in re.finditer(r"private static void (load\w+)\(\)\s*\{", t):
        b = match_brace(t, m.end() - 1)
        group_methods[m.group(1)] = (m.end(), b)
    post_ops = []
    for g in order:
        s, e = group_methods[g]
        body = t[s:e]
        for am in re.finditer(r"((?:Materials\.\w+\s*=\s*)+)(load\w+)\(\);", body):
            fl = re.findall(r"Materials\.(\w+)", am.group(1))
            assigns.append((fl, am.group(2), lineno(t, s + am.start()), g))
        for pm in re.finditer(r"Materials\.(\w+)\.(remove|add)\(SubTag\.(\w+)\);", body):
            post_ops.append({"material": pm.group(1), "op": pm.group(2), "sub_tag": pm.group(3),
                             "line": lineno(t, s + pm.start())})
    mats = []
    iconsets = {}
    for fields, fac, aline, group in assigns:
        field = fields[0]
        mat = new_material()
        mat["java_field"] = field
        mat["java_aliases"] = fields[1:]
        mat["source_line"] = aline
        mat["load_group"] = group
        calls, mline = factories[fac]
        mat["factory_method"] = fac
        for name, args, off in calls:
            apply_builder_call(mat, name, args, lineno(t, off), dyes, tsets, iconsets)
        mats.append(mat)
    return mats, iconsets, post_ops, len(factories)


def parse_ids(src):
    t = strip_comments(read(os.path.join(src, "api/enums/MaterialsIDMap.java")))
    ids = {}  # id -> field ; later put() replaces earlier
    dups = []
    for m in re.finditer(r"\br\(\s*(\d+),\s*Materials\.(\w+)\)", t):
        i = int(m.group(1))
        if i in ids:
            dups.append((i, ids[i], m.group(2)))
        ids[i] = m.group(2)
    return ids, dups


def finish_materials(mats, ids, dyes, post_ops):
    by_field = {m["java_field"]: m for m in mats}
    alias_of = {a: m["java_field"] for m in mats for a in m["java_aliases"]}
    id_of = {}
    for i, f in ids.items():
        f = alias_of.get(f, f)
        if f in id_of:
            raise SystemExit("material %s has two ids" % f)
        id_of[f] = i
    for m in mats:
        m["meta_item_sub_id"] = id_of.get(m["java_field"], -1)
        d = dyes.get(m["dye"]) if m["dye"] else None
        m["dye_rgb"] = d["rgb"] if d else None
        m["density"] = M * m["density_multiplier"] // m["density_divider"]
    for op in post_ops:
        tgt = by_field[op["material"]]
        if op["op"] == "remove" and op["sub_tag"] in tgt.get("_removed", []):
            pass
        tgt.setdefault("_post", []).append(op)
    # Materials constructor: HAS_COLOR always, SMELTING_TO_FLUID for metal items; then post ops.
    for m in mats:
        tags = list(m["sub_tags"])
        if "HAS_COLOR" not in tags:
            tags.append("HAS_COLOR")
        if "metal" in m["generation_bits"] and "SMELTING_TO_FLUID" not in tags:
            tags.append("SMELTING_TO_FLUID")
        for op in m.pop("_post", []):
            if op["op"] == "remove" and op["sub_tag"] in tags:
                tags.remove(op["sub_tag"])
            elif op["op"] == "add" and op["sub_tag"] not in tags:
                tags.append(op["sub_tag"])
        m["sub_tags_effective"] = tags
    # melting point derivation (Materials constructor, source order)
    for m in mats:
        mp = m["melting_point"]
        n = 0
        tot = 0
        for c in m["components"]:
            amt = c["amount"] if isinstance(c["amount"], int) else 0
            n += amt
            comp = by_field.get(c["material"])
            if comp is not None:
                cm = comp["melting_point_effective"]
                if cm is not None and cm > 0:
                    tot += cm * amt
        if mp is not None and mp < 0 and n > 1:
            mp = tot // n
        m["melting_point_effective"] = mp
    return by_field


# --------------------------------------------------------------------------
# Prefixes
# --------------------------------------------------------------------------

BIT_VALUES = {"DUST": 1, "METAL": 2, "GEM": 4, "ORE": 8, "CELL": 16, "PLASMA": 32,
              "TOOL": 64, "GEAR": 128, "EMPTY": 256}
BIT_NAMES = {1: "dust", 2: "metal", 4: "gem", 8: "ore", 16: "cell", 32: "plasma",
             64: "toolhead", 128: "gear", 256: "empty"}


def parse_prefix_texture_ids(src):
    t = strip_comments(read(os.path.join(src, "api/enums/OrePrefixTextureID.java")))
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"public static final int (\w+)\s*=\s*(\d+);", t)}


def parse_cond(expr):
    """Parse an ICondition expression into a nested structure."""
    e = expr.strip()
    m = re.match(r"new ICondition\.(And|Or|Nor|Not|Nand)<>\(", e)
    if m:
        end = match_paren(e, m.end() - 1)
        return {m.group(1).lower(): [parse_cond(x) for x in split_args(e[m.end():end])]}
    m = re.match(r"SubTag\.(\w+)$", e)
    if m:
        return {"tag": m.group(1)}
    return {"unparsed": " ".join(e.split())}


def cond_str(c):
    if "tag" in c:
        return c["tag"]
    if "unparsed" in c:
        return "<%s>" % c["unparsed"]
    (k, v), = c.items()
    return "%s(%s)" % (k.upper(), ", ".join(cond_str(x) for x in v))


def eval_cond(c, tags, mat):
    if "tag" in c:
        return c["tag"] in tags
    if "unparsed" in c:
        # the only lambda: sheetmetal's `mat.hasMetalItems()`
        if "hasMetalItems" in c["unparsed"]:
            return "metal" in mat["generation_bits"]
        raise ValueError(c)
    (k, v), = c.items()
    rs = [eval_cond(x, tags, mat) for x in v]
    if k == "and":
        return all(rs)
    if k == "or":
        return any(rs)
    if k == "nor":
        return not any(rs)
    if k == "nand":
        return not all(rs)
    if k == "not":
        return not rs[0]
    raise ValueError(k)


def parse_prefixes(src, icon_types):
    path = os.path.join(src, "api/enums/OrePrefixes.java")
    t = strip_comments(read(path))
    tex_ids = parse_prefix_texture_ids(src)
    consts = dict(BIT_VALUES)
    consts.update({"M": M, "ORE_STACK_SIZE": 64, "PLANK_STACK_SIZE": 64,
                   "LOG_STACK_SIZE": 64, "OTHER_STACK_SIZE": 64})
    prefixes = []
    for m in re.finditer(r"public static final OrePrefixes (\w+)\s*=\s*new OrePrefixBuilder\(\"([^\"]*)\"\)", t):
        calls, end = parse_chain(t, m.end())
        p = {"java_field": m.group(1), "name": m.group(2), "default_local_name": "",
             "material_prefix": "", "material_suffix": "", "unifiable": False,
             "material_based": False, "self_referencing": False, "container": False,
             "skip_active_unification": False, "recyclable": False, "enchantable": False,
             "generation_bits_value": 0, "material_amount": -1, "max_stack_size": 64,
             "texture_index": -1, "other": [], "notes": [], "line": lineno(t, m.start())}
        for name, args, off in calls:
            a = split_args(args) if args.strip() else []
            if name == "withDefaultLocalName":
                p["default_local_name"] = jstr(a[0])
            elif name == "withPrefix":
                p["material_prefix"] = jstr(a[0])
            elif name == "withSuffix":
                p["material_suffix"] = jstr(a[0])
            elif name == "unifiable":
                p["unifiable"] = True
            elif name == "materialBased":
                p["material_based"] = True
            elif name == "selfReferencing":
                p["self_referencing"] = True
            elif name == "container":
                p["container"] = True
            elif name == "skipActiveUnification":
                p["skip_active_unification"] = True
            elif name == "recyclable":
                p["recyclable"] = True
            elif name == "enchantable":
                p["enchantable"] = True
            elif name == "materialGenerationBits":
                p["generation_bits_value"] = jint(a[0], consts)
            elif name == "materialAmount":
                p["material_amount"] = jint(a[0], consts)
            elif name == "defaultStackSize":
                p["max_stack_size"] = jint(a[0], consts)
            elif name == "textureIndex":
                mm = re.match(r"OrePrefixTextureID\.(\w+)", a[0].strip())
                p["texture_index"] = tex_ids[mm.group(1)] if mm else jint(a[0])
            elif name == "build":
                pass
            else:
                p["other"].append("%s(%s)" % (name, args))
        v = p["generation_bits_value"]
        p["generation_bits"] = [BIT_NAMES[b] for b in sorted(BIT_NAMES) if v & b]
        ma = p["material_amount"]
        p["material_amount_m"] = amount_str(ma) if ma >= 0 else None
        ti = p["texture_index"]
        if 0 <= ti < len(icon_types):
            p["texture_icon_type"] = icon_types[ti]["name"]
            p["texture_icon"] = icon_types[ti]["suffix"].lstrip("/")
        else:
            p["texture_icon_type"] = None
            p["texture_icon"] = None
        p["condition"] = None
        p["secondary_material"] = None
        p["heat_damage"] = 0.0
        p["ignored_materials"] = []
        p["disabled_materials"] = []
        prefixes.append(p)
    byf = {p["java_field"]: p for p in prefixes}
    # static block annotations
    for m in re.finditer(r"^\s{8}(\w+)\.mCondition\s*=\s*", t, re.M):
        i = m.end()
        j = i
        depth = 0
        while True:
            c = t[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            elif c == ";" and depth == 0:
                break
            j += 1
        pf = byf[m.group(1)]
        pf["condition"] = parse_cond(t[i:j])
        pf["condition_text"] = cond_str(pf["condition"])
        pf["notes"].append("OrePrefixes.java:%d mCondition = %s" % (lineno(t, m.start()), pf["condition_text"]))
    for m in re.finditer(r"^\s{8}(\w+)\.mSecondaryMaterial\s*=\s*new MaterialStack\((.*?)\);", t, re.M | re.S):
        if m.group(1) in byf:
            txt = " ".join(m.group(2).split())
            byf[m.group(1)]["secondary_material"] = txt
            byf[m.group(1)]["notes"].append("OrePrefixes.java:%d secondary material %s" % (lineno(t, m.start()), txt))
    for m in re.finditer(r"^\s{8}(\w+)\.mHeatDamage\s*=\s*([\d.]+)F?;", t, re.M):
        byf[m.group(1)]["heat_damage"] = float(m.group(2))
    for m in re.finditer(r"^\s{8}(\w+)\.ignoreMaterials\((.*?)\);", t, re.M | re.S):
        byf[m.group(1)]["ignored_materials"] = [lastname(x) for x in split_args(m.group(2))]
        byf[m.group(1)]["notes"].append(
            "OrePrefixes.java:%d ignoreMaterials (unification only, no effect on generation)" % lineno(t, m.start()))
    for m in re.finditer(r"^\s{8}(\w+)\.disableComponent\(Materials\.(\w+)\);", t, re.M):
        if m.group(1) in byf:
            byf[m.group(1)]["disabled_materials"].append(m.group(2))
            byf[m.group(1)]["notes"].append("OrePrefixes.java:%d disableComponent(%s)" % (lineno(t, m.start()), m.group(2)))
    # Materials.java: ingotHot disabling
    mt = strip_comments(read(os.path.join(src, "api/enums/Materials.java")))
    for m in re.finditer(r"OrePrefixes\.ingotHot\.disableComponent\(Materials\.(\w+)\);", mt):
        byf["ingotHot"]["disabled_materials"].append(m.group(1))
    byf["ingotHot"]["notes"].append(
        "Materials.java:%d disableUnusedHotIngots(): every material for which ingotHot would generate and "
        "blastFurnaceTemp<1750 && autoGenerateBlastFurnaceRecipes is disabled, plus %d hard-coded materials"
        % (lineno(mt, mt.index("disableUnusedHotIngots() {")),
           len(re.findall(r"OrePrefixes\.ingotHot\.disableComponent", mt))))
    return prefixes, byf


# --------------------------------------------------------------------------
# Generated items
# --------------------------------------------------------------------------


def parse_meta_items(src):
    out = []
    for n in ("01", "02", "03"):
        p = os.path.join(src, "common/items/MetaGeneratedItem%s.java" % n)
        t = strip_comments(read(p))
        m = re.search(r"public MetaGeneratedItem%s\(\)\s*\{\s*super\(" % n, t)
        e = match_paren(t, m.end() - 1)
        args = split_args(t[m.end():e])
        key = jstr(args[0])
        slots = []
        for a in args[1:]:
            a = a.strip()
            slots.append(None if a == "null" else a.split(".")[-1])
        out.append({"key": key, "file": "MetaGeneratedItem%s.java" % n,
                    "line": lineno(t, m.start()), "slots": slots})
    return out


def do_generate_item(pf, mat, whitelist, blacklist, disabled):
    """Faithful port of OrePrefixes.doGenerateItem (OrePrefixes.java:3012)."""
    if mat["java_field"] == "_NULL":
        return False
    if mat["meta_item_sub_id"] == -1:
        return False
    if not mat.get("has_parent_mod", True):
        return False
    bits = set(mat["generation_bits"])
    pb = pf["generation_bits_value"]
    if mat["java_field"] not in whitelist[pf["java_field"]]:
        ok = False
        for bit, name in ((1, "dust"), (2, "metal"), (4, "gem"), (8, "ore"), (16, "cell"),
                          (32, "plasma"), (64, "toolhead"), (128, "gear"), (256, "empty")):
            if (pb & bit) and name in bits:
                ok = True
                break
        if not ok:
            return False
    if mat["java_field"] in blacklist[pf["java_field"]]:
        return False
    if mat["java_field"] in disabled[pf["java_field"]]:
        return False
    cond = pf.get("condition")
    if cond is None:
        return True
    return eval_cond(cond, set(mat["sub_tags_effective"]), mat)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC)
    ap.add_argument("--out", default=os.path.join(ROOT, "gen"))
    args = ap.parse_args()
    src, out = args.src, args.out
    os.makedirs(out, exist_ok=True)

    dyes = parse_dyes(src)
    icon_types = parse_icon_types(src)
    tsets = parse_texture_sets(src)
    mats, iconsets, post_ops, nfactories = parse_materials(src, dyes, tsets)
    ids, id_dups = parse_ids(src)
    by_field = finish_materials(mats, ids, dyes, post_ops)
    prefixes, pbyf = parse_prefixes(src, icon_types)

    # ProcessingModSupport: HSLA has no parent mod (RotaryCraft absent)
    by_field["HSLA"]["has_parent_mod"] = False

    # --- materials.json
    mkeys_hidden = {"has_parent_mod"}
    for m in mats:
        m["has_parent_mod"] = m.get("has_parent_mod", True)
    with open(os.path.join(out, "materials.json"), "w", encoding="utf-8") as f:
        json.dump(mats, f, indent=1, ensure_ascii=False)

    # --- whitelist / blacklist / disabled per prefix (as java field names of materials)
    whitelist = {p["java_field"]: set() for p in prefixes}
    blacklist = {p["java_field"]: set() for p in prefixes}
    disabled = {p["java_field"]: set(p["disabled_materials"]) for p in prefixes}
    for m in mats:
        for pn in m["ore_prefix_whitelist"]:
            whitelist[pn].add(m["java_field"])
        for pn in m["ore_prefix_blacklist"]:
            blacklist[pn].add(m["java_field"])

    def merged_whitelist(merge):
        wl = {k: set(v) for k, v in whitelist.items()}
        if merge:  # OrePrefixes static block, OrePrefixes.java:2661
            wl["dust"] |= wl["dustPure"] | wl["dustImpure"] | wl["dustRefined"]
            wl["dustTiny"] |= wl["dust"]
            wl["dustSmall"] |= wl["dust"]
        return wl

    def compute(merge):
        wl = merged_whitelist(merge)
        dis = {k: set(v) for k, v in disabled.items()}
        # Materials.disableUnusedHotIngots(): ingotHot computed before the hard-coded disables
        hot = pbyf["ingotHot"]
        auto = set()
        for m in mats:
            if (do_generate_item(hot, m, wl, blacklist, {k: set() for k in dis})
                    and m["blast_furnace_temp"] < 1750 and m["auto_generate_blast_furnace_recipes"]):
                auto.add(m["java_field"])
        dis["ingotHot"] |= auto
        return wl, dis, auto

    wl, dis, auto_hot = compute(True)
    wl2, dis2, auto_hot2 = compute(False)

    for p in prefixes:
        p["disabled_materials_hardcoded"] = list(p["disabled_materials"])
    pbyf["ingotHot"]["disabled_materials_auto_count"] = len(auto_hot)

    # --- prefixes.json
    with open(os.path.join(out, "prefixes.json"), "w", encoding="utf-8") as f:
        json.dump(prefixes, f, indent=1, ensure_ascii=False)

    # --- generated items
    metas = parse_meta_items(src)
    alias_of = {a: m["java_field"] for m in mats for a in m["java_aliases"]}
    gen_by_id = {i: by_field[alias_of.get(fld, fld)] for i, fld in ids.items()}
    # sGeneratedMaterials only holds materials with parent mod
    gen_by_id = {i: m for i, m in gen_by_id.items() if m["has_parent_mod"] and 0 <= i < 1000}

    items = []
    counts_prefix = {}
    counts_meta = {}
    icon_pairs = set()
    overlay_pairs = set()
    icon_pairs_per_prefix = {}
    missing_icon_prefixes = set()
    seen_ids = {}
    collisions = []
    for meta_idx, meta in enumerate(metas):
        for slot, pname in enumerate(meta["slots"]):
            if pname is None or pname == "___placeholder___":
                continue
            pf = pbyf[pname]
            for sid in sorted(gen_by_id):
                mat = gen_by_id[sid]
                if not do_generate_item(pf, mat, wl, blacklist, dis):
                    continue
                item_id, tag = form_id_and_tag(pname, snake(mat["name"]))
                it = {"prefix": pname, "material": mat["name"], "item_id": item_id, "tag": tag,
                      "meta_item": meta["key"], "damage": slot * 1000 + sid,
                      "prefix_slot": slot, "material_sub_id": sid}
                ics = iconsets.get(mat["java_field"])
                itype = pf["texture_icon_type"]
                if itype is None:
                    missing_icon_prefixes.add(pname)
                    it["icon"] = None
                else:
                    d = ics.dir_for(itype) if ics else "NONE"
                    it["icon"] = "materialicons/%s/%s" % (d, pf["texture_icon"])
                    icon_pairs.add((d, pf["texture_icon"]))
                    overlay_pairs.add((d, pf["texture_icon"] + "_OVERLAY"))
                    icon_pairs_per_prefix.setdefault(pname, set()).add(d)
                if item_id in seen_ids:
                    collisions.append((item_id, seen_ids[item_id], meta["key"]))
                seen_ids[item_id] = meta["key"]
                items.append(it)
                counts_prefix[pname] = counts_prefix.get(pname, 0) + 1
                counts_meta[meta["key"]] = counts_meta.get(meta["key"], 0) + 1

    # alternative (no static dust merge) count
    alt = 0
    for meta in metas:
        for pname in meta["slots"]:
            if pname is None or pname == "___placeholder___":
                continue
            for sid, mat in gen_by_id.items():
                if do_generate_item(pbyf[pname], mat, wl2, blacklist, dis2):
                    alt += 1

    steam = ["Bronze", "Copper", "Tin", "Iron", "WroughtIron", "Steel", "Lead", "Zinc", "Brass",
             "Coal", "Charcoal", "Lignite", "Clay", "Stone", "Wood", "Gold", "Silver", "Nickel",
             "Redstone", "Glass", "Flint", "Obsidian", "Diamond", "Emerald", "Lapis", "Saltpeter",
             "Sulfur", "Salt", "RockSalt", "Gypsum", "Calcite", "Magnetite", "BrownLimonite",
             "YellowLimonite", "BandedIron", "Pyrite", "Cassiterite", "Chalcopyrite", "Malachite",
             "Tetrahedrite", "Sphalerite", "Galena", "Bauxite", "Coke", "Graphite", "Cobalt",
             "Wood", "Water"]
    per_mat = {}
    for it in items:
        per_mat.setdefault(it["material"], []).append(it["prefix"])
    steam_counts = {}
    for s in dict.fromkeys(steam):
        if s in per_mat:
            steam_counts[s] = len(per_mat[s])
        else:
            steam_counts[s] = ("absent" if s not in {m["name"] for m in mats} else 0)

    gen = {
        "rule": "OrePrefixes.doGenerateItem (OrePrefixes.java:3012) applied to every prefix slot of "
                "MetaGeneratedItem01/02/03 x every material with a MaterialsIDMap id (0..999) and a parent mod",
        "counts": {"total": len(items), "per_meta_item": counts_meta,
                   "per_prefix": counts_prefix,
                   "total_without_static_dust_merge": alt},
        "meta_items": [{"key": m["key"], "file": m["file"], "line": m["line"],
                        "slots": m["slots"]} for m in metas],
        "icons": {"distinct_base_icons": len(icon_pairs), "distinct_overlay_icons": len(overlay_pairs),
                  "prefixes_without_texture_index": sorted(missing_icon_prefixes)},
        "items": items,
    }
    with open(os.path.join(out, "generated_items.json"), "w", encoding="utf-8") as f:
        json.dump(gen, f, indent=1, ensure_ascii=False)

    # stats file for README writing
    stats = {
        "materials": len(mats), "factories": nfactories,
        "with_sub_id": sum(1 for m in mats if m["meta_item_sub_id"] >= 0),
        "id_dups": id_dups, "prefixes": len(prefixes),
        "prefixes_materialbased": sum(1 for p in prefixes if p["material_based"]),
        "total_items": len(items), "per_meta": counts_meta, "per_prefix": counts_prefix,
        "alt_total": alt, "icon_pairs": len(icon_pairs), "overlay_pairs": len(overlay_pairs),
        "icon_pairs_by_set": {}, "collisions": collisions,
        "auto_hot_disabled": len(auto_hot), "steam": steam_counts,
        "other_calls": sum(len(m["other"]) for m in mats),
        "missing_icon_prefixes": sorted(missing_icon_prefixes),
        "distinct_icon_dirs": len({d for d, _ in icon_pairs}),
        "unparsed_arg_materials": [m["name"] for m in mats if m["other"]][:20],
    }
    bydir = {}
    for d, s in icon_pairs:
        bydir.setdefault(d, 0)
        bydir[d] += 1
    stats["icon_pairs_by_set"] = dict(sorted(bydir.items(), key=lambda kv: -kv[1])[:15])
    with open(os.path.join(out, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k not in ("steam", "per_prefix")}, indent=1))
    print(json.dumps(stats["steam"]))


if __name__ == "__main__":
    sys.exit(main())
