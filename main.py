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
WALL_TOP = C("#f7d9a8")
WALL_BOT = C("#f2b880")
TABLE_TOP = C("#b97a45")
TABLE_BOT = C("#8a5527")
TABLE_LINE = C("#7c4a20")
SKY = C("#aee2f5")
SKY_DEEP = C("#7cc7ec")
SUN = C("#ffd94d")
HILL = C("#8fd07a")
FRAME = C("#fff6e8")
FRAME_EDGE = C("#c98d54")
SHELF = C("#9c6535")
LEAF = C("#4d9e57")
LEAF_DARK = C("#35703f")
POT = C("#d96c4a")
JAR_A = C("#7fb8c9")
JAR_B = C("#e8a2b4")
JAR_C = C("#f2d06b")
SHADOW = C("#9a6530")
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
    cv.vgrad(0, 730, WALL_TOP, WALL_BOT)
    cv.vgrad(730, 1024, TABLE_TOP, TABLE_BOT)
    # tabletop plank seams converging slightly toward the viewer
    for x_top, x_bot in ((90, 10), (330, 300), (570, 590), (810, 880)):
        cv.line(x_top, 732, x_bot, 1024, 5, TABLE_LINE, alpha=0.55)
    cv.rect(0, 724, 1024, 736, TABLE_LINE)

    # window, upper right: daylight, sun, hills (clipped to the glass)
    cv.rrect(688, 58, 972, 404, 18, FRAME_EDGE)
    cv.rrect(704, 74, 956, 388, 12, SKY)
    cv.clip = (704 * SS, 74 * SS, 956 * SS - 1, 388 * SS - 1)
    cv.ellipse(830, 250, 200, 120, SKY_DEEP, alpha=0.4)
    cv.disc(890, 138, 40, SUN)
    cv.ellipse(772, 402, 180, 84, HILL)
    cv.ellipse(936, 414, 160, 92, LEAF)
    cv.disc(762, 128, 26, FRAME)
    cv.disc(796, 118, 32, FRAME)
    cv.disc(828, 130, 24, FRAME)
    cv.clip = None
    cv.rect(824, 74, 840, 388, FRAME)
    cv.rect(704, 222, 956, 238, FRAME)
    cv.rrect(672, 396, 988, 424, 10, FRAME)

    # shelf with jars, upper left
    cv.rect(46, 196, 308, 214, SHELF)
    cv.rrect(66, 118, 128, 196, 10, JAR_A)
    cv.rect(66, 140, 128, 152, FRAME, )
    cv.rrect(142, 96, 212, 196, 10, JAR_B)
    cv.rect(142, 124, 212, 138, FRAME)
    cv.rrect(226, 128, 288, 196, 10, JAR_C)
    cv.rect(226, 148, 288, 160, FRAME)

    # hanging plant between the shelf and the window
    cv.line(612, 0, 612, 52, 5, SHELF)
    for dx, dy, r in ((-36, 66, 30), (0, 48, 38), (36, 66, 30),
                      (-20, 92, 26), (22, 94, 26)):
        cv.disc(612 + dx, dy, r, LEAF)
    cv.disc(594, 84, 17, LEAF_DARK)
    cv.disc(632, 88, 15, LEAF_DARK)
    cv.polygon([(572, 96), (652, 96), (638, 156), (586, 156)], POT)
    cv.rect(566, 88, 658, 104, C("#c25736"))

    # soft contact shadows on the table
    cv.ellipse(392, 922, 268, 46, SHADOW, alpha=0.55)
    cv.ellipse(770, 908, 230, 42, SHADOW, alpha=0.5)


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

    # planted front leg + prim paw (viewer left), outlined against belly
    cv.line(318, 720, 306, 876, 92, CAT_DARK)
    cv.line(318, 720, 306, 876, 80, CAT)
    cv.ellipse(302, 896, 62, 34, CREAM)
    for dx in (-30, 0, 30):
        cv.line(302 + dx, 878, 302 + dx, 902, 6, CAT_STRIPE)

    # ears (behind head)
    cv.polygon([(222, 300), (252, 118), (372, 210)], CAT)
    cv.polygon([(562, 300), (532, 118), (412, 210)], CAT)
    cv.polygon([(258, 272), (276, 164), (344, 222)], PINK)
    cv.polygon([(526, 272), (508, 164), (440, 222)], PINK)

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

    # muzzle
    cv.ellipse(348, 478, 58, 42, CREAM)
    cv.ellipse(436, 478, 58, 42, CREAM)

    # enormous innocent eyes, staring straight at the viewer
    for ex in (306, 478):
        cv.ellipse(ex, 366, 62, 74, EYE_WHITE)
        cv.disc(ex, 376, 40, IRIS)
        cv.disc(ex, 376, 21, PUPIL)
        cv.disc(ex - 14, 356, 11, EYE_WHITE)
        cv.disc(ex + 15, 392, 6, EYE_WHITE)
        # upper lid line, raised in surprise
        cv.arc(ex, 360, 64, 76, math.radians(195), math.radians(345),
               9, CAT_STRIPE)
    # raised brows
    cv.arc(306, 282, 52, 30, math.radians(200), math.radians(340),
           11, CAT_STRIPE)
    cv.arc(478, 282, 52, 30, math.radians(200), math.radians(340),
           11, CAT_STRIPE)

    # tiny nose and mouth
    cv.polygon([(374, 452), (410, 452), (392, 474)], NOSE)
    cv.arc(374, 478, 19, 15, math.radians(15), math.radians(165),
           7, MOUTH)
    cv.arc(410, 478, 19, 15, math.radians(15), math.radians(165),
           7, MOUTH)

    # whiskers
    for sx, sy, ex, ey in ((300, 462, 150, 430), (298, 486, 152, 492),
                           (302, 508, 176, 548), (484, 462, 634, 430),
                           (486, 486, 632, 492), (482, 508, 608, 548)):
        cv.line(sx, sy, ex, ey, 6, WHISKER)

    # raised "who, me?" arm, drawn over the body so it reads as one limb
    cv.line(540, 660, 618, 500, 88, CAT_DARK)
    cv.line(540, 660, 618, 500, 76, CAT)
    cv.line(560, 596, 606, 578, 13, CAT_STRIPE)
    cv.line(578, 548, 622, 532, 13, CAT_STRIPE)
    # raised paw with toe beans, frozen beside the face
    cv.ellipse(628, 436, 58, 70, CAT_DARK)
    cv.ellipse(628, 436, 52, 64, CREAM)
    cv.ellipse(628, 462, 27, 21, PINK)
    for dx, dy in ((-32, -30), (-11, -42), (11, -42), (32, -30)):
        cv.ellipse(628 + dx, 436 + dy, 11, 14, PINK)
    # the tell: one coffee droplet on the raised paw
    cv.disc(614, 456, 11, COFFEE)
    cv.disc(610, 452, 4, COFFEE_GLOSS)
    # ...and one on a whisker tip
    cv.disc(152, 430, 8, COFFEE)

    # tail tip wrapped in front of the feet, striped
    cv.arc(392, 856, 240, 84, math.radians(18), math.radians(162),
           50, CAT)
    for ang in (45, 75, 105, 135):
        a = math.radians(ang)
        x = 392 + 240 * math.cos(a)
        y = 856 + 84 * math.sin(a)
        cv.line(x, y - 20, x, y + 20, 14, CAT_STRIPE)


