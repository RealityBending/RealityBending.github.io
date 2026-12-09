"""Build the BNA post's body figures from the photos in the talk folder.

    python make_images.py [path/to/pics]

Writes montage.webp (the day: the view, the panel, the talk, four tiles on
transparency), pub.webp (the lab outside the pub), featured.gif (the hero:
the talk's title slide, with its "phase" glitch), the slide_*.webp figures
(five slides of the talk, shot from the built deck), slide_paradox.webp and
slide_priors.gif (two more, animated as they were in the talk: the paradox
of fiction playing its clips and its two clicks, the Bayesian brain turning
its prior's weight), lineup.webp (the
day's programme, set here, with the portraits from the BNA's website) and
software.webp (Pyllusion's and cogmod's logos, from research/img/). The photos and the deck live outside
the repository, in the talk's own folder; edit a crop box or the SLIDES list
below and re-run rather than editing the images.

The hero, the slides and the line-up need Playwright (pip install
playwright; playwright install chromium); without it, without the deck, or
once the BNA has taken its page down, that step is skipped and the file
already here stays.
"""
import base64
import functools
import html
import http.server
import io
import math
import sys
import threading
from pathlib import Path

from PIL import Image, ImageDraw

try:
    HERE = Path(__file__).resolve().parent
except NameError:  # a notebook cell has no __file__
    HERE = Path.cwd()

PICS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\domma\Dropbox\RECHERCHE\talks\2026_12_BNA_London\pics"
)

W = 1100          # the post-figure budget: a 40rem column, doubled
GAP = 14          # ~8px once the figure is scaled to the column
RADIUS = 22       # the prose's 0.8rem corner radius, at the same scale

# Crop boxes as fractions of each source (left, top, right, bottom), so they
# survive the photos being re-exported at another size.
VIEW = ("WhatsApp Image 2026-12-07 at 09.42.09.jpeg", (0.033, 0.0, 0.966, 1.0))
PANEL = ("20261207_144227.webp", (0.107, 0.062, 0.971, 0.927))
STAGE = ("IMG_0027.webp", (0.390, 0.330, 0.975, 0.948))
TALK = ("20261207_170306.webp", (0.186, 0.155, 0.679, 1.0))
PUB = "IMG_0035.webp"

# The talk's slides, from the built Slidev deck next to the photos: the file
# written here, the slide's number in the deck, the click it is shot on, how
# long to let its animations settle (ms). The numbers are positions in
# the BUILT deck, which leaves out the slides marked `hide: true` in
# slides.md: un-hiding one shifts every number after it.
DECK = PICS.parent / "slides"
SLIDES = [
    ("slide_facets.webp", 5, 12, 3000),         # the diamond, all four beliefs named
    # slide 6, the paradox of fiction, is animated: see PARADOX
    ("slide_potentiality.webp", 14, 6, 3000),   # the hatched part above everyday reality
    ("slide_fakeart.webp", 17, 2, 3000),        # the extra AI penalty card
    ("slide_chain.webp", 18, 3, 3000),          # the three ontological chains
    # slide 21, the Bayesian brain, is animated too: see PRIORS
    ("slide_psychedelics.webp", 26, 4, 4000),   # prediction vs. data, with its three verdicts
]
SHOT = (1280, 720)  # exactly 16:9, or the deck letterboxes by a fraction of a pixel

# The paradox of fiction, animated: an animated WebP that plays like the slide
# (FictionParadox.vue in the deck): its three Mufasa clips in turn, each fading
# in over the last frame of the one before, and its two clicks, "we know" cut
# first and then "we feel". The loop is PARADOX_ROUNDS times round the clips,
# so it closes on the same crossfade it opens on; both links come back
# PARADOX_UNDO s before the end, with the slide's own going-back transition.
# Nothing is recorded in real time: every frame is set (each transition and
# each clip seeked to that moment) and then shot.
#
# Two things are not as on the slide, both measured (2026-12-09):
# - WebP and not GIF. A GIF of the same loop was 1.6 MB at 800px with a light
#   median on the clips, 2.8 MB at 880px without, and its palette turned the
#   red of "we feel" orange unless the slide had colours of its own; this is
#   ~0.5 MB at the full figure width, in full colour.
# - The screen's glow is held still, at PARADOX_GLOW of its 4.5 s cycle. Left
#   pulsing, lossy WebP re-encodes the dark gradient around the screen on every
#   step, and the patches show as stepped rectangles at 1:1, still visible at
#   quality 95 (1.2 MB). Held, it is encoded once and is clean.
PARADOX = ("slide_paradox.webp", 6)
PARADOX_ROUNDS = 2
PARADOX_CLICKS = (4.0, 8.5)  # s into the loop
PARADOX_UNDO = 0.45
PARADOX_FPS = 15             # the fastest clip's own rate; slower clips' repeats are merged
PARADOX_GLOW = 0.25          # halfway from rest to peak

