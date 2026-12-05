"""Contact sheet for batch 1: icons at 8x, tinted, next to shippable GT5u references.
Reads only GT5u icons whose audit status is "ship"."""
import json
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import draw_icons as D

ART = D.ART
REF = r"Z:\AE2 Converter\deps\GT5u-history\src\main\resources"
PRE = "assets/gregtech/textures/items/materialicons/"
audit = json.load(open(os.path.join(ART, "texture-audit.json")))
TINTS = {"bronze": (255, 128, 0), "steel": (128, 128, 128), "copper": (255, 100, 0)}


def tint(im, c, ov=None):
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    for y in range(im.size[1]):
        for x in range(im.size[0]):
            r, g, b, a = im.getpixel((x, y))
            if a:
                out.putpixel((x, y), (r * c[0] // 255, g * c[1] // 255, b * c[2] // 255, a))
    if ov is not None:
        out.alpha_composite(ov)
    return out


def load_ref(p):
    if audit.get(PRE + p + ".png", {}).get("status") != "ship":
        return None
    return Image.open(os.path.join(REF, *(PRE + p + ".png").split("/"))).convert("RGBA")


def paste(sheet, im, x, y, k=8, bg=(52, 52, 58, 255)):
    big = im.resize((im.width * k, im.height * k), Image.NEAREST)
    box = Image.new("RGBA", big.size, bg)
    box.alpha_composite(big)
    sheet.alpha_composite(box, (x, y))


def ov_for(stem, sset):
    p = os.path.join(D.OUT, sset, stem + "_OVERLAY.png")
    return Image.open(p).convert("RGBA") if os.path.exists(p) else None


def load_mine(stem, sset):
    return Image.open(os.path.join(D.OUT, sset, stem + ".png")).convert("RGBA")


def main():
    ex = D.extra_sets()
    k, cell, gap = 8, 128, 4
    # sheet 1: stems x (5 base sets bronze) + steel/copper METALLIC + ref
    cols = 5 + 2 + 2
    W = 90 + cols * (cell + gap)
    refs = [("METALLIC/plate", "bronze"), ("SHINY/ingot", "bronze")]
    stems = list(D.SHAPES)
    sheet = Image.new("RGBA", (W, 24 + len(stems) * (cell + gap)), (30, 30, 34, 255))
    d = ImageDraw.Draw(sheet)
    heads = D.BASE_SETS + ["MET steel", "MET copper", "ref plate", "ref ingot"]
    for i, t in enumerate(heads):
        d.text((90 + i * (cell + gap) + 4, 6), t, fill=(220, 220, 220, 255))
    for r, stem in enumerate(stems):
        y = 24 + r * (cell + gap)
        d.text((4, y + 56), stem.replace("toolHead", "tH."), fill=(220, 220, 220, 255))
        x = 90
        for s in D.BASE_SETS:
            paste(sheet, tint(load_mine(stem, s), TINTS["bronze"], ov_for(stem, s)), x, y)
            x += cell + gap
        for tn in ("steel", "copper"):
            paste(sheet, tint(load_mine(stem, "METALLIC"), TINTS[tn], ov_for(stem, "METALLIC")), x, y)
            x += cell + gap
        for p, tn in refs:
            im = load_ref(p)
            if im:
                paste(sheet, tint(im, TINTS[tn]), x, y)
            x += cell + gap
    sheet.save(os.path.join(ART, "redrawn", "contact-batch1.png"))

    # sheet 2: every non-base set, 4x, bronze
    rows = []
    for stem in stems:
        for s in sorted(ex[stem] - set(D.BASE_SETS)):
            rows.append((stem, s))
    k2, c2 = 4, 64
    per = 12
    nrow = (len(rows) + per - 1) // per
    sh2 = Image.new("RGBA", (per * (c2 + 6), nrow * (c2 + 22)), (30, 30, 34, 255))
    d2 = ImageDraw.Draw(sh2)
    for i, (stem, s) in enumerate(rows):
        x, y = (i % per) * (c2 + 6), (i // per) * (c2 + 22)
        paste(sh2, tint(load_mine(stem, s), TINTS["bronze"], ov_for(stem, s)), x, y + 16, k2)
        d2.text((x, y), (s[:7] + "/" + stem.replace("toolHead", "tH")[:6]), fill=(200, 200, 200, 255))
    sh2.save(os.path.join(ART, "redrawn", "contact-batch1-extra.png"))


if __name__ == "__main__":
    main()
