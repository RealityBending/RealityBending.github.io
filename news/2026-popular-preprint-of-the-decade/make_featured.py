"""The hero for this post. Run from anywhere; writes beside itself.

featured.jpg  the award certificate, lying on a wooden desk

The certificate is Preprints.org's 8770x6207 PNG, kept outside the repository
(RECHERCHE/applications/Awards/2026_Preprintsorg_Popular/). The desk is drawn
here rather than photographed, so there is no licence to track: planks of
flat-sawn grain, each its own board, with seams, a light from the top left and
the paper's shadow. Change SEED for a different desk.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()

SOURCE = (
    HERE.parents[3]
    / "RECHERCHE/applications/Awards/2026_Preprintsorg_Popular"
    / "Popular_Preprints_of_the_Decade_Award_2016-2026.png"
)

W, H = 1400, 788  # the hero budget, 16:9 for the card
SS = 2  # the desk is drawn at twice that and scaled down, so the grain is antialiased
SEED = 7

# Walnut, dark enough that both the certificate's white half and its yellow
# half stand off it.
LIGHT = np.array([168, 112, 68], dtype=np.float32) / 255
DARK = np.array([82, 46, 24], dtype=np.float32) / 255

# The certificate: the full-width 16:9 cut that drops the CEO's signature block
# (it starts at y 5020), at 75% of the plate height so it clears the reader's
# middle-~77% crop.
CROP = (0, 50, 8770, 4983)
CERT_H = round(H * 0.75)
CERT_W = round(CERT_H * (CROP[2] - CROP[0]) / (CROP[3] - CROP[1]))
CERT_X, CERT_Y = (W - CERT_W) // 2, (H - CERT_H) // 2


def noise(rng, h, w, cy, cx):
    """Smooth value noise in about [-1, 1]: a (cy, cx) lattice of random
    values interpolated up to (h, w). Few cells along an axis = long, slow
    variation along it."""
    grid = rng.uniform(-1, 1, (max(int(cy), 2), max(int(cx), 2)))
    out = ndimage.zoom(grid, (h / grid.shape[0], w / grid.shape[1]), order=3, mode="reflect", grid_mode=True)
    return out[:h, :w].astype(np.float32)


def board(rng, h, w):
    """One flat-sawn board, h across and w along the grain: (h, w, 3) RGB.

    The growth rings are cylinders around the pith. A board cut at some depth
    from it, with the log's axis not quite parallel to the saw, shows them as
    the arches ("cathedrals") of ordinary plank wood: the ring index is the
    distance from the pith, and that distance drifts along the board."""
    s = SS
    period = rng.uniform(9, 14) * s
    tilt = rng.choice([-1, 1]) * rng.uniform(0.025, 0.07)
    depth = rng.uniform(90, 380) * s + abs(tilt) * w  # never reaches the pith
    pith = rng.uniform(-0.5, 1.5) * h
    v, u = np.mgrid[0:h, 0:w].astype(np.float32)
    if tilt < 0:
        u = w - u
    sway = noise(rng, h, w, 3, w / (320 * s)) * 7 * s + noise(rng, h, w, 4, w / (45 * s)) * 1.0 * s
    drift = noise(rng, h, w, 3, w / (500 * s)) * 6 * s
    r = np.hypot(depth + abs(tilt) * u + sway, v - pith + drift)
    # No two years grow the same: ring widths and how dark each ring's
    # latewood is both vary from one ring to the next.
    years = int(r.max() / period) + 3
    width = np.exp(rng.normal(0, 0.28, years))
    edges = np.concatenate([[0], np.cumsum(width)]) * period * years / width.sum()
    k = np.clip(np.searchsorted(edges, r) - 1, 0, years - 1)
    t = (r - edges[k]) / (edges[k + 1] - edges[k])
    strength = rng.uniform(0.45, 1.0, years)[k]
    # Earlywood pale, darkening into a thin band of latewood, then the sharp
    # start of the next ring (softened over its last few percent, or it aliases).
    ring = t**3.5 * np.clip((1 - t) / 0.06, 0, 1) * strength
    # Fibres: long, hair-thin streaks along the board; pores: short dark ticks.
    fibre = noise(rng, h, w, h / (1.6 * s), w / (160 * s))
    pores = np.clip(noise(rng, h, w, h / (1.1 * s), w / (7 * s)) - 0.5, 0, None) * 2
    mottle = noise(rng, h, w, 5, w / (260 * s))
    g = 0.22 + 0.68 * ring + 0.15 * fibre + 0.09 * mottle + 0.15 * pores
    g = np.clip(g, 0, 1)[..., None]
    rgb = LIGHT * (1 - g) + DARK * g
    # No two boards are quite the same colour.
    tone = rng.normal(1.0, 0.055)
    warm = np.array([1 + rng.normal(0, 0.02), 1.0, 1 - rng.normal(0, 0.03)], dtype=np.float32)
    rgb = rgb * tone * warm
    # Eased edges: the top and left catch the light, the bottom and right
    # fall into the seam.
    edge = 3.0 * s
    lit = np.exp(-(v / edge) ** 2) * 0.07
    shade = np.exp(-((h - 1 - v) / edge) ** 2) * 0.12
    u0 = np.mgrid[0:h, 0:w][1].astype(np.float32)
    lit += np.exp(-(u0 / edge) ** 2) * 0.05
    shade += np.exp(-((w - 1 - u0) / edge) ** 2) * 0.10
    return rgb * (1 + lit - shade)[..., None]


def light(h, w):
    """One lamp at the top left, and the room falling off towards the corners."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    xn, yn = x / w, y / h
    lamp = 0.12 * np.exp(-(((xn - 0.3) / 0.45) ** 2 + ((yn - 0.15) / 0.65) ** 2))
    vignette = 1 - 0.30 * (((xn - 0.5) * 2) ** 2 * 0.5 + ((yn - 0.5) * 2) ** 2 * 0.5) ** 1.3
    return (1 + lamp) * vignette


