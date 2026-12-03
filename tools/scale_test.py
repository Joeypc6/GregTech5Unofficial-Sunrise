"""Scale test for the GT5u port (GTNH-TRACKER 1.1): writes a throwaway native mod with GregTech-sized content.

    python scale_test.py <out folder> <mod id> <factor>

factor 1.0 = 10,000 tinted meta items (400 materials x 25 prefixes) + 2,290 blocks (1,000 ores + 1,290
material blocks), every one with its own 16x16 texture (12,290 textures, as many PNGs as the GT5u jar), 50,000
recipes (20k shaped, 20k shapeless, 5k custom <id>:coke_oven, 5k smelting), c: tags, lang and 4 creative tabs. factor 0 = 1 item (baseline).
Nothing here is GT5u content: names and art are generated.
"""
import json, os, random, struct, sys, zlib, shutil

out, mid, factor = sys.argv[1], sys.argv[2], float(sys.argv[3])
rfactor = float(sys.argv[4]) if len(sys.argv) > 4 else factor
PREFIXES = ["dust", "dustSmall", "dustTiny", "ingot", "nugget", "plate", "plateDouble", "rod", "gear", "gearSmall",
            "bolt", "screw", "ring", "foil", "wireFine", "spring", "rotor", "lens", "gem", "crushed",
            "crushedPurified", "crushedCentrifuged", "dustImpure", "dustPure", "ingotHot"]
STONES = ["stone", "granite", "diorite", "andesite", "netherrack"]
nmat = max(1, int(400 * factor)) if factor > 0 else 0
nore_mat = int(200 * factor)
nblock_mat = int(1290 * factor)
rnd = random.Random(5)


def png(path, w, h, rgb_fn):
    raw = b"".join(b"\x00" + b"".join(bytes(rgb_fn(x, y)) for x in range(w)) for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)


def tex(path, seed, alpha_shape):
    r = random.Random(seed)
    base = [r.randrange(40, 230) for _ in range(3)]
    def px(x, y):
        if alpha_shape and (x < 2 or y < 2 or x > 13 or y > 13) and (x + y + seed) % 3:
            return (0, 0, 0, 0)
        n = r.randrange(-30, 30)
        return tuple(max(0, min(255, c + n)) for c in base) + (255,)
    png(path, 16, 16, px)


def wj(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, separators=(",", ":"))


if os.path.isdir(out):
    for sub in ("assets", "data"):
        shutil.rmtree(os.path.join(out, sub), ignore_errors=True)
A, D = f"{out}/assets/{mid}", f"{out}/data/{mid}"
for d in ("textures/item", "textures/block", "models/item", "models/block", "items", "blockstates", "lang"):
    os.makedirs(f"{A}/{d}", exist_ok=True)
for d in ("sunrise/item", "sunrise/block", "sunrise/creative_tab", "loot_table/blocks", "recipe"):
    os.makedirs(f"{D}/{d}", exist_ok=True)

lang, items, blocks = {}, [], []
mats = [f"m{i:03d}" for i in range(nmat)]
for m in mats:
    tint = rnd.randrange(0x202020, 0xffffff) | 0xff000000
    tint = tint - (1 << 32)  # signed ARGB int
    for p in PREFIXES:
        iid = f"{p.lower()}_{m}"
        items.append(iid)
        wj(f"{D}/sunrise/item/{iid}.json", {"template": "minecraft:paper"})
        wj(f"{A}/models/item/{iid}.json", {"parent": "minecraft:item/generated", "textures": {"layer0": f"{mid}:item/{iid}"}})
        wj(f"{A}/items/{iid}.json", {"model": {"type": "minecraft:model", "model": f"{mid}:item/{iid}",
                                               "tints": [{"type": "minecraft:constant", "value": tint}]}})
        tex(f"{A}/textures/item/{iid}.png", hash(iid) & 0xffff, True)
        lang[f"item.{mid}.{iid}"] = f"{m.upper()} {p}"
if factor == 0:
    items.append("probe")
    wj(f"{D}/sunrise/item/probe.json", {"template": "minecraft:paper"})
    wj(f"{A}/models/item/probe.json", {"parent": "minecraft:item/generated", "textures": {"layer0": f"{mid}:item/probe"}})
    wj(f"{A}/items/probe.json", {"model": {"type": "minecraft:model", "model": f"{mid}:item/probe"}})
    tex(f"{A}/textures/item/probe.png", 1, True)
    lang[f"item.{mid}.probe"] = "Probe"


