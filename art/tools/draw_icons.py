"""Original 16x16 GT-style item icons (batch 1).

Run:  python -I draw_icons.py
Draws every shape as a shade-index image (0 = clear, 1..5 = darkest..lightest,
light from the top-left), adds a 1 px outline, then maps shades to greys per
icon set (NONE, DULL, METALLIC, SHINY, ROUGH, FIERY, ...). Deterministic.
Nothing here reads any GT5u/UU-Tex image; shapes are hand-made grids/polygons.
"""
import json
import math
import os
import re
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
OUT = os.path.join(ART, "redrawn", "assets", "gregtech", "textures", "items", "materialicons")
N = 16


# ---------------------------------------------------------------- helpers
def blank():
    return [[0] * N for _ in range(N)]


def grid(rows):
    g = blank()
    assert len(rows) <= N
    for y, r in enumerate(rows):
        assert len(r) == N, (y, r)
        for x, c in enumerate(r):
            g[y][x] = 0 if c == "." else int(c)
    return g


def poly(g, pts, s):
    """Fill polygon (pixel-centre sampling) with shade s."""
    for y in range(N):
        for x in range(N):
            px, py = x + 0.5, y + 0.5
            inside = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
                    inside = not inside
                j = i
            if inside:
                g[y][x] = s


def setp(g, x, y, s):
    if 0 <= x < N and 0 <= y < N:
        g[y][x] = s


def line(g, x0, y0, x1, y1, s):
    n = max(abs(x1 - x0), abs(y1 - y0), 1)
    for i in range(n + 1):
        setp(g, round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n), s)


# ---------------------------------------------------------------- shapes
def _hammer():
    # sledge head: two strike blocks, bar between, square handle socket.
    g = blank()
    for y in range(3, 13):  # blocks
        for x in range(1, 5):
            g[y][x] = (5 if x == 1 else 4 if x < 4 else 3)
        for x in range(11, 15):
            g[y][x] = (4 if x == 11 else 3 if x < 14 else 2)
    for y in range(5, 11):  # bar
        for x in range(5, 11):
            g[y][x] = 5 if y == 5 else (2 if y == 10 else 4 if y < 8 else 3)
    for y in range(6, 10):  # socket
        for x in range(6, 10):
            g[y][x] = 2
    for x in range(6, 10):
        g[6][x] = 1
    for y in range(6, 10):
        g[y][6] = 1
    # bevel on the strike faces
    for x in (1, 14):
        g[3][x] = 0
        g[12][x] = 0
    return g


def wrench():
    # open-end head, jaw at the top, shank below
    g = blank()
    for y in range(1, 9):
        for x in range(3, 13):
            g[y][x] = 4 if x < 6 else 3 if x < 10 else 2
    for y in range(1, 5):  # jaw opening
        for x in range(7, 9):
            g[y][x] = 0
    for x in range(7, 9):
        g[5][x] = 2
    for y in range(1, 5):
        g[y][6] = 2
        g[y][9] = 2
    for x in range(3, 13):
        g[1][x] = 5 if g[1][x] else 0
    for y in range(1, 9):
        g[y][3] = 5 if g[y][3] else 0
    for x in (3, 12):
        g[8][x] = 0
    for y in range(9, 15):  # shank
        for x in range(6, 10):
            g[y][x] = 5 if x == 6 else 4 if x == 7 else 3 if x == 8 else 2
    for x in range(5, 11):
        g[14][x] = 3
    g[14][5] = 4
    g[14][10] = 2
    g[8][6] = g[8][9] = 3
    return g


