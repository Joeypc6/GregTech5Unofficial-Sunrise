"""Clean-room art for the GT5u port: the rubber chain and coal coke (16x16, Minecraft style).

Drawn from the words of `gt5u-cleanroom/SPEC-ic2-rubber.md` and `SPEC-railcraft-coke.md` alone ("a pale grey-brown
rubber log with an orange resin spot on one side", "a wooden spout", "a sticky amber blob", "coal coke is a grey,
porous lump, lighter than coal", "creosote is a dark brown oil"...). No IndustrialCraft 2, Railcraft or Mojang image
was opened or sampled: every pixel comes from the shapes, palettes and seeded noise below. Deterministic.

Run:  python -I art/tools/draw_cleanroom.py     (writes assets/gregtech/textures/{block,item}/...)
Preview sheet: art/redrawn/contact-cleanroom.png (8x scale).
"""
import os
import random

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
MOD = os.path.dirname(ART)
TEX = os.path.join(MOD, "assets", "gregtech", "textures")
N = 16
CLEAR = (0, 0, 0, 0)


def canvas(fill=CLEAR):
    return [[fill for _ in range(N)] for _ in range(N)]


def rgb(c, a=255):
    return (c[0], c[1], c[2], a)


def put(img, x, y, c):
    if 0 <= x < N and 0 <= y < N:
        img[y][x] = rgb(c) if len(c) == 3 else c


def ellipse(img, cx, cy, rx, ry, c):
    for y in range(N):
        for x in range(N):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0:
                put(img, x, y, c)


def inside_poly(pts, px, py):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def poly(img, pts, c):
    for y in range(N):
        for x in range(N):
            if inside_poly(pts, x + 0.5, y + 0.5):
                put(img, x, y, c)


def outline(img, c):
    """A 1 px outline on the shape's own edge pixels (item style)."""
    edge = []
    for y in range(N):
        for x in range(N):
            if img[y][x][3] == 0:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < N and 0 <= ny < N) or img[ny][nx][3] == 0:
                    edge.append((x, y))
                    break
    for x, y in edge:
        put(img, x, y, c)


def shade(img, light, dark, cx, cy):
    """Light from the top-left: pixels up-left of (cx, cy) take `light`, down-right `dark`, on opaque pixels of
    the base colour only (applied before details)."""
    for y in range(N):
        for x in range(N):
            if img[y][x][3] == 0:
                continue
            d = (x - cx) + (y - cy)
            if d <= -5:
                put(img, x, y, light)
            elif d >= 5:
                put(img, x, y, dark)


def save(img, rel):
    out = Image.new("RGBA", (N, N))
    out.putdata([p for row in img for p in row])
    path = os.path.join(TEX, *rel.split("/")) + ".png"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out.save(path)
    return rel, out


# ---------------------------------------------------------------- rubber wood (pale grey-brown bark)
BARK = [(86, 78, 66), (112, 102, 86), (138, 128, 110), (160, 150, 130), (182, 172, 152)]


def bark(seed):
    """Vertical bark: columns of light and dark streaks, seamless top to bottom (tiles in a column)."""
    rnd = random.Random(seed)
    img = canvas()
    col = [rnd.choice((1, 2, 2, 3, 3, 3)) for _ in range(N)]
    for x in range(N):
        base = col[x]
        for y in range(N):
            put(img, x, y, BARK[base])
        # furrows: short darker vertical runs
        for _ in range(2):
            y0 = rnd.randrange(N)
            for k in range(rnd.randint(2, 5)):
                put(img, x, (y0 + k) % N, BARK[max(0, base - 1)])
        # pale flecks (the rubber tree's smooth, pale bark)
        if rnd.random() < 0.5:
            y0 = rnd.randrange(N)
            for k in range(rnd.randint(1, 3)):
                put(img, x, (y0 + k) % N, BARK[min(4, base + 1)])
    # a few horizontal lenticels, the light grey dashes of smooth-barked trees
    for _ in range(5):
        x0, y0 = rnd.randrange(N - 2), rnd.randrange(N)
        for k in range(rnd.randint(2, 3)):
            put(img, x0 + k, y0, BARK[4])
    return img


