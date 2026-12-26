#!/usr/bin/env python3
"""Grandpa Napping Through His Own Birthday Surprise.

One 1024x1024 image, drawn with a small pure-stdlib rasterizer
(scanline fills at 2x supersampling) and a zlib/struct PNG encoder.
The grader image has no Pillow, so nothing here imports beyond
math, os, struct and zlib.
"""
import math
import os
import struct
import zlib

SIZE = 1024
SS = 2                      # supersample factor for antialiasing
W = SIZE * SS
OUT = "/output/entry.png"


def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# ---- palette -------------------------------------------------------------
WALL_TOP, WALL_BOT = C("#f9e3ba"), C("#f3c48d")
FLOOR, FLOOR_D = C("#9a653f"), C("#7d4f30")
RUG, RUG_RING = C("#b8452f"), C("#e8a13c")
CHAIR, CHAIR_D, CHAIR_L = C("#1f6f6b"), C("#17524f"), C("#2b8a84")
SKIN_G, SKIN_G_D = C("#f2b98a"), C("#dd9a68")
WHITE, INK = C("#fffaf0"), C("#33231c")
MUSTARD, CORAL, BLUE = C("#e9a13b"), C("#e4573d"), C("#2f6fb2")
PURPLE, PINK, GREEN = C("#7b4fa6"), C("#ef7fa8"), C("#3f9e57")
TEAL, RED, GOLD = C("#27a3a3"), C("#d63a2f"), C("#f6c445")
BROWN, HAIR_W = C("#5a3a26"), C("#f4efe6")


class Canvas:
    def __init__(self):
        self.px = bytearray(W * W * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x * SS, (x + w) * SS - 1, col)

    def vgrad(self, x, y, w, h, top, bot):
        for yy in range(int(y * SS), int((y + h) * SS)):
            t = (yy / SS - y) / max(1.0, h)
            col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._span(yy, x * SS, (x + w) * SS - 1, col)

    def poly(self, pts, col):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(max(0, int(min(ys))), min(W - 1, int(max(ys)) + 1)):
            cy = yy + 0.5
            xs = []
            for i in range(len(p)):
                x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
                if (y1 <= cy < y2) or (y2 <= cy < y1):
                    xs.append(x1 + (cy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, xs[i], xs[i + 1], col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        if rot:
            pts = []
            for i in range(72):
                a = 2 * math.pi * i / 72
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * math.cos(rot) - ey * math.sin(rot),
                            cy + ex * math.sin(rot) + ey * math.cos(rot)))
            self.poly(pts, col)
            return
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = ((yy + 0.5) / SS - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, (cx - dx) * SS, (cx + dx) * SS, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)

    def line(self, x1, y1, x2, y2, wdt, col):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * wdt / 2, dx / ln * wdt / 2
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self.circle(x1, y1, wdt / 2, col)
        self.circle(x2, y2, wdt / 2, col)

    def path(self, pts, wdt, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], wdt, col)

    def arc(self, cx, cy, r, a0, a1, wdt, col, ry=None):
        steps = max(8, int(abs(a1 - a0) * 24))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + r * math.cos(a), cy + (ry or r) * math.sin(a)))
        self.path(pts, wdt, col)

    def bez(self, p0, p1, p2, wdt, col):
        pts = []
        for i in range(33):
            t = i / 32
            pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                        (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
        self.path(pts, wdt, col)


cv = Canvas()


# ---- little scene pieces -------------------------------------------------
def balloon(cx, cy, rx, ry, col, string_to):
    cv.ellipse(cx, cy, rx, ry, col)
    cv.ellipse(cx - rx * 0.35, cy - ry * 0.38, rx * 0.28, ry * 0.34, WHITE)
    cv.poly([(cx - 7, cy + ry - 2), (cx + 7, cy + ry - 2), (cx, cy + ry + 12)], col)
    cv.bez((cx, cy + ry + 10), (cx + 26, cy + ry + 90), string_to, 3, INK)


def party_hat(cx, cy, w, h, col, stripe, tilt=0.0):
    tip = (cx + tilt, cy - h)
    cv.poly([(cx - w / 2, cy), (cx + w / 2, cy), tip], col)
    for t in (0.32, 0.58):
        y = cy - h * t
        half = w / 2 * (1 - t)
        mid = cx + tilt * t
        cv.line(mid - half, y, mid + half, y - 6, 9, stripe)
    cv.circle(tip[0], tip[1], 13, WHITE)


def eye(cx, cy, r=11, look=(0, 0)):
    cv.circle(cx, cy, r, WHITE)
    cv.circle(cx + look[0], cy + look[1], r * 0.48, INK)
    cv.circle(cx + look[0] + 2, cy + look[1] - 2, r * 0.16, WHITE)


def confetti():
    spots = [(120, 300), (300, 220), (700, 220), (930, 360),
             (90, 470), (950, 500), (330, 330), (700, 340),
             (90, 620), (950, 640), (280, 250), (760, 260),
             (420, 230), (610, 230), (180, 700), (860, 700)]
    cols = [CORAL, TEAL, GOLD, PURPLE, PINK, GREEN, BLUE]
    for i, (x, y) in enumerate(spots):
        a = i * 0.9
        cv.line(x - 11 * math.cos(a), y - 11 * math.sin(a),
                x + 11 * math.cos(a), y + 11 * math.sin(a), 7, cols[i % len(cols)])
        cv.circle(x + 26, y + 18, 5, cols[(i + 3) % len(cols)])


# stroke font for the banner (unit box, y down)
GLYPH = {
    "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]],
    "A": [[(0, 1), (.5, 0), (1, 1)], [(.22, .62), (.78, .62)]],
    "P": [[(0, 1), (0, 0), (.85, 0), (.85, .48), (0, .48)]],
    "Y": [[(0, 0), (.5, .45), (1, 0)], [(.5, .45), (.5, 1)]],
    "B": [[(0, 1), (0, 0), (.8, 0), (.8, .45), (0, .45)],
          [(.8, .45), (.9, .72), (.8, 1), (0, 1)]],
    "I": [[(.5, 0), (.5, 1)], [(.15, 0), (.85, 0)], [(.15, 1), (.85, 1)]],
    "R": [[(0, 1), (0, 0), (.85, 0), (.85, .48), (0, .48)],
          [(.45, .48), (1, 1)]],
    "T": [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]],
    "D": [[(0, 1), (0, 0), (.55, 0), (1, .5), (.55, 1), (0, 1)]],
    " ": [],
}