def drill():
    g = blank()
    for y in range(1, 11):
        half = 0.9 + (y - 1) * 0.42
        for x in range(N):
            d = x + 0.5 - 8
            if abs(d) <= half:
                u = (d + half) / (2 * half)  # 0 left .. 1 right
                s = 5 if u < 0.2 else 4 if u < 0.45 else 3 if u < 0.75 else 2
                # spiral flute: diagonal dark band
                if (x + y * 2) % 6 in (0, 1) and y > 2:
                    s = max(1, s - 2)
                g[y][x] = s
    for y in range(11, 15):  # hex shank
        for x in range(4, 12):
            g[y][x] = 5 if x == 4 else 4 if x < 7 else 3 if x < 10 else 2
        g[11][4] = 0
        g[11][11] = 0
    for x in range(4, 12):
        g[11][x] = 4 if x < 9 else 3
    g[11][5] = g[11][10] = 2
    g[11][3] = 0
    return g


def chainsaw():
    # chain bar: rounded right end, slot in the middle, teeth on both edges
    g = blank()
    for y in range(4, 12):
        for x in range(1, 15):
            if (x >= 13 and y in (4, 11)) or (x == 14 and y in (5, 10)):
                continue
            g[y][x] = 3
    for x in range(1, 15):
        g[4][x] = 5 if x % 2 == 0 else 3
        g[11][x] = 2 if x % 2 == 0 else 3
        g[5][x] = 4
        g[10][x] = 2
    for x in range(1, 15):
        if g[4][x] == 0:
            g[4][x] = 0
    for y in range(6, 10):  # slot
        for x in range(4, 13):
            g[y][x] = 1 if y in (6, 9) else 2
    for y in range(5, 11):  # mounting plate
        for x in range(1, 4):
            g[y][x] = 4 if y < 8 else 3
    g[7][2] = g[8][2] = 2
    for x in range(13, 15):
        for y in (4, 11):
            g[y][x] = 0
    g[5][14] = 3
    g[10][14] = 2
    for x in range(4, 13, 2):
        g[3][x] = 4
        g[12][x] = 2
    return g


def buzzsaw():
    g = blank()
    teeth = 10
    for y in range(N):
        for x in range(N):
            dx, dy = x + 0.5 - 8, y + 0.5 - 8
            r = math.hypot(dx, dy)
            a = math.atan2(dy, dx) % (2 * math.pi)
            t = (a / (2 * math.pi) * teeth) % 1.0
            lim = 5.4 + 2.3 * (1 - t) if t < 0.85 else 5.4
            if r <= lim:
                lit = (-dx - dy) / (r + 0.01)  # facing the light
                s = 5 if lit > 0.55 else 4 if lit > 0.0 else 3 if lit > -0.5 else 2
                if r < 4.9 and r > 3.0:
                    s = max(2, s - 1)
                g[y][x] = s
    for y in range(N):  # hub + hole
        for x in range(N):
            r = math.hypot(x + 0.5 - 8, y + 0.5 - 8)
            if r < 3.0:
                g[y][x] = 4 if (x + y) % 5 else 3
            if r < 1.4:
                g[y][x] = 1
    return g


def round_():
    g = blank()
    for y in range(N):
        for x in range(N):
            dx, dy = x + 0.5 - 8, y + 0.5 - 8
            if math.hypot(dx, dy) <= 3.9:
                lit = (-dx - dy) / (math.hypot(dx, dy) + 0.01)
                s = 5 if lit > 0.7 else 4 if lit > 0.1 else 3 if lit > -0.5 else 2
                g[y][x] = s
    setp(g, 6, 6, 5)
    return g


def plate_super2():
    g = blank()
    poly(g, [(1, 5), (8, 1), (15, 5), (8, 9)], 4)
    poly(g, [(1, 5), (8, 9), (8, 14), (1, 10)], 3)
    poly(g, [(8, 9), (15, 5), (15, 10), (8, 14)], 2)
    # top-face highlight along the near-left edge
    line(g, 2, 5, 8, 8, 5)
    line(g, 3, 4, 8, 2, 5)
    # layer seams (three stacked plates) following the slope
    for k in (2, 4):
        for x in range(1, 8):
            y = 5 + (x - 1) * 4 // 7 + k + 1
            if g[y][x]:
                g[y][x] = 5 if k == 2 else 4
        for x in range(8, 15):
            y = 9 - (x - 8) * 4 // 7 + k
            if g[y][x]:
                g[y][x] = 1
    return g


