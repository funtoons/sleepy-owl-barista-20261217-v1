#!/usr/bin/env python3
"""Sleepy owl barista pouring a hilariously crooked latte heart.
Stdlib-only span rasterizer, supersampled 2x -> 1024x1024 PNG."""
import math, os, struct, zlib

SS = 2
W = H = 1024
SW = SH = W * SS
buf = bytearray(SW * SH * 3)

def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))

INK = C("#4a2c1a")
CREAM = C("#fff3d6")

def span(py, xa, xb, col, a=1.0):
    if xb < xa or py < 0 or py >= SH:
        return
    xa = max(0, xa); xb = min(SW - 1, xb)
    if xb < xa:
        return
    i = (py * SW + xa) * 3; j = (py * SW + xb) * 3 + 3
    if a >= 1.0:
        buf[i:j] = bytes(col) * (xb - xa + 1)
    else:
        ia = 1.0 - a
        r, g, b = col[0] * a, col[1] * a, col[2] * a
        for k in range(i, j, 3):
            buf[k] = int(buf[k] * ia + r)
            buf[k+1] = int(buf[k+1] * ia + g)
            buf[k+2] = int(buf[k+2] * ia + b)

def _span_coeff(cx, cy, rx, ry, rot):
    cs, sn = math.cos(rot), math.sin(rot)
    A = (cs / rx) ** 2 + (sn / ry) ** 2
    Bk = 2 * (cs * sn / rx ** 2 - sn * cs / ry ** 2)
    return cs, sn, A, Bk

def _row_span(cx, cy, rx, ry, coeff, py):
    cs, sn, A, Bk = coeff
    dy = (py + 0.5) / SS - cy
    B = Bk * dy
    Cc = (dy * sn / rx) ** 2 + (dy * cs / ry) ** 2 - 1.0
    disc = B * B - 4 * A * Cc
    if disc < 0:
        return None
    sq = math.sqrt(disc)
    return (int(math.ceil((cx + (-B - sq) / (2 * A)) * SS - 0.5)),
            int(math.floor((cx + (-B + sq) / (2 * A)) * SS - 0.5)))

def ellipse(cx, cy, rx, ry, col, a=1.0, rot=0.0):
    coeff = _span_coeff(cx, cy, rx, ry, rot)
    r = math.hypot(rx, ry)
    y0 = max(0, int(math.floor((cy - r) * SS)))
    y1 = min(SH - 1, int(math.ceil((cy + r) * SS)))
    for py in range(y0, y1 + 1):
        s = _row_span(cx, cy, rx, ry, coeff, py)
        if s:
            span(py, s[0], s[1], col, a)

def ring(cx, cy, rx, ry, thick, col, a=1.0, rot=0.0):
    t = thick / 2
    co = _span_coeff(cx, cy, rx + t, ry + t, rot)
    ci = _span_coeff(cx, cy, max(1.0, rx - t), max(1.0, ry - t), rot)
    r = math.hypot(rx + t, ry + t)
    y0 = max(0, int(math.floor((cy - r) * SS)))
    y1 = min(SH - 1, int(math.ceil((cy + r) * SS)))
    for py in range(y0, y1 + 1):
        outer = _row_span(cx, cy, rx + t, ry + t, co, py)
        if not outer:
            continue
        inner = _row_span(cx, cy, max(1.0, rx - t), max(1.0, ry - t), ci, py)
        if inner and inner[0] <= inner[1]:
            span(py, outer[0], inner[0] - 1, col, a)
            span(py, inner[1] + 1, outer[1], col, a)
        else:
            span(py, outer[0], outer[1], col, a)

def poly(pts, col, a=1.0):
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys) * SS)))
    y1 = min(SH - 1, int(math.ceil(max(ys) * SS)))
    n = len(pts)
    edges = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS
        nodes = []
        for (xa, ya), (xb, yb) in edges:
            if (ya <= y < yb) or (yb <= y < ya):
                nodes.append(xa + (y - ya) * (xb - xa) / (yb - ya))
        nodes.sort()
        for k in range(0, len(nodes) - 1, 2):
            span(py, int(math.ceil(nodes[k] * SS - 0.5)),
                 int(math.floor(nodes[k + 1] * SS - 0.5)), col, a)

def capsule(xa, ya, xb, yb, w, col, a=1.0):
    dx, dy = xb - xa, yb - ya
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    poly([(xa + nx, ya + ny), (xb + nx, yb + ny),
          (xb - nx, yb - ny), (xa - nx, ya - ny)], col, a)
    ellipse(xa, ya, w / 2, w / 2, col, a)
    ellipse(xb, yb, w / 2, w / 2, col, a)