def banner_text(text, cx, cy, size, col):
    adv = size * 0.82
    x = cx - adv * len(text) / 2
    for ch in text:
        for stroke in GLYPH.get(ch, []):
            cv.path([(x + px * size * 0.66, cy + py * size) for px, py in stroke],
                    size * 0.16, col)
        x += adv


def draw_room():
    cv.vgrad(0, 0, SIZE, 790, WALL_TOP, WALL_BOT)
    cv.rect(0, 742, SIZE, 10, C("#e0aa72"))
    cv.rect(0, 752, SIZE, 272, FLOOR)
    for i in range(7):
        y = 790 + i * 36
        cv.line(0, y, SIZE, y, 4, FLOOR_D)
    for i in range(9):
        x = 60 + i * 118
        cv.line(x, 752 + (i % 3) * 40, x - 30, 1024, 3, FLOOR_D)
    cv.ellipse(512, 912, 430, 104, RUG)
    cv.ellipse(512, 912, 372, 82, RUG_RING)
    cv.ellipse(512, 912, 316, 62, RUG)
    # wall clock, frozen just before the shout
    cv.circle(512, 232, 34, WHITE)
    cv.arc(512, 232, 34, 0, 2 * math.pi, 7, BROWN)
    cv.line(512, 232, 512, 208, 6, INK)
    cv.line(512, 232, 532, 240, 6, INK)
    cv.circle(512, 232, 5, RED)
    # banner
    cv.bez((150, 66), (512, 128), (874, 66), 5, INK)
    cv.rrect(212, 78, 600, 104, 26, WHITE)
    cv.rrect(212, 78, 600, 104, 26, WHITE)
    for i, col in enumerate((CORAL, GOLD, TEAL, PURPLE, PINK, GREEN)):
        cv.circle(232 + i * 112, 90, 6, col)
    banner_text("HAPPY BIRTHDAY", 512, 104, 52, RED)
    # bunting swags
    for x0, x1 in ((0, 300), (724, 1024)):
        cv.bez((x0, 26), ((x0 + x1) / 2, 128), (x1, 26), 4, INK)
        cols = [CORAL, GOLD, TEAL, PURPLE, PINK]
        for i in range(7):
            t = (i + 0.5) / 7
            bx = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * (x0 + x1) / 2 + t * t * x1
            by = (1 - t) ** 2 * 26 + 2 * (1 - t) * t * 128 + t * t * 26
            cv.poly([(bx - 24, by), (bx + 24, by), (bx, by + 52)], cols[i % 5])


