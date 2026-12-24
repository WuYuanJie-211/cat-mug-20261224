#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A hand-written, pure-standard-library rasterizer that paints a flat
illustration of a very innocent orange tabby sitting beside a freshly
toppled mug of coffee.  The scene is drawn at twice the output size and
box-downsampled, which gives clean anti-aliased edges without any
third-party imaging library.  The PNG encoder is also written by hand
(zlib + struct only).
"""

import math
import os
import struct
import zlib

OUT_W = 1024
OUT_H = 1024
SS = 2                      # supersampling factor
W = OUT_W * SS
H = OUT_H * SS


def C(hexstr):
    """'#rrggbb' -> (r, g, b)."""
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# ---------------------------------------------------------------- palette
# Cool, pale wall so the orange cat separates; pale cream tabletop so the
# dark coffee, paw prints and teal mug pop.  Background props are muted.
WALL_TOP = C("#e3efe9")
WALL_BOT = C("#c9ddd2")
WALL_DOT = C("#ffffff")
TABLE_TOP = C("#f6ead0")
TABLE_BOT = C("#ecd9ae")
TABLE_LINE = C("#cdb083")
SKY = C("#cfe6ee")
SKY_DEEP = C("#aecfdc")
SUN = C("#f4dc9a")
HILL = C("#bcd8ae")
FRAME = C("#fffaf0")
FRAME_EDGE = C("#b3a58c")
SHELF = C("#b09a7a")
LEAF = C("#8fb894")
LEAF_DARK = C("#729c7c")
POT = C("#d9a184")
JAR_A = C("#b9d2d8")
JAR_B = C("#e6c3cb")
JAR_C = C("#ecdcab")
SHADOW = C("#d9c096")
CAT = C("#f59a3c")
CAT_DARK = C("#d97a1f")
CAT_STRIPE = C("#c46414")
CREAM = C("#fff1dc")
PINK = C("#f49bb4")
PINK_DEEP = C("#e56b8c")
EYE_WHITE = C("#ffffff")
IRIS = C("#3f8f5f")
PUPIL = C("#1c1410")
NOSE = C("#e56b8c")
MOUTH = C("#8a4a2b")
WHISKER = C("#fff8ec")
MUG = C("#14919b")
MUG_DARK = C("#0c6b73")
MUG_LIGHT = C("#3db6c2")
COFFEE = C("#4a2a14")
COFFEE_LIGHT = C("#6f4423")
COFFEE_GLOSS = C("#a97a4e")
STEAM = C("#ffffff")
STEEL = C("#cfd6da")
STEEL_DARK = C("#9aa6ad")
SAUCER = C("#fff6e8")


class Canvas:
    """RGB bytearray canvas; all public coords are in 1024-space."""

    def __init__(self):
        self.px = bytearray(W * H * 3)
        self.clip = None          # (x0, y0, x1, y1) internal, inclusive

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, rgb):
        """Fill one internal-resolution row segment."""
        if y < 0 or y >= H:
            return
        if self.clip is not None:
            cx0, cy0, cx1, cy1 = self.clip
            if y < cy0 or y > cy1:
                return
            x0 = max(x0, cx0)
            x1 = min(x1, cx1)
        if x0 < 0:
            x0 = 0
        if x1 >= W:
            x1 = W - 1
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.px[base:base + n * 3] = bytes(rgb) * n

    def _blend_span(self, y, x0, x1, rgb, alpha):
        if y < 0 or y >= H:
            return
        if self.clip is not None:
            cx0, cy0, cx1, cy1 = self.clip
            if y < cy0 or y > cy1:
                return
            x0 = max(x0, cx0)
            x1 = min(x1, cx1)
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        r, g, b = rgb
        ia = 1.0 - alpha
        base = (y * W + x0) * 3
        px = self.px
        for i in range(base, base + (x1 - x0 + 1) * 3, 3):
            px[i] = int(px[i] * ia + r * alpha)
            px[i + 1] = int(px[i + 1] * ia + g * alpha)
            px[i + 2] = int(px[i + 2] * ia + b * alpha)

    # -- shapes ---------------------------------------------------------
    def vgrad(self, y0, y1, top, bot):
        """Vertical gradient band across the full width."""
        y0i, y1i = int(y0 * SS), int(y1 * SS)
        for y in range(max(0, y0i), min(H, y1i)):
            t = (y - y0i) / max(1, (y1i - y0i))
            rgb = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._span(y, 0, W - 1, rgb)

    def rect(self, x0, y0, x1, y1, rgb):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS) - 1, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb, alpha=1.0, rot=0.0):
        """Filled ellipse, optionally rotated (radians) and translucent."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        reach = math.hypot(rx, ry)
        y_lo = int(cy - reach)
        y_hi = int(cy + reach)
        cosr, sinr = math.cos(rot), math.sin(rot)
        # For a rotated ellipse each row solves a quadratic in x.
        a = (cosr / rx) ** 2 + (sinr / ry) ** 2
        for y in range(y_lo, y_hi + 1):
            dy = y - cy
            b = 2.0 * dy * sinr * cosr * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            c = (dy * sinr / rx) ** 2 + (dy * cosr / ry) ** 2 - 1.0
            disc = b * b - 4.0 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = int(cx + (-b - root) / (2.0 * a))
            x1 = int(cx + (-b + root) / (2.0 * a))
            if alpha >= 1.0:
                self._span(y, x0, x1, rgb)
            else:
                self._blend_span(y, x0, x1, rgb, alpha)

    def polygon(self, pts, rgb):
        """Scanline polygon fill; pts are (x, y) in 1024-space."""
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i]), int(nodes[i + 1]), rgb)

    def disc(self, cx, cy, r, rgb, alpha=1.0):
        self.ellipse(cx, cy, r, r, rgb, alpha=alpha)

    def line(self, x0, y0, x1, y1, width, rgb, alpha=1.0):
        """Thick line stamped with discs (round caps)."""
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(1.0, width * 0.16)))
        for i in range(steps + 1):
            t = i / steps
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      width / 2.0, rgb, alpha=alpha)

    def polyline(self, pts, width, rgb, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, rgb, alpha=alpha)

    def bezier(self, p0, p1, p2, p3, width, rgb, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40.0
            mt = 1.0 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.polyline(pts, width, rgb, alpha=alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, rgb, alpha=1.0):
        pts = []
        steps = 48
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, rgb, alpha=alpha)

    def rrect(self, x0, y0, x1, y1, rad, rgb):
        self.rect(x0 + rad, y0, x1 - rad, y1, rgb)
        self.rect(x0, y0 + rad, x1, y1 - rad, rgb)
        for cx, cy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                       (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            self.disc(cx, cy, rad, rgb)

    # -- output ---------------------------------------------------------
    def downsample(self):
        """Box-average the supersampled canvas to 1024x1024 RGB bytes."""
        src = self.px
        out = bytearray(OUT_W * OUT_H * 3)
        row = W * 3
        o = 0
        for y in range(OUT_H):
            base = (2 * y) * row
            for x in range(OUT_W):
                i = base + x * 6
                out[o] = (src[i] + src[i + 3] + src[i + row]
                          + src[i + row + 3]) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] + src[i + row + 1]
                              + src[i + row + 4]) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] + src[i + row + 2]
                              + src[i + row + 5]) >> 2
                o += 3
        return bytes(out)