# The Bayesian brain (the last click of IllusionGame.vue in the deck), animated:
# the prior's weight turns from strong to weak and back over its 8 s, and the
# expectation, the percept, their labels, the distance from reality and the
# dial all follow. The slide draws it on requestAnimationFrame, counting from
# the first frame after its drawing appears; here that frame is ours to give,
# so the slide is opened on the click before, requestAnimationFrame is held,
# the click is made, and every frame is then handed an exact time. One
# period, so the loop closes on itself.
#
# A GIF, unlike the paradox slide (2026-12-09): flat drawing on white is what
# a palette is good at, and lossy WebP is not. At the same 80 frames, WebP q86
# was 870 KB and left grey ghosts on the white card wherever a curve or a label
# had just been; lossless WebP was 3.4 MB. The GIF is ~1 MB.
#
# Its palette is seeded, not left to a quantiser. Octree alone had no light
# grey and painted the senses' fill in the expectation's lavender; median cut
# lost colours elsewhere. So the PRIORS_SEED most frequent colours go in first,
# exactly (the white, the slide's black, each fill), then octree's tones for
# the antialiased edges, up to PRIORS_COLOURS. **Seed colours must be spaced**
# (more than 8 levels apart): Pillow matches a pixel to the palette at 6 bits
# a channel, so with 251-254 also in it, the card's white came out 252.
# Mean error over the card 0.78 levels, against octree's 1.92.
PRIORS = ("slide_priors.gif", 21, 4)  # the file, the slide, the drawing's click
PRIORS_COLOURS = 64
PRIORS_SEED = 24
PRIORS_PERIOD = 8.0          # s: PRIOR.period in the component
# The frames are not evenly spaced in time but in the weight: the weight eases
# in and out (a cosine), so evenly spaced frames would crowd the slow ends and
# leave the fast middle steppy. A frame wherever the weight has moved by
# 1/PRIORS_STEPS of its range, or PRIORS_HOLD s has passed: 88 frames, 40 ms
# apart at the fastest (25 fps) and 150 ms at the ends.
PRIORS_STEPS = 40
PRIORS_HOLD = 0.15


def _priors_times():
    """The frames' times (s) in one period, and how long each is shown (ms)."""
    weight = lambda t: (1 + math.cos(2 * math.pi * t / PRIORS_PERIOD)) / 2
    times, t = [0.0], 0.0
    while True:
        lo, hi = t, min(t + PRIORS_HOLD, PRIORS_PERIOD)
        if abs(weight(hi) - weight(t)) > 1 / PRIORS_STEPS:
            for _ in range(60):  # bisect for the time the weight has moved one step
                mid = (lo + hi) / 2
                lo, hi = (lo, mid) if abs(weight(mid) - weight(t)) > 1 / PRIORS_STEPS else (mid, hi)
        t = hi
        if t >= PRIORS_PERIOD - 1e-9:
            break
        times.append(t)
    # centiseconds for a GIF, rounded on the running total so the loop keeps its length
    marks = [round(100 * t) for t in times] + [round(100 * PRIORS_PERIOD)]
    return times, [10 * (b - a) for a, b in zip(marks, marks[1:])]

# The hero: the deck's cover, whose title glitches twice in every 8 s (the
# `phase-*` keyframes in the deck's style.css: hard cuts, 8 to 48 ms apart).
# Each state between two cuts is one frame, held as long as the deck holds
# it, so the GIF is the animation and not a recording of it. HERO is the
# GIF's size.
#
# The slide is zoomed in, not shrunk onto a plate (2026-12-09, at Dominique's
# request: at 75% on a plate, the card showed a wide black margin all round).
# The BNA logo reaches 94.6% of the slide's width, so the slide, centred
# across, can grow to HERO_ZOOM of the frame before it nears the right edge.
# The logo row sits at the very bottom of the slide (its lowest edge HERO_LOGOS
# of the slide's height), and the slide is placed so that edge lands at
# HERO_LOGOS_AT of the frame: close to the bottom, because the card shows the
# whole frame and Dominique asked for little space under the logos.
#
# That only works with the post's "image_position": "center bottom". The
# reader's hero shows 77.4% of the height at full width, the middle by
# default (11.3% to 88.7%, measured), which would cut through logos this low;
# anchored to the bottom it shows 22.6% to 100%, and the title's top, at
# HERO_LOGOS_AT - (0.974 - 0.320) * HERO_ZOOM = 26%, is inside it. Move either
# and check both. The top of the slide, the dotted circle above the title, is
# what the frame crops; the strip under the slide's own bottom edge is
# HERO_PLATE, the slide's edge black, so it does not show.
HERO = (1120, 630)
HERO_ZOOM = 1.05
HERO_LOGOS = 0.974
HERO_LOGOS_AT = 0.95
HERO_PLATE = (5, 5, 7)
HERO_COLOURS = 96
HERO_MIN = 20  # ms: browsers play a GIF frame shorter than this at 100 ms

