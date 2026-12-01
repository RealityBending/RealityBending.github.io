"""Render this post's hero: three early laboratories of experimental psychology
cycling behind the post's title, which is set in gold like an Art Deco poster.

    python make_hero.py                        # featured.gif, the animated hero
    python make_hero.py --variant limelight    # the heavier typeface
    python make_hero.py --still --out x.jpg    # the first frame as a JPEG

The three photographs, in the order they play:

    wundt.jpg         Wundt and colleagues in Leipzig, c. 1910. Also the post's
                      in-body figure, so it is committed, and read as it is.
    binet_full.jpg    Courtier, Binet, Philippe and Henri at the Sorbonne
                      laboratory, 1890s. A 3764x2816 scan with its paper margin
                      and the handwritten names, cropped off below. Gitignored.
    pavlov_full.jpg   Pavlov demonstrating an experiment on a dog, Karl Bulla,
                      1912-13 (Wikimedia Commons, "Ivan-Pavlov06.jpg", public
                      domain). A halftone magazine print. Gitignored.

The typefaces are Poiret One and Limelight (SIL Open Font Licence, from
github.com/google/fonts), kept beside this script and gitignored by name. The
hero only carries their outlines as pixels, so nothing is shipped. A fresh
clone therefore has the hero but not the means to rebuild it, which is the same
trade every _full source in this repository makes.

Edit this script and re-run it rather than editing the image.

**What the GIF costs.** A photographic GIF is the format's worst case, and
there are three photographs here. The cheapest thing the script does is the
transition: a fan of wedges that open from the bottom edge, so each pixel of
the incoming picture changes once and every other pixel is written as the
"unchanged" index. A crossfade changes every pixel on every frame. Everything
that never moves (the title, its outline and the ground under it) is the same
pixels in every frame, so after the first frame it costs almost nothing.
"""

import argparse
import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

try:
    HERE = Path(__file__).resolve().parent
except NameError:                                # a notebook cell has no __file__
    HERE = Path.cwd()

# 16:9, so the index card crops nothing. 800 and not the 1400 a still hero gets:
# measured with everything else fixed, 960x540 was 1129 KB and 800x450 is
# ~790 KB, and the university post's hero is 600px wide and holds up.
W, H = 800, 450
SS = 3                                           # supersample for the type

# Each photograph: the part of the file that is photograph (fractions of the
# source, l t r b), and where the 16:9 window sits vertically inside that
# (0 = top, 1 = bottom).
PHOTOS = [
    dict(file="wundt.jpg", box=(0.0, 0.0, 1.0, 1.0), anchor=0.30),
    dict(file="binet_full.jpg", box=(0.032, 0.036, 0.978, 0.862), anchor=0.35),
    dict(file="pavlov_full.jpg", box=(0.0, 0.0, 1.0, 1.0), anchor=0.20),
]

TITLE = [  # (text, role)
    ("THE NEW", "small"),
    ("GOLDEN AGE", "main"),
    ("OF", "small"),
    ("EXPERIMENTAL PSYCHOLOGY?", "sub"),
]

VARIANTS = {
    # Thin geometric capitals: the Gatsby poster. Thickened with a stroke of
    # its own colour, or the hairlines vanish at the index card's ~385px.
    "poiret": dict(font="PoiretOne-Regular.ttf", embolden=0.045,
                   track=dict(main=0.10, sub=0.10, small=0.42),
                   width=dict(main=0.58, sub=0.70), small=0.40),
    # A heavy deco display face: reads over anything, louder.
    "limelight": dict(font="Limelight-Regular.ttf", embolden=0.0,
                      track=dict(main=0.06, sub=0.05, small=0.34),
                      width=dict(main=0.60, sub=0.74), small=0.40),
}

# The animation. Each photograph holds, then the next one fans open over it.
HOLD_MS = 2600
FAN_FRAMES = 8                                   # frames per transition, the arrival included
FAN_MS = 65                                      # 0.45s a transition: unhurried, not a flash
WEDGES = 9                                       # was 12: fewer, broader rays are calmer
EDGE_PX = 0.7                                    # half-width of a fan's gold leading edge
MEDIAN = 3                                       # grain removed before quantising