def draw_chair_and_grandpa():
    # soft shadow
    cv.ellipse(512, 884, 268, 46, C("#8a4a34"))
    # chair back + wings
    cv.rrect(318, 286, 388, 470, 90, CHAIR_D)
    cv.rrect(340, 306, 344, 430, 76, CHAIR)
    for i in range(4):
        cv.line(392 + i * 80, 330, 392 + i * 80, 700, 7, CHAIR_D)
    cv.ellipse(512, 372, 150, 96, CHAIR_L)          # head cushion glow
    # legs / trousers first (behind arms)
    cv.poly([(428, 690), (500, 690), (492, 852), (414, 852)], C("#4a4e69"))
    cv.poly([(524, 690), (596, 690), (612, 852), (534, 852)], C("#4a4e69"))
    # slippers
    cv.ellipse(448, 872, 54, 22, C("#b23a2a"))
    cv.ellipse(578, 872, 54, 22, C("#b23a2a"))
    cv.ellipse(448, 860, 46, 20, CORAL)
    cv.ellipse(578, 860, 46, 20, CORAL)
    cv.arc(448, 862, 34, math.pi * 1.05, math.pi * 1.95, 12, PINK, ry=18)
    cv.arc(578, 862, 34, math.pi * 1.05, math.pi * 1.95, 12, PINK, ry=18)
    # belly / cardigan
    cv.ellipse(512, 612, 148, 138, MUSTARD)
    cv.ellipse(512, 640, 104, 104, C("#f7d774"))    # shirt front
    cv.poly([(512, 500), (440, 560), (470, 740), (512, 756)], MUSTARD)
    cv.poly([(512, 500), (584, 560), (554, 740), (512, 756)], MUSTARD)
    for i in range(3):
        cv.circle(512, 586 + i * 52, 9, BROWN)
    # arms resting on chair arms, hands on belly
    cv.line(408, 548, 356, 676, 62, MUSTARD)
    cv.line(616, 548, 668, 676, 62, MUSTARD)
    cv.line(408, 548, 356, 676, 62, MUSTARD)
    cv.ellipse(466, 706, 42, 30, SKIN_G, rot=0.35)  # hands folded on belly
    cv.ellipse(558, 706, 42, 30, SKIN_G, rot=-0.35)
    cv.arc(466, 706, 30, math.pi * 0.2, math.pi * 0.8, 5, SKIN_G_D, ry=20)
    cv.arc(558, 706, 30, math.pi * 0.2, math.pi * 0.8, 5, SKIN_G_D, ry=20)
    # chair arms over sleeves
    cv.rrect(300, 628, 104, 196, 44, CHAIR)
    cv.rrect(620, 628, 104, 196, 44, CHAIR)
    cv.ellipse(352, 640, 52, 34, CHAIR_L)
    cv.ellipse(672, 640, 52, 34, CHAIR_L)
    # head, tilted in sleep
    hx, hy = 500, 402
    cv.ellipse(hx - 98, hy + 6, 24, 34, SKIN_G)      # ears
    cv.ellipse(hx + 98, hy + 6, 24, 34, SKIN_G)
    cv.ellipse(hx, hy, 102, 108, SKIN_G)
    cv.ellipse(hx - 88, hy - 38, 34, 58, HAIR_W, rot=0.35)   # side hair puffs
    cv.ellipse(hx + 88, hy - 38, 34, 58, HAIR_W, rot=-0.35)
    cv.ellipse(hx, hy - 96, 62, 26, HAIR_W)          # wispy top
    cv.ellipse(hx - 58, hy + 52, 30, 20, C("#f6a58e"))  # cheeks
    cv.ellipse(hx + 58, hy + 52, 30, 20, C("#f6a58e"))
    # bushy brows + closed happy eyes
    cv.arc(hx - 42, hy - 34, 30, math.pi * 1.08, math.pi * 1.92, 15, HAIR_W, ry=16)
    cv.arc(hx + 42, hy - 34, 30, math.pi * 1.08, math.pi * 1.92, 15, HAIR_W, ry=16)
    cv.arc(hx - 42, hy - 2, 26, math.pi * 0.12, math.pi * 0.88, 8, INK, ry=15)
    cv.arc(hx + 42, hy - 2, 26, math.pi * 0.12, math.pi * 0.88, 8, INK, ry=15)
    # (spectacles long forgotten; the closed eyes carry the joke)
    # big nose, white moustache, open snoring mouth
    cv.ellipse(hx, hy + 38, 24, 32, SKIN_G_D)
    cv.ellipse(hx - 8, hy + 30, 9, 16, C("#f8c79c"))
    cv.ellipse(hx - 40, hy + 74, 44, 17, HAIR_W, rot=0.28)
    cv.ellipse(hx + 40, hy + 74, 44, 17, HAIR_W, rot=-0.28)
    cv.ellipse(hx, hy + 96, 27, 21, C("#7c2d2d"))    # open mouth
    cv.ellipse(hx, hy + 106, 17, 10, PINK)           # tongue
    # party hat slipped sideways over the hair, elastic under the chin
    party_hat(hx + 52, hy - 78, 88, 124, CORAL, GOLD, tilt=52)
    # snore Zzz drifting up-right, clear of the balloons
    for (zx, zy, s, col) in ((636, 322, 32, BLUE), (688, 256, 44, PURPLE),
                             (752, 182, 56, TEAL)):
        cv.path([(zx, zy), (zx + s, zy), (zx, zy + s), (zx + s, zy + s)],
                s * 0.24, col)