# The line-up: the day's talks in programme order, one row each: the time,
# the speaker's portrait, a name and a position, and the talk's title. Times
# and titles are the printed agenda's; the positions are the BNA speakers
# page's, shortened. The portraits are taken from that page, matched on the
# name: the one thing here that needs the network. A row is (time, name,
# position, tag, title).
#
# Two choices of Dominique's (2026-12-08). The agenda prints "Keynote:" before
# David Nutt's title; the tag is left off here. And the panel is not a
# speaker's row: Narender Ramnani chaired it, as he chaired the day, so he is
# not in the picture. A row with no name is a session of its own, drawn as a
# tinted band: its tag as a pill, its title under the pill, both centred on
# the band (`position` is not drawn).
SPEAKERS_URL = "https://www.bna.org.uk/events/festive-symposium-2026/speakers.html"
LINEUP_HEAD = ("BNA Festive Symposium 2026", "The Brain’s Construction of Reality · London, 7 December")
LINEUP = [
    ("10.35 – 11.20", "David Nutt", "Professor of Neuropsychopharmacology, Imperial College London",
     "", "Altered States of Consciousness: What Psychedelics Reveal About the Brain’s Construction of Reality"),
    ("11.20 – 11.55", "Aikaterini Fotopoulou", "Professor of Psychodynamic Neuroscience, University College London",
     "", "The embodied self: how interoception and the body shape our experience of reality"),
    ("11.55 – 12.30", "Nilli Lavie", "Professor of Psychology and Brain Sciences, University College London",
     "", "Attention, sensory gating and why the brain edits reality"),
    ("13.30 – 14.05", "Quinton Deeley", "Senior Lecturer and Consultant Neuropsychiatrist, King’s College London",
     "", "Hallucinations and delusions: understanding psychosis on a continuum"),
    ("14.05 – 14.40", "Christopher Timmermann", "Co-director, UCL Centre for Consciousness Research",
     "", "How short-acting psychedelics deconstruct and reconstruct the mind"),
    ("14.40 – 15.15", "", "",
     "Panel with all seven speakers", "What Can Altered States Teach Us About the Healthy Brain?"),
    ("16.00 – 16.35", "Julie Ji", "Associate Professor of Psychology, University of Plymouth",
     "", "Mental Imagery and the Emotional Imagination"),
    ("16.35 – 17.10", "Dominique Makowski", "Lecturer in Psychology, University of Sussex",
     "", "When Reality Bends: Illusions, Fiction & AI Beliefs"),
]
# The figure is set as a web page, 1040px wide, and shot at W: type sized for
# the 640px column it is read in (a name comes out near 15px there). It is a
# white card, like the talk's white slides. It was transparent first, the type
# sitting straight on the reader's panel, which is a gradient no painted plate
# can match; but type on transparency is type in the alpha plane too, and the
# file was 310 KB against 120. The colours are the reader's own: its text,
# its headings, its link teal, its caption grey.
LINEUP_WIDTH = 1040
LINEUP_CSS = """
html, body { margin: 0; background: #fff; }
.lineup { width: %dpx; box-sizing: border-box; padding: 26px 28px 10px; color: #3d3934;
          background: #fff; font-family: Georgia, "Times New Roman", serif; }
.row:last-child { border-bottom: 0; }
.head { display: flex; justify-content: space-between; align-items: baseline; gap: 20px;
        padding-bottom: 14px; border-bottom: 2px solid #1f241e;
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
.head b { font-size: 19px; letter-spacing: 0.1em; text-transform: uppercase; color: #1f241e; }
.head span { font-size: 17px; color: #8a857c; }
.row { display: grid; grid-template-columns: 124px 84px 300px minmax(0, 1fr); column-gap: 24px;
       align-items: center; padding: 14px 0; border-bottom: 1px solid rgba(31, 36, 30, 0.14); }
.time { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; font-size: 18px;
        font-variant-numeric: tabular-nums; white-space: nowrap; color: #17706f; }
.face { width: 84px; height: 84px; border-radius: 50%%; object-fit: cover; display: block; }
.who b { display: block; font-size: 25px; line-height: 1.15; color: #1f241e; }
.who span { display: block; margin-top: 5px; font-size: 16.5px; line-height: 1.3; color: #8a857c;
            font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
.talk { font-size: 22px; line-height: 1.3; font-style: italic; }
/* a session with no speaker of its own: a band in the reader's teal, a little
   wider than the rows so that its time stays in line with theirs. Its pill
   and, under it, its title are centred on the band, not on what is left of
   it beside the time: the third column is the time's, empty, on the other
   side. The rule above it goes: the band is the break */
.row.session { grid-template-columns: 124px minmax(0, 1fr) 124px; margin: 7px -16px; padding: 16px 16px 18px;
               border-bottom: 0; border-radius: 12px; background: rgba(51, 204, 204, 0.13); }
.row:has(+ .session) { border-bottom-color: transparent; }
.session .talk { font-size: 23px; color: #1f241e; text-align: center; }
.session .tag { display: block; width: max-content; margin: 0 auto 9px; padding: 3px 12px 4px;
                background: #17706f; border-color: #17706f; color: #fff; }
.tag { display: inline-block; margin-right: 9px; padding: 1px 9px 2px; border: 1px solid currentColor;
       border-radius: 99px; vertical-align: 2px; color: #17706f; font-style: normal; font-size: 13px;
       letter-spacing: 0.09em; text-transform: uppercase;
       font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
""" % LINEUP_WIDTH