# GIF palette: 63 real colours plus the index meaning "unchanged". The
# photographs are greyscale under one warm tone, so they need nothing but a
# ramp; the gold, its edges and its blends get the rest from a median cut over
# the pixels the type actually touches.
RAMP = 26
GOLD_COLOURS = 63 - RAMP
CLEAR = 63
CLEAR_RGB = (0, 255, 0)

TONE = np.array([1.0, 0.955, 0.875], dtype=np.float32)   # warm black and white
INK = np.array([0.035, 0.028, 0.020], dtype=np.float32)  # the outline under the gold
GOLD_STOPS = [  # (t down a line of type, rgb): a gentle fall from pale to warm gold
    (0.00, (0.975, 0.885, 0.640)),
    (1.00, (0.840, 0.660, 0.340)),
]
# A first version had a metallic horizon just below the middle of each line
# (pale, then a sharp drop to bronze, then back up): it read as chrome and made
# four lines of type look busy. One soft ramp is calmer and still reads as gold.

# The fans' leading edges: a flat, dimmer gold than the type, so the transition
# is drawn in the same material as the title without competing with it.
EDGE_RGB = np.array([0.600, 0.480, 0.260], dtype=np.float32)


# ------------------------------------------------------------------ the photos

def fit_169(img, box, anchor):
    """Cut the photograph out of its scan, then a 16:9 window out of that."""
    sw, sh = img.size
    l, t, r, b = box
    img = img.crop((round(l * sw), round(t * sh), round(r * sw), round(b * sh)))
    w, h = img.size
    if w / h > W / H:                            # too wide: trim the sides evenly
        nw = round(h * W / H)
        x0 = (w - nw) // 2
        img = img.crop((x0, 0, x0 + nw, h))
    else:                                        # too tall: slide the window
        nh = round(w * H / W)
        y0 = round((h - nh) * anchor)
        img = img.crop((0, y0, w, y0 + nh))
    # Pavlov is a halftone print: a blur sized to the reduction removes the
    # screen before LANCZOS can alias it into moire.
    scale = img.width / W
    if scale > 1.5:
        img = img.filter(ImageFilter.GaussianBlur(0.45 * scale))
    return img.resize((W, H), Image.LANCZOS)


def tone(img):
    """Greyscale, levelled, darkened and toned - one look for three prints.

    The median filter is for the GIF as much as for the eye: film grain and
    halftone are noise LZW cannot compress, and three photographs' worth of it
    was most of the file.
    """
    g = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=(0.6, 0.4))
    g = g.filter(ImageFilter.MedianFilter(MEDIAN))
    lum = np.asarray(g, dtype=np.float32) / 255.0
    return 0.03 + 0.80 * lum ** 1.12


def vignette():
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xs - W / 2) / (W * 0.62)) ** 2 + ((ys - H / 2) / (H * 0.66)) ** 2)
    return 1.0 - 0.50 * np.clip((r - 0.42) / 0.65, 0, 1) ** 1.3


# ----------------------------------------------------------------- the title

def tracked(font_path, text, size, track_em, embolden):
    """A tight L-mode mask of one tracked line at `size` px."""
    font = ImageFont.truetype(str(font_path), max(8, int(round(size))))
    stroke = int(round(embolden * size))
    track = track_em * size
    width = sum(font.getlength(c) for c in text) + track * (len(text) - 1)
    pad = int(size)
    canvas = Image.new("L", (int(width) + 2 * pad + 2 * stroke, int(size * 2.2) + 2 * pad), 0)
    draw = ImageDraw.Draw(canvas)
    x = float(pad + stroke)
    for ch in text:
        draw.text((x, pad + size * 1.3), ch, font=font, fill=255, anchor="ls",
                  stroke_width=stroke, stroke_fill=255)
        x += font.getlength(ch) + track
    return canvas.crop(canvas.getbbox())


def fitted(font_path, text, target_px, track_em, embolden):
    """The size at which a tracked line is target_px wide."""
    probe = tracked(font_path, text, 200, track_em, embolden)
    return 200 * target_px / probe.width


