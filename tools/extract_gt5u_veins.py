"""F7 data: GT5u's ore vein table (OreMixes) and small ore table (SmallOres) as data, for worldgen, JEI and the guide.

    python -I tools/extract_gt5u_veins.py [--src <.../java/gregtech>]

Reads `api/enums/OreMixes.java` and `api/enums/SmallOres.java` of `deps/GT5-Unofficial` (LGPL-3.0) and writes
`gen/veins.json`:

  {"source": ..., "dimensions": {...}, "veins": [...], "small_ores": [...]}

Every entry keeps GT5u's enum order (the order `WorldgenGTOreLayer.sList` / `GregTechAPI.sWorldgenList` hold them,
which the weighted pick walks), its name, the height range (`validateHeights`: max raised to min + 9 for veins; small
ores: max at least min + 1, amount at least 1), weight, density, size (at least 1), the four materials (GT `Materials`
field names; GT++ / BartWorks materials keep their Java expression and `"gt": false`), the dimensions it is enabled in
(GalacticGreg names: "Overworld", "Nether", "The End", "Twilight Forest", or a `DimensionDef` constant name), the
per-dimension height overrides, the stone categories (default `Stone`), and `enabled` (disabledByDefault).
`dimensions` lists the three steam-age dimensions with the GT5u settings the generator uses (galacticgreg's
ModDimensionDef defaults: ore vein chance = `oreveinPercentage` 100, `respectsOreVeinHeights`, TheEnd's
`disableOreVeinHeightChecks()`, and the End's main-island rule of `DimensionDef.getEffectiveDefForChunk`).
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
SRC = os.path.join(os.path.dirname(HERE), "deps", "GT5-Unofficial", "src", "main", "java", "gregtech")
if "--src" in args:
    SRC = args[args.index("--src") + 1]

DIM_NAMES = {"OW": "Overworld", "NETHER": "Nether", "THE_END": "The End", "TWILIGHT_FOREST": "Twilight Forest",
             "EVERGLADES": "Everglades", "ROSS128B": "Ross128b", "ROSS128BA": "Ross128ba", "ASTEROIDS": "Asteroids",
             "KUIPERBELT": "Kuiper Belt"}


def read(rel):
    with open(os.path.join(SRC, *rel.split("/")), encoding="utf-8") as f:
        return f.read()


def strip_comments(s):
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"//[^\n]*", "", s)


def entries(src, builder):
    """(enum constant, builder chain text) in source order."""
    body = strip_comments(src)
    out = []
    for m in re.finditer(r"\n\s*(\w+)\(new %s\(\)" % builder, body):
        start = m.end()
        depth, i = 1, start
        while depth:
            c = body[i]
            depth += c == "("
            depth -= c == ")"
            i += 1
        out.append((m.group(1), body[start:i - 1]))
    return out


def calls(chain):
    """[(method, [args...])] of a builder chain, args split at top-level commas."""
    res = []
    for m in re.finditer(r"\.(\w+)\(", chain):
        i, depth = m.end(), 1
        while depth:
            depth += chain[i] == "("
            depth -= chain[i] == ")"
            i += 1
        inner = chain[m.end():i - 1]
        parts, d, cur = [], 0, ""
        for ch in inner:
            if ch == "," and d == 0:
                parts.append(cur.strip())
                cur = ""
                continue
            d += ch == "("
            d -= ch == ")"
            cur += ch
        if cur.strip():
            parts.append(cur.strip())
        res.append((m.group(1), parts))
    return res


def material(expr):
    m = re.fullmatch(r"Materials\.(\w+)", expr)
    return {"material": m.group(1), "gt": True} if m else {"material": expr, "gt": False}


def dim(expr):
    if expr in DIM_NAMES:
        return DIM_NAMES[expr]
    m = re.fullmatch(r"DimNames\.(\w+)", expr)
    if m and m.group(1) in DIM_NAMES:
        return DIM_NAMES[m.group(1)]
    if expr == "TwilightForest":  # a DimensionDef whose dimension name is the Twilight Forest
        return "Twilight Forest"
    return expr


def parse_vein(name, chain):
    v = {"id": name, "enabled": True, "dims": [], "height_overrides": {}, "stone_categories": ["Stone"]}
    stone_default = True
    for meth, a in calls(chain):
        if meth == "name":
            v["name"] = a[0].strip('"')
        elif meth == "disabledByDefault":
            v["enabled"] = False
        elif meth == "heightRange":
            v["min_y"], v["max_y"] = int(a[0]), int(a[1])
        elif meth == "heightRangeOverride":
            v["height_overrides"][dim(a[0])] = [int(a[1]), max(int(a[2]), int(a[1]) + 9)]
        elif meth in ("weight", "density", "size", "amount"):
            v[meth] = int(a[0])
        elif meth in ("primary", "secondary", "inBetween", "sporadic", "ore"):
            v[{"inBetween": "between"}.get(meth, meth)] = material(a[0])
        elif meth == "enableInDim":
            v["dims"] += [dim(x) for x in a]
        elif meth in ("stoneCategory", "stoneType"):
            if stone_default:
                v["stone_categories"], stone_default = [], False
            v["stone_categories"] += [x.split(".")[-1] for x in a]
        elif meth == "setLocalizedName":
            v["localized_name"] = [x.split(".")[-1] for x in a]
    return v


veins = []
for name, chain in entries(read("api/enums/OreMixes.java"), "OreMixBuilder"):
    v = parse_vein(name, chain)
    v["max_y"] = max(v["max_y"], v["min_y"] + 9)  # WorldgenGTOreLayer.validateHeights
    v["size"] = max(1, v["size"])
    veins.append(v)

small = []
for name, chain in entries(read("api/enums/SmallOres.java"), "SmallOreBuilder"):
    s = parse_vein(name, chain)
    s["max_y"] = max(s["min_y"] + 1, s["max_y"])  # WorldgenGTOreSmallPieces constructor
    s["amount"] = max(1, s["amount"])
    # SmallOreBuilder's stone categories stay null unless set: such a small ore is not stone specific.
    if "Stone" in s["stone_categories"] and not re.search(r"\.stone(Type|Category)\(", chain):
        s["stone_categories"] = None
    small.append(s)

out = {
    "source": "GTNewHorizons/GT5-Unofficial @ b1aee6fa1a, api/enums/OreMixes.java + SmallOres.java (LGPL-3.0)",
    "dimensions": {
        "Overworld": {"id": 0, "ore_vein_chance": 100, "respects_vein_heights": True, "actual_height": 256},
        "Nether": {"id": -1, "ore_vein_chance": 100, "respects_vein_heights": True, "actual_height": 128},
        "The End": {"id": 1, "ore_vein_chance": 100, "respects_vein_heights": False, "actual_height": 256,
                    "main_island_chunk_radius_sq": 256},
    },
    "settings": {"oreveinAttempts": 64, "oreveinMaxPlacementAttempts": 8, "oreveinPlacerOres": True,
                 "oreveinPlacerOresMultiplier": 2, "max_vein_size_chunks": 2},
    "veins": veins,
    "small_ores": small,
}
p = os.path.join(HERE, "gen", "veins.json")
with open(p, "w", encoding="utf-8", newline="\n") as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
steam = {"Overworld", "Nether", "The End"}
nv = {d: sum(1 for v in veins if v["enabled"] and d in v["dims"]) for d in steam}
ns = {d: sum(1 for s in small if s["enabled"] and d in s["dims"]) for d in steam}
print("%d veins, %d small ores; per dimension veins %s, small ores %s" % (len(veins), len(small), nv, ns))