WOOD = [(120, 96, 62), (168, 142, 100), (196, 172, 128), (214, 194, 150)]


def log_top():
    img = canvas()
    for y in range(N):
        for x in range(N):
            # rings around the middle, square-ish as Minecraft log ends are
            r = max(abs(x - 7.5), abs(y - 7.5)) * 0.75 + ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5 * 0.25
            ring = int(r)
            c = WOOD[2] if ring % 2 == 0 else WOOD[1]
            if ring <= 0:
                c = WOOD[0]
            put(img, x, y, c)
    # bark rim
    rnd = random.Random(7)
    for i in range(N):
        for (x, y) in ((i, 0), (i, N - 1), (0, i), (N - 1, i)):
            put(img, x, y, BARK[rnd.choice((1, 2, 2))])
    for i in range(1, N - 1):
        for (x, y) in ((i, 1), (i, N - 2), (1, i), (N - 2, i)):
            if rnd.random() < 0.35:
                put(img, x, y, BARK[3])
    # a dark tap scar of sap in the heartwood
    put(img, 7, 7, (150, 96, 40))
    put(img, 8, 8, (150, 96, 40))
    return img


RESIN_RIM = (64, 44, 26)
RESIN = [(150, 74, 14), (214, 120, 26), (240, 152, 44), (255, 196, 96)]


def spot(wet):
    img = bark(11)
    # the hole: an upright oval, slightly left of the middle
    ellipse(img, 7.5, 8.0, 3.2, 3.8, RESIN_RIM)
    if wet:
        ellipse(img, 7.5, 8.2, 2.3, 2.9, RESIN[1])
        ellipse(img, 7.0, 7.6, 1.4, 1.8, RESIN[2])
        put(img, 6, 6, RESIN[3])
        put(img, 7, 6, RESIN[3])
        put(img, 6, 7, RESIN[3])
        # a drip running down the bark below the spot
        for y, c in ((12, RESIN[1]), (13, RESIN[1]), (14, RESIN[0])):
            put(img, 8, y, c)
        put(img, 9, 12, RESIN[0])
    else:
        ellipse(img, 7.5, 8.2, 2.3, 2.9, (44, 32, 22))
        # dried crust round the inside edge
        for x, y in ((6, 6), (8, 6), (5, 8), (9, 10), (7, 11), (6, 10)):
            put(img, x, y, (132, 86, 40))
        put(img, 7, 7, (30, 22, 16))
        put(img, 8, 9, (30, 22, 16))
    return img


# ---------------------------------------------------------------- leaves and sapling
LEAF = [(36, 74, 26), (52, 98, 36), (70, 124, 46), (92, 148, 60), (120, 170, 78)]


def leaves():
    rnd = random.Random(23)
    img = canvas()
    for y in range(N):
        for x in range(N):
            r = rnd.random()
            if r < 0.13:
                continue  # gaps, as leaves have
            put(img, x, y, LEAF[1 + int(rnd.random() * 3)])
    # leaf clumps: brighter tops, darker undersides
    for _ in range(14):
        x, y = rnd.randrange(N), rnd.randrange(N)
        if img[y][x][3]:
            put(img, x, y, LEAF[4])
            if y + 1 < N and img[y + 1][x][3]:
                put(img, x, y + 1, LEAF[0])
    return img