def tile(name, box, size):
    """Crop a fraction box out of a photo, fill it to size, round its corners."""
    im = Image.open(PICS / name).convert("RGB")
    w, h = im.size
    l, t, r, b = box
    im = im.crop((round(l * w), round(t * h), round(r * w), round(b * h)))
    # cover: scale to fill, then centre-crop any remainder
    tw, th = size
    scale = max(tw / im.width, th / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    im = im.crop((x, y, x + tw, y + th)).convert("RGBA")
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, tw - 1, th - 1), RADIUS, fill=255)
    im.putalpha(mask)
    return im


def montage():
    left = 340
    right = W - left - GAP
    row1 = round(right / 2.16)                # the panel photo's own ratio
    row2 = 290
    half = (right - GAP) // 2
    height = row1 + GAP + row2
    out = Image.new("RGBA", (W, height), (0, 0, 0, 0))
    out.alpha_composite(tile(*VIEW, (left, height)), (0, 0))
    out.alpha_composite(tile(*PANEL, (right, row1)), (left + GAP, 0))
    out.alpha_composite(tile(*STAGE, (half, row2)), (left + GAP, row1 + GAP))
    out.alpha_composite(tile(*TALK, (right - half - GAP, row2)), (left + GAP + half + GAP, row1 + GAP))
    path = HERE / "montage.webp"
    out.save(path, quality=80, method=6)
    return path, out.size


def pub():
    im = Image.open(PICS / PUB).convert("RGB")
    im = im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)
    path = HERE / "pub.webp"
    im.save(path, quality=80, method=6)
    return path, im.size


LOGOS = HERE.parent.parent / "research" / "img"
SOFTWARE_W = 864   # shown at max-width 27rem in the post, doubled
SOFTWARE_HEX = 320  # cogmod's hex, tall; the wordmark is set to sit level with it
SOFTWARE_WORD = 160