def path(pts, w, col, a=1.0, closed=False):
    seq = list(pts) + ([pts[0]] if closed else [])
    for i in range(len(seq) - 1):
        capsule(seq[i][0], seq[i][1], seq[i + 1][0], seq[i + 1][1], w, col, a)

def bez(p0, p1, p2, p3, n=20):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out

def rrect(x, y, w, h, r, col, a=1.0):
    poly([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
          (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)], col, a)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + w - r, y + h - r), (x + r, y + h - r)):
        ellipse(cx, cy, r, r, col, a)

def heart_pts(cx, cy, s, rot=0.0, shear=0.0, squash=1.0):
    """Parametric heart, deliberately crooked: fat left lobe, shrivelled
    right lobe, sheared so the tail bends sideways."""
    pts = []
    for i in range(72):
        t = 2 * math.pi * i / 72
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        if x < 0:
            x *= 1.24; y = y * 1.08 + 1.0
        else:
            x *= 0.70; y = y * 0.80 - 1.4
        x += shear * y
        y *= squash
        cs, sn = math.cos(rot), math.sin(rot)
        pts.append((cx + (x * cs - (-y) * sn) * s,
                    cy + (x * sn + (-y) * cs) * s))
    return pts

def crooked_heart(cx, cy, s, rot=-0.18, squash=0.66):
    """Hand-built heart: fat left lobe, shrivelled right lobe, deep cleft,
    tip bent sideways -- the lopsided payoff, readable at thumbnail size."""
    segs = [((36, 68), (-28, 38), (-92, 18), (-90, -16)),
            ((-90, -16), (-90, -58), (-40, -70), (-10, -16)),
            ((-10, -16), (0, -52), (40, -50), (50, -26)),
            ((50, -26), (55, 4), (48, 38), (36, 68))]
    pts = []
    for seg in segs:
        pts += bez(*seg, n=18)[:-1]
    cs, sn = math.cos(rot), math.sin(rot)
    return [(cx + (x * cs - y * squash * sn) * s,
             cy + (x * sn + y * squash * cs) * s) for x, y in pts]

def star(cx, cy, r, col, a=1.0):
    pts = []
    for i in range(8):
        ang = math.pi * i / 4 - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.34
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    poly(pts, col, a)

def rot_pt(x, y, cx, cy, ang):
    cs, sn = math.cos(ang), math.sin(ang)
    return (cx + x * cs - y * sn, cy + x * sn + y * cs)

# ---------------- background: cozy morning cafe ----------------
top, bot = C("#ffd9a0"), C("#f6b272")
for py in range(SH):
    t = py / (SH - 1)
    col = tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3))
    buf[py * SW * 3:(py + 1) * SW * 3] = bytes(col) * SW
ellipse(185, 215, 285, 285, C("#ffe3ae"))          # morning glow (solid rings)
ellipse(185, 215, 215, 215, C("#ffedb8"))

# arched window
rrect(48, 70, 300, 430, 140, INK)
rrect(64, 86, 268, 398, 128, C("#bfe6ef"))
ellipse(150, 195, 60, 60, C("#fff6c9"))
ellipse(150, 195, 45, 45, C("#ffdf6b"))
for (cx, cy, s) in ((252, 152, 1.0), (118, 336, 0.8), (268, 306, 0.62)):
    ellipse(cx, cy, 56 * s, 25 * s, C("#ffffff"))
    ellipse(cx - 33 * s, cy + 8 * s, 37 * s, 19 * s, C("#ffffff"))
    ellipse(cx + 35 * s, cy + 8 * s, 39 * s, 19 * s, C("#ffffff"))
capsule(198, 92, 198, 478, 12, INK)
capsule(70, 292, 326, 292, 12, INK)
poly([(64, 86), (148, 86), (118, 300), (70, 376)], C("#e86a5e"))
poly([(332, 86), (254, 86), (286, 300), (330, 376)], C("#e86a5e"))
for i in range(4):
    capsule(92 + i * 14, 112, 89 + i * 10, 326, 5, C("#c94f45"))
    capsule(306 - i * 14, 112, 311 - i * 10, 326, 5, C("#c94f45"))

# shelves with jars & cups (right)
for sy in (158, 308):
    rrect(712, sy, 282, 18, 8, C("#8a5a33"))
    rrect(712, sy, 282, 7, 3, C("#a9743f"))