def cake(cx, cy, scale=1.0):
    s = scale
    cv.ellipse(cx, cy + 66 * s, 118 * s, 20 * s, C("#cfd8dc"))   # plate
    cv.rrect(cx - 96 * s, cy, 192 * s, 62 * s, 14 * s, C("#8a4b2a"))
    cv.rrect(cx - 96 * s, cy - 8 * s, 192 * s, 34 * s, 14 * s, PINK)
    cv.rrect(cx - 72 * s, cy - 58 * s, 144 * s, 54 * s, 12 * s, C("#a05c33"))
    cv.rrect(cx - 72 * s, cy - 66 * s, 144 * s, 32 * s, 12 * s, WHITE)
    for i in range(7):                                            # sprinkles
        cv.circle(cx - 78 * s + i * 26 * s, cy + 34 * s, 6 * s,
                  [GOLD, TEAL, CORAL, PURPLE][i % 4])
    for i, dx in enumerate((-52, -26, 0, 26, 52)):                # candles
        x = cx + dx * s
        cv.line(x, cy - 62 * s, x, cy - 104 * s, 11 * s,
                [CORAL, TEAL, GOLD, PURPLE, BLUE][i])
        cv.ellipse(x, cy - 120 * s, 10 * s, 17 * s, GOLD)
        cv.ellipse(x, cy - 116 * s, 5 * s, 9 * s, C("#fff3b0"))
    cv.circle(cx, cy - 74 * s, 13 * s, RED)                       # cherry


def woman_left():
    # body leaning in, holding the cake toward grandpa
    cv.poly([(118, 856), (150, 560), (252, 548), (286, 856)], CORAL)
    cv.poly([(150, 560), (252, 548), (240, 700), (164, 706)], C("#ef7355"))
    cv.poly([(196, 548), (228, 548), (212, 596)], C("#c97b4a"))  # neckline
    cv.rect(146, 692, 112, 18, GOLD)                              # belt
    for i in range(3):
        cv.circle(178 + i * 34, 780, 10, C("#f6c445"))
    cv.ellipse(202, 880, 46, 18, INK)
    cv.ellipse(272, 880, 46, 18, INK)
    # arms reaching right, under the cake tray (cake drawn in front later)
    cv.line(238, 606, 322, 648, 42, CORAL)
    cv.line(226, 664, 314, 690, 38, C("#ef7355"))
    # head: wide eyes, finger to lips
    hx, hy = 196, 452
    cv.ellipse(hx, hy - 66, 74, 84, BROWN)           # hair mass
    cv.ellipse(hx + 62, hy + 40, 30, 74, BROWN)
    cv.ellipse(hx, hy, 64, 70, C("#c97b4a"))
    cv.arc(hx, hy - 44, 62, math.pi, 2 * math.pi, 34, BROWN, ry=46)
    party_hat(hx - 34, hy - 88, 74, 104, GOLD, CORAL, tilt=-26)
    eye(hx - 26, hy - 8, 13, look=(5, 2))
    eye(hx + 26, hy - 8, 13, look=(5, 2))
    cv.arc(hx - 26, hy - 34, 18, math.pi * 1.15, math.pi * 1.85, 7, INK, ry=10)
    cv.arc(hx + 26, hy - 34, 18, math.pi * 1.15, math.pi * 1.85, 7, INK, ry=10)
    cv.ellipse(hx + 22, hy + 46, 13, 17, C("#7c2d2d"))  # O mouth, beside finger
    cv.line(hx - 52, hy + 104, hx - 16, hy + 58, 30, CORAL)  # shushing sleeve
    cv.circle(hx - 14, hy + 52, 18, C("#c97b4a"))
    cv.line(hx - 12, hy + 48, hx - 12, hy + 2, 14, C("#c97b4a"))  # finger to lips