def paint_mug_and_spill(cv):
    # saucer the mug escaped from, peeking out behind the puddle
    cv.ellipse(866, 894, 146, 32, SAUCER)
    cv.ellipse(866, 890, 100, 20, MUG_LIGHT)

    # handle loop sticking up from the toppled mug
    cv.arc(836, 698, 76, 70, math.radians(180), math.radians(360),
           34, MUG_DARK)
    cv.arc(836, 698, 76, 70, math.radians(185), math.radians(355),
           20, MUG)

    # mug body on its side: opening to the left, base to the right
    cv.polygon([(684, 710), (928, 728), (928, 882), (684, 900)], MUG)
    cv.polygon([(684, 710), (928, 728), (928, 784), (684, 770)], MUG_LIGHT)
    cv.ellipse(928, 805, 38, 76, MUG_DARK)          # base cap
    cv.ellipse(928, 805, 24, 56, MUG)
    # simple paw motif on the mug flank
    cv.ellipse(812, 822, 29, 23, FRAME)
    for dx, dy in ((-35, -29), (-12, -41), (12, -41), (35, -29)):
        cv.ellipse(812 + dx, 822 + dy, 11, 15, FRAME)
    # opening rim + the coffee still inside
    cv.ellipse(684, 805, 57, 95, MUG_DARK)
    cv.ellipse(684, 805, 43, 79, FRAME)
    cv.ellipse(690, 810, 35, 67, COFFEE)
    cv.ellipse(682, 778, 15, 29, COFFEE_LIGHT)

    # coffee pouring out of the mouth, down to the table
    cv.bezier((656, 852), (612, 886), (602, 918), (618, 948),
              34, COFFEE)
    cv.bezier((648, 858), (618, 890), (612, 916), (624, 940),
              12, COFFEE_LIGHT)

    # the great glossy puddle spreading toward the bottom edge
    for cx, cy, rx, ry in ((760, 958, 262, 60), (644, 938, 104, 40),
                           (908, 936, 150, 44), (800, 992, 240, 42)):
        cv.ellipse(cx, cy, rx, ry, COFFEE)
    cv.arc(736, 954, 204, 36, math.radians(160), math.radians(320),
           10, COFFEE_GLOSS, alpha=0.8)
    cv.arc(884, 938, 84, 19, math.radians(170), math.radians(330),
           8, COFFEE_GLOSS, alpha=0.8)
    cv.ellipse(648, 948, 42, 10, COFFEE_LIGHT, alpha=0.7)

    # splash droplets
    for cx, cy, r in ((556, 900, 12), (590, 868, 9), (986, 890, 11),
                      (1004, 934, 9), (532, 952, 10), (700, 892, 8)):
        cv.disc(cx, cy, r, COFFEE)

    # one soft steam curl rising from the mug mouth
    cv.bezier((668, 726), (640, 678), (694, 646), (668, 592),
              10, STEAM, alpha=0.45)
    cv.bezier((760, 700), (736, 658), (782, 630), (760, 584),
              8, STEAM, alpha=0.32)

    # spoon knocked aside, clear of the puddle
    cv.line(150, 968, 252, 922, 13, STEEL_DARK)
    cv.ellipse(138, 972, 34, 20, STEEL, rot=math.radians(24))
    cv.ellipse(138, 972, 22, 12, STEEL_DARK, rot=math.radians(24))


def paint_paw_prints(cv):
    """Wet coffee paw prints: puddle -> cat.  The evidence trail."""
    prints = ((482, 926, 1.0, -16), (424, 962, 0.92, 10),
              (356, 976, 0.85, -8))
    for cx, cy, s, tilt in prints:
        cv.ellipse(cx, cy, 21 * s, 16 * s, COFFEE,
                   rot=math.radians(tilt))
        for dx, dy in ((-24, -16), (-8, -24), (9, -24), (25, -15)):
            cv.ellipse(cx + dx * s, cy + dy * s, 8 * s, 10 * s, COFFEE)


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