for jx, col in ((742, "#e86a5e"), (808, "#3f9d96"), (874, "#f2b544")):
    rrect(jx, 96, 48, 62, 10, C(col))
    rrect(jx + 4, 86, 40, 16, 6, INK)
    ellipse(jx + 24, 128, 12, 12, CREAM)
for jx, col in ((738, "#3f9d96"), (822, "#f6e3c5"), (902, "#e86a5e")):
    rrect(jx, 256, 58, 52, 10, C(col))
    ring(jx + 66, 282, 15, 17, 9, C(col))
    ellipse(jx + 29, 260, 26, 8, C("#6b3a22"))
# bunting
path(bez((372, 34), (540, 104), (700, 104), (852, 30)), 5, INK)
for i, col in enumerate(("#e86a5e", "#f2b544", "#3f9d96", "#f6e3c5", "#e86a5e", "#f2b544")):
    bx = 432 + i * 74; by = 64 + 24 * math.sin(math.pi * (i + 0.5) / 6)
    poly([(bx - 25, by - 13), (bx + 25, by - 13), (bx, by + 36)], C(col))
# menu board
rrect(724, 356, 242, 148, 14, INK)
rrect(736, 368, 218, 124, 10, C("#37524e"))
ellipse(792, 434, 29, 23, CREAM)
ring(825, 434, 13, 14, 7, CREAM)
path(bez((778, 398), (767, 380), (792, 371), (781, 355)), 6, CREAM)
for i, wd in enumerate((80, 58, 90)):
    capsule(850, 402 + i * 32, 850 + wd, 402 + i * 32, 9, C("#cfe0d8"))

# ---------------- the owl ----------------
OX, OY = 408, 508
for i, ang in enumerate((-0.45, -0.12, 0.2)):            # tail feathers
    ellipse(OX - 232, OY + 196 + i * 34, 88, 28, C("#7a4a26"), 1.0, rot=ang)
ellipse(OX, OY, 246, 292, INK)                           # body
ellipse(OX, OY - 6, 236, 282, C("#a96a38"))
ellipse(OX - 76, OY - 96, 172, 212, C("#b57a42"))
ellipse(OX + 126, OY + 76, 122, 212, C("#96602f"))
for side in (-1, 1):                                     # ruffled side feathers
    for i in range(5):
        yy = OY - 190 + i * 58
        xx = OX + side * (208 - abs(i - 2) * 12)
        poly([(xx, yy - 28), (xx + side * 46, yy + 4), (xx, yy + 36)], C("#8a5327"))
        poly([(xx, yy - 16), (xx + side * 32, yy + 3), (xx, yy + 25)], C("#a96a38"))
# ear tufts, right one flopped sideways (sleepy)
poly([(OX - 196, OY - 230), (OX - 240, OY - 350), (OX - 94, OY - 272)], INK)
poly([(OX - 189, OY - 235), (OX - 224, OY - 332), (OX - 107, OY - 268)], C("#8a5327"))
poly([(OX + 116, OY - 274), (OX + 242, OY - 318), (OX + 214, OY - 206), (OX + 148, OY - 236)], INK)
poly([(OX + 125, OY - 266), (OX + 224, OY - 302), (OX + 205, OY - 219), (OX + 151, OY - 239)], C("#8a5327"))
for dx, lean in ((-58, -20), (0, 4), (56, 24)):          # messy head spikes
    poly([(OX + dx - 17, OY - 272), (OX + dx + lean, OY - 330), (OX + dx + 19, OY - 270)],
         C("#8a5327"))