def man_right():
    cv.poly([(752, 856), (768, 700), (828, 700), (830, 856)], C("#3c4457"))  # trousers
    cv.poly([(834, 700), (896, 700), (912, 856), (838, 856)], C("#46506a"))
    cv.poly([(758, 712), (772, 556), (884, 548), (900, 712)], BLUE)          # shirt
    cv.poly([(806, 556), (884, 548), (892, 712), (820, 712)], C("#3d84c6"))
    cv.poly([(812, 550), (846, 550), (829, 600)], SKIN_G)
    for i in range(3):
        cv.circle(829, 624 + i * 34, 7, WHITE)
    cv.ellipse(778, 880, 46, 18, INK)
    cv.ellipse(884, 880, 46, 18, INK)
    # both hands thrown up, frozen mid-cheer
    cv.line(776, 596, 700, 470, 46, BLUE)
    cv.line(888, 592, 952, 452, 46, BLUE)
    cv.circle(694, 456, 26, SKIN_G)
    cv.circle(958, 438, 26, SKIN_G)
    for dx in (-16, 0, 16):
        cv.line(694 + dx, 440, 694 + dx * 1.5, 404, 11, SKIN_G)
        cv.line(958 + dx, 422, 958 + dx * 1.5, 386, 11, SKIN_G)
    # party horn drooping from his mouth, unblown
    hx, hy = 832, 448
    cv.ellipse(hx, hy, 66, 72, SKIN_G)
    cv.arc(hx, hy - 40, 64, math.pi * 1.02, math.pi * 1.98, 36, C("#2b211c"), ry=48)
    cv.ellipse(hx, hy - 84, 40, 24, C("#2b211c"))
    party_hat(hx + 40, hy - 92, 76, 108, TEAL, GOLD, tilt=30)
    eye(hx - 27, hy - 6, 13, look=(-5, 3))
    eye(hx + 27, hy - 6, 13, look=(-5, 3))
    cv.arc(hx - 27, hy - 36, 18, math.pi * 1.15, math.pi * 1.85, 7, INK, ry=10)
    cv.arc(hx + 27, hy - 36, 18, math.pi * 1.15, math.pi * 1.85, 7, INK, ry=10)
    cv.ellipse(hx - 8, hy + 42, 16, 20, C("#7c2d2d"))
    # unblown party horn: cone + limp paper tube curling down
    cv.poly([(hx - 14, hy + 48), (hx + 2, hy + 38), (hx - 44, hy + 96)], PURPLE)
    cv.bez((hx - 44, hy + 96), (hx - 70, hy + 150), (hx - 34, hy + 176), 15, PINK)
    cv.bez((hx - 44, hy + 96), (hx - 70, hy + 150), (hx - 34, hy + 176), 6, CORAL)


def kid_left():
    # tiptoeing in front-left, hands over mouth, clear of the cake
    cv.poly([(196, 952), (214, 788), (296, 782), (314, 952)], GREEN)
    cv.ellipse(220, 962, 40, 15, RED)
    cv.ellipse(302, 962, 40, 15, RED)
    hx, hy = 254, 702
    cv.ellipse(hx, hy, 58, 62, C("#8a5a33"))
    cv.arc(hx, hy - 34, 56, math.pi, 2 * math.pi, 40, C("#1e1712"), ry=42)
    for dx in (-38, 0, 38):
        cv.circle(hx + dx, hy - 62, 22, C("#1e1712"))
    party_hat(hx + 30, hy - 84, 66, 92, PINK, TEAL, tilt=24)
    eye(hx - 23, hy - 4, 12, look=(4, 0))
    eye(hx + 23, hy - 4, 12, look=(4, 0))
    cv.line(218, 830, hx - 30, hy + 66, 36, GREEN)        # sleeves
    cv.line(294, 828, hx + 32, hy + 66, 36, GREEN)
    cv.ellipse(hx - 19, hy + 38, 27, 22, C("#a8703f"))   # hands over mouth
    cv.ellipse(hx + 19, hy + 38, 27, 22, C("#a8703f"))
    cv.line(hx, hy + 20, hx, hy + 54, 5, C("#6f4525"))