def desk(rng):
    h, w = H * SS, W * SS
    out = np.zeros((h, w, 3), dtype=np.float32)
    y = -rng.uniform(0.2, 0.8) * 260 * SS
    while y < h:
        bh = int(rng.uniform(230, 290) * SS)
        x = -rng.uniform(0, 1800) * SS
        while x < w:
            bw = int(rng.uniform(1300, 2600) * SS)
            plank = board(rng, bh, bw)
            y0, x0 = int(y), int(x)
            ys, xs = max(y0, 0), max(x0, 0)
            ye, xe = min(y0 + bh, h), min(x0 + bw, w)
            if ye > ys and xe > xs:
                out[ys:ye, xs:xe] = plank[ys - y0 : ye - y0, xs - x0 : xe - x0]
            x += bw
        y += bh
    out *= light(h, w)[..., None]
    img = Image.fromarray((np.clip(out, 0, 1) * 255).round().astype(np.uint8))
    return img.resize((W, H), Image.LANCZOS)


def shadow():
    """How much each pixel of the desk is darkened by the paper on it: a tight
    contact shadow and a wide soft one, both thrown down and right."""
    def cast(dx, dy, blur, strength):
        m = Image.new("L", (W, H), 0)
        m.paste(255, (CERT_X + dx, CERT_Y + dy, CERT_X + dx + CERT_W, CERT_Y + dy + CERT_H))
        return np.asarray(m.filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32) / 255 * strength

    soft = cast(5, 11, 16, 0.50)
    contact = cast(1, 2, 2.5, 0.55)
    return 1 - (1 - soft) * (1 - contact)


def main():
    if not SOURCE.exists():
        sys.exit(f"Certificate not found: {SOURCE}")
    rng = np.random.default_rng(SEED)
    plate = np.asarray(desk(rng), dtype=np.float32) / 255
    plate *= (1 - shadow())[..., None]

    cert = Image.open(SOURCE).convert("RGB").crop(CROP)
    cert = cert.resize((CERT_W, CERT_H), Image.LANCZOS, reducing_gap=3.0)
    cert = np.asarray(cert, dtype=np.float32) / 255
    # The paper is under the same lamp as the desk, but only a little of it:
    # it is a certificate, and its white should still read as white.
    lamp = light(H, W)[CERT_Y : CERT_Y + CERT_H, CERT_X : CERT_X + CERT_W]
    cert *= (1 - 0.15 * (lamp.max() - lamp))[..., None]
    plate[CERT_Y : CERT_Y + CERT_H, CERT_X : CERT_X + CERT_W] = cert

    out = Image.fromarray((np.clip(plate, 0, 1) * 255).round().astype(np.uint8))
    path = HERE / "featured.jpg"
    # 4:4:4 and q86 because most of the picture is small type.
    out.save(path, quality=86, subsampling=0, optimize=True, progressive=True)
    print(f"✓ {path.name} {W}×{H}, {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