# face discs
ellipse(OX - 104, OY - 150, 112, 118, C("#f6dfae"))
ellipse(OX + 104, OY - 150, 112, 118, C("#f6dfae"))
ellipse(OX, OY - 116, 96, 104, C("#fbecc4"))
path(bez((OX - 188, OY - 236), (OX - 130, OY - 260), (OX - 64, OY - 254), (OX - 24, OY - 226)), 13, C("#7a4a26"))
path(bez((OX + 28, OY - 230), (OX + 84, OY - 256), (OX + 150, OY - 252), (OX + 188, OY - 222)), 13, C("#7a4a26"))
# right eye open, glancing down at the mug, heavy lid
ellipse(OX + 104, OY - 152, 62, 66, INK)
ellipse(OX + 104, OY - 152, 54, 58, C("#f7b733"))
ellipse(OX + 118, OY - 127, 30, 34, C("#2b1a10"))
ellipse(OX + 129, OY - 142, 11, 13, C("#ffffff"))
ellipse(OX + 104, OY - 198, 58, 25, C("#a96a38"))
path(bez((OX + 48, OY - 188), (OX + 104, OY - 171), (OX + 160, OY - 188), (OX + 162, OY - 188)), 10, INK)
# left eye half-shut: droopy lid, pupil sliver, lashes
ellipse(OX - 104, OY - 152, 62, 66, INK)
ellipse(OX - 104, OY - 152, 54, 58, C("#f7b733"))
ellipse(OX - 95, OY - 121, 26, 28, C("#2b1a10"))
ellipse(OX - 104, OY - 178, 62, 51, C("#bd7f47"))
ellipse(OX - 104, OY - 198, 58, 29, C("#a96a38"))
path(bez((OX - 164, OY - 151), (OX - 104, OY - 127), (OX - 44, OY - 151), (OX - 42, OY - 151)), 12, INK)
for lx in (-148, -116, -84):
    capsule(OX + lx, OY - 139, OX + lx - 8, OY - 119, 8, INK)
path(bez((OX - 156, OY - 66), (OX - 104, OY - 49), (OX - 52, OY - 66), (OX - 50, OY - 66)), 8, C("#c99a5b"))
path(bez((OX + 52, OY - 66), (OX + 104, OY - 49), (OX + 156, OY - 66), (OX + 158, OY - 66)), 8, C("#c99a5b"))
poly([(OX - 34, OY - 84), (OX + 34, OY - 84), (OX, OY - 34)], INK)   # beak
poly([(OX - 26, OY - 82), (OX + 26, OY - 82), (OX, OY - 44)], C("#f2992e"))
ellipse(OX, OY - 67, 13, 9, C("#c46a12"))
ellipse(OX - 172, OY - 78, 38, 24, C("#f2a08e"))
ellipse(OX + 172, OY - 78, 38, 24, C("#f2a08e"))
def draw_z(cx, cy, s, col):
    path([(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s), (cx + s, cy + s)],
         max(6.0, 13 * s / 30), col)
draw_z(146, 262, 26, C("#5b7fa6"))
draw_z(198, 206, 19, C("#7fa3c4"))
draw_z(238, 164, 13, C("#a8c4de"))

# belly, chest scallops, apron
ellipse(OX, OY + 150, 168, 168, C("#f6dfae"))
for row in range(3):
    for i in range(4):
        cx = OX - 96 + i * 64 + (32 if row % 2 else 0); cy = OY + 16 + row * 38
        path(bez((cx - 26, cy), (cx - 10, cy + 22), (cx + 10, cy + 22), (cx + 26, cy)),
             7, C("#d9b478"))
capsule(OX - 138, OY + 42, OX - 208, OY - 2, 27, C("#2f7f78"))   # straps to shoulders
capsule(OX + 138, OY + 42, OX + 208, OY - 2, 27, C("#2f7f78"))
apron = [(OX - 150, OY + 40), (OX + 150, OY + 40), (OX + 188, OY + 306), (OX - 188, OY + 306)]
poly([(x, y + 8) for x, y in apron], INK)
poly(apron, C("#3f9d96"))
poly([(OX - 150, OY + 40), (OX - 42, OY + 40), (OX - 72, OY + 306), (OX - 188, OY + 306)],
     C("#4fb3ab"))
capsule(OX - 150, OY + 44, OX + 150, OY + 44, 12, C("#2f7f78"))
poly([(OX - 52, OY + 30), (OX + 52, OY + 30), (OX, OY + 96)], C("#e86a5e"))  # neckerchief
ellipse(OX, OY + 38, 17, 15, C("#cf5245"))
rrect(OX - 78, OY + 198, 156, 96, 16, C("#2f7f78"))      # pocket
rrect(OX - 66, OY + 210, 132, 72, 12, C("#357f78"))
capsule(OX + 36, OY + 198, OX + 60, OY + 142, 11, C("#d9d9d9"))
ellipse(OX + 64, OY + 132, 15, 20, C("#e8e8e8"), 1.0, rot=0.4)
poly(heart_pts(OX - 34, OY + 244, 1.15), C("#f6e3c5"))   # neat heart patch (contrast)
path(bez((OX - 188, OY + 122), (OX - 254, OY + 152), (OX - 240, OY + 216), (OX - 198, OY + 198)),
     16, C("#2f7f78"))