def write_png(path, rgb, width, height):
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height,
                                        8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)


# ------------------------------------------------------------------- scene
def paint_room(cv):
    cv.vgrad(0, 706, WALL_TOP, WALL_BOT)
    cv.vgrad(706, 1024, TABLE_TOP, TABLE_BOT)
    # faint wallpaper dots: kitchen density without competing with the cat
    for gy in range(36, 700, 72):
        offset = 36 if (gy // 72) % 2 else 0
        for gx in range(36 + offset, 1024, 72):
            cv.disc(gx, gy, 7, WALL_DOT, alpha=0.35)
    # pale backsplash tile band along the wall/table junction
    cv.rect(0, 622, 1024, 706, C("#edf2ea"))
    for tx in range(0, 1025, 86):
        cv.line(tx, 622, tx, 706, 4, WALL_BOT, alpha=0.8)
    cv.line(0, 664, 1024, 664, 4, WALL_BOT, alpha=0.8)
    # tabletop plank seams converging slightly toward the viewer
    for x_top, x_bot in ((90, 10), (330, 300), (570, 590), (810, 880)):
        cv.line(x_top, 708, x_bot, 1024, 5, TABLE_LINE, alpha=0.6)
    cv.rect(0, 700, 1024, 712, TABLE_LINE)

    # window, upper right: muted daylight, sun, hills (clipped to glass)
    cv.rrect(714, 62, 954, 368, 16, FRAME_EDGE)
    cv.rrect(728, 76, 940, 354, 10, SKY)
    cv.clip = (728 * SS, 76 * SS, 940 * SS - 1, 354 * SS - 1)
    cv.ellipse(834, 230, 170, 105, SKY_DEEP, alpha=0.45)
    cv.disc(884, 132, 33, SUN)
    cv.ellipse(782, 368, 150, 72, HILL)
    cv.ellipse(922, 378, 135, 80, LEAF)
    cv.disc(772, 124, 22, FRAME)
    cv.disc(802, 115, 27, FRAME)
    cv.disc(830, 126, 20, FRAME)
    cv.clip = None
    cv.rect(826, 76, 840, 354, FRAME)
    cv.rect(728, 206, 940, 220, FRAME)
    cv.rrect(700, 360, 968, 384, 9, FRAME)

    # shelf with jars, upper left (pale, low visual weight)
    cv.rect(48, 190, 288, 206, SHELF)
    cv.rrect(66, 120, 122, 190, 9, JAR_A)
    cv.rect(66, 140, 122, 151, FRAME)
    cv.rrect(136, 102, 200, 190, 9, JAR_B)
    cv.rect(136, 126, 200, 139, FRAME)
    cv.rrect(214, 128, 272, 190, 9, JAR_C)
    cv.rect(214, 147, 272, 158, FRAME)

    # small framed picture on the wall right of the cat, kept muted
    cv.rrect(716, 416, 852, 528, 8, FRAME_EDGE)
    cv.rrect(728, 428, 840, 516, 6, SKY)
    cv.clip = (728 * SS, 428 * SS, 840 * SS - 1, 516 * SS - 1)
    cv.disc(812, 456, 16, SUN)
    cv.ellipse(772, 522, 58, 28, HILL)
    cv.ellipse(824, 526, 44, 24, LEAF)
    cv.clip = None

    # hanging plant between the picture and the window
    cv.line(596, 0, 596, 46, 5, SHELF)
    for dx, dy, r in ((-30, 58, 25), (0, 42, 32), (30, 58, 25),
                      (-17, 80, 21), (19, 82, 21)):
        cv.disc(596 + dx, dy, r, LEAF)
    cv.disc(581, 73, 14, LEAF_DARK)
    cv.disc(613, 76, 13, LEAF_DARK)
    cv.polygon([(563, 84), (629, 84), (618, 136), (574, 136)], POT)
    cv.rect(558, 77, 634, 91, C("#c98f6f"))

    # soft contact shadows on the pale table
    cv.ellipse(362, 912, 252, 42, SHADOW, alpha=0.55)
    cv.ellipse(768, 884, 215, 38, SHADOW, alpha=0.5)


def paint_cat(cv):
    # tail curled neatly around the feet (behind body, front arc later)
    cv.arc(392, 842, 252, 96, math.radians(150), math.radians(390),
           54, CAT_DARK)
    # body
    cv.ellipse(392, 668, 238, 278, CAT)
    cv.ellipse(392, 716, 138, 196, CREAM)
    # body side stripes: short slashes following the flank
    for yy in (556, 624, 692):
        cv.line(178, yy, 238, yy + 22, 16, CAT_STRIPE)
        cv.line(606, yy, 546, yy + 22, 16, CAT_STRIPE)

    # ears (behind head); uneven heights give the head its slight tilt
    cv.polygon([(222, 300), (250, 110), (372, 208)], CAT)
    cv.polygon([(562, 290), (542, 130), (412, 202)], CAT)
    cv.polygon([(258, 270), (274, 160), (344, 220)], PINK)
    cv.polygon([(528, 264), (514, 172), (442, 216)], PINK)

    # head, tilted very slightly by offsetting the features
    cv.ellipse(392, 368, 216, 192, CAT)
    cv.ellipse(292, 470, 96, 66, CAT)      # cheeks
    cv.ellipse(492, 470, 96, 66, CAT)
    # forehead stripes
    for dx, tilt in ((-72, -14), (-26, -5), (22, 5), (68, 14)):
        cv.line(392 + dx, 196, 392 + dx + tilt, 258, 17, CAT_STRIPE)
    # cheek stripes
    for yy in (420, 466):
        cv.line(196, yy, 262, yy + 10, 13, CAT_STRIPE)
        cv.line(588, yy, 522, yy + 10, 13, CAT_STRIPE)

    # muzzle, nudged with the head tilt
    cv.ellipse(342, 482, 58, 42, CREAM)
    cv.ellipse(430, 474, 58, 42, CREAM)

    # Enormous wide eyes, but the pupils glance up and away to the
    # upper-left, away from the mug: performed innocence, not a stare.
    for ex, ey in ((304, 362), (476, 350)):
        cv.ellipse(ex, ey, 62, 74, EYE_WHITE)
        cv.disc(ex - 18, ey - 20, 39, IRIS)
        cv.disc(ex - 19, ey - 21, 21, PUPIL)
        cv.disc(ex - 32, ey - 38, 11, EYE_WHITE)
        cv.disc(ex - 4, ey - 6, 6, EYE_WHITE)
        # upper lid line, raised
        cv.arc(ex, ey - 6, 64, 76, math.radians(195), math.radians(345),
               9, CAT_STRIPE)
    # brows raised high in innocence
    cv.arc(304, 274, 52, 30, math.radians(200), math.radians(340),
           11, CAT_STRIPE)
    cv.arc(476, 262, 52, 30, math.radians(200), math.radians(340),
           11, CAT_STRIPE)

    # tiny nose and tiny mouth
    cv.polygon([(368, 454), (402, 450), (386, 472)], NOSE)
    cv.arc(371, 479, 15, 11, math.radians(15), math.radians(165),
           6, MOUTH)
    cv.arc(401, 477, 15, 11, math.radians(15), math.radians(165),
           6, MOUTH)

    # whiskers
    for sx, sy, ex, ey in ((296, 466, 148, 432), (294, 490, 150, 494),
                           (298, 512, 174, 550), (478, 456, 628, 422),
                           (480, 480, 626, 484), (476, 502, 602, 540)):
        cv.line(sx, sy, ex, ey, 6, WHISKER)

    # tail wrapped neatly in front of the body, striped; the front
    # paws are planted over it, side by side, prim and symmetrical.
    cv.arc(392, 838, 232, 72, math.radians(18), math.radians(162),
           46, CAT)
    for ang in (38, 68, 98, 128):
        a = math.radians(ang)
        x = 392 + 232 * math.cos(a)
        y = 838 + 72 * math.sin(a)
        cv.line(x, y - 18, x, y + 18, 13, CAT_STRIPE)

    # BOTH front legs planted neatly in front, outlined against the
    # cream belly so the prim pose reads at thumbnail size.
    for lx in (336, 448):
        cv.line(lx, 698, lx, 862, 88, CAT_DARK)
        cv.line(lx, 698, lx, 862, 76, CAT)
        cv.ellipse(lx - 4, 888, 60, 35, CAT_DARK)
        cv.ellipse(lx - 4, 888, 55, 31, CREAM)
        for dx in (-28, 0, 28):
            cv.line(lx - 4 + dx, 868, lx - 4 + dx, 892, 6, CAT_STRIPE)
    # The tell, big enough for a thumbnail: the mug-side paw is dipped
    # in coffee to the toes, dark against the cream paw and pale table.
    # The other paw stays spotless.
    cv.ellipse(444, 906, 50, 16, COFFEE)
    cv.ellipse(444, 893, 29, 10, COFFEE)
    cv.ellipse(426, 902, 12, 5, COFFEE_GLOSS, alpha=0.85)


def paint_mug_and_spill(cv):
    # saucer the mug escaped from, peeking out behind the puddle
    cv.ellipse(822, 862, 132, 27, SAUCER)
    cv.ellipse(822, 859, 72, 13, SKY)

    # Handle: a modest loop on the top side of the tipped mug, drawn
    # before the body so both ends bury into the flank and attach.
    cv.arc(798, 714, 54, 46, math.radians(180), math.radians(360),
           30, MUG_DARK)
    cv.arc(798, 714, 54, 46, math.radians(185), math.radians(355),
           17, MUG)

    # Mug body on its side, pulled back into frame with margin on the
    # right: opening to the left, base to the right.
    cv.polygon([(648, 692), (888, 706), (888, 848), (648, 862)], MUG)
    cv.polygon([(648, 692), (888, 706), (888, 756), (648, 746)],
               MUG_LIGHT)
    cv.ellipse(888, 777, 34, 70, MUG_DARK)          # base cap
    cv.ellipse(888, 777, 21, 52, MUG)
    # simple paw motif on the mug flank
    cv.ellipse(782, 798, 27, 21, FRAME)
    for dx, dy in ((-33, -27), (-11, -38), (11, -38), (33, -27)):
        cv.ellipse(782 + dx, 798 + dy, 10, 14, FRAME)
    # opening rim + the coffee still inside
    cv.ellipse(648, 777, 52, 85, MUG_DARK)
    cv.ellipse(648, 777, 39, 70, FRAME)
    cv.ellipse(654, 782, 32, 59, COFFEE)
    cv.ellipse(646, 752, 14, 26, COFFEE_LIGHT)

    # coffee pouring out of the mouth, down to the table
    cv.bezier((622, 826), (588, 856), (582, 884), (600, 908),
              32, COFFEE)
    cv.bezier((615, 832), (592, 860), (588, 884), (602, 902),
              11, COFFEE_LIGHT)

    # The whole glossy puddle inside the frame, clear of every edge,
    # with the cat sitting primly just outside it.
    for cx, cy, rx, ry in ((770, 928, 212, 50), (648, 904, 96, 36),
                           (882, 904, 102, 34)):
        cv.ellipse(cx, cy, rx, ry, COFFEE)
    cv.arc(748, 924, 168, 32, math.radians(160), math.radians(320),
           10, COFFEE_GLOSS, alpha=0.85)
    cv.arc(878, 906, 72, 17, math.radians(170), math.radians(330),
           8, COFFEE_GLOSS, alpha=0.85)
    cv.ellipse(646, 912, 38, 9, COFFEE_LIGHT, alpha=0.7)

    # a few bold splash droplets only, inside the frame
    for cx, cy, r in ((566, 876, 12), (958, 862, 11), (676, 874, 10)):
        cv.disc(cx, cy, r, COFFEE)

    # soft steam curls rising from the mug mouth
    cv.bezier((634, 700), (610, 656), (660, 626), (638, 576),
              10, STEAM, alpha=0.5)
    cv.bezier((700, 682), (680, 644), (720, 618), (702, 574),
              8, STEAM, alpha=0.35)

    # spoon knocked aside, clear of the puddle
    cv.line(146, 956, 244, 912, 13, STEEL_DARK)
    cv.ellipse(134, 960, 33, 19, STEEL, rot=math.radians(24))
    cv.ellipse(134, 960, 21, 11, STEEL_DARK, rot=math.radians(24))


def paint_paw_prints(cv):
    """Bold wet coffee paw prints: puddle -> dipped paw.  Evidence."""
    prints = ((524, 944, 1.12, -14), (468, 964, 1.05, 9),
              (410, 980, 0.98, -7))
    for cx, cy, s, tilt in prints:
        cv.ellipse(cx, cy, 26 * s, 19 * s, COFFEE,
                   rot=math.radians(tilt))
        for dx, dy in ((-30, -19), (-10, -29), (11, -29), (31, -18)):
            cv.ellipse(cx + dx * s, cy + dy * s, 10 * s, 13 * s, COFFEE)


def render():
    cv = Canvas()
    paint_room(cv)
    paint_cat(cv)
    paint_mug_and_spill(cv)
    paint_paw_prints(cv)
    return cv.downsample()


def main():
    rgb = render()
    if os.path.isdir("/output"):
        path = "/output/entry.png"
    else:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "entry.png")
    write_png(path, rgb, OUT_W, OUT_H)


if __name__ == "__main__":
    main()