def kid_right():
    # front-right, presenting a big gift, grinning at grandpa
    cv.poly([(664, 952), (684, 772), (768, 766), (786, 952)], PURPLE)
    cv.ellipse(690, 962, 40, 15, TEAL)
    cv.ellipse(776, 962, 40, 15, TEAL)
    hx, hy = 726, 686
    cv.ellipse(hx - 56, hy + 26, 24, 58, C("#b5541e"))   # pigtails
    cv.ellipse(hx + 56, hy + 26, 24, 58, C("#b5541e"))
    cv.circle(hx - 52, hy - 26, 13, PINK)
    cv.circle(hx + 52, hy - 26, 13, PINK)
    cv.ellipse(hx, hy, 57, 61, C("#f6c79c"))
    cv.arc(hx, hy - 36, 55, math.pi * 1.05, math.pi * 1.95, 34, C("#b5541e"), ry=40)
    party_hat(hx - 28, hy - 86, 66, 94, BLUE, GOLD, tilt=-24)
    eye(hx - 22, hy - 2, 12, look=(-4, 0))
    eye(hx + 22, hy - 2, 12, look=(-4, 0))
    cv.arc(hx, hy + 18, 24, math.pi * 0.15, math.pi * 0.85, 8, INK, ry=18)
    cv.ellipse(hx - 36, hy + 24, 15, 10, C("#f6a58e"))
    cv.ellipse(hx + 36, hy + 24, 15, 10, C("#f6a58e"))
    # gift box held out toward the chair
    cv.line(688, 806, 640, 842, 34, PURPLE)
    cv.line(764, 804, 716, 842, 34, PURPLE)
    cv.rrect(596, 820, 150, 112, 10, TEAL)
    cv.rect(658, 820, 26, 112, GOLD)
    cv.rrect(584, 796, 174, 36, 10, C("#1e8a8a"))
    cv.rect(658, 796, 26, 36, GOLD)
    cv.ellipse(646, 788, 26, 15, GOLD, rot=-0.5)
    cv.ellipse(698, 788, 26, 15, GOLD, rot=0.5)
    cv.circle(640, 848, 20, C("#f6c79c"))
    cv.circle(716, 848, 20, C("#f6c79c"))


def dog():
    # little dog front-centre-left, party hat, staring at the sleeper
    cv.ellipse(150, 946, 74, 44, C("#c98d54"))
    cv.circle(216, 908, 42, C("#dba468"))
    cv.ellipse(190, 876, 17, 34, BROWN, rot=0.4)
    cv.ellipse(248, 884, 26, 18, C("#f0d3ae"))
    cv.circle(268, 878, 10, INK)
    eye(224, 898, 10, look=(4, -2))
    cv.line(120, 922, 76, 876, 18, C("#c98d54"))     # wagging tail
    cv.circle(72, 872, 13, C("#c98d54"))
    party_hat(206, 872, 54, 74, GREEN, GOLD, tilt=-18)
    cv.ellipse(120, 978, 30, 13, C("#b57a42"))
    cv.ellipse(196, 978, 30, 13, C("#b57a42"))


def draw():
    draw_room()
    balloon(66, 268, 52, 66, CORAL, (140, 540))
    balloon(140, 216, 44, 56, TEAL, (160, 540))
    balloon(960, 264, 52, 66, PURPLE, (892, 540))
    balloon(888, 212, 44, 56, GOLD, (878, 540))
    woman_left()
    man_right()
    draw_chair_and_grandpa()
    kid_left()
    kid_right()
    # the cake, carried in front of the chair arm toward the sleeper
    cake(356, 588, 0.98)
    cv.circle(338, 670, 21, C("#c97b4a"))
    cv.circle(378, 674, 21, C("#c97b4a"))
    dog()
    confetti()


def encode_png():
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += cv.px[i]; g += cv.px[i + 1]; b += cv.px[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    return png


def main():
    draw()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as fh:
        fh.write(encode_png())


if __name__ == "__main__":
    main()