path(bez((OX + 188, OY + 122), (OX + 250, OY + 148), (OX + 242, OY + 210), (OX + 200, OY + 194)),
     16, C("#2f7f78"))
# droopy left wing
ellipse(OX - 214, OY + 138, 50, 128, INK, 1.0, rot=0.26)
ellipse(OX - 214, OY + 134, 43, 120, C("#8a5327"), 1.0, rot=0.26)
for i in range(3):
    path(bez((OX - 238 + i * 22, OY + 52), (OX - 248 + i * 22, OY + 152),
             (OX - 232 + i * 20, OY + 226), (OX - 218 + i * 19, OY + 254)), 7, C("#6f3f1d"))
# right wing reaching under the pitcher
path(bez((OX + 192, OY + 96), (OX + 298, OY + 76), (OX + 362, OY + 104), (OX + 398, OY + 134)),
     70, INK)
path(bez((OX + 192, OY + 92), (OX + 298, OY + 72), (OX + 362, OY + 100), (OX + 398, OY + 130)),
     58, C("#8a5327"))
for i in range(3):
    capsule(OX + 398, OY + 130, OX + 428 + i * 5, OY + 108 + i * 23, 19, C("#7a4a26"))

# counter front occludes the owl below the waist (barista behind counter)
poly([(0, 792), (1024, 792), (1024, 1024), (0, 1024)], C("#9c6538"))
poly([(0, 792), (1024, 792), (1024, 828), (0, 828)], C("#bd8148"))
for i in range(7):
    capsule(40 + i * 150, 852, 20 + i * 150, 1012, 6, C("#85552c"))
ellipse(300, 800, 330, 20, C("#d9a05e"))

# ---------------- pitcher, tilted, pouring ----------------
PX, PY, PROT = 830, 532, -0.55
jug = [rot_pt(x, y, PX, PY, PROT) for x, y in
       [(-74, -96), (66, -96), (84, 58), (52, 106), (-52, 106), (-84, 58)]]
hx, hy = rot_pt(98, -4, PX, PY, PROT)                    # handle behind jug
ring(hx, hy, 33, 55, 17, INK, 1.0, rot=PROT)
ring(hx, hy, 33, 55, 10, C("#9fb4bc"), 1.0, rot=PROT)
poly([(x + 5, y + 7) for x, y in jug], INK)
poly(jug, C("#c7d3d8"))
poly([rot_pt(x, y, PX, PY, PROT) for x, y in
      [(-74, -96), (-18, -96), (-26, 106), (-52, 106), (-84, 58)]], C("#e2ebee"))
poly([rot_pt(x, y, PX, PY, PROT) for x, y in
      [(32, -96), (66, -96), (84, 58), (52, 106), (24, 106)]], C("#9fb4bc"))
spout = [rot_pt(x, y, PX, PY, PROT) for x, y in [(-58, -100), (-152, -106), (-76, -36)]]
poly(spout, C("#b9c9cf"))
path(spout + [spout[0]], 7, INK)
mx, my = rot_pt(-6, -96, PX, PY, PROT)                   # rim + milk surface
ellipse(mx, my, 72, 21, INK, 1.0, rot=PROT)
ellipse(mx, my, 65, 17, C("#8fa6ae"), 1.0, rot=PROT)
ellipse(mx - 8, my + 2, 52, 13, C("#ffffff"), 1.0, rot=PROT)
path([rot_pt(-46, -64, PX, PY, PROT), rot_pt(-52, 26, PX, PY, PROT)], 11, C("#f4f9fa"))

# milk stream from spout tip into the mug
spx, spy = rot_pt(-150, -104, PX, PY, PROT)
stream = bez((spx + 4, spy + 6), (spx - 22, spy + 96), (636, 656), (664, 744), 26)
path(stream, 17, C("#ffffff"))
path(stream, 8, C("#fff8ec"))
ellipse(666, 750, 30, 11, C("#ffffff"))
for dx, dy, r in ((-46, 12, 8), (42, 6, 7), (-30, 30, 6)):
    ellipse(666 + dx, 744 + dy, r, r * 1.2, C("#ffffff"))

# ---------------- big foreground mug + crooked heart ----------------
MX, MY = 664, 856
ellipse(MX, 994, 258, 32, C("#7e4f2a"))
ellipse(MX, 972, 252, 40, C("#f6e3c5"))
ellipse(MX, 964, 252, 40, C("#fff6e0"))
ring(MX, 964, 196, 28, 6, C("#e3c491"))
ring(MX + 238, MY + 26, 62, 82, 34, INK)
ring(MX + 238, MY + 26, 62, 82, 24, C("#e86a5e"))
body = [(MX - 216, MY - 96), (MX + 216, MY - 96), (MX + 192, MY + 104),
        (MX + 120, MY + 132), (MX - 120, MY + 132), (MX - 192, MY + 104)]