def diamond(draw, cx, cy, r):
    draw.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=255)


def flank(draw, x_left, x_right, cy, gap, length, rule, sep, dia):
    """◆═══ … ═══◆ either side of a small line: a double rule and a diamond."""
    for side in (-1, 1):
        inner = x_left - gap if side < 0 else x_right + gap
        diamond(draw, inner, cy, dia)
        a = inner + side * (dia + gap * 0.5)
        b = a + side * length
        x0, x1 = sorted((a, b))
        for dy in (-sep / 2, sep / 2):
            draw.rectangle([x0, cy + dy - rule / 2, x1, cy + dy + rule / 2], fill=255)


def steps(draw, cx, y, widths, rule, pitch, down=True):
    """Stacked rules narrowing away from the type - the Deco step."""
    for i, w in enumerate(widths):
        yy = y + (i * pitch if down else -i * pitch)
        draw.rectangle([cx - w / 2, yy - rule / 2, cx + w / 2, yy + rule / 2], fill=255)


def layout(cfg):
    """The title and its ornaments as one mask, plus the gold gradient's t-map,
    both at 1x. Returns (mask, t_map, (top, bottom) of the ink)."""
    font = HERE / cfg["font"]
    BW, BH = W * SS, H * SS
    main_size = fitted(font, "GOLDEN AGE", cfg["width"]["main"] * BW,
                       cfg["track"]["main"], cfg["embolden"])
    sizes = {
        "main": main_size,
        "sub": fitted(font, TITLE[3][0], cfg["width"]["sub"] * BW,
                      cfg["track"]["sub"], cfg["embolden"]),
        "small": main_size * cfg["small"],
    }
    inks = [tracked(font, text, sizes[role], cfg["track"][role], cfg["embolden"])
            for text, role in TITLE]

    cap = inks[1].height                         # the main line's ink height
    gaps = [0.42 * cap, 0.34 * cap, 0.40 * cap]
    rule, sep, pitch = 1.4 * SS, 4.2 * SS, 6.5 * SS
    step_w = [0.20 * BW, 0.11 * BW, 0.04 * BW]
    step_room = 0.30 * cap + 2 * pitch           # ornaments above and below

    block = sum(i.height for i in inks) + sum(gaps) + 2 * step_room
    y = BH / 2 - block / 2 + step_room

    mask = Image.new("L", (BW, BH), 0)
    draw = ImageDraw.Draw(mask)
    tmap = np.full((BH, BW), 0.5, dtype=np.float32)
    # The top steps mirror the bottom ones: the same 0.30*cap clear of the type,
    # widest rule nearest it. (They once started at the type's own top edge and
    # ran through "THE NEW".)
    top_ink = y - step_room
    steps(draw, BW / 2, y - 0.30 * cap, step_w, rule, pitch, down=False)

    for k, ((text, role), ink) in enumerate(zip(TITLE, inks)):
        x = (BW - ink.width) / 2
        yi = int(round(y))
        mask.paste(255, (int(round(x)), yi), ink)
        tmap[yi:yi + ink.height] = np.linspace(0, 1, ink.height, dtype=np.float32)[:, None]
        if role == "small":
            length = (0.17 if k == 0 else 0.07) * BW
            flank(draw, x, x + ink.width, yi + ink.height / 2, gap=0.55 * ink.height,
                  length=length, rule=rule, sep=sep, dia=0.22 * ink.height)
        y += ink.height + (gaps[k] if k < len(gaps) else 0)

    bottom_ink = y + 0.30 * cap + 2 * pitch
    steps(draw, BW / 2, y + 0.30 * cap, step_w, rule, pitch, down=True)

    small = mask.resize((W, H), Image.LANCZOS)
    t_small = np.asarray(Image.fromarray((tmap * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR),
                         dtype=np.float32) / 255.0
    return (np.asarray(small, dtype=np.float32) / 255.0, t_small,
            (int(top_ink / SS), int(math.ceil(bottom_ink / SS))))


def gold_at(t):
    ts = [s[0] for s in GOLD_STOPS]
    cols = np.array([s[1] for s in GOLD_STOPS], dtype=np.float32)
    return np.stack([np.interp(t, ts, cols[:, c]) for c in range(3)], axis=-1)


# --------------------------------------------------------------- the frames

def ground(mask):
    """What is painted once and reused under every photograph: the vignette, a
    soft dark halo behind the title, a drop shadow, and the outline."""
    m8 = Image.fromarray((mask * 255).astype(np.uint8))
    halo = np.asarray(m8.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(20)),
                      dtype=np.float32) / 255.0
    shadow = np.asarray(Image.fromarray((mask * 255).astype(np.uint8))
                        .transform((W, H), Image.AFFINE, (1, 0, -2, 0, 1, -3))
                        .filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0
    outline = np.asarray(m8.filter(ImageFilter.MaxFilter(3)), dtype=np.float32) / 255.0
    shade = vignette() * (1 - 0.62 * np.clip(halo * 2.4, 0, 1)) * (1 - 0.80 * shadow)
    return shade, np.clip(outline, 0, 1)


def compose(lum, shade, outline, mask, gold, edge=None):
    """One frame: toned photograph under the ground, outline, gold."""
    arr = (lum * shade)[..., None] * TONE
    if edge is not None:                         # the gold leading edge of a fan
        arr = arr * (1 - edge[..., None]) + EDGE_RGB * edge[..., None]
    arr = arr * (1 - outline[..., None]) + INK * outline[..., None]
    arr = arr * (1 - mask[..., None]) + gold * mask[..., None]
    return np.clip(arr, 0, 1).astype(np.float32)


def fan_geometry():
    """Each pixel's angular offset from the centre of its wedge, and its radius,
    seen from a point just below the bottom edge."""
    ox, oy = W / 2, H * 1.08
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    theta = np.arctan2(oy - ys, xs - ox)         # 0 at the right, pi at the left
    width = math.pi / WEDGES
    offset = np.abs((theta % width) - width / 2)
    return offset, np.hypot(xs - ox, ys - oy), width


def plan():
    """Every frame as (from, to, progress, ms). Opens on the first photograph,
    held: that is the frame a crawler shows for a GIF og:image, and the one
    `--still` writes."""
    frames = []
    n = len(PHOTOS)
    for i in range(n):
        frames.append((i, i, 1.0, HOLD_MS))
        for f in range(1, FAN_FRAMES):
            t = f / FAN_FRAMES
            frames.append((i, (i + 1) % n, 0.5 - 0.5 * math.cos(math.pi * t), FAN_MS))
    return frames


def report(top, bot):
    """The two crops this picture has to survive, printed on every run: the
    index card takes 16:9 (all of it, here), the reader's hero the picture's
    own ratio under `max-height: 22rem` in a panel up to 920px wide."""
    for name, kept in (("card", min(1.0, (W * 9 / 16) / H)), ("hero", min(1.0, 352 / (920 * H / W)))):
        lo, hi = H * (1 - kept) / 2, H * (1 + kept) / 2
        clear = min(top - lo, hi - bot)
        print(f"  {name}: keeps y {lo:.0f}-{hi:.0f}, ink {top}-{bot}, "
              f"{clear:+.0f}px clearance [{'ok' if clear > 0 else 'CUT'}]")


def build(variant, out_path, still):
    cfg = VARIANTS[variant]
    mask, tmap, (top, bot) = layout(cfg)
    gold = gold_at(tmap)
    shade, outline = ground(mask)
    lums = [tone(fit_169(Image.open(HERE / p["file"]).convert("RGB"), p["box"], p["anchor"]))
            for p in PHOTOS]

    if still:
        rgb = compose(lums[0], shade, outline, mask, gold)
        img = Image.fromarray((rgb * 255).astype(np.uint8))
        img.save(out_path, "JPEG", quality=86, subsampling=0, optimize=True, progressive=True)
        print(f"✓ {out_path.name} - {variant} still, {W}x{H}, {out_path.stat().st_size / 1024:.0f} KB")
        report(top, bot)
        return

    offset, radius, width = fan_geometry()
    frames, durations = [], []
    for a, b, p, ms in plan():
        if a == b:
            frames.append(compose(lums[a], shade, outline, mask, gold))
        else:
            half = p * width / 2
            reveal = offset <= half
            lum = np.where(reveal, lums[b], lums[a])
            # A hard edge, one flat gold: an antialiased one blends into a
            # different colour over every pixel of photograph it crosses, and
            # those lines are redrawn on every frame of every fan.
            edge = (np.abs(offset - half) * radius < EDGE_PX).astype(np.float32)
            frames.append(compose(lum, shade, outline, mask, gold, edge))
        durations.append(ms)

    write_gif(frames, durations, mask, outline, out_path)
    print(f"✓ {out_path.name} - {variant}, {W}x{H}, {len(frames)} frames, "
          f"{sum(durations) / 1000:.1f}s loop, {out_path.stat().st_size / 1024:.0f} KB")
    report(top, bot)


def palette_for(frames, mask, outline):
    """A warm grey ramp for the photographs, and a median cut for the gold.

    The ramp is exact: a photograph pixel here is a luminance times TONE and
    nothing else, so it lies on that line. The median cut is fed only pixels the
    type, its outline or a fan's edge touched - over all the frames, so the gold
    is not starved of colours by the half-million photograph pixels around it.
    """
    levels = np.linspace(0, 1, RAMP, dtype=np.float32) ** 2.0 * 0.86
    ramp = (levels[:, None] * TONE[None, :] * 255).round().astype(np.uint8)

    touched = (mask > 0.01) | (outline > 0.01)
    picks = [f[touched] for f in frames[:: max(1, len(frames) // 6)]]
    gold_px = np.concatenate(picks + [f[(np.abs(f - (f.mean(axis=-1, keepdims=True) * TONE /
                                                    TONE.mean())) > 0.06).any(axis=-1)]
                                      for f in frames], axis=0)
    strip = Image.fromarray((gold_px[None, :, :] * 255).astype(np.uint8))
    golds = strip.quantize(colors=GOLD_COLOURS, method=Image.MEDIANCUT).getpalette()[: GOLD_COLOURS * 3]
    pal = list(ramp.reshape(-1)) + golds
    pal += [0, 0, 0] * (63 - len(pal) // 3)
    return [int(v) for v in pal] + list(CLEAR_RGB)


def write_gif(frames, durations, mask, outline, out_path):
    """One shared palette, and every unchanged pixel written as the clear index.

    Quantising each frame on its own palette is what makes PIL die on
    "Transparency for P mode should be bytes or int" *after* truncating the
    file it was writing. And the clear index is what makes the fan cheap.
    """
    pal = palette_for(frames, mask, outline)
    ref = Image.new("P", (1, 1))
    ref.putpalette(pal + [0, 0, 0] * (256 - len(pal) // 3))

    arrays = []
    for f in frames:
        img = Image.fromarray((f * 255).round().astype(np.uint8))
        q = np.asarray(img.quantize(palette=ref, dither=Image.Dither.NONE), dtype=np.uint8)
        arrays.append(q)

    out = []
    for i, a in enumerate(arrays):
        a = a.copy()
        if i:
            a[a == arrays[i - 1]] = CLEAR
        frame = Image.new("P", (W, H))
        frame.frombytes(a.tobytes())
        frame.putpalette(pal)
        out.append(frame)

    # Written to a temporary file and renamed: with the target open elsewhere,
    # Windows refuses the rename and leaves a zero-byte GIF behind.
    tmp = out_path.with_suffix(".gif.tmp")
    out[0].save(tmp, "GIF", save_all=True, append_images=out[1:], duration=durations,
                loop=0, disposal=1, transparency=CLEAR, optimize=False)
    os.replace(tmp, out_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="poiret", choices=sorted(VARIANTS))
    ap.add_argument("--still", action="store_true", help="write the first frame as a JPEG")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    out = args.out or (HERE / ("featured.jpg" if args.still else "featured.gif"))
    build(args.variant, out, args.still)