def software():
    """Pyllusion's wordmark and cogmod's hex side by side, on transparency.

    Both come from the Research section's own copies, cropped to their content
    first so the gap between them is the one set here and not their margins."""
    word = Image.open(LOGOS / "logo-pyllusion.png").convert("RGBA")
    word = word.crop(word.getchannel("A").getbbox())
    word = word.resize((round(word.width * SOFTWARE_WORD / word.height), SOFTWARE_WORD), Image.LANCZOS)
    hexa = Image.open(LOGOS / "logo-cogmod.png").convert("RGBA")
    hexa = hexa.crop(hexa.getchannel("A").getbbox())
    hexa = hexa.resize((round(hexa.width * SOFTWARE_HEX / hexa.height), SOFTWARE_HEX), Image.LANCZOS)
    gap = SOFTWARE_W - word.width - hexa.width
    out = Image.new("RGBA", (SOFTWARE_W, SOFTWARE_HEX), (0, 0, 0, 0))
    out.alpha_composite(word, (0, (SOFTWARE_HEX - word.height) // 2))
    out.alpha_composite(hexa, (word.width + gap, 0))
    path = HERE / "software.webp"
    out.save(path, quality=88, method=6)
    return path, out.size


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def _serve_deck():
    """The built deck on a throwaway server: from file:// its module scripts
    are blocked and the page is blank. Returns the server and its URL."""
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Quiet, directory=str(DECK))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def _deck_tools(what):
    """Playwright, if it and the built deck are both there; else say so."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(f"{what}: skipped, Playwright is not installed")
        return None
    if not (DECK / "index.html").exists():
        print(f"{what}: skipped, no built deck in {DECK}")
        return None
    return sync_playwright


# Every cut of the cover's glitch, as fractions of its cycle, and the cycle's length
_HERO_CUTS = """() => {
    const phase = document.getAnimations().filter((a) => (a.animationName || "").startsWith("phase-"))
    const cuts = new Set([0])
    phase.forEach((a) => a.effect.getKeyframes().forEach((k) => cuts.add(k.computedOffset)))
    return { cuts: [...cuts].sort((a, b) => a - b), cycle: phase[0].effect.getComputedTiming().duration }
}"""
# Hold the glitch at one moment of its cycle (ms), and the title's slow
# breathing at its start: it turns in 7 s against the glitch's 8, so the two
# only line up again after 56
_HERO_SEEK = """(time) => {
    document.getAnimations().forEach((a) => {
        const name = a.animationName || ""
        if (name.startsWith("phase-")) { a.pause(); a.currentTime = time }
        else if (name === "rebel-fringe") { a.pause(); a.currentTime = 0 }
    })
    return new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
}"""


def hero():
    """The cover slide as a GIF: steady, with the title's two glitches per cycle."""
    sync_playwright = _deck_tools("hero")
    if not sync_playwright:
        return []
    server, url = _serve_deck()
    slide = (round(HERO[0] * HERO_ZOOM), round(HERO[1] * HERO_ZOOM))
    at = ((HERO[0] - slide[0]) // 2, round(HERO[1] * (HERO_LOGOS_AT - HERO_LOGOS * HERO_ZOOM)))
    shots = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(
                viewport={"width": SHOT[0], "height": SHOT[1]}, device_scale_factor=2
            ).new_page()
            page.goto(f"{url}#/1", wait_until="networkidle")
            page.wait_for_timeout(1500)
            timing = page.evaluate(_HERO_CUTS)
            cuts, cycle = timing["cuts"], timing["cycle"]
            for start, end in zip(cuts, cuts[1:] + [1]):
                page.evaluate(_HERO_SEEK, start * cycle + 2)  # just past the cut
                shots.append((page.screenshot(), (end - start) * cycle))
            browser.close()
    finally:
        server.shutdown()

    # A state too short for a GIF frame gives its time to the one before it
    states = []
    for shot, ms in shots:
        if states and ms < HERO_MIN * 0.75:
            states[-1][1] += ms
        else:
            states.append([shot, ms])
    frames, delays = [], []
    for shot, ms in states:
        im = Image.open(io.BytesIO(shot)).convert("RGB").resize(slide, Image.LANCZOS)
        plate = Image.new("RGB", HERO, HERO_PLATE)
        plate.paste(im, at)  # off the frame at the top and both sides: cropped
        frames.append(plate)
        delays.append(max(HERO_MIN, round(ms / 10) * 10))

    # One palette for every frame, taken from all of them at once: the reds
    # and blues of the glitch are not in the steady frame
    sheet = Image.new("RGB", (HERO[0], HERO[1] * len(frames)))
    for i, frame in enumerate(frames):
        sheet.paste(frame, (0, HERO[1] * i))
    palette = sheet.quantize(HERO_COLOURS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    path = HERE / "featured.gif"
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=delays, loop=0, optimize=False)
    print(f"hero: {len(frames)} frames, {sum(delays) / 1000:.1f} s loop")
    return [(path, HERO)]


def slides():
    """Shoot SLIDES from the built deck, at twice the figure width, and scale down.

    Its two presenter's markers, the slide number and the progress line, are
    hidden.
    """
    sync_playwright = _deck_tools("slides")
    if not sync_playwright:
        return []
    server, url = _serve_deck()
    size = (W, round(W * SHOT[1] / SHOT[0]))
    made = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(
                viewport={"width": SHOT[0], "height": SHOT[1]}, device_scale_factor=2
            ).new_page()
            for name, number, click, wait in SLIDES:
                page.goto("about:blank")  # a fresh load, so every animation starts over
                page.goto(f"{url}#/{number}?clicks={click}", wait_until="networkidle")
                page.add_style_tag(content=".slide-number, .progress-line { display: none !important }")
                page.wait_for_timeout(wait)
                # Stop whatever the slide draws frame by frame, and let the last
                # frame land: shot while a loop was running, the Bayesian brain
                # once came out with two of its labels half painted in the
                # wrong place.
                page.evaluate("window.requestAnimationFrame = () => 0")
                page.wait_for_timeout(400)
                im = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
                im = im.resize(size, Image.LANCZOS)
                path = HERE / name
                im.save(path, quality=86, method=6)
                made.append((path, im.size))
            browser.close()
    finally:
        server.shutdown()
    return made


# Before the deck loads: the clips never play by themselves, and the slide never
# hears one end, so it cannot move on to the next clip behind our back.
_PARADOX_INIT = """
HTMLMediaElement.prototype.play = function () { return Promise.resolve() }
const _add = EventTarget.prototype.addEventListener
EventTarget.prototype.addEventListener = function (type, ...rest) {
    if (type === "ended" && this instanceof HTMLMediaElement) return
    return _add.call(this, type, ...rest)
}
"""
_FRAME = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"
# Show clip i (the slide's own `on` class, so its own 0.6 s crossfade runs)
_PARADOX_SHOW = """(i) => document.querySelectorAll(".paradox-screen video")
    .forEach((v, j) => v.classList.toggle("on", j === i))"""
# Every animation that has appeared since the last call starts at `start` (s)
_PARADOX_TRACK = """(start) => {
    const p = (window.__paradox ||= { known: new Set(), tracked: new Map() })
    for (const a of document.getAnimations()) {
        if (p.known.has(a)) continue
        p.known.add(a)
        if (a.effect.getComputedTiming().iterations === Infinity) continue  // the glow: seeked on its own
        if (start === null) { a.finish(); continue }  // the warm-up: land at once
        a.pause()
        p.tracked.set(a, start)
    }
}"""
# Set the slide to time t (s): each transition to its own time since it
# started, each endless animation (the glow) to `glow` of its cycle, and the
# clips that show to their frames
_PARADOX_SEEK = """async ({ t, glow, clips }) => {
    const p = window.__paradox
    for (const a of document.getAnimations()) {
        if (p.tracked.has(a)) { a.currentTime = Math.max(0, (t - p.tracked.get(a)) * 1000); continue }
        const d = a.effect.getComputedTiming().duration
        if (a.effect.getComputedTiming().iterations !== Infinity || !d) continue
        a.pause()
        a.currentTime = glow * d
    }
    const videos = [...document.querySelectorAll(".paradox-screen video")]
    await Promise.all(Object.entries(clips).map(([i, time]) => new Promise((done) => {
        const v = videos[i]
        if (Math.abs(v.currentTime - time) < 1e-4) return done()
        v.addEventListener("seeked", done, { once: true })
        v.currentTime = time
    })))
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
}"""


def _paradox_shots(sync_playwright):
    """Every frame of the loop, as screenshots of the slide set to that moment."""
    number = PARADOX[1]
    server, url = _serve_deck()
    shots = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": SHOT[0], "height": SHOT[1]})
            context.add_init_script(_PARADOX_INIT)
            page = context.new_page()
            # not "networkidle": with the clips held paused, their loads never settle
            page.goto(f"{url}#/{number}?clicks=0", wait_until="load")
            page.add_style_tag(content=".slide-number, .progress-line { display: none !important }")
            page.wait_for_function(
                "[...document.querySelectorAll('.paradox-screen video')].every((v) => v.readyState >= 2)"
            )
            page.wait_for_timeout(1500)
            durations = page.evaluate(
                "[...document.querySelectorAll('.paradox-screen video')].map((v) => v.duration)"
            )
            last = len(durations) - 1
            round_ = sum(durations)
            loop = PARADOX_ROUNDS * round_

            # The clips' schedule: when each one comes on, round after round
            starts, s = [], 0.0
            while s < loop - 1e-6:
                for i, d in enumerate(durations):
                    starts.append((s, i))
                    s += d
            events = [(s, "clip", i) for s, i in starts]
            events += [(t, "key", "ArrowRight") for t in PARADOX_CLICKS]
            events.append((loop - PARADOX_UNDO, "key", "ArrowLeft"))
            events.sort(key=lambda e: e[0])

            # Warm-up: the last clip on and landed, so the loop opens on the
            # same crossfade it closes on
            page.evaluate(_PARADOX_SHOW, last)
            page.evaluate(_FRAME)
            page.evaluate(_PARADOX_TRACK, None)

            n = round(loop * PARADOX_FPS)
            pending = list(events)
            for k in range(n):
                t = k / PARADOX_FPS
                while pending and pending[0][0] <= t + 1e-9:
                    start, kind, arg = pending.pop(0)
                    if kind == "clip":
                        page.evaluate(_PARADOX_SHOW, arg)
                    elif arg == "ArrowLeft":  # both links back at once, as going back two clicks
                        page.keyboard.press(arg)
                        page.keyboard.press(arg)
                    else:
                        page.keyboard.press(arg)
                    page.evaluate(_FRAME)
                    page.evaluate(_PARADOX_TRACK, start)
                # The clip on, from its start; the one before it, on its last
                # frame for as long as it is still fading out
                j = max(i for i, (s, _) in enumerate(starts) if s <= t + 1e-9)
                s, on = starts[j]
                clips = {on: min(t - s + 0.001, durations[on] - 0.001)}
                prev = (on - 1) % len(durations)
                if t - s < 0.7:
                    clips[prev] = durations[prev] - 0.001
                clips = {str(i): time for i, time in clips.items()}  # a JS object's keys are strings
                page.evaluate(_PARADOX_SEEK, {"t": t, "glow": PARADOX_GLOW, "clips": clips})
                shots.append(page.screenshot())
            browser.close()
    finally:
        server.shutdown()
    return shots


def paradox():
    """The paradox of fiction slide, animated, playing as it did in the talk."""
    sync_playwright = _deck_tools("paradox")
    if not sync_playwright:
        return []
    shots = _paradox_shots(sync_playwright)
    size = (W, round(W * SHOT[1] / SHOT[0]))
    frames = [Image.open(io.BytesIO(s)).convert("RGB").resize(size, Image.LANCZOS) for s in shots]
    # Milliseconds, rounded on the running total so the loop keeps its length
    marks = [round(k * 1000 / PARADOX_FPS) for k in range(len(frames) + 1)]
    delays = [b - a for a, b in zip(marks, marks[1:])]
    path = HERE / PARADOX[0]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=delays, loop=0,
                   quality=86, method=6, minimize_size=True)
    print(f"paradox: {len(frames)} frames set, {sum(delays) / 1000:.1f} s loop")
    return [(path, size)]


# Before the deck loads: requestAnimationFrame as usual until __rafHold(),
# then a queue that runs only when __rafStep(time) is called, with that time
_RAF_HOLD = """
(() => {
    const real = window.requestAnimationFrame.bind(window)
    const realCancel = window.cancelAnimationFrame.bind(window)
    const queue = new Map()
    let held = false, next = 1e6
    window.requestAnimationFrame = (cb) => {
        if (!held) return real(cb)
        queue.set(next, cb)
        return next++
    }
    window.cancelAnimationFrame = (id) => { if (!queue.delete(id)) realCancel(id) }
    window.__rafHold = () => { held = true }
    window.__rafStep = async (time) => {
        const due = [...queue.values()]
        queue.clear()
        due.forEach((cb) => cb(time))
        await new Promise((done) => setTimeout(done, 0))  // Vue patches the DOM
    }
})()
"""


def _priors_shots(sync_playwright):
    """Every frame of one period, the slide's clock handed each frame's time."""
    name, number, click = PRIORS
    server, url = _serve_deck()
    shots = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(
                viewport={"width": SHOT[0], "height": SHOT[1]}, device_scale_factor=2
            )
            context.add_init_script(_RAF_HOLD)
            page = context.new_page()
            page.goto(f"{url}#/{number}?clicks={click - 1}", wait_until="networkidle")
            page.add_style_tag(content=".slide-number, .progress-line { display: none !important }")
            page.wait_for_timeout(2000)
            page.evaluate("window.__rafHold()")
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(1500)  # the card's 0.25 s delay and 0.6 s fade run on their own
            start = 1000  # ms: the slide's clock starts at its first frame, so at 0 here
            for t in _priors_times()[0]:
                page.evaluate("(time) => window.__rafStep(time)", start + 1000 * t)
                shots.append(page.screenshot())
            browser.close()
    finally:
        server.shutdown()
    return shots


def priors():
    """The Bayesian brain, its prior's weight turning as it did in the talk."""
    sync_playwright = _deck_tools("priors")
    if not sync_playwright:
        return []
    shots = _priors_shots(sync_playwright)
    size = (W, round(W * SHOT[1] / SHOT[0]))
    frames = [Image.open(io.BytesIO(s)).convert("RGB").resize(size, Image.LANCZOS) for s in shots]
    # One palette for every frame (see PRIORS_SEED), no dither
    sample = frames[:: max(1, len(frames) // 15)]
    sheet = Image.new("RGB", (size[0], size[1] * len(sample)))
    for i, frame in enumerate(sample):
        sheet.paste(frame, (0, size[1] * i))
    apart = lambda c, chosen, gap: all(max(abs(a - b) for a, b in zip(c, d)) > gap for d in chosen)
    chosen = []
    for _, c in sorted(sheet.getcolors(1 << 24), reverse=True):
        if apart(c, chosen, 8):
            chosen.append(c)
            if len(chosen) == PRIORS_SEED:
                break
    tones = sheet.quantize(PRIORS_COLOURS, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    tones = tones.getpalette()[: 3 * PRIORS_COLOURS]
    for i in range(0, len(tones), 3):
        c = tuple(tones[i : i + 3])
        if len(chosen) < PRIORS_COLOURS and apart(c, chosen, 4):
            chosen.append(c)
    flat = [v for c in chosen for v in c]
    palette = Image.new("P", (1, 1))
    palette.putpalette(flat + [0] * (768 - len(flat)))
    frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    delays = _priors_times()[1]
    path = HERE / PRIORS[0]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=delays, loop=0, optimize=False)
    print(f"priors: {len(frames)} frames, {sum(delays) / 1000:.1f} s loop")
    return [(path, size)]


def lineup():
    """Set the day's programme as a figure, with the portraits from the BNA's page.

    The consent script is blocked rather than answered: no banner over the
    page, and none of the trackers it would have gated.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("lineup: skipped, Playwright is not installed")
        return []
    esc = html.escape
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(
                viewport={"width": 1000, "height": 1000}, device_scale_factor=2
            ).new_page()
            page.route("**/*cookiebot*/**", lambda route: route.abort())
            page.goto(SPEAKERS_URL, wait_until="networkidle")
            faces = {}
            # the grid's own portraits: each speaker's pop-up holds a second, hidden one
            for img in page.locator(".event-speaker-grid img.profile-image").all():
                if img.is_visible():
                    # the page writes five of its eight names with two spaces
                    name = " ".join(img.get_attribute("alt").split())
                    faces[name] = base64.b64encode(img.screenshot()).decode()
            missing = [row[1] for row in LINEUP if row[1] and row[1] not in faces]
            if missing:
                raise RuntimeError(f"no portrait on the BNA's page for {', '.join(missing)}")

            rows = ""
            for time, name, position, tag, title in LINEUP:
                label = f'<span class="tag">{esc(tag)}</span>' if tag else ""
                if not name:  # a session of its own, not a speaker's
                    rows += (
                        f'<div class="row session"><div class="time">{esc(time)}</div>'
                        f'<div class="talk">{label}{esc(title)}</div></div>'
                    )
                    continue
                rows += (
                    f'<div class="row"><div class="time">{esc(time)}</div>'
                    f'<img class="face" src="data:image/png;base64,{faces[name]}">'
                    f'<div class="who"><b>{esc(name)}</b><span>{esc(position)}</span></div>'
                    f'<div class="talk">{label}{esc(title)}</div></div>'
                )
            page.goto("about:blank")
            page.set_viewport_size({"width": LINEUP_WIDTH, "height": 1000})
            page.set_content(
                f"<style>{LINEUP_CSS}</style><div class='lineup'><div class='head'>"
                f"<b>{esc(LINEUP_HEAD[0])}</b><span>{esc(LINEUP_HEAD[1])}</span></div>{rows}</div>"
            )
            shot = page.locator(".lineup").screenshot()
            browser.close()
    except Exception as error:  # the page is the BNA's, and will not be there for ever
        print(f"lineup: skipped, {str(error).splitlines()[0]}")
        return []
    im = Image.open(io.BytesIO(shot)).convert("RGB")
    im = im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)
    path = HERE / "lineup.webp"
    im.save(path, quality=86, method=6)
    return [(path, im.size)]


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for path, size in (montage(), pub(), software(), *hero(), *slides(), *paradox(), *priors(), *lineup()):
        print(f"{path.name}: {size[0]}×{size[1]}, {path.stat().st_size // 1024} KB")