def _winding(g, x0, x1, y0, slope):
    n = x1 - x0
    for k in range(n + 1):
        x = x0 + k
        top = y0 + slope - (k * slope) // n
        setp(g, x, top, 5 if k < n * 0.45 else 4)
        setp(g, x, top + 1, 3)
        setp(g, x, top + 2, 2)
    # wire ends read as round caps
    setp(g, x0 - 1, y0 + slope + 1, 3)
    setp(g, x1 + 1, y0 + 1, 3)


def spring_big():
    g = blank()
    sl = 3
    for i in range(3):  # back strands first (shadowed return path of the wire)
        y0 = 1 + i * 4
        line(g, 11, y0 + 1, 4, y0 + 4 + sl - 1, 2)
    for i in range(3):
        _winding(g, 4, 11, 1 + i * 4, sl)
    return g


def spring_small():
    g = blank()
    sl = 2
    for i in range(2):
        y0 = 3 + i * 4
        line(g, 10, y0 + 1, 5, y0 + 4 + sl - 1, 2)
    for i in range(2):
        _winding(g, 5, 10, 3 + i * 4, sl)
    return g


def lens():
    g = blank()
    for y in range(N):
        for x in range(N):
            dx, dy = x + 0.5 - 8, y + 0.5 - 8
            r = math.hypot(dx, dy)
            if r <= 6.1:
                s = 3 if r < 4.6 else 2  # rim ring
                if r < 4.6:
                    lit = (-dx - dy) / (r + 0.01)
                    s = 5 if (lit > 0.6 and r > 1.5) else 4 if lit > -0.2 else 3
                g[y][x] = s
    return g


def ingot():
    g = blank()
    poly(g, [(1, 9), (4, 5), (15, 5), (12, 9)], 4)  # top
    poly(g, [(1, 9), (12, 9), (12, 13), (1, 13)], 3)  # front
    poly(g, [(12, 9), (15, 5), (15, 9), (12, 13)], 2)  # right
    line(g, 4, 6, 13, 6, 5)
    line(g, 2, 9, 11, 9, 5)
    return g


def gem():
    g = blank()
    poly(g, [(4, 1), (11, 1), (14, 5), (1, 5)], 4)  # crown
    poly(g, [(1, 5), (14, 5), (7.5, 14)], 3)  # pavilion
    poly(g, [(5, 1), (10, 1), (10.5, 5), (4.5, 5)], 5)  # table / crown centre
    poly(g, [(10, 1), (11, 1), (14, 5), (10.5, 5)], 3)  # crown right
    poly(g, [(1, 5), (4.5, 5), (7.5, 14)], 4)  # pavilion left
    poly(g, [(10.5, 5), (14, 5), (7.5, 14)], 2)  # pavilion right
    poly(g, [(4.5, 5), (10.5, 5), (7.5, 14)], 3)  # pavilion centre
    setp(g, 3, 3, 5)
    setp(g, 5, 6, 5)
    setp(g, 6, 8, 4)
    return g


SHAPES = {
    "toolHeadHammer": _hammer,
    "toolHeadWrench": wrench,
    "toolHeadDrill": drill,
    "toolHeadChainsaw": chainsaw,
    "toolHeadBuzzSaw": buzzsaw,
    "round": round_,
    "plateSuperdense": plate_super2,
    "spring": spring_big,
    "springSmall": spring_small,
    "lens": lens,
    "ingotHot": ingot,
    "gemFlawless": gem,
}


# ---------------------------------------------------------------- outline
def outline(g):
    """Rim pixels: lit sides (top/left open) go dark-ish, shadow sides darkest."""
    out = [row[:] for row in g]
    for y in range(N):
        for x in range(N):
            if not g[y][x]:
                continue

            def clear(dx, dy):
                xx, yy = x + dx, y + dy
                return not (0 <= xx < N and 0 <= yy < N) or g[yy][xx] == 0

            if clear(1, 0) or clear(0, 1):
                out[y][x] = 1
            elif clear(-1, 0) or clear(0, -1):
                out[y][x] = min(g[y][x], 2) if g[y][x] > 2 else g[y][x]
    return out