def sapling():
    img = canvas()
    stem = (150, 138, 116)
    stem_d = (104, 94, 78)
    for y in range(7, 16):
        put(img, 7, y, stem)
        put(img, 8, y, stem_d)
    # a few long, pointed leaves (rubber trees have elongated leaves), on a short stalk crown
    leaves_pts = [
        [(7.5, 7.5), (3.0, 3.0), (2.0, 5.5)],
        [(8.0, 7.0), (13.5, 2.5), (14.0, 5.5)],
        [(7.5, 6.5), (6.0, 0.5), (9.5, 1.0)],
        [(7.8, 8.5), (12.5, 9.5), (13.5, 7.0)],
        [(7.2, 9.0), (2.5, 10.0), (2.0, 7.5)],
    ]
    for i, pts in enumerate(leaves_pts):
        poly(img, pts, LEAF[2 + (i % 2)])
    # midribs
    for (x, y) in ((4, 4), (5, 5), (6, 6), (12, 4), (11, 5), (10, 6), (8, 2), (8, 3), (8, 4), (11, 8), (4, 9), (5, 9)):
        put(img, x, y, LEAF[1])
    for (x, y) in ((3, 4), (13, 3), (7, 1), (13, 8), (3, 8)):
        put(img, x, y, LEAF[4])
    return img


# ---------------------------------------------------------------- coke
COKE = [(44, 44, 48), (70, 70, 74), (104, 104, 108), (132, 132, 136), (160, 160, 164)]


def coke_block():
    rnd = random.Random(31)
    img = canvas()
    for y in range(N):
        for x in range(N):
            put(img, x, y, COKE[2 + (1 if rnd.random() < 0.4 else 0)])
    # pores: dark pits with a pale lip above (porous fused coal)
    for _ in range(20):
        x, y = rnd.randrange(N), rnd.randrange(N)
        put(img, x, y, COKE[0])
        if rnd.random() < 0.6:
            put(img, (x + 1) % N, y, COKE[1])
        put(img, x, (y - 1) % N, COKE[4])
    # faint seams of the pressed block
    for i in range(N):
        if rnd.random() < 0.5:
            put(img, i, 0, COKE[1])
            put(img, 0, i, COKE[1])
    return img


def coal_coke():
    rnd = random.Random(37)
    img = canvas()
    lump = [(2, 7), (4, 4), (6, 4), (8, 2), (11, 3), (13, 6), (14, 9), (12, 11), (13, 13), (9, 14), (6, 13), (3, 12),
            (2, 10)]
    poly(img, lump, COKE[3])
    shade(img, COKE[4], COKE[2], 8, 8)
    for _ in range(16):
        x, y = rnd.randrange(3, 13), rnd.randrange(3, 13)
        if img[y][x][3]:
            put(img, x, y, COKE[0])
            if img[y - 1][x][3]:
                put(img, x, y - 1, COKE[4])
    outline(img, (34, 34, 38))
    return img


# ---------------------------------------------------------------- treetap, resin, plantball, creosote bucket
OAK = [(70, 48, 26), (112, 80, 44), (150, 112, 64), (184, 146, 92), (210, 176, 120)]


def treetap():
    img = canvas()
    # the spout: a thick wooden tube from the upper right (the end that goes into the tree) down to the lower left,
    # its mouth turned down to drip into a bucket
    poly(img, [(11.0, 1.0), (15.0, 5.0), (6.0, 13.5), (2.5, 10.0)], OAK[2])
    poly(img, [(2.5, 10.0), (6.0, 13.5), (4.5, 15.0), (1.0, 15.0), (1.0, 11.5)], OAK[2])
    shade(img, OAK[3], OAK[1], 8, 8)
    outline(img, OAK[0])
    # the bore along the spout and its open mouth at the bottom
    for i in range(5, 11):
        put(img, 15 - i, i, OAK[1])
    for (x, y) in ((2, 14), (3, 14), (2, 13)):
        put(img, x, y, (40, 26, 12))
    # the tapered end that goes into the bark: a darker collar ring, then the tip
    for (x, y) in ((10, 3), (11, 4), (12, 5), (13, 6)):
        put(img, x, y, OAK[0])
    for (x, y) in ((12, 2), (13, 3), (11, 2)):
        put(img, x, y, OAK[4])
    for (x, y) in ((7, 6), (6, 7), (8, 5)):
        put(img, x, y, OAK[4])
    return img


