#!/usr/bin/env python3
"""One image: a cat working the night shift at a convenience store.

Pure-stdlib procedural illustration. A small signed-distance rasterizer
(ellipses, rounded rects, capsules, polygons, a 5x7 bitmap font) paints a
1024x1024 scene into a pixel buffer, which is written as a PNG with zlib.
Deterministic: the only randomness is a seeded generator for shelf stock.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
buf = bytearray(W * H * 3)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (int(lerp(c1[0], c2[0], t)), int(lerp(c1[1], c2[1], t)),
            int(lerp(c1[2], c2[2], t)))


def blend(x, y, col, a):
    if a <= 0.0 or x < 0 or x >= W or y < 0 or y >= H:
        return
    i = (y * W + x) * 3
    if a >= 0.995:
        buf[i] = col[0]
        buf[i + 1] = col[1]
        buf[i + 2] = col[2]
    else:
        ia = 1.0 - a
        buf[i] = int(buf[i] * ia + col[0] * a)
        buf[i + 1] = int(buf[i + 1] * ia + col[1] * a)
        buf[i + 2] = int(buf[i + 2] * ia + col[2] * a)


def fill_rect(x0, y0, x1, y1, col, a=1.0):
    x0 = max(0, int(x0)); y0 = max(0, int(y0))
    x1 = min(W, int(x1)); y1 = min(H, int(y1))
    if x1 <= x0 or y1 <= y0:
        return
    if a >= 0.995:
        row = bytes(col) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * W + x0) * 3
            buf[i:i + len(row)] = row
    else:
        for y in range(y0, y1):
            for x in range(x0, x1):
                blend(x, y, col, a)


def vgrad(x0, y0, x1, y1, top, bot):
    x0 = max(0, int(x0)); x1 = min(W, int(x1))
    y0 = max(0, int(y0)); y1 = min(H, int(y1))
    span = max(1, y1 - y0 - 1)
    for y in range(y0, y1):
        col = mix(top, bot, (y - y0) / span)
        row = bytes(col) * (x1 - x0)
        i = (y * W + x0) * 3
        buf[i:i + len(row)] = row


def ellipse(cx, cy, rx, ry, col, a=1.0, grad_to=None):
    x0 = max(0, int(cx - rx - 2)); x1 = min(W - 1, int(cx + rx + 2))
    y0 = max(0, int(cy - ry - 2)); y1 = min(H - 1, int(cy + ry + 2))
    aa = min(rx, ry) * 0.9
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        t = clamp((y - (cy - ry)) / (2.0 * ry))
        c = mix(col, grad_to, t) if grad_to else col
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            d = math.sqrt(dx * dx + dy * dy)
            cov = clamp((1.0 - d) * aa + 0.5)
            if cov > 0.0:
                blend(x, y, c, a * cov)


def glow(cx, cy, rx, ry, col, a):
    """Radial falloff ellipse: warm light / soft shadow."""
    x0 = max(0, int(cx - rx)); x1 = min(W - 1, int(cx + rx))
    y0 = max(0, int(cy - ry)); y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            d2 = dx * dx + dy * dy
            if d2 < 1.0:
                blend(x, y, col, a * (1.0 - d2) ** 1.5)


def rrect(x0, y0, x1, y1, r, col, a=1.0, grad_to=None):
    cx = (x0 + x1) / 2.0; cy = (y0 + y1) / 2.0
    hw = (x1 - x0) / 2.0; hh = (y1 - y0) / 2.0
    r = min(r, hw, hh)
    for y in range(max(0, int(y0) - 2), min(H - 1, int(y1) + 2) + 1):
        qy = abs(y - cy) - (hh - r)
        t = clamp((y - y0) / max(1.0, y1 - y0))
        c = mix(col, grad_to, t) if grad_to else col
        for x in range(max(0, int(x0) - 2), min(W - 1, int(x1) + 2) + 1):
            qx = abs(x - cx) - (hw - r)
            ox = max(qx, 0.0); oy = max(qy, 0.0)
            sdf = math.hypot(ox, oy) + min(max(qx, qy), 0.0) - r
            cov = clamp(0.5 - sdf)
            if cov > 0.0:
                blend(x, y, c, a * cov)


def capsule(x1, y1, x2, y2, width, col, a=1.0):
    r = width / 2.0
    minx = max(0, int(min(x1, x2) - r - 2)); maxx = min(W - 1, int(max(x1, x2) + r + 2))
    miny = max(0, int(min(y1, y2) - r - 2)); maxy = min(H - 1, int(max(y1, y2) + r + 2))
    vx = x2 - x1; vy = y2 - y1
    vv = vx * vx + vy * vy or 1.0
    for y in range(miny, maxy + 1):
        for x in range(minx, maxx + 1):
            t = clamp(((x - x1) * vx + (y - y1) * vy) / vv)
            px = x1 + vx * t; py = y1 + vy * t
            d = math.hypot(x - px, y - py)
            cov = clamp(0.5 - (d - r))
            if cov > 0.0:
                blend(x, y, col, a * cov)


def poly(points, col, a=1.0, grad_to=None):
    xs = [p[0] for p in points]; ys = [p[1] for p in points]
    minx = max(0, int(min(xs)) - 2); maxx = min(W - 1, int(max(xs)) + 2)
    miny = max(0, int(min(ys)) - 2); maxy = min(H - 1, int(max(ys)) + 2)
    n = len(points)
    span = max(1.0, max(ys) - min(ys))
    for y in range(miny, maxy + 1):
        t = clamp((y - min(ys)) / span)
        c = mix(col, grad_to, t) if grad_to else col
        for x in range(minx, maxx + 1):
            inside = False
            dmin = 1e9
            j = n - 1
            for i in range(n):
                xi, yi = points[i]; xj, yj = points[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    inside = not inside
                vx = xj - xi; vy = yj - yi
                vv = vx * vx + vy * vy or 1.0
                tt = clamp(((x - xi) * vx + (y - yi) * vy) / vv)
                d = math.hypot(x - (xi + vx * tt), y - (yi + vy * tt))
                if d < dmin:
                    dmin = d
                j = i
            cov = clamp(0.5 + dmin) if inside else clamp(0.5 - dmin)
            if cov > 0.0:
                blend(x, y, c, a * cov)


def arc(cx, cy, rx, ry, a0, a1, width, col, a=1.0, steps=40):
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
        if prev:
            capsule(prev[0], prev[1], p[0], p[1], width, col, a)
        prev = p


# ---- 5x7 bitmap font -------------------------------------------------------
FONT = {
    'A': ".###./#...#/#...#/#####/#...#/#...#/#...#",
    'B': "####./#...#/#...#/####./#...#/#...#/####.",
    'C': ".####/#..../#..../#..../#..../#..../.####",
    'D': "####./#...#/#...#/#...#/#...#/#...#/####.",
    'E': "#####/#..../#..../####./#..../#..../#####",
    'F': "#####/#..../#..../####./#..../#..../#....",
    'G': ".####/#..../#..../#.###/#...#/#...#/.###.",
    'H': "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    'I': "#####/..#../..#../..#../..#../..#../#####",
    'J': "..###/...#./...#./...#./...#./#..#./.##..",
    'K': "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    'L': "#..../#..../#..../#..../#..../#..../#####",
    'M': "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    'N': "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    'O': ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    'P': "####./#...#/#...#/####./#..../#..../#....",
    'Q': ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    'R': "####./#...#/#...#/####./#.#../#..#./#...#",
    'S': ".####/#..../#..../.###./....#/....#/####.",
    'T': "#####/..#../..#../..#../..#../..#../..#..",
    'U': "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    'V': "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    'W': "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    'X': "#...#/.#.#./..#../..#../..#../.#.#./#...#",
    'Y': "#...#/#...#/.#.#./..#../..#../..#../..#..",
    'Z': "#####/....#/...#./..#../.#.../#..../#####",
    '0': ".###./#..##/#.#.#/##..#/#...#/#...#/.###.",
    '1': "..#../.##../..#../..#../..#../..#../#####",
    '2': ".###./#...#/....#/...#./..#../.#.../#####",
    '3': "####./....#/....#/.###./....#/....#/####.",
    '4': "...#./..##./.#.#./#..#./#####/...#./...#.",
    '5': "#####/#..../####./....#/....#/#...#/.###.",
    '6': ".###./#..../#..../####./#...#/#...#/.###.",
    '7': "#####/....#/...#./..#../..#../..#../..#..",
    '8': ".###./#...#/#...#/.###./#...#/#...#/.###.",
    '9': ".###./#...#/#...#/.####/....#/....#/.###.",
    '.': "...../...../...../...../...../.##../.##..",
    ':': "...../.##../.##../...../.##../.##../.....",
    '$': "..#../.####/#.#../.###./..#.#/####./..#..",
    '-': "...../...../...../#####/...../...../.....",
    '!': "..#../..#../..#../..#../..#../...../..#..",
    '?': ".###./#...#/....#/...#./..#../...../..#..",
    '/': "....#/....#/...#./..#../.#.../#..../#....",
    ' ': "...../...../...../...../...../...../.....",
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def text(x, y, s, scale, col, a=1.0):
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' ']).split('/')
        for row_i, row in enumerate(glyph):
            for col_i, px in enumerate(row):
                if px == '#':
                    fill_rect(x + col_i * scale, y + row_i * scale,
                              x + (col_i + 1) * scale, y + (row_i + 1) * scale,
                              col, a)
        x += 6 * scale


def text_c(cx, y, s, scale, col, a=1.0):
    text(cx - text_width(s, scale) // 2, y, s, scale, col, a)


def paw_print(cx, cy, s, col, a=1.0):
    ellipse(cx, cy + 0.35 * s, 0.62 * s, 0.48 * s, col, a)
    for dx, dy in ((-0.72, -0.28), (-0.25, -0.55), (0.25, -0.55), (0.72, -0.28)):
        ellipse(cx + dx * s, cy + dy * s, 0.24 * s, 0.32 * s, col, a)


# ---- palette ---------------------------------------------------------------
INK = (38, 32, 40)
CREAM = (255, 243, 219)
FUR = (244, 154, 62)
FUR_LIGHT = (255, 190, 102)
FUR_DARK = (203, 106, 38)
TEAL = (17, 105, 110)
TEAL_DARK = (10, 66, 76)
TEAL_LIGHT = (38, 150, 148)
PINK = (244, 130, 145)
RED = (232, 64, 72)

rng = random.Random(20261222)

# ---- room: wall, ceiling lights -------------------------------------------
vgrad(0, 0, W, 700, (16, 44, 62), (28, 92, 96))
vgrad(0, 0, W, 86, (10, 30, 46), (18, 52, 70))
for lx in (300, 700):
    glow(lx, 92, 300, 150, (255, 214, 140), 0.30)
    rrect(lx - 150, 30, lx + 150, 58, 14, (255, 238, 196), grad_to=(255, 206, 130))
    rrect(lx - 150, 30, lx + 150, 58, 14, (255, 255, 255), a=0.0)
glow(512, 330, 620, 430, (255, 196, 110), 0.16)

# neon OPEN 24H sign, top left
rrect(44, 96, 344, 168, 18, (14, 26, 48), grad_to=(24, 40, 70))
rrect(44, 96, 344, 168, 18, (255, 92, 140), a=0.0)
arc(0, 0, 1, 1, 0, 0, 1, INK, a=0.0)  # no-op keeps arc warm in profile
for (x0, y0, x1, y1) in ((56, 108, 332, 108), (56, 156, 332, 156),
                         (56, 108, 56, 156), (332, 108, 332, 156)):
    capsule(x0, y0, x1, y1, 5, (255, 110, 160), 0.95)
glow(194, 132, 190, 70, (255, 80, 140), 0.22)
text_c(194, 114, "OPEN 24H", 5, (255, 190, 215))

# wall clock showing 3:00, top right
ellipse(898, 132, 66, 66, (12, 30, 44))
ellipse(898, 132, 58, 58, (250, 246, 232), grad_to=(226, 216, 196))
for k in range(12):
    ang = k * math.pi / 6
    capsule(898 + 46 * math.sin(ang), 132 - 46 * math.cos(ang),
            898 + 53 * math.sin(ang), 132 - 53 * math.cos(ang), 4, INK)
capsule(898, 132, 898, 92, 7, INK)          # minute hand up
capsule(898, 132, 934, 132, 9, INK)         # hour hand on 3
ellipse(898, 132, 8, 8, RED)

# employee-of-the-month frame, top centre-right
rrect(596, 92, 742, 172, 8, (92, 58, 34), grad_to=(66, 40, 24))
rrect(606, 102, 732, 162, 6, (255, 240, 205))
ellipse(644, 134, 24, 21, FUR)
poly([(626, 122), (630, 102), (644, 116)], FUR)
poly([(662, 122), (658, 102), (644, 116)], FUR)
ellipse(636, 132, 3, 4, INK); ellipse(652, 132, 3, 4, INK)
text(682, 112, "BEST", 2, (120, 80, 40))
text(682, 130, "STAFF", 2, (120, 80, 40))

# ---- back shelves full of stock -------------------------------------------
rrect(30, 196, 994, 656, 14, (24, 58, 66), grad_to=(16, 42, 52))
SNACK = [(238, 84, 72), (250, 176, 52), (86, 178, 120), (70, 140, 220),
         (168, 96, 220), (240, 110, 170), (250, 214, 80), (90, 200, 205)]
for row, base in enumerate((330, 462, 594)):
    x = 52
    while x < 930:
        kind = rng.randrange(3)
        col = SNACK[rng.randrange(len(SNACK))]
        w = rng.choice((44, 50, 56))
        h = rng.choice((86, 98, 110))
        if kind == 0:      # snack packet
            rrect(x, base - h, x + w, base, 7, col,
                  grad_to=mix(col, (0, 0, 0), 0.28))
            fill_rect(x + 3, base - h + 4, x + w - 3, base - h + 14,
                      mix(col, (255, 255, 255), 0.45))
            ellipse(x + w / 2, base - h / 2, w * 0.30, h * 0.24,
                    (255, 250, 235), 0.92)
            ellipse(x + w / 2, base - h / 2, w * 0.16, h * 0.13, col)
        elif kind == 1:    # can
            rrect(x + 6, base - h + 10, x + w - 6, base, 6, col,
                  grad_to=mix(col, (0, 0, 0), 0.32))
            ellipse(x + w / 2, base - h + 10, (w - 12) / 2, 8,
                    (214, 220, 226))
            fill_rect(x + 6, base - h * 0.62, x + w - 6, base - h * 0.40,
                      (255, 250, 235), 0.9)
        else:              # bottle
            rrect(x + 4, base - h + 26, x + w - 4, base, 10, col,
                  grad_to=mix(col, (0, 0, 0), 0.30))
            fill_rect(x + w / 2 - 8, base - h + 8, x + w / 2 + 8,
                      base - h + 30, mix(col, (0, 0, 0), 0.15))
            rrect(x + w / 2 - 10, base - h, x + w / 2 + 10, base - h + 12,
                  3, (250, 246, 235))
            rrect(x + 10, base - h * 0.55, x + w - 10, base - h * 0.25,
                  5, (255, 250, 235), 0.92)
        x += w + 14
    rrect(38, base, 986, base + 16, 6, (226, 196, 150),
          grad_to=(178, 144, 100))
    fill_rect(38, base + 16, 986, base + 22, (10, 34, 44), 0.55)
text(66, 206, "SNACKS", 3, (255, 224, 150))
text(856, 206, "DRINKS", 3, (170, 235, 230))

# ---- cat: tail, body, uniform ---------------------------------------------
tail_pts = [(285, 690), (232, 610), (208, 520), (222, 452), (268, 418)]
for i in range(len(tail_pts) - 1):
    capsule(tail_pts[i][0], tail_pts[i][1], tail_pts[i + 1][0],
            tail_pts[i + 1][1], 46, FUR)
for (tx, ty) in ((228, 565), (214, 500), (232, 440)):
    capsule(tx - 20, ty + 8, tx + 20, ty - 8, 13, FUR_DARK, 0.85)
ellipse(270, 417, 19, 19, FUR_LIGHT)

ellipse(475, 700, 218, 185, FUR, grad_to=FUR_DARK)          # torso fur
ellipse(475, 700, 150, 150, CREAM)                          # chest
poly([(392, 578), (558, 578), (612, 740), (338, 740)], TEAL,
     grad_to=TEAL_DARK)                                     # apron
capsule(408, 585, 442, 520, 26, TEAL)                       # straps
capsule(542, 585, 508, 520, 26, TEAL)
poly([(438, 578), (512, 578), (475, 626)], CREAM)           # shirt V
rrect(430, 660, 520, 716, 10, TEAL_DARK)                    # pocket
paw_print(475, 686, 17, (255, 224, 150))

# ---- cat head --------------------------------------------------------------
poly([(322, 340), (348, 158), (458, 262)], FUR, grad_to=FUR_DARK)   # ears
poly([(628, 340), (602, 158), (492, 262)], FUR, grad_to=FUR_DARK)
poly([(348, 318), (364, 202), (430, 268)], PINK)
poly([(602, 318), (586, 202), (520, 268)], PINK)
ellipse(475, 408, 192, 172, FUR_LIGHT, grad_to=FUR)                  # head
ellipse(475, 470, 150, 110, FUR, a=0.35)
for sx in (-58, 0, 58):                                              # brow stripes
    capsule(475 + sx, 318, 475 + sx, 352, 13, FUR_DARK, 0.8)
for sgn in (-1, 1):                                                  # cheek stripes
    capsule(475 + sgn * 168, 452, 475 + sgn * 126, 462, 11, FUR_DARK, 0.75)
    capsule(475 + sgn * 162, 492, 475 + sgn * 124, 494, 11, FUR_DARK, 0.75)

# staff cap between the ears
ellipse(475, 262, 132, 78, TEAL_LIGHT, grad_to=TEAL_DARK)
ellipse(475, 330, 158, 30, TEAL_DARK, grad_to=(8, 48, 58))
ellipse(475, 322, 158, 26, TEAL)
paw_print(475, 272, 26, (255, 224, 150))

# tired professional face
ellipse(475, 528, 98, 64, CREAM)                                     # muzzle
for sgn in (-1, 1):
    ex = 475 + sgn * 82
    ellipse(ex, 438, 44, 50, (255, 252, 240))                        # eye white
    ellipse(ex, 442, 36, 44, (245, 166, 35), grad_to=(205, 110, 20)) # amber iris
    ellipse(ex + 13, 446, 15, 30, INK)                               # pupil, side-eye
    ellipse(ex + 18, 430, 7, 10, (255, 255, 255))
    ellipse(ex, 408, 47, 34, FUR)                                    # heavy upper lid
    arc(ex, 424, 44, 30, math.pi * 1.08, math.pi * 1.92, 7, FUR_DARK)
    arc(ex, 486, 36, 16, math.pi * 0.15, math.pi * 0.85, 5,
        FUR_DARK, a=0.55)                                            # eye bag
    capsule(ex - 38, 382, ex + 38, 388, 9, FUR_DARK, 0.9)            # flat brow
    ellipse(475 + sgn * 128, 512, 30, 17, PINK, a=0.45)              # blush
poly([(452, 502), (498, 502), (475, 528)], (232, 96, 116))           # nose
capsule(475, 528, 475, 542, 6, (150, 80, 70))
capsule(442, 552, 508, 552, 7, (120, 62, 58))                         # flat mouth
poly([(492, 552), (506, 552), (499, 572)], (255, 255, 255))          # one fang
for sgn in (-1, 1):                                                  # whiskers
    for k, dy in enumerate((-14, 2, 18)):
        capsule(475 + sgn * 62, 522 + dy,
                475 + sgn * 196, 506 + dy * 2.1, 4,
                (255, 250, 238), 0.85)

# name tag on the apron: the night manager
rrect(378, 600, 474, 646, 9, (250, 248, 240), grad_to=(222, 218, 205))
fill_rect(378, 600, 474, 612, RED)
text_c(426, 618, "MISO", 3, INK)
paw_print(526, 622, 16, (255, 224, 150))

# ---- counter ---------------------------------------------------------------
poly([(0, 668), (1024, 668), (1024, 726), (0, 726)], (246, 226, 190),
     grad_to=(214, 182, 140))                                        # counter top
fill_rect(0, 722, 1024, 730, (150, 116, 78))
vgrad(0, 730, 1024, 1024, (20, 110, 112), (10, 62, 72))              # front
for px in range(64, 1024, 128):
    fill_rect(px, 748, px + 5, 1006, (8, 48, 58), 0.6)
fill_rect(0, 748, 1024, 756, (255, 224, 150), 0.85)
glow(475, 700, 430, 90, (70, 40, 20), 0.18)

# taped sign on the counter front
rrect(140, 812, 492, 946, 8, (30, 40, 50), a=0.35)
rrect(132, 804, 484, 938, 8, (255, 248, 228), grad_to=(238, 226, 198))
for tx in (168, 412):
    poly([(tx, 790), (tx + 56, 790), (tx + 48, 822), (tx + 8, 822)],
         (250, 220, 140), a=0.9)
text_c(308, 828, "NO REFUNDS", 5, (196, 44, 52))
text_c(308, 882, "NO EXCEPTIONS", 3, INK)
paw_print(770, 872, 44, (255, 224, 150), 0.9)
text_c(770, 934, "NIGHT MART", 3, (255, 224, 150))

# ---- on the counter: coffee, bell, treats, scanner, till -------------------
glow(140, 706, 90, 22, (60, 35, 15), 0.35)
poly([(98, 592), (184, 592), (172, 706), (110, 706)], (252, 250, 244),
     grad_to=(222, 214, 198))                                        # coffee cup
rrect(92, 574, 190, 598, 9, (70, 48, 40))
poly([(103, 630), (179, 630), (174, 678), (108, 678)], (226, 120, 52),
     grad_to=(196, 92, 38))                                          # sleeve
text_c(141, 642, "3AM", 3, (255, 248, 230))
for sx in (126, 156):                                                # steam wisps
    pts = [(sx + 9 * math.sin(t / 9.0), 562 - t) for t in range(0, 64, 8)]
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 5,
                (255, 255, 255), 0.42 - i * 0.04)

ellipse(452, 708, 52, 14, (90, 70, 50), a=0.4)
ellipse(452, 692, 46, 30, (216, 224, 232), grad_to=(150, 162, 178))  # service bell
ellipse(436, 678, 16, 10, (255, 255, 255), a=0.85)
ellipse(452, 660, 9, 9, RED)
fill_rect(404, 700, 500, 710, (90, 100, 114))

# bag of cat treats being scanned
glow(622, 712, 95, 20, (60, 35, 15), 0.35)
rrect(562, 560, 684, 708, 14, (150, 84, 205), grad_to=(104, 52, 160))
fill_rect(570, 568, 676, 588, (196, 150, 240))
fill_rect(570, 688, 676, 702, (84, 40, 130))
paw_print(602, 618, 28, (255, 224, 150))
text(574, 664, "TREATS", 3, (255, 248, 230))
rrect(640, 596, 680, 646, 4, (255, 255, 255))                        # barcode
for i, bw in enumerate((3, 2, 4, 2, 3, 2, 4)):
    fill_rect(644 + i * 5, 602, 644 + i * 5 + bw, 632, INK)

# till with receipt
glow(862, 714, 150, 22, (60, 35, 15), 0.35)
poly([(742, 616), (742, 512), (770, 486), (798, 512), (798, 616)],
     (255, 252, 242), grad_to=(232, 226, 210))                       # receipt
for ry in range(516, 600, 16):
    fill_rect(752, ry, 788, ry + 5, (170, 172, 178))
rrect(786, 452, 968, 606, 16, (36, 44, 58), grad_to=(22, 28, 40))    # screen
rrect(802, 468, 952, 590, 10, (168, 240, 205), grad_to=(120, 214, 178))
text(816, 486, "TREATS", 3, (16, 70, 60))
text(816, 522, "TOTAL", 3, (16, 70, 60))
text(816, 548, "$3.00", 4, (12, 56, 50))
rrect(756, 600, 976, 714, 14, (52, 64, 82), grad_to=(34, 42, 58))    # base
for r in range(3):
    for c in range(6):
        rrect(776 + c * 32, 618 + r * 30, 800 + c * 32, 640 + r * 30, 5,
              (226, 232, 240) if (r + c) % 4 else (255, 196, 92))
fill_rect(756, 600, 976, 612, (255, 196, 92))

# ---- arms and paws over the counter ----------------------------------------
capsule(338, 606, 302, 682, 62, TEAL)                                # left sleeve
capsule(314, 646, 300, 690, 54, FUR)
ellipse(298, 700, 64, 30, FUR_LIGHT, grad_to=FUR)                    # bored paw
for tx in (262, 292, 322):
    capsule(tx, 686, tx, 706, 5, FUR_DARK, 0.8)
arc(298, 664, 52, 20, math.pi * 1.2, math.pi * 1.8, 5,
    (255, 255, 255), a=0.45)                                         # tapping arc

capsule(616, 598, 696, 598, 62, TEAL)                                # right sleeve
capsule(662, 600, 714, 618, 52, FUR)
poly([(686, 566), (658, 602), (658, 636), (686, 600)],
     RED, a=0.42)                                                    # laser beam
capsule(686, 583, 662, 620, 6, RED, 0.95)
rrect(684, 543, 774, 607, 14, (44, 52, 68), grad_to=(28, 34, 48))    # scanner gun
rrect(684, 557, 708, 599, 6, RED)
ellipse(696, 578, 6, 14, (255, 170, 170))
capsule(726, 600, 740, 664, 30, (44, 52, 68))                        # grip
ellipse(724, 628, 42, 34, FUR_LIGHT, grad_to=FUR)                    # paw on grip
for tx in (700, 724, 748):
    capsule(tx, 612, tx, 634, 5, FUR_DARK, 0.8)

# ---- finish: warm pool of light, vignette ----------------------------------
glow(475, 430, 560, 520, (255, 205, 130), 0.10)
for (vx, vy) in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
    glow(vx, vy, 430, 430, (6, 18, 28), 0.34)


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