poly([(x, y + 8) for x, y in body], INK)
poly(body, C("#e86a5e"))
poly([(MX - 216, MY - 96), (MX - 96, MY - 96), (MX - 104, MY + 128), (MX - 192, MY + 104)],
     C("#f2826f"))
poly([(MX + 120, MY - 96), (MX + 216, MY - 96), (MX + 192, MY + 104), (MX + 120, MY + 132)],
     C("#cf5245"))
capsule(MX - 196, MY + 62, MX + 196, MY + 62, 14, C("#f6e3c5"))
ellipse(MX - 118, MY + 6, 30, 30, C("#f6e3c5"))          # sleepy moon decal
ellipse(MX - 104, MY - 2, 26, 26, C("#e86a5e"))
star(MX - 64, MY - 24, 15, C("#f6e3c5"))
ellipse(MX, MY - 96, 222, 62, INK)                       # coffee surface
ellipse(MX, MY - 98, 214, 56, C("#5a3320"))
ellipse(MX - 34, MY - 108, 146, 34, C("#6a3f27"))
# THE crooked heart: fat left lobe, shrivelled right, tilted, bent tail.
# Kept tall enough to read as a heart at thumbnail size.
poly(crooked_heart(MX + 4, MY - 98, 1.18), C("#e8cfa0"))
poly(crooked_heart(MX - 2, MY - 104, 1.18), C("#fff6e0"))
for dx, dy, r in ((104, -86, 12), (134, -77, 8), (156, -70, 5)):  # foam trail
    ellipse(MX + dx, MY + dy, r, r * 0.55, C("#fff6e0"))

# croissant plate + coffee beans + sparkles
ellipse(150, 950, 138, 33, C("#7e4f2a"))
ellipse(150, 942, 138, 36, C("#fff6e0"))
for cx, cy, r in ((92, 922, 44), (150, 906, 52), (208, 922, 44)):
    ellipse(cx, cy, r, r * 0.72, C("#d98e3b"))
    ellipse(cx - 8, cy - 10, r * 0.62, r * 0.4, C("#eda94f"))
for i in range(3):
    capsule(112 + i * 38, 892, 104 + i * 38, 940, 8, C("#b56f26"))
for bx, by, ang in ((330, 962, 0.5), (386, 984, -0.4), (920, 968, 0.9), (872, 992, 0.2)):
    ellipse(bx, by, 22, 15, C("#5a3320"), 1.0, rot=ang)
    path([rot_pt(-16, 0, bx, by, ang), rot_pt(16, 0, bx, by, ang)], 5, C("#3c2113"))
for sx, sy, r in ((640, 296, 19), (704, 392, 13), (112, 566, 15), (962, 606, 14)):
    star(sx, sy, r, C("#fff3b0"))

# ---------------- downsample (SWAR byte averages) + PNG ----------------
M = int.from_bytes(b"\xfe" * (SW * 3), "little")
M1 = int.from_bytes(b"\xfe" * W, "little")
out = bytearray(W * H * 3)
for y in range(H):
    a = int.from_bytes(buf[(2 * y) * SW * 3:(2 * y + 1) * SW * 3], "little")
    b = int.from_bytes(buf[(2 * y + 1) * SW * 3:(2 * y + 2) * SW * 3], "little")
    vb = (((a & M) + (b & M)) >> 1).to_bytes(SW * 3, "little")
    row = bytearray(W * 3)
    for ch in range(3):
        even = int.from_bytes(vb[ch::6], "little")
        odd = int.from_bytes(vb[ch + 3::6], "little")
        row[ch::3] = (((even & M1) + (odd & M1)) >> 1).to_bytes(W, "little")
    out[y * W * 3:(y + 1) * W * 3] = row

def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

raw = bytearray()
for y in range(H):
    raw.append(0)
    raw += out[y * W * 3:(y + 1) * W * 3]
png = (b"\x89PNG\r\n\x1a\n"
       + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
       + chunk(b"IEND", b""))
os.makedirs("/output", exist_ok=True)
with open("/output/entry.png", "wb") as f:
    f.write(png)
print("wrote /output/entry.png", len(png), "bytes")