# ---------------------------------------------------------------- sets
def h(x, y, salt):
    v = (x * 73856093) ^ (y * 19349663) ^ (salt * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 65535.0


PAL = {
    "NONE": {1: 104, 2: 148, 3: 182, 4: 212, 5: 238},
    "DULL": {1: 122, 2: 156, 3: 180, 4: 198, 5: 212},
    "METALLIC": {1: 90, 2: 140, 3: 184, 4: 222, 5: 250},
    "SHINY": {1: 126, 2: 178, 3: 212, 4: 242, 5: 255},
    "ROUGH": {1: 116, 2: 152, 3: 178, 4: 198, 5: 214},
    "FIERY": {1: 100, 2: 146, 3: 184, 4: 214, 5: 240},
    "MAGNETIC": {1: 88, 2: 136, 3: 178, 4: 214, 5: 244},
    "NUCLEAR": {1: 110, 2: 150, 3: 182, 4: 206, 5: 226},
}
GEMSET = {"DIAMOND", "EMERALD", "RUBY", "OPAL", "GEM_A", "GEM_HORIZONTAL", "GEM_VERTICAL",
          "GLASS", "LAPIS", "NETHERSTAR", "REFINED"}


def shade_pixel(sset, s, x, y, salt, edge):
    pal = PAL.get(sset)
    if pal is None:
        pal = PAL["SHINY"] if sset in GEMSET else PAL["NONE"]
    v = pal[s]
    if sset == "ROUGH" and not edge:
        v += int((h(x, y, salt) - 0.5) * 34)
    elif sset == "ROUGH":
        v += int((h(x, y, salt) - 0.5) * 14)
    elif sset == "FIERY" and s >= 3 and (x * 7 + y * 13) % 9 == 0:
        v += 28
    elif sset == "MAGNETIC" and s in (3, 4) and (x + y) % 4 == 0:
        v -= 22
    elif sset == "NUCLEAR" and s in (3, 4) and (x * 5 + y * 3) % 7 == 0:
        v += 22
    elif sset == "GEM_HORIZONTAL" and s >= 3 and y % 2 == 0:
        v -= 22
    elif sset == "GEM_VERTICAL" and s >= 3 and x % 2 == 0:
        v -= 22
    elif sset == "GEM_A" and s >= 3 and (x + y) % 3 == 0:
        v -= 24
    elif sset in ("DIAMOND", "RUBY", "EMERALD") and s == 5:
        v = 255
    elif sset == "OPAL" and s >= 3 and h(x, y, salt + 9) > 0.8:
        v -= 30
    elif sset == "LAPIS" and 2 <= s and h(x, y, salt + 3) > 0.84:
        v -= 45
    elif sset == "GLASS":
        v = min(255, v + 10)
        if s in (2, 3) and (x + y) % 2 == 0:
            v += 14
    elif sset == "NETHERSTAR" and s >= 4 and h(x, y, salt + 5) > 0.8:
        v = 255
    elif sset == "REFINED" and s in (3, 4) and y % 3 == 0:
        v += 10
    return max(0, min(255, v))


def render(stem, sset):
    g = outline(SHAPES[stem]())
    salt = sum(map(ord, stem))
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    for y in range(N):
        for x in range(N):
            s = g[y][x]
            if s:
                v = shade_pixel(sset, s, x, y, salt, s == 1)
                im.putpixel((x, y), (v, v, v, 255))
    return im


def mask(stem):
    g = SHAPES[stem]()
    return [[1 if g[y][x] else 0 for x in range(N)] for y in range(N)]


# ---------------------------------------------------------------- overlays
def overlay(stem, sset):
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    if stem == "ingotHot":
        g = SHAPES["ingotHot"]()
        for y in range(N):
            for x in range(N):
                if g[y][x]:
                    s = g[y][x]
                    top = y <= 8
                    if top:
                        c = (255, 214, 70, 120) if s >= 4 else (255, 170, 40, 120)
                    else:
                        c = (255, 140, 30, 110) if s == 3 else (230, 90, 20, 110)
                    im.putpixel((x, y), c)
        # halo
        for y in range(N):
            for x in range(N):
                if not g[y][x]:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        xx, yy = x + dx, y + dy
                        if 0 <= xx < N and 0 <= yy < N and g[yy][xx]:
                            im.putpixel((x, y), (255, 120, 20, 90))
                            break
        # white-hot streaks
        for x in range(5, 13):
            if g[6][x]:
                im.putpixel((x, 6), (255, 250, 190, 230))
    elif stem == "lens":  # NONE: glassy sheen crescent
        for (x, y, a) in [(4, 5, 200), (5, 4, 200), (6, 3, 200), (4, 6, 140), (3, 6, 90), (7, 3, 140),
                          (5, 5, 110), (11, 11, 90), (10, 12, 90), (12, 10, 90)]:
            im.putpixel((x, y), (255, 255, 255, a))
    elif stem == "round":  # FIERY: ember glow
        for (x, y, c) in [(6, 7, (255, 200, 60, 220)), (7, 7, (255, 230, 120, 240)), (7, 8, (255, 150, 30, 220)),
                          (8, 8, (255, 90, 20, 200)), (9, 9, (255, 140, 30, 180)), (6, 9, (255, 90, 20, 140))]:
            im.putpixel((x, y), c)
    elif stem == "plateSuperdense":  # LAPIS flecks
        for (x, y) in [(6, 5), (9, 4), (11, 6), (4, 6), (8, 7), (5, 9), (10, 10), (13, 7), (3, 8), (7, 12)]:
            im.putpixel((x, y), (30, 58, 170, 255))
        for (x, y) in [(8, 5), (5, 8), (11, 9)]:
            im.putpixel((x, y), (235, 200, 70, 255))
    else:
        return None
    return im


# ---------------------------------------------------------------- batch
BASE_SETS = ["NONE", "DULL", "METALLIC", "SHINY", "ROUGH"]


def extra_sets():
    d = json.load(open(os.path.join(ART, "texture-audit.json")))
    ex = {s: set() for s in SHAPES}
    pre = "assets/gregtech/textures/items/materialicons/"
    for k, v in d.items():
        if v["status"] != "redraw":
            continue
        m = re.match(re.escape(pre) + r"([^/]+)/([^/]+)\.png$", k)
        if not m:
            continue
        sset, name = m.groups()
        ov = name.endswith("_OVERLAY")
        name = name.replace("_OVERLAY", "")
        if name in ex and not ov:
            ex[name].add(sset)
    return ex


def save(im, sset, name):
    p = os.path.join(OUT, sset, name + ".png")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    im.save(p)
    return p


def main():
    ex = extra_sets()
    written = []
    for stem in SHAPES:
        sets = BASE_SETS + sorted(ex[stem] - set(BASE_SETS))
        for s in sets:
            written.append(save(render(stem, s), s, stem))
        if stem == "ingotHot":
            for s in sets:
                written.append(save(overlay(stem, s), s, stem + "_OVERLAY"))
    # redraw-status overlays (the shipped overlays of other sets are kept as is)
    for stem, sset in (("lens", "NONE"), ("round", "FIERY"), ("plateSuperdense", "LAPIS")):
        written.append(save(overlay(stem, sset), sset, stem + "_OVERLAY"))
    with open(os.path.join(ART, "redrawn", "batch1-files.txt"), "w") as f:
        for p in written:
            f.write(os.path.relpath(p, os.path.join(ART, "redrawn")).replace("\\", "/") + "\n")
    print(len(written), "files")


if __name__ == "__main__":
    main()