def add_block(bid, name, template):
    blocks.append(bid)
    wj(f"{D}/sunrise/block/{bid}.json", {"template": template, "properties": {"hardness": 3.0, "explosion_resistance": 3.0, "requires_tool": True}})
    wj(f"{A}/blockstates/{bid}.json", {"variants": {"": {"model": f"{mid}:block/{bid}"}}})
    wj(f"{A}/models/block/{bid}.json", {"parent": "minecraft:block/cube_all", "textures": {"all": f"{mid}:block/{bid}"}})
    wj(f"{A}/items/{bid}.json", {"model": {"type": "minecraft:model", "model": f"{mid}:block/{bid}"}})
    wj(f"{D}/loot_table/blocks/{bid}.json", {"type": "minecraft:block", "pools": [{"rolls": 1, "entries": [{"type": "minecraft:item", "name": f"{mid}:{bid}"}], "condition": {"type": "minecraft:survives_explosion"}}]})
    tex(f"{A}/textures/block/{bid}.png", hash(bid) & 0xffff, False)
    lang[f"block.{mid}.{bid}"] = name


for i in range(nore_mat):
    for s in STONES:
        add_block(f"ore_{s}_o{i:03d}", f"{s} ore O{i:03d}", "minecraft:iron_ore")
for i in range(nblock_mat):
    add_block(f"block_b{i:04d}", f"Block of B{i:04d}", "minecraft:iron_block")

allids = [f"{mid}:{x}" for x in items + blocks]
if factor == 0 and rfactor > 0:
    # Recipes-only repro: the recipes name vanilla items, so the package holds recipes and nothing else.
    allids = ["minecraft:" + x for x in (
        "stone cobblestone dirt oak_log oak_planks stick iron_ingot gold_ingot copper_ingot diamond emerald coal "
        "charcoal redstone lapis_lazuli quartz glass sand gravel clay_ball brick flint string leather paper book "
        "iron_nugget gold_nugget bone bone_meal wheat bread apple sugar egg feather gunpowder slime_ball ender_pearl "
        "blaze_rod blaze_powder glowstone_dust netherrack obsidian iron_block gold_block copper_block coal_block "
        "furnace crafting_table chest hopper piston observer rail torch lantern bucket shears compass clock").split()]
    items = [x for x in items if x != "probe"] if False else items
nrec = int(50000 * rfactor)
for i in range(nrec):
    res = rnd.choice(allids)
    if i < nrec * 0.4:
        keys = {k: rnd.choice(allids) for k in "abc"}
        pat = ["".join(rnd.choice("abc ") for _ in range(3)) for _ in range(3)]
        pat[1] = "a" + pat[1][1:]
        used = set("".join(pat)) - {" "}
        r = {"type": "minecraft:crafting_shaped", "pattern": pat, "key": {k: keys[k] for k in used},
             "result": {"id": res, "count": rnd.randrange(1, 9)}, "category": "misc"}
    elif i < nrec * 0.8:
        r = {"type": "minecraft:crafting_shapeless", "ingredients": [rnd.choice(allids) for _ in range(rnd.randrange(1, 9))],
             "result": {"id": res, "count": rnd.randrange(1, 9)}, "category": "misc"}
    elif i < nrec * 0.9:
        r = {"type": f"{mid}:coke_oven", "ingredient": {"item": rnd.choice(allids), "count": rnd.randrange(1, 4)},
             "result": {"id": res, "count": 1}, "fluid": {"id": "minecraft:water", "amount": rnd.randrange(30, 4500)},
             "duration": rnd.randrange(100, 16200), "eut": 0}
    else:
        r = {"type": "minecraft:smelting", "ingredient": rnd.choice(allids), "result": {"id": res},
             "experience": 0.1, "cookingtime": 200, "category": "misc"}
    wj(f"{D}/recipe/r{i:05d}.json", r)

for m in mats:
    for p in ("ingot", "dust", "plate", "nugget", "gear", "rod"):
        wj(f"{out}/data/c/tags/item/{p}s/{mid}_{m}.json", {"values": [f"{mid}:{p.lower()}_{m}"]})

ids = allids
chunk = max(1, (len(ids) + 3) // 4)
for t in range(4):
    part = ids[t * chunk:(t + 1) * chunk]
    if part:
        wj(f"{D}/sunrise/creative_tab/tab{t}.json", {"title": f"itemGroup.{mid}.tab{t}", "icon": part[0], "items": part})
        lang[f"itemGroup.{mid}.tab{t}"] = f"{mid} {t}"
wj(f"{A}/lang/en_us.json", lang)
print(f"{mid}: {len(items)} items, {len(blocks)} blocks, {len(items) + len(blocks)} textures, {nrec} recipes")