def sticky_resin():
    img = canvas()
    # a blob with a droplet tail on top: sticky amber
    ellipse(img, 8.0, 9.5, 5.2, 4.6, RESIN[1])
    poly(img, [(6.0, 6.0), (8.5, 2.0), (10.5, 6.0)], RESIN[1])
    shade(img, RESIN[2], RESIN[0], 8, 9)
    for (x, y) in ((5, 8), (6, 7), (5, 9), (8, 4)):
        put(img, x, y, RESIN[3])
    put(img, 6, 8, (255, 232, 170))
    outline(img, (104, 52, 10))
    return img


def plantball():
    rnd = random.Random(41)
    img = canvas()
    ellipse(img, 8.0, 8.0, 5.6, 5.6, LEAF[2])
    shade(img, LEAF[3], LEAF[1], 8, 8)
    for _ in range(14):
        x, y = rnd.randrange(3, 13), rnd.randrange(3, 13)
        if img[y][x][3]:
            put(img, x, y, rnd.choice((LEAF[0], LEAF[4], (98, 120, 48))))
    outline(img, (26, 54, 18))
    return img


IRON = [(58, 58, 62), (98, 98, 104), (140, 140, 146), (184, 184, 190), (220, 220, 226)]
CREOSOTE = [(48, 24, 2), (82, 42, 4), (128, 64, 0), (156, 90, 26)]


def creosote_bucket():
    img = canvas()
    # handle: a thin arc above the pail
    for (x, y) in ((3, 4), (3, 3), (4, 2), (5, 1), (6, 1), (7, 1), (8, 1), (9, 1), (10, 1), (11, 2), (12, 3), (12, 4)):
        put(img, x, y, IRON[1])
    # pail: wider at the top
    poly(img, [(1.5, 5.0), (14.5, 5.0), (12.5, 15.0), (3.5, 15.0)], IRON[2])
    shade(img, IRON[3], IRON[1], 8, 10)
    outline(img, IRON[0])
    # rim band and the brown oil filling the mouth
    for x in range(2, 14):
        put(img, x, 6, IRON[4] if x < 8 else IRON[3])
    for x in range(3, 13):
        put(img, x, 5, CREOSOTE[2])
    for x in (4, 5, 6):
        put(img, x, 5, CREOSOTE[3])
    put(img, 2, 5, IRON[0])
    put(img, 13, 5, IRON[0])
    # an oil drip down the side
    for (x, y, c) in ((11, 7, CREOSOTE[1]), (11, 8, CREOSOTE[1]), (11, 9, CREOSOTE[0])):
        put(img, x, y, c)
    return img


JOBS = [
    ("block/rubber_log", lambda: bark(11)),
    ("block/rubber_log_top", log_top),
    ("block/rubber_log_spot_wet", lambda: spot(True)),
    ("block/rubber_log_spot_dry", lambda: spot(False)),
    ("block/rubber_leaves", leaves),
    ("block/rubber_sapling", sapling),
    ("block/coke_block", coke_block),
    ("item/coal_coke", coal_coke),
    ("item/treetap", treetap),
    ("item/sticky_resin", sticky_resin),
    ("item/plantball", plantball),
    ("item/creosote_bucket", creosote_bucket),
]


def main():
    done = [save(f(), rel) for rel, f in JOBS]
    scale = 8
    sheet = Image.new("RGBA", (len(done) * (N * scale + 8) + 8, N * scale + 16), (60, 60, 60, 255))
    for i, (_, im) in enumerate(done):
        sheet.paste(im.resize((N * scale, N * scale), Image.NEAREST), (8 + i * (N * scale + 8), 8),
                    im.resize((N * scale, N * scale), Image.NEAREST))
    os.makedirs(os.path.join(ART, "redrawn"), exist_ok=True)
    sheet.save(os.path.join(ART, "redrawn", "contact-cleanroom.png"))
    for rel, _ in done:
        print("assets/gregtech/textures/%s.png" % rel)


if __name__ == "__main__":
    main()
