#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

The joke, in one frame: at 3 a.m. the carrots hold their synchronized
diving final -- off a celery springboard, head-first into the hummus bowl.
One carrot is already in (greens kicking above the splash), two are mid-dive
in identical tucked poses, and the next finalist waits on the board with its
arms up. Eggs spectate from their carton; a lemon half lifeguards the rim.

Stdlib only (no PIL in the sandbox): a tiny supersampling rasterizer draws
the scene at 2x and box-downsamples to 1024x1024, then writes a PNG with
zlib/struct. Deterministic, no network, no randomness without a fixed seed.
Output: /output/entry.png (falls back to ./entry.png when /output is absent).
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor
SW, SH = W * SS, H * SS


def hx(s):
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


# palette -----------------------------------------------------------------
NAVY_TOP = hx("0a2436")
NAVY_BOT = hx("17465e")
WALL = hx("1d5a74")
WALL_D = hx("123c50")
SHELF = hx("bfe3ea")
SHELF_D = hx("7fb6c4")
CREAM = hx("f6e3b4")
HUMMUS = hx("eec987")
HUMMUS_D = hx("d9ab5e")
OLIVE_OIL = hx("c98f2e")
BOWL = hx("d64541")
BOWL_D = hx("a93230")
CARROT = hx("f2762e")
CARROT_D = hx("cf5518")
CARROT_L = hx("ffa25e")
LEAF = hx("3fa34d")
LEAF_D = hx("2c7a38")
CELERY = hx("9ccc65")
CELERY_D = hx("6fa843")
INK = hx("20303a")
WHITE = hx("ffffff")
EGG = hx("fdf6e3")
CARTON = hx("c9a06c")
CARTON_D = hx("a67c4e")
LEMON = hx("ffd93b")
LEMON_D = hx("e0aa12")
CUC = hx("2e7d4f")
CUC_L = hx("cdeac0")
JAR_R = hx("8e3b46")
JAR_G = hx("4a7a5b")
JAR_Y = hx("b98a3a")
GLOW = hx("fff3c4")


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def _blend_row(self, y, x0, x1, color, alpha):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        r, g, b = color
        base = y * SW * 3
        if alpha >= 255:
            seg = bytes((r, g, b)) * (x1 - x0 + 1)
            self.px[base + x0 * 3: base + (x1 + 1) * 3] = seg
        else:
            ia = 255 - alpha
            for x in range(x0, x1 + 1):
                i = base + x * 3
                self.px[i] = (r * alpha + self.px[i] * ia) // 255
                self.px[i + 1] = (g * alpha + self.px[i + 1] * ia) // 255
                self.px[i + 2] = (b * alpha + self.px[i + 2] * ia) // 255

    def poly(self, pts, color, alpha=255):
        """Scanline polygon fill. pts in 1024-space."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = p[i]
                x2, yy2 = p[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._blend_row(y, int(math.ceil(xs[i] - 0.5)),
                                int(math.floor(xs[i + 1] - 0.5)), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0):
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            x, y = rx * math.cos(a), ry * math.sin(a)
            if rot:
                c, s = math.cos(rot), math.sin(rot)
                x, y = x * c - y * s, x * s + y * c
            pts.append((cx + x, cy + y))
        self.poly(pts, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def capsule(self, x1, y1, x2, y2, w, color, alpha=255):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * w / 2, dx / ln * w / 2
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        self.circle(x1, y1, w / 2, color, alpha)
        self.circle(x2, y2, w / 2, color, alpha)

    def arc(self, cx, cy, r, a0, a1, w, color, alpha=255, ry=None):
        steps = max(8, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pt = (cx + r * math.cos(a), cy + (ry or r) * math.sin(a))
            if prev:
                self.capsule(prev[0], prev[1], pt[0], pt[1], w, color, alpha)
            prev = pt

    def rrect(self, x, y, w, h, r, color, alpha=255):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -math.pi / 2),
                           (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, math.pi / 2),
                           (x + r, y + r, math.pi)):
            for i in range(9):
                a = a0 + (math.pi / 2) * i / 8
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, color, alpha)

    def gradient(self, top, bot):
        for y in range(SH):
            t = y / (SH - 1)
            c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._blend_row(y, 0, SW - 1, c, 255)

    def downsample_png(self):
        raw = bytearray()
        for y in range(H):
            raw.append(0)
            r0 = (2 * y) * SW * 3
            r1 = (2 * y + 1) * SW * 3
            for x in range(W):
                i0 = r0 + 6 * x
                i1 = r1 + 6 * x
                for k in range(3):
                    raw.append((self.px[i0 + k] + self.px[i0 + 3 + k] +
                                self.px[i1 + k] + self.px[i1 + 3 + k] + 2) // 4)
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
                chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
                chunk(b"IEND", b""))


def rot_pt(cx, cy, dx, dy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)


def carrot(cv, cx, cy, ang, length, width, mood="grin", arms="back", face_u=-0.30):
    """A carrot whose tip points along `ang` (radians, 0 = right, y down).
    Local frame: u along body (tip at +length/2), v across."""
    def P(u, v):
        return rot_pt(cx, cy, u, v, ang)

    # arms first (behind body)
    if arms == "back":            # swept back like a diver
        for sgn in (-1, 1):
            a = P(-length * 0.18, sgn * width * 0.42)
            b = P(-length * 0.52, sgn * width * 0.95)
            cv.capsule(a[0], a[1], b[0], b[1], 13, CARROT_D)
            cv.circle(b[0], b[1], 11, CARROT_D)
    elif arms == "up":            # waiting on the board, arms raised
        for sgn in (-1, 1):
            a = P(-length * 0.05, sgn * width * 0.45)
            b = P(-length * 0.42, sgn * width * 1.05)
            cv.capsule(a[0], a[1], b[0], b[1], 13, CARROT_D)
            cv.circle(b[0], b[1], 11, CARROT_D)
    elif arms == "flail":
        for sgn, du in ((-1, -0.30), (1, -0.05)):
            a = P(-length * 0.10, sgn * width * 0.42)
            b = P(length * du, sgn * width * 1.15)
            cv.capsule(a[0], a[1], b[0], b[1], 13, CARROT_D)
            cv.circle(b[0], b[1], 11, CARROT_D)

    # leafy top at the blunt end (trailing = kicking legs when diving)
    for dv, du in ((-0.55, -0.30), (-0.18, -0.38), (0.22, -0.38), (0.58, -0.28)):
        a = P(-length * 0.46, dv * width * 0.5)
        b = P(-length * 0.46 - length * 0.24, dv * width * 1.15)
        cv.capsule(a[0], a[1], b[0], b[1], 16, LEAF)
        cv.ellipse(b[0], b[1], 22, 12, LEAF_D, rot=ang)

    # body: tapered, slightly curved sides
    pts = []
    for i in range(21):
        t = i / 20                      # 0 blunt -> 1 tip
        u = -length / 2 + t * length
        half = width / 2 * (1 - t) ** 0.72 + 2
        pts.append(P(u, -half))
    for i in range(20, -1, -1):
        t = i / 20
        u = -length / 2 + t * length
        half = width / 2 * (1 - t) ** 0.72 + 2
        pts.append(P(u, half))
    cv.poly(pts, CARROT)
    # lit side
    pts2 = []
    for i in range(21):
        t = i / 20
        u = -length / 2 + t * length
        half = width / 2 * (1 - t) ** 0.72 + 2
        pts2.append(P(u, -half))
    for i in range(20, -1, -1):
        t = i / 20
        u = -length / 2 + t * length
        half = width / 2 * (1 - t) ** 0.72 + 2
        pts2.append(P(u, -half * 0.25))
    cv.poly(pts2, CARROT_L, 130)
    # stripes
    for t, frac in ((0.22, 0.55), (0.42, 0.45), (0.62, 0.4), (0.80, 0.35)):
        u = -length / 2 + t * length
        half = width / 2 * (1 - t) ** 0.72
        a = P(u, -half * frac)
        b = P(u + 10, half * frac * 0.4)
        cv.capsule(a[0], a[1], b[0], b[1], 7, CARROT_D, 200)

    # face near the blunt end
    fu = length * face_u
    for sgn in (-1, 1):
        e = P(fu, sgn * width * 0.20)
        cv.circle(e[0], e[1], 13, WHITE)
        p = P(fu + 5, sgn * width * 0.20)
        cv.circle(p[0], p[1], 6.5, INK)
    # goggle strap
    a = P(fu - 4, -width * 0.46)
    b = P(fu - 4, width * 0.46)
    cv.capsule(a[0], a[1], b[0], b[1], 8, INK, 90)
    # mouth
    m = P(fu + length * 0.13, 0)
    if mood == "grin":
        cv.ellipse(m[0], m[1], 13, 9, INK, rot=ang)
        t = P(fu + length * 0.13 - 3, 0)
        cv.ellipse(t[0], t[1], 9, 4.5, WHITE, rot=ang)
    elif mood == "ooh":
        cv.circle(m[0], m[1], 10, INK)
    else:  # determined flat line
        a = P(fu + length * 0.13, -13)
        b = P(fu + length * 0.13, 13)
        cv.capsule(a[0], a[1], b[0], b[1], 7, INK)


def jar(cv, x, y, w, h, body, lid):
    cv.rrect(x, y, w, h, 14, body)
    cv.rrect(x + 6, y + 10, w * 0.28, h - 24, 10, WHITE, 55)
    cv.rrect(x - 3, y - 16, w + 6, 20, 6, lid)


def draw():
    cv = Canvas()
    cv.gradient(NAVY_TOP, NAVY_BOT)

    # fridge interior: back wall + side walls in perspective
    cv.poly([(70, 60), (954, 60), (954, 964), (70, 964)], WALL_D)
    cv.poly([(130, 110), (894, 110), (894, 914), (130, 914)], WALL)
    cv.poly([(70, 60), (130, 110), (130, 914), (70, 964)], hx("0e3145"))
    cv.poly([(954, 60), (894, 110), (894, 914), (954, 964)], hx("0e3145"))
    cv.poly([(70, 60), (954, 60), (894, 110), (130, 110)], hx("2a6b85"))
    # cold mist pooling at the bottom
    for cx, cy, rx, ry, a in ((330, 938, 190, 30, 30), (700, 946, 185, 32, 34),
                               (512, 920, 300, 24, 20)):
        cv.ellipse(cx, cy, rx, ry, WHITE, a)

    # bulb + glow (top centre-left)
    for r, a in ((320, 12), (260, 14), (205, 16), (155, 20), (110, 26), (72, 34)):
        cv.circle(472, 130, r, GLOW, a)
    cv.rrect(434, 96, 76, 26, 10, SHELF_D)
    cv.circle(472, 142, 29, hx("fff8dc"))
    cv.circle(472, 142, 16, WHITE)

    # wall clock: 3:00 sharp
    cv.circle(828, 166, 46, WHITE)
    cv.arc(828, 166, 46, 0, 2 * math.pi, 10, INK)
    for i in range(12):
        a = i * math.pi / 6
        cv.capsule(828 + 35 * math.cos(a), 166 + 35 * math.sin(a),
                   828 + 41 * math.cos(a), 166 + 41 * math.sin(a), 5, INK)
    cv.capsule(828, 166, 828, 136, 9, INK)          # minute hand up
    cv.capsule(828, 166, 856, 166, 11, BOWL)        # hour hand on 3
    cv.circle(828, 166, 8, INK)

    # top shelf with muted jars (left) -- depth, not story
    cv.poly([(130, 300), (560, 300), (560, 316), (130, 316)], SHELF)
    cv.poly([(130, 316), (560, 316), (560, 326), (130, 326)], SHELF_D)
    jar(cv, 168, 196, 74, 104, JAR_R, INK)
    jar(cv, 262, 222, 60, 78, JAR_G, INK)
    jar(cv, 340, 186, 84, 114, JAR_Y, INK)

    # egg spectators in their carton, top-right shelf
    cv.poly([(560, 300), (894, 300), (894, 316), (560, 316)], SHELF)
    cv.poly([(560, 316), (894, 316), (894, 326), (560, 326)], SHELF_D)
    egg_x = [622, 690, 758, 826]
    for i, ex in enumerate(egg_x):
        cv.ellipse(ex, 252, 31, 40, EGG)
        for sgn in (-1, 1):
            cv.circle(ex + sgn * 11, 244, 5.5, INK)
        cv.arc(ex, 256, 11, 0.25 * math.pi, 0.75 * math.pi, 5, INK)
        if i == 1:   # one egg waves a tiny flag
            cv.capsule(ex + 26, 258, ex + 52, 214, 6, EGG)
            cv.poly([(ex + 52, 214), (ex + 92, 224), (ex + 52, 238)], BOWL)
    cv.poly([(578, 272), (870, 272), (852, 302), (596, 302)], CARTON)
    cv.poly([(578, 272), (870, 272), (864, 284), (584, 284)], CARTON_D)

    # (trajectory dots removed: read as condensation)

    # celery springboard off the left shelf
    cv.poly([(130, 512), (470, 556), (470, 580), (130, 540)], CELERY_D)
    cv.poly([(130, 500), (470, 544), (470, 558), (130, 514)], CELERY)
    for t in (0.15, 0.35, 0.55, 0.75, 0.92):
        x = 130 + 340 * t
        y = 507 + 44 * t
        cv.capsule(x, y - 4, x + 26, y + 3, 6, CELERY_D, 160)
    # springboard base: a cheese wedge stack on the crisper
    cv.poly([(150, 640), (300, 640), (150, 512)], hx("f4c542"))
    for cx, cy, r in ((185, 612, 15), (225, 628, 11), (172, 578, 9)):
        cv.circle(cx, cy, r, hx("d9a521"))
    cv.rrect(130, 640, 210, 16, 6, SHELF_D)

    # ---- the hummus bowl (focal point) ----
    bx, by, brx, bry = 600, 694, 330, 92
    # bowl body
    pts = []
    for i in range(25):
        t = i / 24
        a = math.pi * t                     # left rim -> bottom -> right rim
        pts.append((bx - brx * math.cos(a), by + 205 * math.sin(a) ** 0.85))
    cv.poly(pts + [(bx + brx, by), (bx - brx, by)], BOWL)
    cv.arc(bx, by + 6, brx * 0.97, 0.12 * math.pi, 0.88 * math.pi, 16,
           BOWL_D, 160, ry=200)
    cv.ellipse(bx, by + 212, 150, 20, hx("0a2436"), 120)   # shadow/foot
    # hummus surface
    cv.ellipse(bx, by, brx, bry, HUMMUS)
    cv.ellipse(bx, by - 6, brx * 0.88, bry * 0.78, CREAM, 120)
    # olive-oil swirl + paprika + chickpeas
    cv.arc(bx - 40, by - 4, 190, 0.15 * math.pi, 1.5 * math.pi, 13,
           OLIVE_OIL, 170, ry=48)
    cv.arc(bx + 30, by + 8, 110, 1.1 * math.pi, 2.4 * math.pi, 11,
           OLIVE_OIL, 150, ry=30)
    seed = 7
    for _ in range(46):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        a = (seed % 628) / 100
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        rr = 0.25 + (seed % 70) / 100
        cv.circle(bx + brx * rr * math.cos(a), by + bry * rr * math.sin(a),
                  4.5, BOWL, 190)
    for cx, cy in ((392, 724), (452, 674), (806, 682), (852, 730), (716, 744)):
        cv.circle(cx, cy, 17, hx("e3b96a"))
        cv.circle(cx - 5, cy - 6, 6, CREAM, 160)
    # cucumber slices floating like pool rings
    for cx, cy, rx in ((368, 694, 44), (838, 706, 40)):
        cv.ellipse(cx, cy, rx, rx * 0.42, CUC)
        cv.ellipse(cx, cy, rx * 0.78, rx * 0.30, CUC_L)
        cv.ellipse(cx, cy, rx * 0.34, rx * 0.13, HUMMUS)

    # carrot already in: head-first, greens kicking above the splash
    carrot(cv, 640, 596, math.radians(96), 235, 88, mood="ooh", arms="flail", face_u=0.16)
    # splash crown + droplets around the entry point
    for dx, dy, r in ((-70, -6, 20), (-38, -26, 24), (0, -34, 27),
                      (42, -24, 23), (74, -4, 18), (-96, 12, 14), (98, 14, 13)):
        cv.ellipse(640 + dx, 698 + dy, r, r * 0.72, CREAM)
    for dx, dy, r in ((-120, -70, 9), (-84, -104, 8), (-30, -128, 9),
                      (36, -122, 8), (92, -92, 9), (128, -52, 7),
                      (-150, -30, 6), (156, -18, 6)):
        cv.circle(640 + dx, 698 + dy, r, CREAM, 235)
    cv.ellipse(640, 704, 118, 26, CREAM, 200)
    cv.ellipse(640, 702, 78, 17, HUMMUS_D, 160)

    # speed lines trailing the divers (parallel to the dive direction)
    for (sx, sy) in ((392, 330), (420, 368), (586, 276), (614, 314)):
        cv.capsule(sx, sy, sx + 52, sy + 72, 9, CREAM, 120)

    # two synchronized divers mid-air, identical tucked pose
    carrot(cv, 512, 448, math.radians(54), 245, 90, mood="flat", arms="back", face_u=0.20)
    carrot(cv, 700, 398, math.radians(54), 245, 90, mood="flat", arms="back", face_u=0.20)

    # next finalist standing on the board, arms up, nervous grin
    carrot(cv, 358, 426, math.radians(90), 205, 80, mood="grin", arms="up")

    # lemon-half lifeguard on the right rim, sunglasses + whistle
    lx, ly = 862, 650
    cv.ellipse(lx, ly, 58, 44, LEMON_D)
    cv.ellipse(lx, ly - 4, 50, 37, LEMON)
    for a in (0.3, 1.2, 2.1, 3.4, 4.4, 5.4):
        cv.capsule(lx, ly - 4, lx + 42 * math.cos(a), ly - 4 + 30 * math.sin(a),
                   5, CREAM, 200)
    cv.rrect(lx - 40, ly - 26, 34, 20, 8, INK)
    cv.rrect(lx + 6, ly - 26, 34, 20, 8, INK)
    cv.capsule(lx - 6, ly - 18, lx + 6, ly - 18, 6, INK)
    cv.capsule(lx + 28, ly + 16, lx + 46, ly + 36, 6, INK)     # whistle cord
    cv.circle(lx + 50, ly + 42, 13, BOWL)
    cv.circle(lx + 50, ly + 42, 6, WHITE)

    # condensation droplets on the walls
    seed = 99
    for _ in range(34):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = 150 + seed % 724
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = 130 + seed % 740
        if 250 < x < 930 and 560 < y < 940:
            continue
        cv.circle(x, y, 4, WHITE, 42)

    # door frame edge glow so it reads as a fridge, not a room
    # thin door-seal line around the opening
    for (x1, y1, x2, y2) in ((70, 60, 954, 60), (954, 60, 954, 964),
                             (954, 964, 70, 964), (70, 964, 70, 60)):
        cv.capsule(x1, y1, x2, y2, 7, SHELF, 130)
    return cv


def main():
    png = draw().downsample_png()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    with open(out, "wb") as f:
        f.write(png)
    print(f"wrote {out} ({len(png)} bytes)")


if __name__ == "__main__":
    main()
