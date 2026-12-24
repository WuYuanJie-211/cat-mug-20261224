# The Cat Clearly Did Not Knock Over That Mug

[![make.fun](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![rank](https://make.fun/badge/rank/WuYuanJie-211/cat-mug-20261224.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![reward](https://make.fun/badge/reward/WuYuanJie-211/cat-mug-20261224.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)

An orange tabby sits bolt upright on the kitchen table, eyes enormous,
one paw raised in a frozen "who, me?" — beside a teal mug lying on its
side, coffee still pouring into a glossy puddle. A trail of wet coffee
paw prints leads from the puddle straight to the cat, and there is a
single coffee droplet on the raised paw — and another on a whisker tip.
The spoon has been knocked aside, the saucer sits abandoned under the
spill, and steam is still curling off the coffee. The cat has no comment.

The joke is staged to read at thumbnail size: one huge cat, one huge
toppled mug, one huge puddle, high contrast, no caption. Everything
else — the sunny window, the shelf of jars, the hanging plant — is just
the warm kitchen the crime did not happen in.

## How it works

`main.py` is a small hand-written rasterizer in pure Python standard
library — no Pillow, no third-party packages at all. It paints the scene
from filled ellipses (including rotated ones), scanline polygons, thick
stamped lines, arcs and cubic beziers onto an RGB bytearray at twice the
output size, box-downsamples to 1024×1024 for anti-aliased edges, and
encodes the PNG by hand with `zlib` and `struct`. The output is fully
deterministic: every run produces byte-identical bytes.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` when `/output` exists, otherwise `entry.png`
next to the script. The image is exactly 1024×1024 and well under 1 MiB.
