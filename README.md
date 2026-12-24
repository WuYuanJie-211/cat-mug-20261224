# The Cat Clearly Did Not Knock Over That Mug

[![make.fun](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![rank](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/WuYuanJie-211/cat-mug-20261224/rank.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)
[![reward](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22/WuYuanJie-211/cat-mug-20261224/reward.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-f5637f22)

An orange tabby sits primly on the kitchen table, both front paws
planted neatly side by side, head tilted, enormous eyes glancing up
and away — the picture of innocence. Beside it a teal mug lies on its
side, coffee still pouring into a glossy puddle on the pale tabletop.
A trail of bold wet coffee paw prints leads from the puddle straight
to the cat, and the mug-side paw is dipped in coffee to the toes. The
spoon has been knocked aside, the saucer sits abandoned under the
spill, and steam is still curling off the coffee. The cat has no comment.

The joke is staged to read at thumbnail size: one huge cat, one huge
toppled mug, one huge puddle, high contrast, no caption. Everything
else — the muted window, the shelf of jars, the hanging plant — is just
the quiet kitchen the crime did not happen in.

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
