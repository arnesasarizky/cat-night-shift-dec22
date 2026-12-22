# Cat Night Shift

[![Last commit](https://img.shields.io/github/last-commit/arnesasarizky/cat-night-shift-dec22)](https://github.com/arnesasarizky/cat-night-shift-dec22)
[![License](https://img.shields.io/github/license/arnesasarizky/cat-night-shift-dec22)](https://github.com/arnesasarizky/cat-night-shift-dec22)
[![Repo size](https://img.shields.io/github/repo-size/arnesasarizky/cat-night-shift-dec22)](https://github.com/arnesasarizky/cat-night-shift-dec22)

One square 1024x1024 image for the make.fun bounty "One Image: A Cat
Working the Night Shift at a Convenience Store".

Miso, the night manager, has run this till for years. It is 3 a.m. (the
clock says so), the coffee says 3AM, the only purchase is a bag of cat
treats, and the sign on the counter is final: NO REFUNDS, NO EXCEPTIONS.

`main.py` is a pure-stdlib procedural illustration: a small
signed-distance rasterizer (ellipses, rounded rects, capsules, polygons,
radial glows and a 5x7 bitmap font) paints the scene into a pixel buffer
and writes `/output/entry.png` (or `$MAKEFUN_OUTPUT_DIR/entry.png`) as a
PNG via zlib. No third-party packages, fully deterministic — two runs
produce byte-identical output.

Run it with:

```sh
python3 -P -s main.py
```
